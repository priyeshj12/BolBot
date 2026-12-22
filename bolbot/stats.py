import threading
from collections import Counter

from bolbot.console import format_price, set_title


class Stats:
    """Results of everything that ran since the bot was started."""

    def __init__(self):
        self.orders = []
        self.failed = Counter()  # state -> how many tasks failed there
        self.stopped = 0
        self.retries = 0
        self.lock = threading.Lock()

    def add_order(self, order):
        with self.lock:
            self.orders.append(order)
        self.show_in_title()

    def add_failed(self, state):
        with self.lock:
            self.failed[state] += 1
        self.show_in_title()

    def add_stopped(self):
        with self.lock:
            self.stopped += 1

    def add_retry(self):
        with self.lock:
            self.retries += 1

    def show_in_title(self):
        set_title(f"Checkouts: {len(self.orders)} - Failed: {sum(self.failed.values())}")

    def success_rate(self):
        total = len(self.orders) + sum(self.failed.values()) + self.stopped
        return round(100 * len(self.orders) / total) if total else 0

    def lines(self):
        lines = [
            f"Checkouts:    {len(self.orders)}",
            f"Failed:       {sum(self.failed.values())}",
            f"Stopped:      {self.stopped}",
            f"Success rate: {self.success_rate()}%",
            f"Retries:      {self.retries}",
        ]
        for state, amount in self.failed.most_common():
            lines.append(f"Failed at {state}: {amount}")
        if self.orders:
            times = [order.checkout_time for order in self.orders]
            lines.append(
                f"Checkout time: fastest {min(times):.2f} sec, "
                f"average {sum(times) / len(times):.2f} sec, slowest {max(times):.2f} sec"
            )
        spend = Counter()
        for order in self.orders:
            spend[order.product_code] += order.price * order.quantity
        for code, cents in spend.most_common():
            lines.append(f"Spent on {code}: {format_price(cents)}")
        return lines
