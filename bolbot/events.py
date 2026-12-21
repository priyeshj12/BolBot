"""The event bus. Tasks publish what happened, interfaces decide how to show it.

Every event is immutable, carries its simulated time in `at` and can describe itself in one
plain line of text. The engine never prints.
"""

from collections.abc import Callable
from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Any, ClassVar

from bolbot.models import TaskState, format_clock, format_price


class Level(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    GOOD = "good"
    WARNING = "warning"
    BAD = "bad"


class CaptchaStatus(StrEnum):
    WAITING = "waiting"
    SOLVING = "solving"
    READY = "ready"
    USED = "used"
    EXPIRED = "expired"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ProxyStatus(StrEnum):
    HEALTHY = "healthy"
    SLOW = "slow"
    BENCHED = "benched"


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    level: ClassVar[Level] = Level.INFO
    at: float

    @property
    def text(self) -> str:
        raise NotImplementedError

    @property
    def severity(self) -> Level:
        return self.level

    def to_dict(self) -> dict[str, Any]:
        """Return plain JSON data, including the text line shown to the user."""
        data: dict[str, Any] = {"type": type(self).__name__}
        data.update({field.name: getattr(self, field.name) for field in fields(self)})
        data["level"] = self.severity.value
        data["text"] = self.text
        return data


@dataclass(frozen=True, slots=True, kw_only=True)
class TaskEvent(Event):
    task_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RunStarted(Event):
    seed: int
    scenario: str
    description: str

    @property
    def text(self) -> str:
        return f"scenario {self.scenario}, seed {self.seed}: {self.description}"


@dataclass(frozen=True, slots=True, kw_only=True)
class RunFinished(Event):
    reason: str

    @property
    def text(self) -> str:
        return f"run finished: {self.reason}"


@dataclass(frozen=True, slots=True, kw_only=True)
class TaskAdded(TaskEvent):
    level: ClassVar[Level] = Level.DEBUG
    group: str
    mode: str
    profile: str
    product: str

    @property
    def text(self) -> str:
        target = self.product or "new account"
        return f"added to {self.group!r} in {self.mode} mode for {target}"


@dataclass(frozen=True, slots=True, kw_only=True)
class StateChanged(TaskEvent):
    old: TaskState
    new: TaskState
    stage: TaskState
    reason: str

    @property
    def severity(self) -> Level:
        match self.new:
            case TaskState.SUCCESS:
                return Level.GOOD
            case TaskState.FAILED:
                return Level.BAD
            case (
                TaskState.CAPTCHA
                | TaskState.RETRY
                | TaskState.HANDOFF
                | TaskState.STOPPED
            ):
                return Level.WARNING
        return Level.INFO

    @property
    def text(self) -> str:
        suffix = f" ({self.reason})" if self.reason else ""
        return f"{self.old} > {self.new}{suffix}"


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionOpened(TaskEvent):
    proxy: str
    user_agent: str

    @property
    def text(self) -> str:
        return f"using proxy {self.proxy} as {self.user_agent}"


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestSimulated(TaskEvent):
    level: ClassVar[Level] = Level.DEBUG
    method: str
    url: str
    outcome: str
    latency_ms: int

    @property
    def text(self) -> str:
        return f"simulated {self.method} {self.url} -> {self.outcome}, {self.latency_ms} ms"


@dataclass(frozen=True, slots=True, kw_only=True)
class StepDone(TaskEvent):
    """A stage finished a step worth mentioning."""

    detail: str

    @property
    def text(self) -> str:
        return self.detail


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptchaChanged(TaskEvent):
    ticket: str
    site: str
    status: CaptchaStatus
    expires_at: float | None

    @property
    def severity(self) -> Level:
        match self.status:
            case CaptchaStatus.READY:
                return Level.GOOD
            case CaptchaStatus.EXPIRED | CaptchaStatus.FAILED:
                return Level.WARNING
        return Level.INFO

    @property
    def text(self) -> str:
        suffix = (
            f", fake token valid until {format_clock(self.expires_at)}"
            if self.status is CaptchaStatus.READY and self.expires_at is not None
            else ""
        )
        return f"captcha {self.ticket} for {self.site}: {self.status}{suffix}"


@dataclass(frozen=True, slots=True, kw_only=True)
class ProxyChanged(Event):
    proxy: str
    status: ProxyStatus
    latency_ms: int
    failures: int

    @property
    def severity(self) -> Level:
        return Level.INFO if self.status is ProxyStatus.HEALTHY else Level.WARNING

    @property
    def text(self) -> str:
        return (
            f"proxy {self.proxy}: {self.status}, {self.latency_ms} ms, "
            f"{self.failures} recent failure(s)"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ProductChanged(Event):
    code: str
    name: str
    stock: int
    price_cents: int

    @property
    def severity(self) -> Level:
        return Level.GOOD if self.stock else Level.INFO

    @property
    def text(self) -> str:
        stock = f"{self.stock} in stock" if self.stock else "out of stock"
        return f"monitor: {self.name} is {stock} at {format_price(self.price_cents)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseScheduled(Event):
    name: str
    starts_at: float

    @property
    def text(self) -> str:
        return f"release calendar: {self.name} at {format_clock(self.starts_at)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderPlaced(TaskEvent):
    level: ClassVar[Level] = Level.GOOD
    number: str
    product_code: str
    product: str
    quantity: int
    total_cents: int
    email: str
    mode: str
    method: str
    bank: str
    payment_reference: str
    checkout_seconds: float

    @property
    def text(self) -> str:
        return (
            f"order {self.number}: {self.quantity} x {self.product} for "
            f"{format_price(self.total_cents)} with {self.method}, "
            f"checkout took {self.checkout_seconds:.2f} s"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AccountCreated(TaskEvent):
    """A generated account. The password is masked before it gets here."""

    level: ClassVar[Level] = Level.GOOD
    email: str
    password: str
    first_name: str
    last_name: str
    street: str
    house_number: str
    postal_code: str
    city: str
    phone: str

    @property
    def text(self) -> str:
        return f"account created: {self.email}"


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationPrepared(TaskEvent):
    """The Discord message the original would have sent. It is only ever previewed."""

    payload: dict[str, Any]

    @property
    def text(self) -> str:
        return "Discord notification prepared as a preview, not sent"


Subscriber = Callable[[Event], None]


class EventBus:
    """Hands every event to every subscriber, in order and on the publishing thread.

    Only one engine thread runs at a time, so subscribers see events one by one. A subscriber
    that belongs to another thread must queue what it receives.
    """

    def __init__(self) -> None:
        self._subscribers: list[Subscriber] = []

    def subscribe(self, subscriber: Subscriber) -> None:
        self._subscribers.append(subscriber)

    def publish(self, event: Event) -> None:
        for subscriber in self._subscribers:
            subscriber(event)
