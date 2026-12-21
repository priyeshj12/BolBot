import random

from bolbot.captcha import CaptchaQueue
from bolbot.clock import Clock
from bolbot.console import Log
from bolbot.monitor import Monitor
from bolbot.proxies import ProxyPool
from bolbot.shop import SimulatedShop
from bolbot.tasks import BuyTask, GenTask

THREAD_DELAY = 0.1  # seconds between starting two threads


class Release:
    """One simulated release, with everything the tasks share."""

    def __init__(self, config, scenario, stats, seed, speed=1.0, write=print):
        self.config = config
        self.settings = config.settings
        self.stats = stats
        self.seed = seed
        self.chances = scenario["chances"]
        self.tasks = []
        self.clock = Clock(speed)
        self.log = Log(self.clock, write, self.settings["debug"])
        self.proxies = ProxyPool(config.proxies, self.clock, self.log, self.make_rng)
        self.shop = SimulatedShop(scenario, self.clock, self.log, self.make_rng)
        self.captchas = CaptchaQueue(
            self.clock, self.log, self.settings["captchaSlots"], self.chances["captcha_fails"]
        )
        self.monitor = Monitor(
            self.clock,
            self.log,
            self.shop,
            self.proxies,
            self.make_rng,
            delay=self.settings["delay"] / 1000,
            timeout=self.settings["timeOut"],
        )

    def make_rng(self, name):
        """Random numbers that only depend on the seed and the name."""
        return random.Random(f"{self.seed} {name}")

    def run_safe(self, tasks):
        self.start([BuyTask(i, self, "Safe", t, t.url, t.product_code) for i, t in enumerate(tasks)])

    def run_surprise(self, tasks, url, product_code):
        self.start([BuyTask(i, self, "Surprise", t, url, product_code) for i, t in enumerate(tasks)])

    def run_generator(self):
        self.start([GenTask(i, self) for i in range(self.config.generator["quantity"])])

    def start(self, tasks):
        self.tasks = tasks
        for number, task in enumerate(tasks):
            self.clock.start_thread(task.start, delay=number * THREAD_DELAY)
        self.clock.run()

    def test_proxies(self):
        for proxy in self.proxies.proxies:
            self.clock.start_thread(
                self.proxies.test, proxy, self.make_rng(f"test {proxy.name}"), self.chances["proxy_error"]
            )
        self.clock.run()
