"""PAYMENT: choose iDEAL or AfterPay and execute the payment in two steps."""

from bolbot.errors import HandoffTimeout
from bolbot.models import Order, PaymentMethod, TaskState
from bolbot.stages.base import TaskContext
from bolbot.store import PaymentPlan


def pay(ctx: TaskContext, plan: PaymentPlan, cart_started: float) -> Order:
    store, session = ctx.store, ctx.session
    method = (
        PaymentMethod.AFTERPAY if ctx.task.options.afterpay else PaymentMethod.IDEAL
    )
    bank = ctx.profile.bank if method is PaymentMethod.IDEAL else ""
    number = store.set_payment_method(session, plan, method, bank)
    ctx.note(f"payment method set to {method} {bank}".rstrip())
    if ctx.task.options.handoff and not ctx.handoff_done:
        hand_off(ctx)
    callback = store.execute_payment_plan(session, plan)
    ctx.note("payment step 1 of 2 done")
    reference = store.finish_payment(session, plan, callback)
    ctx.note("payment step 2 of 2 done")
    return Order(
        number=number,
        product=plan.product,
        quantity=plan.quantity,
        email=ctx.task.account.email,
        mode=ctx.task.mode,
        method=method,
        bank=bank,
        payment_reference=reference,
        checkout_seconds=round(ctx.now - cart_started, 3),
    )


def hand_off(ctx: TaskContext) -> None:
    """Pause until the user confirms the simulated bank step."""
    ctx.machine.move(TaskState.HANDOFF, "waiting for you to confirm the payment")
    if not ctx.wait_for_handoff():
        raise HandoffTimeout
    ctx.handoff_done = True
    ctx.machine.resume()
