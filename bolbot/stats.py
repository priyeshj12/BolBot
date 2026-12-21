from collections import Counter

from bolbot.console import format_price, set_title


class Stats:
    """Results of everything that ran since the bot was started."""

    def __init__(self):
        self.orders = []
        self.accounts = []
        self.failed = Counter()  # state -> how many tasks failed there
        self.stopped = 0
        self.retries = 0
        self.captchas = 0

    def show_in_title(self):
        failed = sum(self.failed.values())
        set_title(f"Checkouts: {len(self.orders)} - Accounts: {len(self.accounts)} - Failed: {failed}")

    def success_rate(self):
        success = len(self.orders) + len(self.accounts)
        total = success + sum(self.failed.values()) + self.stopped
        return round(100 * success / total) if total else 0

    def lines(self):
        lines = [
            f"Checkouts:     {len(self.orders)}",
            f"Accounts made: {len(self.accounts)}",
            f"Failed:        {sum(self.failed.values())}",
            f"Stopped:       {self.stopped}",
            f"Success rate:  {self.success_rate()}%",
            f"Captchas:      {self.captchas}",
            f"Retries:       {self.retries}",
        ]
        for state, amount in self.failed.most_common():
            lines.append(f"Failed at {state}: {amount}")
        if self.orders:
            times = [order.checkout_time for order in self.orders]
            lines.append(
                f"Checkout time: fastest {min(times):.2f} sec, "
                f"average {sum(times) / len(times):.2f} sec, slowest {max(times):.2f} sec"
            )
            fast = sum(seconds < 5 for seconds in times)
            slow = sum(seconds >= 10 for seconds in times)
            lines.append(f"Under 5 sec: {fast}, 5 to 10 sec: {len(times) - fast - slow}, over 10 sec: {slow}")
        spend = Counter()
        for order in self.orders:
            spend[order.product_code] += order.total
        for code, cents in spend.most_common():
            lines.append(f"Fake spend on {code}: {format_price(cents)}")
        return lines
