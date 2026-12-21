"""The simulated shop. It only exists in memory and never goes online."""
from collections import namedtuple

from bolbot import endpoints
from bolbot.errors import CaptchaAsked, GiveUp, ProxyError, SiteError, SoldOut

SHOP = "bol.com"
OTHER_SELLERS = ["Bolder Deals", "Example Trading", "Sample Resale"]

Offer = namedtuple("Offer", "seller stock price")


class Product:
    """Stock and price of one product. Follows the restocks of the scenario."""

    def __init__(self, restocks, rng):
        self.stock = 0
        self.price = 0
        self.plan = []
        for restock in restocks:
            self.plan.append((restock["at"], restock["stock"], round(restock["price"] * 100)))
            for _ in range(restock["rivals"]):
                self.plan.append((restock["at"] + rng.uniform(0.5, 7), 0, 0))
        self.plan.sort()

    def update(self, now):
        """Do everything that should have happened by now."""
        while self.plan and self.plan[0][0] <= now:
            _, stock, price = self.plan.pop(0)
            if stock:
                self.stock += stock
                self.price = price
            elif self.stock:
                self.stock -= 1  # bought by someone else


class SimulatedShop:
    def __init__(self, scenario, clock, log, make_rng):
        self.clock = clock
        self.log = log
        self.make_rng = make_rng
        self.restocks = scenario["restocks"]
        self.chances = scenario["chances"]
        self.closes = scenario["end"]
        self.products = {}
        self.baskets = {}
        self.reserved = {}

    def request(self, task, method, url):
        """Wait as long as a real request would take. Sometimes it goes wrong."""
        self.clock.sleep((task.proxy.ping + task.rng.randint(60, 240)) / 1000)
        luck = task.rng.random()
        for chance, error in (
            (self.chances["proxy_error"] * task.proxy.quality, ProxyError("Proxy error")),
            (self.chances["rate_limit"], SiteError("429 too many requests")),
            (self.chances["banned"], SiteError("503 temporarily banned")),
        ):
            if luck < chance:
                self.log.request(task.name, method, url, error)
                raise error
            luck -= chance
        self.log.request(task.name, method, url, 200)

    def product(self, code):
        if code not in self.products:
            self.products[code] = Product(self.restocks, self.make_rng(f"product {code}"))
        product = self.products[code]
        product.update(self.clock.now)
        return product

    # Login and registration

    def open_homepage(self, task):
        self.request(task, "GET", endpoints.HOME)

    def get_login_tokens(self, task):
        self.request(task, "GET", endpoints.LOGIN_PAGE)

    def login(self, task, captcha):
        self.request(task, "POST", endpoints.LOGIN_API)
        self.check_captcha(task, captcha)
        if self.make_rng(f"login {task.email}").random() < self.chances["bad_login"]:
            raise GiveUp("Wrong password")
        old_items = task.rng.choice([0, 0, 1, 2])
        self.baskets[task.name] = [f"sim-item-{i + 1}" for i in range(old_items)]

    def check_login(self, task):
        self.request(task, "GET", endpoints.ACCOUNT_OVERVIEW)

    def get_register_token(self, task):
        self.request(task, "GET", endpoints.REGISTER)

    def register(self, task, captcha):
        self.request(task, "POST", endpoints.REGISTER)
        self.check_captcha(task, captcha)

    def check_captcha(self, task, captcha):
        if captcha is None:
            if task.rng.random() < self.chances["captcha"]:
                raise CaptchaAsked
        elif captcha.expires <= self.clock.now:
            raise SiteError("Captcha token expired")

    # Cart

    def get_basket(self, task):
        self.request(task, "GET", endpoints.BASKET)
        return list(self.baskets[task.name])

    def remove_item(self, task, item):
        self.request(task, "DELETE", endpoints.BASKET_ITEMS + item)
        self.baskets[task.name].remove(item)

    def get_offers(self, task, code):
        self.request(task, "GET", endpoints.OFFERS.format(product_code=code))
        product = self.product(code)
        offers = [Offer(seller, 5, product.price) for seller in OTHER_SELLERS]
        offers.insert(1, Offer(SHOP, product.stock, product.price))
        return offers

    def add_to_cart(self, task):
        self.request(task, "GET", endpoints.ADD_TO_BASKET)

    # Checkout. The stock is only reserved here, so tasks can still lose in the cart.

    def open_checkout(self, task, code, quantity):
        self.request(task, "GET", endpoints.CHECKOUT)
        product = self.product(code)
        if product.stock < quantity:
            raise SoldOut("OOS on checkout")
        product.stock -= quantity
        self.reserved[task.name] = (product, quantity)
        return product.price

    def set_payment(self, task):
        self.request(task, "POST", endpoints.UPDATE_PAYMENT_METHOD)

    def execute_payment(self, task):
        self.request(task, "POST", endpoints.EXECUTE_PAYMENT_PLAN)

    def finish_payment(self, task):
        self.request(task, "POST", endpoints.PAYMENT_EXECUTION)
        if task.rng.random() < self.chances["declined"]:
            raise GiveUp("Payment declined by the bank")
        del self.reserved[task.name]
        return f"SIM-{task.rng.randrange(10**6):06d}"

    def leave(self, task):
        """Put a reserved product back when a task did not finish."""
        if task.name in self.reserved:
            product, quantity = self.reserved.pop(task.name)
            product.stock += quantity


def find_shop_offer(offers):
    """The offer of the shop itself. The name has to match completely, "Bolder Deals" is not it."""
    for offer in offers:
        if offer.seller.lower() == SHOP:
            return offer
    return None


def can_buy(offer, quantity, max_price):
    return offer.stock >= quantity and (max_price is None or offer.price <= max_price)
