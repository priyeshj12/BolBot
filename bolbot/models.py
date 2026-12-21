"""Plain data types shared by the engine, the stages and the interfaces."""

import re
from dataclasses import dataclass
from enum import StrEnum

from bolbot.errors import ConfigError
from bolbot.masking import Secret

_PRODUCT_CODE = re.compile(r"\d{10,}")


class TaskState(StrEnum):
    IDLE = "IDLE"
    LOGIN = "LOGIN"
    REGISTER = "REGISTER"
    MONITOR = "MONITOR"
    CART = "CART"
    CHECKOUT = "CHECKOUT"
    PAYMENT = "PAYMENT"
    CAPTCHA = "CAPTCHA"
    RETRY = "RETRY"
    HANDOFF = "HANDOFF"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    STOPPED = "STOPPED"

    @property
    def is_final(self) -> bool:
        return self in (TaskState.SUCCESS, TaskState.FAILED, TaskState.STOPPED)


class Mode(StrEnum):
    SAFE = "safe"
    SURPRISE = "surprise"
    GENERATOR = "generator"


class PaymentMethod(StrEnum):
    IDEAL = "iDEAL"
    AFTERPAY = "AfterPay"


@dataclass(frozen=True, slots=True)
class Account:
    email: str
    password: Secret


@dataclass(frozen=True, slots=True)
class Profile:
    """Reusable shipping and payment details, separate from tasks."""

    name: str
    first_name: str
    last_name: str
    street: str
    house_number: str
    postal_code: str
    city: str
    phone: str
    bank: str


@dataclass(frozen=True, slots=True)
class GeneratorTemplate:
    """Input for the account generator."""

    first_name: str
    last_name: str
    password: Secret
    street: str
    house_number: str
    postal_code: str
    city: str
    catchall: str
    quantity: int


@dataclass(frozen=True, slots=True)
class Product:
    code: str
    name: str
    price_cents: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TaskOptions:
    """Everything a task needs to know besides who it is and what it buys."""

    quantity: int = 1
    max_price_cents: int | None = None
    afterpay: bool = False
    handoff: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Task:
    id: str
    group: str
    mode: Mode
    profile: str
    account: Account
    product_url: str = ""
    options: TaskOptions = TaskOptions()

    @property
    def product_code(self) -> str:
        return product_code_from_url(self.product_url) if self.product_url else ""


@dataclass(frozen=True, slots=True, kw_only=True)
class GroupSpec:
    """Recipe for a group of similar tasks."""

    name: str
    mode: Mode
    count: int
    profiles: tuple[str, ...] = ()
    product_url: str = ""
    options: TaskOptions = TaskOptions()


@dataclass(frozen=True, slots=True, kw_only=True)
class Preset:
    """Saved quick task settings: everything except the product URL."""

    name: str
    count: int
    profiles: tuple[str, ...]
    options: TaskOptions

    def to_group(self, name: str, product_url: str) -> GroupSpec:
        return GroupSpec(
            name=name,
            mode=Mode.SURPRISE,
            count=self.count,
            profiles=self.profiles,
            product_url=product_url,
            options=self.options,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    number: str
    product: Product
    quantity: int
    email: str
    mode: Mode
    method: PaymentMethod
    bank: str
    payment_reference: str
    checkout_seconds: float

    @property
    def total_cents(self) -> int:
        return self.product.price_cents * self.quantity


def product_code_from_url(url: str) -> str:
    """Return the product code: the first run of ten or more digits in the URL."""
    match = _PRODUCT_CODE.search(url)
    if match is None:
        raise ConfigError(f"no product code (10 or more digits) in URL: {url!r}")
    return match.group()


def format_price(cents: int) -> str:
    return f"EUR {cents / 100:.2f}"


def format_clock(seconds: float) -> str:
    """Format simulated seconds as MM:SS.mmm."""
    minutes, rest = divmod(round(seconds * 1000), 60_000)
    return f"{minutes:02d}:{rest // 1000:02d}.{rest % 1000:03d}"
