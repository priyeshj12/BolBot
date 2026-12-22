import pytest

from bolbot.clock import Clock
from bolbot.errors import GiveUp, SiteError
from bolbot.release import Release
from bolbot.stats import Stats
from bolbot.tasks import NEXT_STATES, State, Task, backoff
from demo.shop import FakeSite


@pytest.fixture
def release(make_release):
    return make_release()


@pytest.fixture
def task(release, config):
    account = config.accounts[0]
    task = Task(0, release, "Safe", account, account.url, account.product_code)
    task.proxy = release.proxies.get()
    return task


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
    attempts, errors = [], []

    def step():
        attempts.append(release.clock.now)
        raise SiteError("nope")

    def body():
        try:
            task.do(State.LOGIN, step)
        except GiveUp as error:
            errors.append(str(error))

    release.clock.start_thread(body)
    release.clock.run()
    assert errors == ["No luck after 3 attempts"]
    assert attempts == [0, 2, 6]


def test_with_the_real_clock_and_threads(config):
    """Everything real except the shop, so this one really races."""
    clock = Clock()
    scenario = {
        "restocks": [{"at": 0, "stock": 5, "rivals": 0, "price": 49.99}],
        "chances": dict.fromkeys(["captcha", "proxy_error", "site_error", "bad_login", "payment_failed"], 0),
    }
    config.settings.update(delay=100, atcDelay=0, timeOut=4)
    lines = []
    release = Release(config, Stats(), clock, FakeSite(scenario, clock, 1).make_shop, lines.append)
    release.run_safe(config.accounts[:3])
    assert [task.state for task in release.tasks] == [State.SUCCESS] * 3
    assert len(release.stats.orders) == 3
