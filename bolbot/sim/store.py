"""A web shop that only exists in memory.

Every method waits a simulated moment, may fail with a typed error, and publishes the request
the original bot would have sent. Nothing here can open a connection.
"""

from collections.abc import Callable
from typing import Final

from bolbot import endpoints
from bolbot.errors import (
    CaptchaExpired,
    CaptchaRequired,
    Forbidden,
    LoginRejected,
    PaymentDeclined,
    ProxyFailure,
    RateLimited,
    RetryableError,
    ServerError,
)
from bolbot.events import EventBus, RequestSimulated
from bolbot.masking import Secret
from bolbot.models import Account, PaymentMethod
from bolbot.services.captcha import CaptchaToken
from bolbot.sim.catalog import Catalog, Shelf
from bolbot.sim.rng import derive
from bolbot.sim.scenario import Rates
from bolbot.store import (
    BasketItem,
    LoginTokens,
    NewAccount,
    Offer,
    PaymentCallback,
    PaymentPlan,
    Session,
)

THIRD_PARTY_SELLERS: Final = ("Bolder Deals", "Example Trading", "Sample Resale")
LEFTOVER_CHANCE: Final = 0.35


class SimulatedStore:
    def __init__(
        self,
        catalog: Catalog,
        rates: Rates,
        bus: EventBus,
        *,
        seed: int,
        now: Callable[[], float],
    ) -> None:
        self._catalog = catalog
        self._rates = rates
        self._bus = bus
        self._seed = seed
        self._now = now
        self._baskets: dict[str, list[BasketItem]] = {}
        self._wanted: dict[str, tuple[Shelf, int]] = {}
        self._reserved: dict[str, tuple[Shelf, int]] = {}
        self._orders: dict[str, str] = {}

    # Login.

    def warm_up(self, session: Session) -> None:
        self._request(session, "GET", endpoints.HOME)

    def fetch_login_tokens(self, session: Session) -> LoginTokens:
        self._request(session, "GET", endpoints.LOGIN_PAGE)
        return LoginTokens(_fake_token(session, "csrf"), _fake_token(session, "crv"))

    def log_in(
        self,
        session: Session,
        account: Account,
        tokens: LoginTokens,
        captcha: CaptchaToken | None,
    ) -> None:
        self._request(session, "POST", endpoints.LOGIN_API)
        self._check_captcha(session, captcha, "login")
        luck = derive(self._seed, "account", account.email).random()
        if luck < self._rates.login_rejected:
            raise LoginRejected
        self._baskets[session.task_id] = self._leftovers(session)

    def verify_login(self, session: Session) -> None:
        self._request(session, "GET", endpoints.ACCOUNT_OVERVIEW)

    # Basket and offers.

    def read_basket(self, session: Session) -> list[BasketItem]:
        self._request(session, "GET", endpoints.BASKET)
        return list(self._baskets.get(session.task_id, ()))

    def remove_item(self, session: Session, item: BasketItem) -> None:
        self._request(session, "DELETE", endpoints.BASKET_ITEMS + item.id)
        self._baskets[session.task_id].remove(item)

    def list_offers(self, session: Session, product_code: str) -> list[Offer]:
        url = endpoints.OFFERS.format(product_code=product_code)
        self._request(session, "GET", url)
        shelf = self._catalog.shelf(product_code)
        rng = derive(self._seed, "offers", product_code)
        offers = [
            Offer(f"sim-{rng.getrandbits(32):08x}", seller, shelf.product, stock=5)
            for seller in THIRD_PARTY_SELLERS
        ]
        own = Offer(
            f"sim-{rng.getrandbits(32):08x}", "bol.com", shelf.product, shelf.stock
        )
        offers.insert(rng.randrange(len(offers) + 1), own)
        return offers

    def add_to_basket(self, session: Session, offer: Offer, quantity: int) -> None:
        self._request(session, "GET", endpoints.ADD_TO_BASKET)
        shelf = self._catalog.shelf(offer.product.code)
        self._wanted[session.task_id] = (shelf, quantity)

    # Checkout and payment.

    def open_checkout(self, session: Session) -> PaymentPlan:
        """Reserve the basket. The original saw a sold out item as a redirect to the basket."""
        self._request(session, "GET", endpoints.CHECKOUT)
        shelf, quantity = self._wanted.pop(session.task_id)
        shelf.reserve(quantity)
        self._reserved[session.task_id] = (shelf, quantity)
        return PaymentPlan(
            id=f"SIM-PLAN-{session.task_id}-{session.rng.randrange(10**6):06d}",
            order_hash=_fake_token(session, "order"),
            product=shelf.product,
            quantity=quantity,
        )

    def set_payment_method(
        self,
        session: Session,
        plan: PaymentPlan,
        method: PaymentMethod,
        bank: str,
    ) -> str:
        self._request(session, "POST", endpoints.UPDATE_PAYMENT_METHOD)
        if plan.id not in self._orders:
            self._orders[plan.id] = f"SIM-{len(self._orders) + 1:06d}"
        return self._orders[plan.id]

    def execute_payment_plan(
        self,
        session: Session,
        plan: PaymentPlan,
    ) -> PaymentCallback:
        self._request(session, "POST", endpoints.EXECUTE_PAYMENT_PLAN)
        return PaymentCallback(_fake_token(session, "callback"), "/simulated/callback")

    def finish_payment(
        self,
        session: Session,
        plan: PaymentPlan,
        callback: PaymentCallback,
    ) -> str:
        self._request(session, "POST", endpoints.PAYMENT_EXECUTION)
        if session.rng.random() < self._rates.payment_declined:
            raise PaymentDeclined
        del self._reserved[session.task_id]
        return f"SIM-PAY-{session.rng.getrandbits(32):08X}"

    def abandon(self, session: Session) -> None:
        """Forget the session and put a reserved item back on the shelf."""
        self._baskets.pop(session.task_id, None)
        self._wanted.pop(session.task_id, None)
        if session.task_id in self._reserved:
            shelf, quantity = self._reserved.pop(session.task_id)
            shelf.put_back(quantity)

    # Registration.

    def fetch_registration_token(self, session: Session) -> Secret:
        self._request(session, "GET", endpoints.REGISTER)
        return _fake_token(session, "registration")

    def register(
        self,
        session: Session,
        new: NewAccount,
        token: Secret,
        captcha: CaptchaToken | None,
    ) -> None:
        self._request(session, "POST", endpoints.REGISTER)
        self._check_captcha(session, captcha, "registration")

    # Shared behaviour.

    def _request(self, session: Session, method: str, url: str) -> None:
        """Wait for the simulated latency, then succeed or raise a retryable error."""
        latency_ms = session.proxy.latency_ms + session.rng.randrange(60, 240)
        session.sleep(latency_ms / 1000)
        problem = self._roll_failure(session)
        self._bus.publish(
            RequestSimulated(
                at=self._now(),
                task_id=session.task_id,
                method=method,
                url=url,
                outcome=problem.summary if problem else "200",
                latency_ms=latency_ms,
            )
        )
        if problem is not None:
            raise problem

    def _roll_failure(self, session: Session) -> type[RetryableError] | None:
        """Decide with one draw which failure, if any, hits this request."""
        rates = self._rates
        luck = session.rng.random()
        for chance, problem in (
            (rates.proxy_failure * session.proxy.unreliability, ProxyFailure),
            (rates.rate_limit, RateLimited),
            (rates.forbidden, Forbidden),
            (rates.server_error, ServerError),
        ):
            if luck < chance:
                return problem
            luck -= chance
        return None

    def _check_captcha(
        self, session: Session, captcha: CaptchaToken | None, site: str
    ) -> None:
        if captcha is None:
            if session.rng.random() < self._rates.captcha:
                raise CaptchaRequired(site)
        elif captcha.expires_at <= self._now():
            raise CaptchaExpired

    def _leftovers(self, session: Session) -> list[BasketItem]:
        """Some accounts still have old items in the basket, which the cart stage clears."""
        if session.rng.random() >= LEFTOVER_CHANCE:
            return []
        return [
            BasketItem(f"sim-item-{number}", "Forgotten example item", 1)
            for number in range(1, session.rng.randrange(2, 4))
        ]


def _fake_token(session: Session, purpose: str) -> Secret:
    return Secret(f"fake-{purpose}-{session.rng.getrandbits(32):08x}")
