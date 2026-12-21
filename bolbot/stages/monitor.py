"""MONITOR: wait until the shop itself has stock at an acceptable price."""

from dataclasses import dataclass

from bolbot.errors import MonitorTimeout
from bolbot.models import format_price
from bolbot.stages.base import TaskContext
from bolbot.store import Offer


@dataclass(frozen=True, slots=True)
class MonitorResult:
    offer: Offer
    waited: float

    @property
    def summary(self) -> str:
        price = format_price(self.offer.product.price_cents)
        return (
            f"woken by the monitor after {self.waited:.1f} s: "
            f"{self.offer.stock} in stock at {price}"
        )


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
    return MonitorResult(offer, waited=ctx.now - started)
