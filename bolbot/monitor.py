import threading

from bolbot.clock import Stopped
from bolbot.console import BUSY, GOOD
from bolbot.errors import GiveUp, SiteError
from bolbot.offers import find_shop_offer


class Monitor:
    """Checks a product for all tasks at once and wakes them when there is stock."""

    def __init__(self, clock, log, make_shop, proxies, delay, timeout):
        self.clock = clock
        self.log = log
        self.make_shop = make_shop
        self.proxies = proxies
        self.delay = delay
        self.stop_at = clock.now + timeout
        self.waiting = {}  # product code -> queue of tasks
        self.running = set()
        self.lock = threading.Lock()

    def wait_for_stock(self, product_code):
        with self.lock:
            queue = self.waiting.setdefault(product_code, [])
            ticket = self.clock.join_queue(queue)
            if product_code not in self.running:
                self.running.add(product_code)
                self.clock.start_thread(self.watch, product_code, queue)
        self.clock.wait(ticket)
        if self.clock.now >= self.stop_at:
            raise GiveUp("No stock before the time out")

    def watch(self, product_code, queue):
        """Runs in its own thread for as long as there are tasks waiting."""
        try:
            self.check_until_empty(product_code, queue)
        except Stopped:
            raise
        except Exception:
            # Do not let the tasks wait forever for a thread that crashed
            with self.lock:
                self.running.remove(product_code)
                self.clock.wake(queue)
            raise

    def check_until_empty(self, product_code, queue):
        shop = self.make_shop(self.proxies.no_proxy, self.clock)
        while True:
            with self.lock:
                if self.clock.now >= self.stop_at:
                    self.clock.wake(queue)
                if not queue:
                    self.running.remove(product_code)
                    return
            if self.in_stock(shop, product_code):
                with self.lock:
                    self.clock.wake(queue)
            self.clock.sleep(self.delay)

    def in_stock(self, shop, product_code):
        try:
            offer = find_shop_offer(shop.get_offers(product_code))
        except SiteError as error:
            self.log("Monitor", f"{error}, trying again", BUSY)
            return False
        if offer:
            self.log("Monitor", f"{product_code} IN STOCK", GOOD)
        else:
            self.log("Monitor", f"{product_code} is OOS, checking again in {self.delay:g} sec", BUSY)
        return bool(offer)
