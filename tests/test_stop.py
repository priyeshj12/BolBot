"""What happens after ctrl+c, with the real tasks, requests and clock where that matters."""
import threading

import pytest
from test_shop import BASKET_PAGE, CHECKOUT_PAGE, LOGIN_PAGE, OFFERS_PAGE, FakeAnswers

from bolbot import endpoints
from bolbot.clock import Clock, Stopped
from bolbot.errors import SiteError
from bolbot.proxies import Proxy
from bolbot.release import Release
from bolbot.shop import BolShop
from bolbot.stats import Stats
from bolbot.tasks import State
from demo.clock import SimulatedClock
from demo.shop import FakeShop

IDEAL = "https://pay.example.com/ideal"
BEFORE_PAYMENT = [
    ("Home",),
    (LOGIN_PAGE,),
    ("{}",),
    ("Account",),
    (OFFERS_PAGE,),  # the monitor
    (BASKET_PAGE,),
    ("",),  # delete the old items
    ("",),
    (OFFERS_PAGE,),
    ("{}",),
    (CHECKOUT_PAGE,),
]
PAYMENT = [
    ('{"orderNumber": "555", "paymentPlanLines": [{"idealBankName": "ING"}]}',),
    ('{"data": {"hash": "h4sh", "callbackPath": "/back"}}',),
    ("", 200, IDEAL),
]
AFTERPAY = [('{"orderNumber": "777"}',)]


class Site(FakeAnswers):
    """Calls on_request(number) while a request is on its way."""

    def __init__(self, answers, on_request):
        super().__init__()
        self.on_request = on_request
        for answer in answers:
            self.add(*answer)

    def send(self, request, **kwargs):
        response = super().send(request, **kwargs)
        self.on_request(len(self.requests))
        return response


@pytest.fixture
def make_real_release(config):
    """Everything real, except that the answers come from the site."""

    def make(site):
        def make_shop(proxy, clock):
            shop = BolShop(proxy, clock)
            shop.session.mount("https://", site)
            return shop

        config.settings.update(delay=0, atcDelay=0)
        lines = []
        release = Release(config._replace(proxies=[]), Stats(), Clock(), make_shop, lines.append)
        release.lines = lines
        return release

    return make


@pytest.mark.parametrize("clock", [Clock(), SimulatedClock()])
def test_a_payment_goes_on_after_a_stop(clock):
    log = []

    def pay():
        clock.must_finish()
        clock.stop()
        clock.sleep(1)  # longer than the patience for the others
        clock.check_stop()
        log.append("paid")

    def pay_too_late():
        clock.sleep(0)
        clock.must_finish()
        log.append("paid too late")

    clock.start_thread(pay)
    clock.start_thread(clock.sleep, 1000)
    clock.start_thread(pay_too_late, delay=0.5)
    clock.run()
    assert log == ["paid"]


@pytest.mark.parametrize("clock", [Clock(), SimulatedClock()])
def test_nothing_starts_after_a_stop(clock):
    started = []
    site = Site([("Home",)], None)
    shop = BolShop(Proxy(), clock)
    shop.session.mount("https://", site)
    clock.stop()
    clock.start_thread(started.append, "thread")
    clock.run()
    for start in (shop.open_homepage, clock.must_finish):
        with pytest.raises(Stopped):
            start()
    assert started == site.requests == []


def test_nothing_is_logged_after_a_stop(make_release):
    release = make_release()
    release.log("Task 0", "before")
    release.clock.stop()
    with pytest.raises(Stopped):
        release.log("Task 0", "after")
    assert len(release.lines) == 1


@pytest.mark.parametrize("afterpay", [False, True])
def test_stop_during_every_request(make_real_release, config, afterpay):
    answers = BEFORE_PAYMENT + (AFTERPAY if afterpay else PAYMENT)
    account = config.accounts[0]._replace(afterpay=afterpay, quantity=1, max_price=None)
    for stop_at in range(1, len(answers) + 1):
        site = Site(answers, lambda number, stop_at=stop_at: number == stop_at and release.clock.stop())
        release = make_real_release(site)
        release.run_safe([account])
        results = (len(site.requests), len(release.stats.orders), release.stats.stopped, release.stats.failed.total())
        if stop_at <= len(BEFORE_PAYMENT):
            assert results == (stop_at, 0, 1, 0)
        else:
            assert results == (len(answers), 1, 0, 0)
            assert "Checkout complete" in release.lines[-1]


def test_a_redirect_is_not_followed_after_a_stop():
    clock = Clock()
    site = Site([("", 302), ("Home",)], lambda number: clock.stop())
    send = site.send

    def redirect(request, **kwargs):
        response = send(request, **kwargs)
        response.headers["Location"] = endpoints.HOME
        return response

    site.send = redirect
    shop = BolShop(Proxy(), clock)
    shop.session.mount("https://", site)
    with pytest.raises(Stopped):
        shop.open_homepage()
    assert len(site.requests) == 1


def test_a_hanging_request_is_left_behind(make_real_release, config):
    answer = threading.Event()

    def hang(number):
        if number == 3:
            release.clock.stop()
        answer.wait(60)

    site = Site(BEFORE_PAYMENT * 3, hang)
    release = make_real_release(site)
    release.run_safe(config.accounts[:3])
    hanging = [thread for thread in release.clock._threads if thread.is_alive()]
    assert len(hanging) == 3
    assert all(thread.daemon for thread in hanging)  # or they keep the program open
    assert [task.state for task in release.tasks] == [State.STOPPED] * 3
    assert release.stats.stopped == 3

    # Nothing happens any more when the answer comes after all
    lines = list(release.lines)
    answer.set()
    for thread in hanging:
        thread.join(60)
        assert not thread.is_alive()
    assert len(site.requests) == 3
    assert release.lines == lines
    assert (release.stats.stopped, release.stats.retries, release.stats.failed.total()) == (3, 0, 0)


def test_a_task_that_was_stopped_can_not_fail_too(make_release, config):
    release = make_release()
    release.clock.stop()
    release.run_safe(config.accounts[:1])
    with pytest.raises(Stopped):
        release.tasks[0].set_state(State.FAILED)
    assert release.stats.stopped == 1


def test_a_failed_payment_is_tried_again_after_a_stop(make_release, config, monkeypatch):
    release = make_release("quiet_restock")
    finish_payment = FakeShop.finish_payment
    failed = []

    def fail_once(shop, *args):
        if not failed:
            failed.append(shop)
            release.clock.stop()
            raise SiteError("Status 503")
        return finish_payment(shop, *args)

    monkeypatch.setattr(FakeShop, "finish_payment", fail_once)
    release.run_safe(config.accounts[:1])
    assert failed
    assert len(release.stats.orders) == 1


def test_every_task_counts_once(make_release, config):
    paid = 0
    for moment in range(0, 40, 2):
        first, second = make_release(seed=3), make_release(seed=3)
        for release in (first, second):
            release.clock.start_thread(release.clock.stop, delay=moment)
            release.run_safe(config.accounts)
            stats = release.stats
            assert len(stats.orders) + stats.failed.total() + stats.stopped == len(config.accounts)
            assert {task.state for task in release.tasks} <= {State.SUCCESS, State.FAILED, State.STOPPED}
        assert first.lines == second.lines
        paid = max(paid, len(first.stats.orders))
    assert paid
