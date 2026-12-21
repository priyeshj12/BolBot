"""CHECKOUT: open the checkout page and collect the payment plan."""

from bolbot.stages.base import TaskContext
from bolbot.store import PaymentPlan


def open_checkout(ctx: TaskContext) -> PaymentPlan:
    """Raise SoldOut when the last units went to someone else in the meantime."""
    plan = ctx.store.open_checkout(ctx.session)
    ctx.note(f"reserved {plan.quantity} x {plan.product.name}")
    return plan
