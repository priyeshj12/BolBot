"""A queue of simulated captcha challenges.

Nothing is solved here. A challenge waits for a free slot, takes a random number of simulated
seconds and then yields a fake token that expires 120 seconds later.
"""

from collections import deque
from dataclasses import dataclass, field
from functools import partial
from random import Random
from typing import Final

from bolbot import endpoints
from bolbot.engine.scheduler import Scheduler, Signal, Worker
from bolbot.errors import CaptchaFailed
from bolbot.events import CaptchaChanged, CaptchaStatus, EventBus, RequestSimulated
from bolbot.masking import Secret

TOKEN_LIFETIME: Final = 120.0
SOLVE_TIMEOUT: Final = 180.0


@dataclass(frozen=True, slots=True)
class CaptchaToken:
    ticket: str
    value: Secret
    expires_at: float


@dataclass(slots=True, eq=False)
class CaptchaTicket:
    id: str
    task_id: str
    site: str
    solve_seconds: float
    will_fail: bool
    fake_value: str
    status: CaptchaStatus = CaptchaStatus.WAITING
    expires_at: float | None = None
    solved: Signal = field(default_factory=Signal)


class CaptchaQueue:
    def __init__(
        self,
        scheduler: Scheduler,
        bus: EventBus,
        *,
        slots: int,
        solve_seconds: tuple[float, float],
        failure_rate: float,
    ) -> None:
        self._scheduler = scheduler
        self._bus = bus
        self._free_slots = slots
        self._solve_seconds = solve_seconds
        self._failure_rate = failure_rate
        self._line: deque[CaptchaTicket] = deque()
        self._tickets: dict[str, CaptchaTicket] = {}

    def solve(
        self, worker: Worker, task_id: str, site: str, rng: Random
    ) -> CaptchaToken:
        """Queue a challenge and pause the worker until its token is ready."""
        ticket = CaptchaTicket(
            id=f"C{len(self._tickets) + 1:03d}",
            task_id=task_id,
            site=site,
            solve_seconds=rng.uniform(*self._solve_seconds),
            will_fail=rng.random() < self._failure_rate,
            fake_value=f"fake-token-{rng.getrandbits(32):08x}",
        )
        self._tickets[ticket.id] = ticket
        self._line.append(ticket)
        self._set_status(ticket, CaptchaStatus.WAITING)
        self._fill_slots()
        try:
            self._scheduler.wait(worker, ticket.solved, SOLVE_TIMEOUT)
        finally:
            if ticket.status in (CaptchaStatus.WAITING, CaptchaStatus.SOLVING):
                self._cancel(ticket)
        if ticket.status is not CaptchaStatus.READY or ticket.expires_at is None:
            raise CaptchaFailed
        return CaptchaToken(ticket.id, Secret(ticket.fake_value), ticket.expires_at)

    def mark_used(self, token: CaptchaToken) -> None:
        self._set_status(self._tickets[token.ticket], CaptchaStatus.USED)

    def _fill_slots(self) -> None:
        while self._free_slots and self._line:
            self._free_slots -= 1
            ticket = self._line.popleft()
            self._log_request(ticket, endpoints.CAPTCHA_CREATE_TASK)
            self._set_status(ticket, CaptchaStatus.SOLVING)
            self._scheduler.call_later(
                ticket.solve_seconds, partial(self._finish, ticket)
            )

    def _finish(self, ticket: CaptchaTicket) -> None:
        self._free_slots += 1
        if ticket.status is CaptchaStatus.SOLVING:
            self._log_request(ticket, endpoints.CAPTCHA_GET_RESULT)
            if ticket.will_fail:
                self._set_status(ticket, CaptchaStatus.FAILED)
            else:
                ticket.expires_at = self._scheduler.clock.now + TOKEN_LIFETIME
                self._set_status(ticket, CaptchaStatus.READY)
                self._scheduler.call_later(
                    TOKEN_LIFETIME, partial(self._expire, ticket)
                )
            self._scheduler.notify(ticket.solved)
        self._fill_slots()

    def _expire(self, ticket: CaptchaTicket) -> None:
        if ticket.status is CaptchaStatus.READY:
            self._set_status(ticket, CaptchaStatus.EXPIRED)

    def _cancel(self, ticket: CaptchaTicket) -> None:
        if ticket in self._line:
            self._line.remove(ticket)
        self._set_status(ticket, CaptchaStatus.CANCELLED)

    def _set_status(self, ticket: CaptchaTicket, status: CaptchaStatus) -> None:
        ticket.status = status
        self._bus.publish(
            CaptchaChanged(
                at=self._scheduler.clock.now,
                task_id=ticket.task_id,
                ticket=ticket.id,
                site=ticket.site,
                status=status,
                expires_at=ticket.expires_at,
            )
        )

    def _log_request(self, ticket: CaptchaTicket, url: str) -> None:
        self._bus.publish(
            RequestSimulated(
                at=self._scheduler.clock.now,
                task_id=ticket.task_id,
                method="POST",
                url=url,
                outcome="200",
                latency_ms=0,
            )
        )
