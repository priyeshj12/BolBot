"""Runs the bot against a fake shop: python -m demo"""
import argparse
import sys

from bolbot.console import LINE, clear, setup
from bolbot.errors import ConfigError
from bolbot.menu import Menu
from demo.release import FOLDER, load_demo_config, load_scenario, make_demo_release, scenario_names

OUTPUT = FOLDER / "successful_checkouts.csv"


def get_speed(text):
    if text == "max":
        return None
    speed = float(text)
    if not 0 < speed <= 1000:
        raise ValueError
    return speed


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="python -m demo", description="BolBot SIMULATION, nothing goes online")
    parser.add_argument("--auto", action="store_true", help="start all tasks without the menu")
    parser.add_argument("--scenario", default="hyped_release", help=", ".join(scenario_names()))
    parser.add_argument("--seed", type=int, help="same seed, same result")
    parser.add_argument("--speed", type=get_speed, default=1.0, help="2 is twice as fast, or max")
    args = parser.parse_args(arguments)

    setup()
    try:
        scenario = load_scenario(args.scenario)
    except ConfigError as error:
        sys.exit(f"Error: {error}")
    seeds = iter(range(scenario["seed"] if args.seed is None else args.seed, sys.maxsize))

    def make_release(config, stats):
        return make_demo_release(config, stats, scenario, next(seeds), args.speed)

    menu = Menu(load_demo_config(), make_release, OUTPUT)
    if not args.auto:
        clear()
    print(LINE)
    print("SIMULATION, nothing goes online")
    menu.show_header()
    if args.auto:
        menu.run(lambda release: release.run_safe(menu.config.accounts))
        print(LINE)
        menu.show_stats()
        return
    try:
        menu.loop()
    except (EOFError, KeyboardInterrupt):
        print()


if __name__ == "__main__":
    main()
