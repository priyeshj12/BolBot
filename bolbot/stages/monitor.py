"""MONITOR: wait until the shop itself has stock at an acceptable price."""

from dataclasses import dataclass

from bolbot.errors import MonitorTimeout
from bolbot.models import Product, format_price
from bolbot.stages.base import TaskContext


@dataclass(frozen=True, slots=True)
class MonitorResult:
    product: Product
    waited: float


def wait_for_stock(ctx: TaskContext) -> MonitorResult:
    started = ctx.now
    offer = ctx.monitor.wait_for_stock(
        ctx.worker,
        ctx.task.product_code,
        ctx.task.options.max_price_cents,
        ctx.settings.monitor_timeout,
    )
    if offer is None:
        raise MonitorTimeout
    price = format_price(offer.product.price_cents)
    ctx.note(f"woken by the monitor: {offer.stock} in stock at {price}")
    return MonitorResult(offer.product, waited=ctx.now - started)
