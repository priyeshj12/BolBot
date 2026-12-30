import threading
from collections import namedtuple
from enum import Enum

from bolbot.clock import Stopped
from bolbot.console import BAD, BUSY, GOOD, INFO, format_price
from bolbot.discord import send_webhook
from bolbot.errors import GiveUp, ProxyError, SiteError, SoldOut
from bolbot.offers import find_shop_offer

ATTEMPTS = {"Safe": 3, "Surprise": 5}
PAYMENT_ATTEMPTS = 5
MAX_ROUNDS = 4  # how often a task goes for the product before it gives up


class State(Enum):
    IDLE = "idle"
    LOGIN = "login"
    MONITOR = "monitor"
    CART = "cart"
    CHECKOUT = "checkout"
    PAYMENT = "payment"
    SUCCESS = "success"
    FAILED = "failed"
    STOPPED = "stopped"


# Every state a task can go to. FAILED and STOPPED are always possible.
NEXT_STATES = {
    State.IDLE: {State.LOGIN},
    State.LOGIN: {State.MONITOR},
    State.MONITOR: {State.CART},
    State.CART: {State.CHECKOUT, State.MONITOR},
    State.CHECKOUT: {State.PAYMENT, State.MONITOR},
    State.PAYMENT: {State.SUCCESS},
}

Order = namedtuple("Order", "time number product_code quantity price email mode checkout_time product_url payment_url")


def backoff(attempt):
    """2, 4, 8, ... seconds. The first attempt is number 1."""
    return min(2**attempt, 30)


class Task:
    """One checkout, in its own thread.

    Safe mode and surprise mode are the same. Surprise mode only gets its URL later.
    """

    def __init__(self, number, release, mode, account, url, product_code):
        self.name = f"Task {number}"
        self.release = release
        self.clock = release.clock
        self.mode = mode
        self.account = account
        self.url = url
        self.product_code = product_code
        self.state = State.IDLE
        self.proxy = None
        self.shop = None
        self.lock = threading.Lock()

    def log(self, message, colour=INFO):
        self.release.log(self.name, message, colour)

    def set_state(self, state):
        with self.lock:
            if self.state is State.STOPPED:
                raise Stopped  # the release did not wait for this task
            if state not in NEXT_STATES.get(self.state, set()) | {State.FAILED, State.STOPPED}:
                raise RuntimeError(f"{self.name} can not go from {self.state.value} to {state.value}")
            self.state = state

    def stop(self):
        """Called by the release, because the thread of the task can still hang in a request."""
        with self.lock:
            if self.state in (State.SUCCESS, State.FAILED):
                return
            self.state = State.STOPPED
        self.release.stats.add_stopped()

    def start(self):
        stats = self.release.stats
        self.proxy = self.release.proxies.get()
        self.shop = self.release.make_shop(self.proxy, self.clock)
        try:
            self.log(f"Using {self.proxy.name}")
            order = self.work()
            self.set_state(State.SUCCESS)
            stats.add_order(order)
            self.notify(order)
        except GiveUp as error:
            self.log(f"{error}. Task stopped", BAD)
            failed_at = self.state.value
            self.set_state(State.FAILED)
            stats.add_failed(failed_at)
        finally:
            self.release.proxies.give_back(self.proxy)

    def work(self):
        self.do(State.LOGIN, self.login)
        for _ in range(MAX_ROUNDS):
            self.set_state(State.MONITOR)
            self.log("Waiting for stock", BUSY)
            self.release.monitor.wait_for_stock(self.product_code)
            started = self.clock.now
            try:
                self.do(State.CART, self.fill_cart)
                plan = self.do(State.CHECKOUT, self.checkout)
            except SoldOut as error:
                self.log(str(error), BAD)
                continue
            self.clock.must_finish()  # half a payment can leave an order that nobody knows about
            number, payment_url = self.do(State.PAYMENT, lambda plan=plan: self.pay(plan))
            seconds = self.clock.now - started
            self.log(f"Checkout complete: order {number}, {format_price(plan.price)}, {seconds:.2f} sec", GOOD)
            return Order(
                time=self.clock.date_time(),
                number=number,
                product_code=self.product_code,
                quantity=self.account.quantity,
                price=plan.price,
                email=self.account.email,
                mode=self.mode,
                checkout_time=seconds,
                product_url=self.url,
                payment_url=payment_url,
            )
        raise GiveUp(f"Missed it {MAX_ROUNDS} times")

    def do(self, state, step):
        """Go to a state and do its step, with a few retries."""
        self.set_state(state)
        attempts = PAYMENT_ATTEMPTS if state is State.PAYMENT else ATTEMPTS[self.mode]
        for attempt in range(1, attempts + 1):
            try:
                result = step()
                self.release.proxies.worked(self.proxy)
                return result
            except SiteError as error:
                self.log(str(error), BAD)
                if isinstance(error, ProxyError):
                    self.rotate_proxy()
                if attempt < attempts:
                    self.release.stats.add_retry()
                    self.log(f"Retrying {state.value} in {backoff(attempt)} sec ({attempt}/{attempts})", BUSY)
                    self.clock.sleep(backoff(attempt))
        raise GiveUp(f"No luck after {attempts} attempts")

    def rotate_proxy(self):
        old = self.proxy
        self.release.proxies.failed(old)
        self.proxy = self.release.proxies.get(avoid=old)
        self.release.proxies.give_back(old)
        self.shop.use_proxy(self.proxy)
        self.log(f"Switched to {self.proxy.name}")

    def login(self):
        self.shop.open_homepage()
        self.log("Logging in", BUSY)
        self.shop.login(self.account.email, self.account.password)
        self.log(f"Successfully logged in: {self.account.email}")

    def fill_cart(self):
        items = self.shop.get_basket()
        for number, item in enumerate(items, start=1):
            self.shop.remove_item(item)
            self.log(f"Deleted {number}/{len(items)} old items from cart")
        offers = self.shop.get_offers(self.product_code)
        offer = find_shop_offer(offers)
        if not offer:
            raise SoldOut("Product is OOS, only other sellers left")
        self.log(f"Found offer of {offer.seller} between {len(offers)} sellers")
        self.clock.sleep(self.release.settings["atcDelay"] / 1000)
        self.log("Trying to add to cart", BUSY)
        self.shop.add_to_cart(self.product_code, offer, self.account.quantity)
        self.log(f"Added {self.account.quantity} item(s) to cart", GOOD)

    def checkout(self):
        self.log("Opening checkout", BUSY)
        plan = self.shop.open_checkout()
        if self.account.max_price is not None and plan.price > self.account.max_price:
            raise SoldOut(f"Too expensive: {format_price(plan.price)}")
        return plan

    def pay(self, plan):
        """Returns the order number and the iDEAL link, if there is one."""
        if self.account.afterpay:
            self.log("Paying with the AfterPay of the account", BUSY)
            return self.shop.pay_with_afterpay(plan), None
        number, bank_name = self.shop.set_bank(plan, self.account.bank)
        self.log(f"iDEAL bank set to {bank_name}")
        self.log("Executing payment (1/2)", BUSY)
        payment_hash, callback_path = self.shop.execute_payment(plan, number)
        self.log("Executing payment (2/2)", BUSY)
        return number, self.shop.finish_payment(plan, payment_hash, callback_path)

    def notify(self, order):
        url = self.release.settings["webHook"]
        if not url:
            return
        try:
            send_webhook(url, order)
            self.log("Sent webhook to Discord")
        except SiteError as error:
            self.log(f"Could not send webhook to Discord: {error}", BAD)
