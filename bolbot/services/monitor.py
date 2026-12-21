"""Watches simulated products and wakes waiting tasks when stock appears.

Tasks that want the same product share one watcher thread, so ten waiting tasks cause one
simulated request per interval instead of ten.
"""

from collections.abc import Callable
from typing import Final

from bolbot.engine.scheduler import Scheduler, Signal, Worker
from bolbot.errors import RetryableError
from bolbot.events import EventBus, ProductChanged
from bolbot.store import Offer, Session, Store

MAX_CHECKS: Final = 100_000


class Watch:
    """The latest view of one product, and the tasks waiting for it."""

    def __init__(self, code: str) -> None:
        self.code = code
        self.available = Signal()
        self.offer: Offer | None = None
        self.running = False


class ProductMonitor:
    def __init__(
        self,
        scheduler: Scheduler,
        bus: EventBus,
        store: Store,
        *,
        delay: float,
        open_session: Callable[[Worker, str], Session],
    ) -> None:
        self._scheduler = scheduler
        self._bus = bus
        self._store = store
        self._delay = delay
        self._open_session = open_session
        self._watches: dict[str, Watch] = {}

    def wait_for_stock(
        self,
        worker: Worker,
        product_code: str,
        max_price_cents: int | None,
        timeout: float,
    ) -> Offer | None:
        """Pause the worker until the next check that finds an affordable offer.

        Return None when the timeout passes first.
        """
        deadline = self._scheduler.clock.now + timeout
        watch = self._watches.setdefault(product_code, Watch(product_code))
        while (remaining := deadline - self._scheduler.clock.now) > 0:
            self._ensure_running(watch)
            if not self._scheduler.wait(worker, watch.available, remaining):
                return None
            offer = watch.offer
            if offer is not None and (
                max_price_cents is None or offer.product.price_cents <= max_price_cents
            ):
                return offer
        return None

    def _ensure_running(self, watch: Watch) -> None:
        if not watch.running:
            watch.running = True
            number = list(self._watches).index(watch.code) + 1
            self._scheduler.spawn(
                f"M{number:02d}", lambda worker: self._check_until_idle(worker, watch)
            )

    def _check_until_idle(self, worker: Worker, watch: Watch) -> None:
        """Body of the watcher thread. It ends as soon as no task is waiting."""
        try:
            session = self._open_session(worker, worker.name)
            for _ in range(MAX_CHECKS):
                if not watch.available.waiting:
                    return
                try:
                    offers = self._store.list_offers(session, watch.code)
                except RetryableError:
                    pass
                else:
                    self._compare(watch, first_party(offers))
                self._scheduler.sleep(worker, self._delay)
        finally:
            watch.running = False

    def _compare(self, watch: Watch, offer: Offer | None) -> None:
        if offer is not None and offer != watch.offer:
            self._bus.publish(
                ProductChanged(
                    at=self._scheduler.clock.now,
                    code=offer.product.code,
                    name=offer.product.name,
                    stock=offer.stock,
                    price_cents=offer.product.price_cents,
                )
            )
        watch.offer = offer
        if offer is not None and offer.stock:
            self._scheduler.notify(watch.available)


def first_party(offers: list[Offer], seller: str = "bol.com") -> Offer | None:
    """Return the offer sold by the shop itself, not by a third-party seller.

    The name has to match completely. The original accepted every seller with "Bol" in it.
    """
    for offer in offers:
        if offer.seller.strip().casefold() == seller:
            return offer
    return None
