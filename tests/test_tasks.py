import random

import pytest

from bolbot.captcha import TOKEN_SECONDS, Token
from bolbot.errors import GiveUp, SiteError
from bolbot.shop import Offer, find_shop_offer
from bolbot.tasks import NEXT_STATES, BuyTask, State, backoff, get_random_string


@pytest.fixture
def release(make_release):
    release = make_release()
    release.chances.update(dict.fromkeys(release.chances, 0))
    return release


@pytest.fixture
def task(release, config):
    task = BuyTask(0, release, "Safe", config.tasks[1], config.tasks[1].url, config.tasks[1].product_code)
    task.proxy = release.proxies.get()
    return task


def run(release, function, *args):
    """Run something in a task thread and return what it raised, if anything."""
    errors = []

    def body():
        try:
            function(*args)
        except (GiveUp, SiteError) as error:
            errors.append(error)

    release.clock.start_thread(body)
    release.clock.run()
    return errors[0] if errors else None


def test_states_of_a_checkout(task):
    for state in (State.LOGIN, State.MONITOR, State.CART, State.CHECKOUT, State.PAYMENT, State.SUCCESS):
        task.set_state(state)


def test_states_can_not_be_skipped(task):
    with pytest.raises(RuntimeError, match="from idle to payment"):
        task.set_state(State.PAYMENT)
    assert task.state is State.IDLE


def test_sold_out_goes_back_to_monitor():
    assert State.MONITOR in NEXT_STATES[State.CART] & NEXT_STATES[State.CHECKOUT]


def test_backoff():
    assert [backoff(attempt) for attempt in (1, 2, 3, 10)] == [2, 4, 8, 30]


def test_retries_stop(release, task):
    attempts = []

    def step():
        attempts.append(release.clock.now)
        raise SiteError("nope")

    error = run(release, task.do, State.LOGIN, step)
    assert "3 attempts" in str(error)
    assert attempts == [0, 2, 6]


def test_retry_can_work(release, task):
    answers = [SiteError("nope"), None]

    def step():
        answer = answers.pop(0)
        if answer:
            raise answer

    assert run(release, task.do, State.LOGIN, step) is None
    assert task.stats.retries == 1


def test_captcha_token_expires(release, task):
    release.clock.now = 200.0
    good, old = Token("fake", 200.001), Token("fake", 200.0)
    assert TOKEN_SECONDS == 120
    assert release.captchas.is_valid(good)
    assert not release.captchas.is_valid(old)
    release.shop.check_captcha(task, good)
    with pytest.raises(SiteError, match="expired"):
        release.shop.check_captcha(task, old)


def test_captcha_slots(release):
    done = []

    def solve(name):
        token = release.captchas.solve(name, random.Random(1))
        assert token.expires == pytest.approx(release.clock.now + 120)
        done.append(name)

    for number in range(5):
        release.clock.start_thread(solve, f"Task {number}")
    release.clock.run()
    assert len(done) == 5
    assert sum("Waiting for a captcha slot" in line for line in release.lines) == 2


def test_only_the_shop_itself_counts():
    other, shop = Offer("Bolder Deals", 5, 100), Offer("bol.com", 5, 100)
    assert find_shop_offer([other]) is None
    assert find_shop_offer([other, shop]) is shop


def test_random_string_has_a_new_length_every_time():
    rng = random.Random(1)
    assert {len(get_random_string(rng)) for _ in range(500)} == set(range(6, 18))
