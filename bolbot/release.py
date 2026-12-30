from bolbot.console import Log, printer
from bolbot.monitor import Monitor
from bolbot.proxies import Proxy, ProxyPool
from bolbot.tasks import Task

THREAD_DELAY = 0.1  # seconds between starting two threads


class Release:
    """Starts the tasks for one release and holds everything they share."""

    def __init__(self, config, stats, clock, make_shop, write=printer):
        self.settings = config.settings
        self.stats = stats
        self.clock = clock
        self.make_shop = make_shop  # makes a new session for a proxy
        self.tasks = []
        self.log = Log(clock, write)
        self.proxies = ProxyPool([Proxy(*proxy) for proxy in config.proxies], clock, self.log)
        self.monitor = Monitor(
            clock,
            self.log,
            make_shop,
            self.proxies,
            delay=self.settings["delay"] / 1000,
            timeout=self.settings["timeOut"],
        )

    def run_safe(self, accounts):
        self.run([Task(i, self, "Safe", a, a.url, a.product_code) for i, a in enumerate(accounts)])

    def run_surprise(self, accounts, url, product_code):
        self.run([Task(i, self, "Surprise", a, url, product_code) for i, a in enumerate(accounts)])

    def run(self, tasks):
        self.tasks = tasks
        for number, task in enumerate(tasks):
            self.clock.start_thread(task.start, delay=number * THREAD_DELAY)
        self.wait()
        if self.clock.stopped:
            for task in tasks:
                task.stop()

    def test_proxies(self):
        for proxy in self.proxies.proxies:
            self.clock.start_thread(self.proxies.test, proxy, self.make_shop)
        self.wait()

    def wait(self):
        """Wait until all threads are done and everything they logged is on the screen."""
        try:
            self.clock.run()
        finally:
            printer.flush()
