from types import SimpleNamespace

from bolbot.console import BUSY, GOOD, format_price
from bolbot.errors import GiveUp, SiteError
from bolbot.shop import can_buy, find_shop_offer


class Monitor:
    """Checks a product for all tasks at once and wakes them when there is stock."""

    def __init__(self, clock, log, shop, proxies, make_rng, delay, timeout):
        self.clock = clock
        self.log = log
        self.shop = shop
        self.proxies = proxies
        self.make_rng = make_rng
        self.delay = delay
        self.timeout = timeout
        self.waiting = {}  # product code -> queue of tasks
        self.running = set()
        self.offers = {}

    def wait_for_stock(self, code, quantity, max_price):
        give_up_at = self.clock.now + self.timeout
        queue = self.waiting.setdefault(code, [])
        while self.clock.now < min(give_up_at, self.shop.closes):
            if code not in self.running:
                self.running.add(code)
                self.clock.start_thread(self.watch, code)
            self.clock.wait_in(queue)
            offer = self.offers.get(code)
            if offer and can_buy(offer, quantity, max_price):
                return
        raise GiveUp("Release is over")

    def watch(self, code):
        me = SimpleNamespace(
            name="Monitor", proxy=self.proxies.no_proxy, rng=self.make_rng(f"monitor {code} {self.clock.now}")
        )
        queue = self.waiting[code]
        try:
            while queue and self.clock.now < self.shop.closes:
                try:
                    offer = find_shop_offer(self.shop.get_offers(me, code))
                except SiteError as error:
                    self.log("Monitor", f"{error}, trying again", BUSY)
                else:
                    self.show(code, offer)
                    if offer.stock:
                        self.clock.wake(queue)
                self.clock.sleep(self.delay)
        finally:
            self.running.remove(code)
            self.offers.pop(code, None)
            self.clock.wake(queue)

    def show(self, code, offer):
        old = self.offers.get(code)
        self.offers[code] = offer
        if not offer.stock:
            self.log("Monitor", f"{code} is OOS, checking again in {self.delay:g} sec", BUSY)
        elif offer != old:
            self.log("Monitor", f"{code} IN STOCK: {offer.stock} for {format_price(offer.price)}", GOOD)
