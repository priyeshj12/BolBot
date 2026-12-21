"""The store interface: everything the bot asks of a web shop, and the data that comes back."""

from collections.abc import Callable
from dataclasses import dataclass
from random import Random
from typing import Protocol

from bolbot.masking import Secret
from bolbot.models import Account, GeneratorTemplate, PaymentMethod, Product
from bolbot.services.captcha import CaptchaToken
from bolbot.services.proxies import ProxyHealth


@dataclass(slots=True)
class Session:
    """One simulated browser session: who is connecting, and through which proxy."""

    task_id: str
    rng: Random
    proxy: ProxyHealth
    user_agent: str
    sleep: Callable[[float], None]


@dataclass(frozen=True, slots=True)
class LoginTokens:
    csrf: Secret
    crv: Secret


@dataclass(frozen=True, slots=True)
class BasketItem:
    id: str
    name: str
    quantity: int


@dataclass(frozen=True, slots=True)
class Offer:
    uid: str
    seller: str
    product: Product
    stock: int


@dataclass(frozen=True, slots=True)
class PaymentPlan:
    """What the original scraped from the checkout page before paying."""

    id: str
    order_hash: Secret
    product: Product
    quantity: int


@dataclass(frozen=True, slots=True)
class PaymentCallback:
    hash: Secret
    path: str


@dataclass(frozen=True, slots=True, kw_only=True)
class NewAccount:
    account: Account
    template: GeneratorTemplate
    phone: str


class Store(Protocol):
    """Everything the bot asks of a web shop. The only implementation is SimulatedStore."""

    def warm_up(self, session: Session) -> None: ...

    def fetch_login_tokens(self, session: Session) -> LoginTokens: ...

    def log_in(
        self,
        session: Session,
        account: Account,
        tokens: LoginTokens,
        captcha: CaptchaToken | None,
    ) -> None: ...

    def verify_login(self, session: Session) -> None: ...

    def read_basket(self, session: Session) -> list[BasketItem]: ...

    def remove_item(self, session: Session, item: BasketItem) -> None: ...

    def list_offers(self, session: Session, product_code: str) -> list[Offer]: ...

    def add_to_basket(self, session: Session, offer: Offer, quantity: int) -> None: ...

    def open_checkout(self, session: Session) -> PaymentPlan: ...

    def set_payment_method(
        self, session: Session, plan: PaymentPlan, method: PaymentMethod, bank: str
    ) -> str: ...

    def execute_payment_plan(
        self, session: Session, plan: PaymentPlan
    ) -> PaymentCallback: ...

    def finish_payment(
        self, session: Session, plan: PaymentPlan, callback: PaymentCallback
    ) -> str: ...

    def fetch_registration_token(self, session: Session) -> Secret: ...

    def register(
        self,
        session: Session,
        new: NewAccount,
        token: Secret,
        captcha: CaptchaToken | None,
    ) -> None: ...

    def abandon(self, session: Session) -> None: ...
