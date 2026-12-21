from random import Random

import pytest

from bolbot.engine.clock import Clock
from bolbot.engine.scheduler import Scheduler, Worker
from bolbot.errors import CaptchaExpired, CaptchaFailed
from bolbot.events import CaptchaChanged, CaptchaStatus, Event, EventBus
from bolbot.masking import Secret
from bolbot.models import Account
from bolbot.services.captcha import TOKEN_LIFETIME, CaptchaQueue, CaptchaToken
from bolbot.services.proxies import ProxyHealth
from bolbot.sim.catalog import Catalog
from bolbot.sim.scenario import Rates
from bolbot.sim.store import SimulatedStore
from bolbot.store import LoginTokens, Session


class Bench:
    """A captcha queue with everything around it."""

    def __init__(self, *, slots: int = 1, failure_rate: float = 0.0) -> None:
        self.scheduler = Scheduler(Clock(None))
        self.events: list[CaptchaChanged] = []
        self.bus = EventBus()
        self.bus.subscribe(self._keep)
        self.queue = CaptchaQueue(
            self.scheduler,
            self.bus,
            slots=slots,
            solve_seconds=(5, 5),
            failure_rate=failure_rate,
        )

    def _keep(self, event: Event) -> None:
        if isinstance(event, CaptchaChanged):
            self.events.append(event)

    def solve(self, worker: Worker) -> CaptchaToken:
        return self.queue.solve(worker, worker.name, "login", Random(1))

    def history(self, ticket: str) -> list[tuple[float, CaptchaStatus]]:
        return [(e.at, e.status) for e in self.events if e.ticket == ticket]


def test_unused_token_expires_after_120_seconds() -> None:
    bench = Bench()
    tokens: list[CaptchaToken] = []
    bench.scheduler.spawn("T1", lambda worker: tokens.append(bench.solve(worker)))
    bench.scheduler.run()
    assert TOKEN_LIFETIME == 120
    assert tokens[0].expires_at == 125
    assert bench.history("C001") == [
        (0, CaptchaStatus.WAITING),
        (0, CaptchaStatus.SOLVING),
        (5, CaptchaStatus.READY),
        (125, CaptchaStatus.EXPIRED),
    ]


def test_used_token_does_not_expire() -> None:
    bench = Bench()
    bench.scheduler.spawn(
        "T1", lambda worker: bench.queue.mark_used(bench.solve(worker))
    )
    bench.scheduler.run()
    assert bench.history("C001")[-1] == (5, CaptchaStatus.USED)


def test_challenges_queue_for_a_free_slot() -> None:
    bench = Bench(slots=1)
    for name in ("T1", "T2"):
        bench.scheduler.spawn(name, bench.solve)
    bench.scheduler.run()
    assert (5, CaptchaStatus.SOLVING) in bench.history("C002")
    assert (10, CaptchaStatus.READY) in bench.history("C002")


def test_failed_challenge_raises() -> None:
    bench = Bench(failure_rate=1.0)
    caught: list[CaptchaFailed] = []

    def body(worker: Worker) -> None:
        with pytest.raises(CaptchaFailed) as problem:
            bench.solve(worker)
        caught.append(problem.value)

    bench.scheduler.spawn("T1", body)
    bench.scheduler.run()
    assert len(caught) == 1


def test_stopping_a_task_frees_its_place_in_the_queue() -> None:
    bench = Bench(slots=1)
    first = bench.scheduler.spawn("T1", bench.solve)
    bench.scheduler.spawn("T2", bench.solve)
    bench.scheduler.call_later(1, lambda: bench.scheduler.cancel(first))
    bench.scheduler.run()
    assert bench.history("C001")[-1] == (1, CaptchaStatus.CANCELLED)
    assert (10, CaptchaStatus.READY) in bench.history("C002")


def test_store_refuses_an_expired_token() -> None:
    rates = Rates(
        captcha=1,
        captcha_failure=0,
        captcha_seconds=(1, 1),
        proxy_failure=0,
        rate_limit=0,
        forbidden=0,
        server_error=0,
        login_rejected=0,
        payment_declined=0,
    )
    store = SimulatedStore(
        Catalog((), seed=1), rates, EventBus(), seed=1, now=lambda: 120.0
    )
    proxy = ProxyHealth("direct", latency_ms=1, unreliability=0)
    session = Session("T1", Random(1), proxy, "test", sleep=lambda _seconds: None)
    account = Account("demo@example.com", Secret("x"))
    tokens = LoginTokens(Secret("a"), Secret("b"))
    store.log_in(session, account, tokens, CaptchaToken("C1", Secret("t"), 120.001))
    with pytest.raises(CaptchaExpired):
        store.log_in(session, account, tokens, CaptchaToken("C1", Secret("t"), 120.0))
