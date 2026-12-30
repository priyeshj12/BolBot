import json
from pathlib import Path

from bolbot.config import load_config
from bolbot.console import printer
from bolbot.errors import ConfigError
from bolbot.release import Release
from demo.clock import SimulatedClock
from demo.shop import FakeSite

FOLDER = Path(__file__).resolve().parent


def scenario_names():
    return sorted(path.stem for path in (FOLDER / "scenarios").glob("*.json"))


def load_scenario(name):
    if name not in scenario_names():
        raise ConfigError(f"Unknown scenario {name!r}, choose from: {', '.join(scenario_names())}")
    return json.loads((FOLDER / "scenarios" / f"{name}.json").read_text(encoding="utf-8"))


def load_demo_config():
    config = load_config(FOLDER / "config")
    config.settings["webHook"] = ""  # the demo never sends anything
    return config


def make_demo_release(config, stats, scenario, seed, speed=1.0, write=printer):
    """The real release and tasks, with a fake shop and a simulated clock."""
    clock = SimulatedClock(speed)
    site = FakeSite(scenario, clock, seed)
    return Release(config, stats, clock, site.make_shop, lambda line: write(f"[SIM] {line}"))
