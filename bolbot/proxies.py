import threading

from bolbot.console import BAD, BUSY, GOOD
from bolbot.errors import SiteError

FAILS_BEFORE_BENCH = 2
BENCH_SECONDS = 30


class Proxy:
    def __init__(self, host="", port="", user="", password=""):
        self.name = f"{host}:{port}" if host else "no proxy"  # safe to print
        self.url = f"http://{user}:{password}@{host}:{port}" if host else None
        self.fails = 0
        self.benched_until = 0
        self.users = 0


class ProxyPool:
    """Gives every task a proxy and keeps bad ones on the bench for a while."""

    def __init__(self, proxies, clock, log):
        self.proxies = proxies
        self.clock = clock
        self.log = log
        self.no_proxy = Proxy()
        self.lock = threading.Lock()

    def is_benched(self, proxy):
        return proxy.benched_until > self.clock.now

    def get(self, avoid=None):
        """The least used proxy that works. Without a proxylist this is no proxy at all."""
        if not self.proxies:
            return self.no_proxy
        with self.lock:
            good = [p for p in self.proxies if not self.is_benched(p) and p is not avoid]
            if good:
                proxy = min(good, key=lambda p: p.users)
            else:
                proxy = min(self.proxies, key=lambda p: p.benched_until)
            proxy.users += 1
        return proxy

    def give_back(self, proxy):
        with self.lock:
            proxy.users -= 1

    def worked(self, proxy):
        proxy.fails = 0

    def failed(self, proxy):
        with self.lock:
            proxy.fails += 1
            bench = proxy.fails >= FAILS_BEFORE_BENCH and proxy is not self.no_proxy
            if bench:
                proxy.fails = 0
                proxy.benched_until = self.clock.now + BENCH_SECONDS
        if bench:
            self.log("Proxy", f"{proxy.name} benched for {BENCH_SECONDS} seconds", BUSY)

    def test(self, proxy, make_shop):
        """Thread for the proxy tester."""
        shop = make_shop(proxy, self.clock)
        started = self.clock.now
        try:
            shop.open_homepage()
        except SiteError as error:
            self.log("Proxy", f"{proxy.name} does not work: {error}", BAD)
        else:
            self.log("Proxy", f"{proxy.name} works: {(self.clock.now - started) * 1000:.0f}ms", GOOD)
