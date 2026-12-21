"""Entry point: `python -m bolbot`."""

import argparse
import signal
import sys
from collections.abc import Sequence
from pathlib import Path

from bolbot.config import DEFAULT_CONFIG_DIR, load_config
from bolbot.engine.engine import Engine
from bolbot.errors import BolBotError
from bolbot.recording import Recorder
from bolbot.services.analytics import Analytics, summary_lines
from bolbot.services.exporter import Exporter
from bolbot.sim.scenario import DEFAULT_DEMO, SANDBOX, demo_names, load_scenario
from bolbot.ui.app import BolBotApp
from bolbot.ui.headless import HeadlessPrinter, print_summary


def parse_speed(text: str) -> float | None:
    """Accept a positive number, or `max` for no waiting at all."""
    if text == "max":
        return None
    try:
        speed = float(text)
    except ValueError:
        speed = 0.0
    if not 0 < speed <= 1000:
        raise argparse.ArgumentTypeError("use a number from 0 to 1000, or max")
    return speed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m bolbot",
        description="BolBot SIMULATION: an archived checkout bot that never goes online.",
    )
    parser.add_argument(
        "--demo", action="store_true", help="play a scripted release in the dashboard"
    )
    parser.add_argument(
        "--headless", action="store_true", help="play it as plain log lines instead"
    )
    parser.add_argument(
        "--scenario",
        choices=demo_names(),
        metavar="NAME",
        help=f"which release to play: {', '.join(demo_names())} "
        f"(default: {DEFAULT_DEMO})",
    )
    parser.add_argument(
        "--seed", type=int, help="same seed, same run (default: set by the scenario)"
    )
    parser.add_argument(
        "--speed", type=parse_speed, default=1.0, help="2 is twice as fast, or max"
    )
    parser.add_argument(
        "--record", type=Path, metavar="FILE", help="save the run as JSON for web/"
    )
    parser.add_argument(
        "--export", type=Path, metavar="FOLDER", help="save orders and accounts as CSV"
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_DIR,
        metavar="FOLDER",
        help="use another config folder",
    )
    return parser


def run_headless(engine: Engine) -> None:
    analytics = Analytics()
    engine.bus.subscribe(analytics)
    engine.bus.subscribe(HeadlessPrinter(live=engine.clock.speed is not None))
    signal.signal(signal.SIGINT, lambda _signal, _frame: engine.shut_down())
    engine.run_scripted()
    print_summary(summary_lines(analytics, engine.scenario.name, engine.seed))


def run_dashboard(engine: Engine, *, scripted: bool) -> None:
    app = BolBotApp(engine, scripted=scripted)
    app.run()
    if app.crash is not None:
        raise app.crash


def main(arguments: Sequence[str] | None = None) -> int:
    parser = build_parser()
    options = parser.parse_args(arguments)
    scripted = options.demo or options.headless or options.scenario is not None
    if options.speed is None and not scripted:
        parser.error("--speed max needs --demo or --headless")
    try:
        config = load_config(options.config)
        name = options.scenario or (DEFAULT_DEMO if scripted else SANDBOX)
        scenario = load_scenario(name, config.profiles)
        engine = Engine(config, scenario, seed=options.seed, speed=options.speed)
        recorder, exporter = Recorder(), Exporter()
        if options.record:
            engine.bus.subscribe(recorder)
        if options.export:
            engine.bus.subscribe(exporter)
        if options.headless:
            run_headless(engine)
        else:
            run_dashboard(engine, scripted=scripted)
        if options.record:
            recorder.write(options.record)
        if options.export:
            exporter.write(options.export)
    except BolBotError as problem:
        print(f"bolbot: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
