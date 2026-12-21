import string
from collections import namedtuple
from enum import Enum

from bolbot.clock import Stopped
from bolbot.console import BAD, BUSY, GOOD, format_price
from bolbot.errors import CaptchaAsked, GiveUp, ProxyError, SiteError, SoldOut
from bolbot.shop import can_buy, find_shop_offer

ATTEMPTS = {"Safe": 3, "Surprise": 5, "Generator": 3}
MAX_ROUNDS = 4  # how often a task goes for the product before it gives up
USER_AGENTS = ["Windows", "macOS", "Linux", "Android"]


class State(Enum):
    IDLE = "idle"
    LOGIN = "login"
    REGISTER = "register"
    MONITOR = "monitor"
    CART = "cart"
    CHECKOUT = "checkout"
    PAYMENT = "payment"
    SUCCESS = "success"
    FAILED = "failed"
    STOPPED = "stopped"


# Every state a task can go to. FAILED and STOPPED are always possible.
NEXT_STATES = {
    State.IDLE: {State.LOGIN, State.REGISTER},
    State.LOGIN: {State.MONITOR},
    State.REGISTER: {State.SUCCESS},
    State.MONITOR: {State.CART},
    State.CART: {State.CHECKOUT, State.MONITOR},
    State.CHECKOUT: {State.PAYMENT, State.MONITOR},
    State.PAYMENT: {State.SUCCESS},
}

Order = namedtuple("Order", "time number product_code quantity total email mode method checkout_time url")
Account = namedtuple("Account", "email password first_name last_name street house_number postal_code city phone")


def backoff(attempt):
    """2, 4, 8, ... seconds. The first attempt is number 1."""
    return min(2**attempt, 30)


def get_random_string(rng):
    letters_and_digits = string.ascii_letters + string.digits
    return "".join(rng.choice(letters_and_digits) for _ in range(rng.randint(6, 17)))


class BaseTask:
    """Things every task does: states, retries, captchas and proxies."""

    def __init__(self, number, release, mode):
        self.name = f"Task {number}"
        self.release = release
        self.mode = mode
        self.clock = release.clock
        self.shop = release.shop
        self.stats = release.stats
        self.rng = release.make_rng(self.name)
        self.state = State.IDLE
        self.proxy = None
        self.captcha = None

    def log(self, message, colour=""):
        self.release.log(self.name, message, colour)

    def set_state(self, state):
        if state not in NEXT_STATES.get(self.state, set()) | {State.FAILED, State.STOPPED}:
            raise RuntimeError(f"{self.name} can not go from {self.state.value} to {state.value}")
        self.state = state

    def start(self):
        """Runs in its own thread."""
        self.proxy = self.release.proxies.get()
        self.log(f"Using {self.proxy.name} and a random {self.rng.choice(USER_AGENTS)} user agent")
        try:
            self.work()
            self.set_state(State.SUCCESS)
        except GiveUp as error:
            self.log(f"{error}. Task stopped", BAD)
            self.stats.failed[self.state.value] += 1
            self.set_state(State.FAILED)
        except Stopped:
            self.stats.stopped += 1
            self.set_state(State.STOPPED)
            raise
        finally:
            self.shop.leave(self)
            self.release.proxies.give_back(self.proxy)
            self.stats.show_in_title()

    def work(self):
        raise NotImplementedError

    def do(self, state, step):
        """Go to a state and do its step, with a few retries."""
        self.set_state(state)
        attempts = ATTEMPTS[self.mode]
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
                    self.stats.retries += 1
                    self.log(f"Retrying {state.value} in {backoff(attempt)} sec ({attempt}/{attempts})", BUSY)
                    self.clock.sleep(backoff(attempt))
        raise GiveUp(f"No luck after {attempts} attempts")

    def rotate_proxy(self):
        old = self.proxy
        self.release.proxies.failed(old)
        self.release.proxies.give_back(old)
        self.proxy = self.release.proxies.get(avoid=old)
        self.log(f"Switched to {self.proxy.name}")

    def send_with_captcha(self, send):
        """Send a form. If the shop asks for a captcha, get a token and send it again."""
        if not self.release.captchas.is_valid(self.captcha):
            self.captcha = None
        try:
            send(self, self.captcha)
        except CaptchaAsked:
            self.log("Captcha asked", BAD)
            self.stats.captchas += 1
            self.captcha = self.release.captchas.solve(self.name, self.rng)
            send(self, self.captcha)
        self.captcha = None


