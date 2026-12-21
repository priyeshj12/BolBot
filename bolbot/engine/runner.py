"""Runs one task from start to finish.

Safe mode and surprise mode follow the same route and only differ in their settings. The
account generator takes the short route through REGISTER.
"""

from collections.abc import Callable
from functools import partial
from typing import TypeVar

from bolbot.errors import (
    BackToMonitor,
    FatalError,
    ProxyFailure,
    RetriesExhausted,
    RetryableError,
    TaskStopped,
)
from bolbot.events import NotificationPrepared, OrderPlaced, SessionOpened
from bolbot.models import Account, Mode, Order, TaskState
from bolbot.services.notifier import build_notification
from bolbot.services.proxies import ProxyPool
from bolbot.stages.base import TaskContext
from bolbot.stages.cart import fill_cart
from bolbot.stages.checkout import open_checkout
from bolbot.stages.login import log_in
from bolbot.stages.monitor import wait_for_stock
from bolbot.stages.payment import pay
from bolbot.stages.register import random_local_part, register_account

T = TypeVar("T")


class TaskRunner:
    def __init__(self, ctx: TaskContext, proxies: ProxyPool) -> None:
        self._ctx = ctx
        self._proxies = proxies
        self._policy = ctx.settings.retries[ctx.task.mode]

    def run(self) -> None:
        """Body of the task thread. Every way out ends in a final state."""
        ctx = self._ctx
        try:
            ctx.scheduler.sleep(ctx.worker, 0)
            self._announce_session()
            if ctx.task.mode is Mode.GENERATOR:
                self._generate_account()
            else:
                self._buy()
        except TaskStopped:
            ctx.machine.move(TaskState.STOPPED)
        except FatalError as problem:
            ctx.machine.move(TaskState.FAILED, str(problem))
        else:
            ctx.machine.move(TaskState.SUCCESS)
        finally:
            ctx.store.abandon(ctx.session)
            self._proxies.release(ctx.session.proxy)

    def _buy(self) -> None:
        self._ctx.note(self._stage(TaskState.LOGIN, log_in).summary)
        self._publish_order(self._buy_when_available())

    def _buy_when_available(self) -> Order:
        """Go back to the monitor after selling out, for a limited number of rounds."""
        ctx = self._ctx
        reason = ""
        for _ in range(ctx.settings.max_rounds):
            ctx.machine.move(TaskState.MONITOR, reason)
            ctx.note(wait_for_stock(ctx).summary)
            started = ctx.now
            try:
                ctx.note(self._stage(TaskState.CART, fill_cart).summary)
                plan = self._stage(TaskState.CHECKOUT, open_checkout)
            except BackToMonitor as problem:
                reason = str(problem)
                continue
            return self._stage(
                TaskState.PAYMENT, partial(pay, plan=plan, cart_started=started)
            )
        raise RetriesExhausted(f"{reason} in all {ctx.settings.max_rounds} rounds")

    def _generate_account(self) -> None:
        ctx = self._ctx
        template = ctx.generator
        email = random_local_part(ctx.session.rng) + template.catchall
        account = Account(email, template.password)
        created = self._stage(
            TaskState.REGISTER, partial(register_account, account=account)
        )
        ctx.bus.publish(created)

    def _stage(self, state: TaskState, action: Callable[[TaskContext], T]) -> T:
        """Run one stage, repeating it with a backoff delay when that makes sense."""
        ctx = self._ctx
        ctx.machine.move(state)
        for attempt in range(1, self._policy.max_attempts + 1):
            try:
                result = action(ctx)
            except RetryableError as problem:
                if isinstance(problem, ProxyFailure):
                    self._rotate_proxy()
                if not self._policy.allows_retry(attempt):
                    raise RetriesExhausted(
                        f"{problem} on attempt {attempt} of {attempt}"
                    ) from problem
                delay = self._policy.delay_after(attempt)
                ctx.machine.move(
                    TaskState.RETRY,
                    f"{problem}, attempt {attempt + 1} of "
                    f"{self._policy.max_attempts} in {delay:g} s",
                )
                ctx.scheduler.sleep(ctx.worker, delay)
                ctx.machine.resume()
            else:
                self._proxies.report_success(ctx.session.proxy)
                return result
        raise AssertionError("the last attempt always returns or raises")

    def _rotate_proxy(self) -> None:
        session = self._ctx.session
        failed = session.proxy
        self._proxies.report_failure(failed)
        self._proxies.release(failed)
        session.proxy = self._proxies.assign(avoid=failed.label)
        if session.proxy is not failed:
            self._announce_session()

    def _announce_session(self) -> None:
        ctx = self._ctx
        ctx.bus.publish(
            SessionOpened(
                at=ctx.now,
                task_id=ctx.task.id,
                proxy=ctx.session.proxy.label,
                user_agent=ctx.session.user_agent,
            )
        )

    def _publish_order(self, order: Order) -> None:
        ctx = self._ctx
        ctx.bus.publish(
            OrderPlaced(
                at=ctx.now,
                task_id=ctx.task.id,
                number=order.number,
                product_code=order.product.code,
                product=order.product.name,
                quantity=order.quantity,
                total_cents=order.total_cents,
                email=order.email,
                mode=order.mode,
                method=order.method,
                bank=order.bank,
                payment_reference=order.payment_reference,
                checkout_seconds=order.checkout_seconds,
            )
        )
        ctx.bus.publish(
            NotificationPrepared(
                at=ctx.now,
                task_id=ctx.task.id,
                payload=build_notification(order, ctx.task.product_url, ctx.now),
            )
        )
