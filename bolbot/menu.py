import argparse
import signal
import sys
import time

from colorama import Fore

from bolbot.config import get_product_code, load_config, load_scenario, scenario_names
from bolbot.console import LINE, clear, setup
from bolbot.discord import make_webhook, preview
from bolbot.errors import ConfigError
from bolbot.export import OUTPUT, save_accounts, save_checkouts
from bolbot.release import Release
from bolbot.stats import Stats

OPTIONS = """\
1. Start safe tasks with created accounts
2. Start surprise tasks with created accounts
3. Start account generator
4. Test proxies
5. Show stats
6. Show last Discord webhook
7. Exit"""


class Menu:
    def __init__(self, config, scenario, seed, speed, output):
        self.config = config
        self.scenario = scenario
        self.seed = seed
        self.speed = speed
        self.output = output
        self.stats = Stats()

    def show_header(self, scenario_name):
        print(LINE)
        print("BolBot | V2.0.0 | SIMULATION")
        print("Nothing goes online. Not affiliated with bol.com")
        print(LINE)
        print("Loaded settings.json successfully")
        print(f"Loaded {len(self.config.tasks)} tasks successfully")
        print(f"Loaded {len(self.config.profiles)} profiles successfully")
        print(f"Loaded {len(self.config.proxies)} proxies successfully")
        print(f"Scenario: {scenario_name}, seed {self.seed}")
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
            "6": self.show_webhook,
        }
        while True:
            print(OPTIONS)
            choice = input(time.strftime("[%H:%M:%S]") + " Please select: ").strip()
            if choice == "7":
                return
            print(LINE)
            if choice in actions:
                actions[choice]()
            else:
                print(Fore.RED + "That is not a valid option!")
            print(LINE)

    def safe_mode(self):
        tasks = self.choose_group()
        print(f"Starting {len(tasks)} safe tasks, ctrl+c to stop")
        self.run(lambda release: release.run_safe(tasks))

    def surprise_mode(self):
        url = input("Paste the product URL for surprise mode\n").strip()
        try:
            product_code = get_product_code(url)
        except ConfigError as error:
            print(Fore.RED + str(error))
            return
        tasks = self.choose_group()
        print(f"Starting {len(tasks)} surprise tasks for {product_code}, ctrl+c to stop")
        self.run(lambda release: release.run_surprise(tasks, url, product_code))

    def generator(self):
        print(f"Starting account generator with {self.config.generator['quantity']} tasks, ctrl+c to stop")
        self.run(lambda release: release.run_generator())

    def test_proxies(self):
        if not self.config.proxies:
            print("No proxies in proxylist.txt")
            return
        self.run(lambda release: release.test_proxies())

    def show_stats(self):
        print("\n".join(self.stats.lines()))

    def show_webhook(self):
        if self.stats.orders:
            print("\n".join(preview(make_webhook(self.stats.orders[-1]))))
        else:
            print("No checkouts yet")

    def choose_group(self):
        groups = list(dict.fromkeys(task.group for task in self.config.tasks))
        for number, group in enumerate(groups, start=1):
            amount = sum(task.group == group for task in self.config.tasks)
            print(f"{number}. {group} ({amount} tasks)")
        while True:
            choice = input("Which group? Press enter for all: ").strip()
            if not choice:
                return self.config.tasks
            if choice in [str(number + 1) for number in range(len(groups))]:
                name = groups[int(choice) - 1]
                return [task for task in self.config.tasks if task.group == name]
            print(Fore.RED + "That is not a valid option!")

    def run(self, start):
        """Run a release, save the results and make sure the next one is different."""
        old_orders, old_accounts = len(self.stats.orders), len(self.stats.accounts)
        release = Release(self.config, self.scenario, self.stats, self.seed, self.speed)
        self.seed += 1
        old_handler = signal.signal(signal.SIGINT, lambda *_: release.clock.stop())
        try:
            start(release)
        finally:
            signal.signal(signal.SIGINT, old_handler)
        if release.clock.stopped:
            print("Stopped all tasks")
        orders, accounts = self.stats.orders[old_orders:], self.stats.accounts[old_accounts:]
        if orders:
            save_checkouts(orders, self.output)
            print(f"Saved {len(orders)} checkouts to {self.output / 'successful_checkouts.csv'}")
        if accounts:
            save_accounts(accounts, self.output)
            print(f"Saved {len(accounts)} accounts to {self.output / 'generated_accounts.csv'}")


def get_speed(text):
    if text == "max":
        return None
    try:
        speed = float(text)
    except ValueError:
        speed = 0
    if not 0 < speed <= 1000:
        raise argparse.ArgumentTypeError("should be a number up to 1000, or max")
    return speed


def main(arguments=None):
    parser = argparse.ArgumentParser(description="BolBot SIMULATION, nothing goes online")
    parser.add_argument("--demo", action="store_true", help="run all safe tasks once and show the stats")
    parser.add_argument("--scenario", default="hyped_release", help=", ".join(scenario_names()))
    parser.add_argument("--seed", type=int, help="same seed, same result")
    parser.add_argument("--speed", type=get_speed, default=1.0, help="2 is twice as fast, or max")
    args = parser.parse_args(arguments)

    setup()
    try:
        scenario = load_scenario(args.scenario)
        seed = scenario["seed"] if args.seed is None else args.seed
        menu = Menu(load_config(), scenario, seed, args.speed, OUTPUT)
    except ConfigError as error:
        sys.exit(f"Error: {error}")

    if not args.demo:
        clear()
    menu.show_header(args.scenario)
    if args.demo:
        menu.run(lambda release: release.run_safe(menu.config.tasks))
        print(LINE)
        menu.show_stats()
        return
    try:
        menu.loop()
    except (EOFError, KeyboardInterrupt):
        print()