class BuyTask(BaseTask):
    """Safe mode and surprise mode. Surprise mode only gets the product later."""

    def __init__(self, number, release, mode, task, url, product_code):
        super().__init__(number, release, mode)
        self.task = task
        self.email = task.email
        self.url = url
        self.product_code = product_code

    def work(self):
        self.do(State.LOGIN, self.login)
        for _ in range(MAX_ROUNDS):
            self.set_state(State.MONITOR)
            self.log("Waiting for stock", BUSY)
            self.release.monitor.wait_for_stock(
                self.product_code, self.task.quantity, self.task.max_price
            )
            started = self.clock.now
            try:
                self.do(State.CART, self.fill_cart)
                price = self.do(State.CHECKOUT, self.checkout)
            except SoldOut as error:
                self.log(str(error), BAD)
                continue
            number, method = self.do(State.PAYMENT, self.pay)
            self.finish(number, method, price, self.clock.now - started)
            return
        raise GiveUp(f"Sold out {MAX_ROUNDS} times")

    def login(self):
        self.shop.open_homepage(self)
        self.log("Scraping login tokens", BUSY)
        self.shop.get_login_tokens(self)
        self.log("Logging in", BUSY)
        self.send_with_captcha(self.shop.login)
        self.shop.check_login(self)
        self.log(f"Successfully logged in: {self.email}")

    def fill_cart(self):
        items = self.shop.get_basket(self)
        for number, item in enumerate(items, start=1):
            self.shop.remove_item(self, item)
            self.log(f"Deleted {number}/{len(items)} old items from cart")
        offers = self.shop.get_offers(self, self.product_code)
        offer = find_shop_offer(offers)
        if not can_buy(offer, self.task.quantity, self.task.max_price):
            raise SoldOut("Product is OOS or too expensive")
        self.log(f"Found offer of {offer.seller} between {len(offers)} sellers")
        self.clock.sleep(self.release.settings["atcDelay"] / 1000)
        self.log("Trying to add to cart", BUSY)
        self.shop.add_to_cart(self)
        self.log(f"Added {self.task.quantity} item(s) to cart", GOOD)

    def checkout(self):
        profile = self.task.profile
        self.log(f"Checking out with profile {profile.name} ({profile.postal_code} {profile.city})", BUSY)
        return self.shop.open_checkout(self, self.product_code, self.task.quantity)

    def pay(self):
        method = "AfterPay" if self.task.afterpay else f"iDEAL {self.task.profile.bank}"
        self.shop.set_payment(self)
        self.log(f"Payment method set to {method}")
        self.log("Executing payment (1/2)", BUSY)
        self.shop.execute_payment(self)
        self.log("Executing payment (2/2)", BUSY)
        return self.shop.finish_payment(self), method

    def finish(self, number, method, price, seconds):
        order = Order(
            time=self.clock.now,
            number=number,
            product_code=self.product_code,
            quantity=self.task.quantity,
            total=price * self.task.quantity,
            email=self.email,
            mode=self.mode,
            method=method,
            checkout_time=seconds,
            url=self.url,
        )
        self.stats.orders.append(order)
        self.log(f"Checkout complete: order {number}, {format_price(order.total)}, {seconds:.2f} sec", GOOD)
        self.log("Discord webhook made, not sent")


class GenTask(BaseTask):
    """Makes one simulated account."""

    def __init__(self, number, release):
        super().__init__(number, release, "Generator")
        self.template = release.config.generator
        self.email = get_random_string(self.rng) + self.template["catchall"]

    def work(self):
        self.log(f"Using email: {self.email}")
        self.do(State.REGISTER, self.register)
        details = {name: self.template[name] for name in Account._fields if name in self.template}
        # 31600000xxx is not a number that can belong to someone
        phone = f"31600000{self.rng.randrange(1000):03d}"
        self.stats.accounts.append(Account(email=self.email, phone=phone, **details))
        self.log("Successfully made account!", GOOD)

    def register(self):
        self.log("Scraping register token", BUSY)
        self.shop.get_register_token(self)
        self.log("Attempting to register", BUSY)
        self.send_with_captcha(self.shop.register)
