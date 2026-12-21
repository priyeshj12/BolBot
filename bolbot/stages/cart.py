"""CART: empty the basket, pick the first-party offer and add it."""

from dataclasses import dataclass

from bolbot.errors import PriceTooHigh, SoldOut
from bolbot.services.monitor import first_party
from bolbot.stages.base import TaskContext
from bolbot.store import Offer


@dataclass(frozen=True, slots=True)
class CartResult:
    offer: Offer
    quantity: int
    removed: int


def fill_cart(ctx: TaskContext) -> CartResult:
    removed = clear_cart(ctx)
    offer = choose_offer(ctx)
    quantity = ctx.task.options.quantity
    ctx.scheduler.sleep(ctx.worker, ctx.settings.add_to_cart_delay)
    ctx.store.add_to_basket(ctx.session, offer, quantity)
    ctx.note(f"added {quantity} x {offer.product.name} to the cart")
    return CartResult(offer, quantity, removed)


def clear_cart(ctx: TaskContext) -> int:
    """Remove everything that is still in the basket and return how much that was."""
    items = ctx.store.read_basket(ctx.session)
    for item in items:
        ctx.store.remove_item(ctx.session, item)
    if items:
        ctx.note(f"cleared {len(items)} old item(s) from the cart")
    return len(items)


def choose_offer(ctx: TaskContext) -> Offer:
    """Pick the offer of the shop itself and skip third-party sellers."""
    offers = ctx.store.list_offers(ctx.session, ctx.task.product_code)
    offer = first_party(offers)
    if offer is None or not offer.stock:
        raise SoldOut("only third-party sellers have stock")
    limit = ctx.task.options.max_price_cents
    if limit is not None and offer.product.price_cents > limit:
        raise PriceTooHigh
    ctx.note(f"chose the first-party offer out of {len(offers)} sellers")
    return offer
