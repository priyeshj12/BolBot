"""A fake shop for the demo and the tests. It only exists in memory."""
import random

from bolbot.errors import GiveUp, ProxyError, SiteError, SoldOut
from bolbot.offers import Offer, PaymentPlan

OTHER_SELLERS = ["Bolder Deals", "Example Trading", "Sample Resale"]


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


class FakeSite:
    """The stock behind all sessions."""

    def __init__(self, scenario, clock, seed):
        self.clock = clock
        self.seed = seed
        self.restocks = scenario["restocks"]
        self.chances = scenario["chances"]
        self.products = {}
        self.sessions = 0

    def make_rng(self, name):
        """Random numbers that only depend on the seed and the name."""
        return random.Random(f"{self.seed} {name}")

    def product(self, code):
        if code not in self.products:
            self.products[code] = Product(self.restocks, self.make_rng(f"product {code}"))
        self.products[code].update(self.clock.now)
        return self.products[code]

    def make_shop(self, proxy, clock):
        self.sessions += 1
        return FakeShop(self, proxy, clock, self.make_rng(f"session {self.sessions}"))


class FakeShop:
    """Has the same methods as BolShop."""

    def __init__(self, site, proxy, clock, rng):
        self.site = site
        self.clock = clock
        self.rng = rng
        self.basket = [f"sim-item-{i + 1}" for i in range(rng.choice([0, 0, 1, 2]))]
        self.wanted = None
        self.reserved = 0
        self.use_proxy(proxy)

    def use_proxy(self, proxy):
        rng = self.site.make_rng(proxy.name)
        self.ping = rng.randint(40, 320)
        self.proxy_chance = self.site.chances["proxy_error"] * rng.uniform(0.2, 2)

    def request(self):
        """Wait as long as a real request would take. Sometimes it goes wrong."""
        self.clock.sleep((self.ping + self.rng.randint(60, 240)) / 1000)
        luck = self.rng.random()
        if luck < self.proxy_chance:
            raise ProxyError("Proxy error")
        if luck < self.proxy_chance + self.site.chances["site_error"]:
            raise SiteError(f"Status {self.rng.choice([403, 429, 503])}")

    def open_homepage(self):
        self.request()

    def login(self, email, password):
        self.request()
        self.request()
        if self.rng.random() < self.site.chances["captcha"]:
            raise GiveUp("Captcha asked")
        if self.rng.random() < self.site.chances["bad_login"]:
            raise SiteError("Could not login")

    def put_back(self):
        """Give the reserved items back to the shop."""
        if self.reserved:
            self.site.product(self.wanted[0]).stock += self.reserved
            self.reserved = 0

    def get_basket(self):
        self.put_back()
        self.request()
        return list(self.basket)

    def remove_item(self, item_id):
        self.request()
        self.basket.remove(item_id)

    def get_offers(self, product_code):
        self.request()
        offers = [Offer(seller, f"sim-{seller}") for seller in OTHER_SELLERS]
        if self.site.product(product_code).stock:
            offers.insert(1, Offer("bol.com", "sim-bol"))
        return offers

    def add_to_cart(self, product_code, offer, quantity):
        self.request()
        self.wanted = (product_code, quantity)

    def open_checkout(self):
        self.request()
        product_code, quantity = self.wanted
        product = self.site.product(product_code)
        if product.stock < quantity:
            raise SoldOut("OOS on checkout")
        product.stock -= quantity
        self.reserved = quantity
        return PaymentPlan("sim-plan", "sim-hash", product.price)

    def pay_with_afterpay(self, plan):
        try:
            self.request()
        except SiteError as error:
            self.put_back()
            raise GiveUp(f"AfterPay failed: {error}") from None
        self.reserved = 0
        return f"SIM-{self.rng.randrange(10**6):06d}"

    def set_bank(self, plan, bank):
        self.request()
        return f"SIM-{self.rng.randrange(10**6):06d}", bank

    def execute_payment(self, plan, order_number):
        self.request()
        return "sim-hash", "/sim-callback"

    def finish_payment(self, plan, payment_hash, callback_path):
        self.request()
        if self.rng.random() < self.site.chances["payment_failed"]:
            self.put_back()
            raise GiveUp("Payment failed")
        self.reserved = 0
        return "https://pay.example.com/simulated"
