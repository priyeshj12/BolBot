from collections.abc import Callable

import pytest

from bolbot.config import Config, load_config
from bolbot.engine.engine import Engine
from bolbot.events import Event
from bolbot.sim.scenario import load_scenario

RunScenario = Callable[..., tuple[Engine, list[Event]]]


@pytest.fixture(scope="session")
def config() -> Config:
    return load_config()


@pytest.fixture
def run_scenario(config: Config) -> RunScenario:
    """Play a scenario without waiting and return the engine and everything it published."""

    def run(name: str, seed: int | None = None) -> tuple[Engine, list[Event]]:
        scenario = load_scenario(name, config.profiles)
        engine = Engine(config, scenario, seed=seed, speed=None)
        events: list[Event] = []
        engine.bus.subscribe(events.append)
        engine.run_scripted()
        return engine, events

    return run
