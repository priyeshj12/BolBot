import signal
import sys
import threading
import time

from colorama import Fore

from bolbot.clock import Clock
from bolbot.config import ROOT, get_product_code, load_config
from bolbot.console import LINE, clear, setup
from bolbot.errors import ConfigError
from bolbot.export import save_checkouts
from bolbot.release import Release
from bolbot.stats import Stats

OUTPUT = ROOT / "successful_checkouts.csv"
OPTIONS = """\
1. Start safe tasks with created accounts
2. Start surprise tasks with created accounts
3. Start account generator
4. Test proxies
5. Show stats
6. Exit"""


def make_release(config, stats):
    if any(account.email.endswith("@example.com") for account in config.accounts):
        raise ConfigError("tasks.csv still has the example accounts, fill in your own first")
    from bolbot.shop import BolShop  # slow to load, so not before the menu is on the screen

    return Release(config, stats, Clock(), BolShop)


class Menu:
    def __init__(self, config, make_release, output):
        self.config = config
        self.make_release = make_release
        self.output = output
        self.stats = Stats()
        self.saved = 0  # how many orders of the stats are in the output
        self.save_error = None

    def show_header(self):
        print(LINE)
        print("BolBot | V2.0.0")
        print(LINE)
        print("Loaded settings.json successfully")
        print(f"Loaded {len(self.config.accounts)} tasks successfully")
        print(f"Loaded {len(self.config.proxies)} proxies successfully")
        print(f"Webhook: {'on' if self.config.settings['webHook'] else 'off'}")
        print(f"Delay: {self.config.settings['delay']}ms")
        print(f"ATC Delay: {self.config.settings['atcDelay']}ms")
        print(LINE)

    def loop(self):
        actions = {
            "1": self.safe_mode,
            "2": self.surprise_mode,
            "3": self.generator,
            "4": self.test_proxies,
            "5": self.show_stats,
        }
        while True:
            print(OPTIONS)
            choice = input(time.strftime("[%H:%M:%S]") + " Please select: ").strip()
            if choice == "6":
                return
            print(LINE)
            try:
                if choice not in actions:
                    raise ConfigError("That is not a valid option!")
                actions[choice]()
            except ConfigError as error:
                print(Fore.RED + str(error))
            print(LINE)

    def safe_mode(self):
        accounts = self.choose_group()
        print(f"Starting {len(accounts)} safe tasks, ctrl+c to stop")
        self.run(lambda release: release.run_safe(accounts))

    def surprise_mode(self):
        url = input("Paste the product URL for surprise mode\n").strip()
        product_code = get_product_code(url)
        accounts = self.choose_group()
        print(f"Starting {len(accounts)} surprise tasks for {product_code}, ctrl+c to stop")
        self.run(lambda release: release.run_surprise(accounts, url, product_code))

    def generator(self):
        print("Left out of this version, the old code is in the old folder")

    def test_proxies(self):
        if not self.config.proxies:
            raise ConfigError("No proxies in proxylist.txt")
        self.run(lambda release: release.test_proxies())

    def show_stats(self):
        print("\n".join(self.stats.lines()))

    def choose_group(self):
        groups = {}
        for account in self.config.accounts:
            groups.setdefault(account.group, []).append(account)
        for number, (group, accounts) in enumerate(groups.items(), start=1):
            print(f"{number}. {group} ({len(accounts)} tasks)")
        while True:
            choice = input("Which group? Press enter for all: ").strip()
            if not choice:
                return self.config.accounts
            if choice in [str(number + 1) for number in range(len(groups))]:
                return list(groups.values())[int(choice) - 1]
            print(Fore.RED + "That is not a valid option!")

    def run(self, start):
        already_saved = self.saved
        done = threading.Event()
        saver = threading.Thread(target=self.keep_saving, args=[done], daemon=True)
        saver.start()
        pressed = []  # ctrl+c while the release is made, the first time that takes a moment
        old_handler = signal.signal(signal.SIGINT, lambda *_: pressed.append(True))
        try:
            release = self.make_release(self.config, self.stats)
            signal.signal(signal.SIGINT, lambda *_: release.clock.stop())
            if pressed:
                release.clock.stop()
            start(release)
        finally:
            done.set()
            saver.join()
            signal.signal(signal.SIGINT, old_handler)
        if release.clock.stopped:
            print("Stopped all tasks")
        if self.saved > already_saved:
            print(f"Saved {self.saved - already_saved} checkouts to {self.output}")
        unsaved = self.stats.orders[self.saved :]
        if unsaved:
            print(Fore.RED + f"Could not save {len(unsaved)} checkouts to {self.output}: {self.save_error}")
            for order in unsaved:
                print(f"{order.number} {order.email}: {order.payment_url or 'AfterPay'}")

    def keep_saving(self, done):
        """Has its own thread, so no task has to wait for the disk and no link has to wait for the last task."""
        while not done.wait(0.2):
            self.save()
        self.save()

    def save(self):
        """Save the orders that are not in the output yet."""
        orders = self.stats.orders[self.saved :]
        if not orders:
            return
        try:
            save_checkouts(orders, self.output)
            self.saved += len(orders)
        except OSError as error:  # disk full, or open in Excel. The next save tries again
            self.save_error = error


def main():
    setup()
    try:
        menu = Menu(load_config(), make_release, OUTPUT)
    except ConfigError as error:
        sys.exit(f"Error: {error}")
    clear()
    menu.show_header()
    try:
        menu.loop()
    except (EOFError, KeyboardInterrupt):
        print()
