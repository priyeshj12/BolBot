"""Simulated proxy pool: assignment, health, benching, rotation and a tester.

The proxies are labels. No connection is ever made through them, or to them.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from random import Random
from typing import Final

from bolbot.events import EventBus, ProxyChanged, ProxyStatus
from bolbot.masking import MASK, Secret
from bolbot.sim.rng import derive

SLOW_FROM_MS: Final = 250
DIRECT: Final = "direct"


@dataclass(frozen=True, slots=True)
class Proxy:
    host: str
    port: int
    user: Secret
    password: Secret

    @property
    def label(self) -> str:
        """Host and port. Credentials never appear in a label."""
        return f"{self.host}:{self.port}"

    def __str__(self) -> str:
        return f"{self.label}:{MASK}:{MASK}"


@dataclass(slots=True, eq=False)
class ProxyHealth:
    """What the pool knows about one proxy, or about the direct connection."""

    label: str
    latency_ms: int
    unreliability: float
    failures: int = 0
    benched_until: float = 0.0
    tasks: int = 0

    def status(self, now: float) -> ProxyStatus:
        if self.benched_until > now:
            return ProxyStatus.BENCHED
        return (
            ProxyStatus.SLOW if self.latency_ms >= SLOW_FROM_MS else ProxyStatus.HEALTHY
        )


class ProxyPool:
    def __init__(
        self,
        proxies: Sequence[Proxy],
        *,
        seed: int,
        bus: EventBus,
        now: Callable[[], float],
        call_later: Callable[[float, Callable[[], None]], None],
        bench_after: int,
        bench_seconds: float,
    ) -> None:
        self._bus = bus
        self._now = now
        self._call_later = call_later
        self._bench_after = bench_after
        self._bench_seconds = bench_seconds
        self.direct = ProxyHealth(DIRECT, latency_ms=40, unreliability=0.2)
        self._pool = [
            self._describe(proxy, derive(seed, "proxy", proxy.label))
            for proxy in proxies
        ]

    @staticmethod
    def _describe(proxy: Proxy, rng: Random) -> ProxyHealth:
        return ProxyHealth(
            proxy.label,
            latency_ms=round(rng.uniform(40, 320)),
            unreliability=rng.uniform(0.2, 2.0),
        )

    @property
    def members(self) -> tuple[ProxyHealth, ...]:
        return tuple(self._pool)

    def assign(self, *, avoid: str = "") -> ProxyHealth:
        """Pick the least used proxy that is not benched.

        An empty pool means a direct connection. When every proxy is benched, the one that
        comes back first is used, so a task never crashes over its proxies.
        """
        if not self._pool:
            self.direct.tasks += 1
            return self.direct
        now = self._now()
        usable = [p for p in self._pool if p.status(now) is not ProxyStatus.BENCHED]
        if len(usable) > 1:
            usable = [p for p in usable if p.label != avoid]
        chosen = (
            min(usable, key=lambda p: p.tasks)
            if usable
            else min(self._pool, key=lambda p: p.benched_until)
        )
        chosen.tasks += 1
        return chosen

    def release(self, proxy: ProxyHealth) -> None:
        proxy.tasks -= 1

    def report_success(self, proxy: ProxyHealth) -> None:
        proxy.failures = 0

    def report_failure(self, proxy: ProxyHealth) -> None:
        """Count a failure and bench the proxy once it reaches the limit."""
        proxy.failures += 1
        if proxy.failures >= self._bench_after and proxy is not self.direct:
            proxy.benched_until = self._now() + self._bench_seconds
            self._call_later(self._bench_seconds, partial(self._return, proxy))
        self._publish(proxy)

    def _return(self, proxy: ProxyHealth) -> None:
        """Let a benched proxy play again with a clean record."""
        if proxy.benched_until == self._now():
            proxy.failures = 0
            self._publish(proxy)

    def record_test(self, proxy: ProxyHealth, latency_ms: int, *, passed: bool) -> None:
        """Store the outcome of a simulated proxy test."""
        proxy.latency_ms = latency_ms
        if passed:
            proxy.failures = 0
            proxy.benched_until = 0.0
            self._publish(proxy)
        else:
            self.report_failure(proxy)

    def _publish(self, proxy: ProxyHealth) -> None:
        now = self._now()
        self._bus.publish(
            ProxyChanged(
                at=now,
                proxy=proxy.label,
                status=proxy.status(now),
                latency_ms=proxy.latency_ms,
                failures=proxy.failures,
            )
        )
