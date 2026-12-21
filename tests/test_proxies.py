from collections.abc import Callable

from bolbot.events import Event, EventBus, ProxyChanged, ProxyStatus
from bolbot.masking import Secret
from bolbot.services.proxies import DIRECT, Proxy, ProxyPool


class Clock:
    """A clock that moves by hand and runs what became due on the way."""

    def __init__(self) -> None:
        self.now = 0.0
        self._planned: list[tuple[float, Callable[[], None]]] = []

    def __call__(self) -> float:
        return self.now

    def call_later(self, delay: float, action: Callable[[], None]) -> None:
        self._planned.append((self.now + delay, action))

    def move_to(self, moment: float) -> None:
        due = [plan for plan in self._planned if plan[0] <= moment]
        self._planned = [plan for plan in self._planned if plan[0] > moment]
        for self.now, action in due:
            action()
        self.now = moment


def build(count: int, clock: Clock, events: list[Event] | None = None) -> ProxyPool:
    bus = EventBus()
    if events is not None:
        bus.subscribe(events.append)
    proxies = [
        Proxy(f"192.0.2.{n}", 8080, Secret("user"), Secret("hunter2"))
        for n in range(1, count + 1)
    ]
    return ProxyPool(
        proxies,
        seed=1,
        bus=bus,
        now=clock,
        call_later=clock.call_later,
        bench_after=2,
        bench_seconds=30,
    )


def test_empty_pool_connects_directly_and_is_never_benched() -> None:
    clock = Clock()
    pool = build(0, clock)
    proxy = pool.assign()
    for _ in range(5):
        pool.report_failure(proxy)
    assert proxy.label == DIRECT
    assert proxy.status(clock()) is not ProxyStatus.BENCHED


def test_tasks_are_spread_over_the_pool() -> None:
    pool = build(3, Clock())
    assert len({pool.assign().label for _ in range(3)}) == 3


def test_failing_proxy_is_benched_and_comes_back() -> None:
    clock = Clock()
    events: list[Event] = []
    pool = build(2, clock, events)
    bad = pool.assign()
    pool.report_failure(bad)
    assert bad.status(clock()) is not ProxyStatus.BENCHED
    pool.report_failure(bad)
    assert bad.status(clock()) is ProxyStatus.BENCHED
    assert all(pool.assign() is not bad for _ in range(5))
    clock.move_to(30.0)
    assert bad.status(clock()) is not ProxyStatus.BENCHED
    assert bad.failures == 0
    statuses = [event.status for event in events if isinstance(event, ProxyChanged)]
    assert [status is ProxyStatus.BENCHED for status in statuses] == [
        False,
        True,
        False,
    ]


def test_success_resets_the_failure_count() -> None:
    clock = Clock()
    pool = build(1, clock)
    proxy = pool.assign()
    pool.report_failure(proxy)
    pool.report_success(proxy)
    pool.report_failure(proxy)
    assert proxy.status(clock()) is not ProxyStatus.BENCHED


def test_rotation_avoids_the_proxy_that_just_failed() -> None:
    pool = build(2, Clock())
    first = pool.assign()
    pool.release(first)
    assert pool.assign(avoid=first.label) is not first


def test_all_benched_uses_the_first_one_back() -> None:
    clock = Clock()
    pool = build(2, clock)
    first, second = pool.members
    for proxy, moment in ((second, 0.0), (first, 10.0)):
        clock.move_to(moment)
        pool.report_failure(proxy)
        pool.report_failure(proxy)
    assert pool.assign() is second


def test_proxy_test_benches_and_recovers() -> None:
    clock = Clock()
    pool = build(1, clock)
    (proxy,) = pool.members
    pool.record_test(proxy, 500, passed=True)
    assert proxy.status(clock()) is ProxyStatus.SLOW
    pool.record_test(proxy, 500, passed=False)
    pool.record_test(proxy, 500, passed=False)
    assert proxy.status(clock()) is ProxyStatus.BENCHED
    pool.record_test(proxy, 50, passed=True)
    assert proxy.status(clock()) is ProxyStatus.HEALTHY


def test_credentials_stay_hidden() -> None:
    proxy = Proxy("192.0.2.1", 8080, Secret("user"), Secret("hunter2"))
    assert str(proxy) == "192.0.2.1:8080:****:****"
    assert "hunter2" not in repr(proxy)
