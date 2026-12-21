"""Simulated proxies. Nothing ever connects to them."""
from bolbot.console import BAD, BUSY, GOOD

FAILS_BEFORE_BENCH = 2
BENCH_SECONDS = 30


class ProxyState:
    def __init__(self, name, rng):
        self.name = name  # host:port, never the login
        self.ping = rng.randint(40, 320)
        self.quality = rng.uniform(0.2, 2.0)  # higher is worse
        self.fails = 0
        self.benched_until = 0
        self.users = 0


class ProxyPool:
    def __init__(self, proxies, clock, log, make_rng):
        self.clock = clock
        self.log = log
        self.no_proxy = ProxyState("no proxy", make_rng("no proxy"))
        names = [f"{proxy.host}:{proxy.port}" for proxy in proxies]
        self.proxies = [ProxyState(name, make_rng(f"proxy {name}")) for name in names]

    def is_benched(self, proxy):
        return proxy.benched_until > self.clock.now

    def get(self, avoid=None):
        """The least used proxy that works. Without a proxylist this is no proxy at all."""
        if not self.proxies:
            return self.no_proxy
        good = [p for p in self.proxies if not self.is_benched(p) and p is not avoid]
        if good:
            proxy = min(good, key=lambda p: p.users)
        else:
            proxy = min(self.proxies, key=lambda p: p.benched_until)
        proxy.users += 1
        return proxy

    def give_back(self, proxy):
        proxy.users -= 1

    def worked(self, proxy):
        proxy.fails = 0

    def failed(self, proxy):
        proxy.fails += 1
        if proxy.fails >= FAILS_BEFORE_BENCH and proxy is not self.no_proxy:
            proxy.fails = 0
            proxy.benched_until = self.clock.now + BENCH_SECONDS
            self.log("Proxy", f"{proxy.name} benched for {BENCH_SECONDS} seconds", BUSY)

    def test(self, proxy, rng, chance):
        """Thread for the proxy tester."""
        self.log("Proxy", f"Testing {proxy.name}", BUSY)
        ping = proxy.ping + rng.randint(-20, 20)
        self.clock.sleep(ping / 1000)
        if rng.random() < chance * proxy.quality:
            self.log("Proxy", f"{proxy.name} is dead", BAD)
        elif ping >= 250:
            self.log("Proxy", f"{proxy.name} is slow: {ping}ms", BUSY)
        else:
            self.log("Proxy", f"{proxy.name} works: {ping}ms", GOOD)
