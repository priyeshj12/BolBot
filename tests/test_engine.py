"""Commands the dashboard gives to the engine: groups, quick tasks, stop and handoff."""

from collections.abc import Callable
from typing import Any

import pytest

from bolbot.config import Config
from bolbot.engine.engine import Engine
from bolbot.errors import ConfigError
from bolbot.events import Event, StateChanged, TaskAdded
from bolbot.models import GroupSpec, Mode, TaskState
from bolbot.sim.scenario import SANDBOX, load_scenario

UNKNOWN_URL = "https://shop.example.com/p/mystery/9911223344556677/"


class Sandbox:
    """An interactive engine without real waiting, driven by planned commands."""

    def __init__(self, config: Config) -> None:
        self.engine = Engine(
            config, load_scenario(SANDBOX, config.profiles), speed=None
        )
        self.events: list[Event] = []
        self.engine.bus.subscribe(self.events.append)

    def at(self, moment: float, command: Callable[[], Any]) -> None:
        self.engine.scheduler.call_later(moment, command)

    def run(self, seconds: float) -> None:
        self.at(seconds, self.engine.shut_down)
        self.engine.run_interactive()

    def states(self, group: str) -> list[TaskState]:
        return [entry.machine.state for entry in self.engine.groups[group]]

    def moves(self) -> list[StateChanged]:
        return [event for event in self.events if isinstance(event, StateChanged)]


@pytest.fixture
def sandbox(config: Config) -> Sandbox:
    return Sandbox(config)


def test_nothing_starts_without_a_command(sandbox: Sandbox) -> None:
    sandbox.run(30)
    assert sandbox.moves() == []
    assert len(sandbox.states("Card collectors")) == 3


def test_start_and_stop_a_group(sandbox: Sandbox) -> None:
    engine = sandbox.engine
    sandbox.at(1, lambda: engine.start_group("Card collectors"))
    sandbox.at(2, lambda: engine.stop_group("Card collectors"))
    sandbox.at(3, lambda: engine.stop_group("Card collectors"))
    sandbox.run(5)
    assert set(sandbox.states("Card collectors")) == {TaskState.STOPPED}
    assert {move.at for move in sandbox.moves() if move.new.is_final} == {2}


def test_a_finished_group_can_start_again(sandbox: Sandbox) -> None:
    engine = sandbox.engine
    sandbox.at(1, lambda: engine.start_group("Jubilee tin"))
    sandbox.at(2, lambda: engine.stop_group("Jubilee tin"))
    sandbox.at(3, lambda: engine.start_group("Jubilee tin"))
    sandbox.at(3.5, lambda: engine.start_group("Jubilee tin"))
    sandbox.run(5)
    starts = [move.at for move in sandbox.moves() if move.new is TaskState.LOGIN]
    assert starts == [1, 3]


def test_duplicate_gets_new_ids_and_a_free_name(sandbox: Sandbox) -> None:
    for _ in range(2):
        sandbox.at(1, lambda: sandbox.engine.duplicate_group("Jubilee tin"))
    sandbox.run(2)
    added = [event for event in sandbox.events if isinstance(event, TaskAdded)]
    assert len({event.task_id for event in added}) == len(added)
    assert {"Jubilee tin (2)", "Jubilee tin (3)"} <= {event.group for event in added}


def test_quick_task_buys_an_unknown_product(sandbox: Sandbox, config: Config) -> None:
    preset = next(p for p in config.presets if p.name == "Fast five")
    sandbox.at(1, lambda: sandbox.engine.quick_task(UNKNOWN_URL, preset))
    sandbox.run(120)
    states = sandbox.states("Quick: Fast five")
    assert len(states) == 5
    assert TaskState.SUCCESS in states


def test_handoff_waits_for_the_user(sandbox: Sandbox, config: Config) -> None:
    preset = next(p for p in config.presets if p.options.handoff)
    engine = sandbox.engine
    sandbox.at(1, lambda: engine.quick_task(UNKNOWN_URL, preset))
    paused: list[int] = []

    def confirm(event: Event) -> None:
        if isinstance(event, StateChanged) and event.new is TaskState.HANDOFF:
            paused.append(1)
            engine.scheduler.call_later(10, engine.confirm_handoffs)

    engine.bus.subscribe(confirm)
    sandbox.run(200)
    assert paused
    returns = [m for m in sandbox.moves() if m.old is TaskState.HANDOFF]
    assert {move.new for move in returns} == {TaskState.PAYMENT}


def test_unconfirmed_handoff_fails(sandbox: Sandbox, config: Config) -> None:
    preset = next(p for p in config.presets if p.options.handoff)
    sandbox.at(1, lambda: sandbox.engine.quick_task(UNKNOWN_URL, preset))
    sandbox.run(300)
    failures = [m for m in sandbox.moves() if m.old is TaskState.HANDOFF]
    assert failures
    assert {move.new for move in failures} == {TaskState.FAILED}


def test_scheduled_group_starts_on_time(sandbox: Sandbox) -> None:
    sandbox.at(1, lambda: sandbox.engine.schedule_group("Original task", 20))
    sandbox.run(40)
    assert sandbox.moves()[0].at == 21


def test_bad_groups_are_refused(sandbox: Sandbox) -> None:
    spec = GroupSpec(name="Twice", mode=Mode.GENERATOR, count=1)
    sandbox.engine.create_group(spec)
    with pytest.raises(ConfigError, match="already exists"):
        sandbox.engine.create_group(spec)
    with pytest.raises(ConfigError, match="unknown group"):
        sandbox.engine.start_group("Nope")
    with pytest.raises(ConfigError, match="no product code"):
        sandbox.engine.quick_task(
            "https://shop.example.com/", sandbox.engine.config.presets[0]
        )


def test_hundreds_of_threads(sandbox: Sandbox) -> None:
    engine = sandbox.engine
    engine.create_group(
        GroupSpec(
            name="Crowd",
            mode=Mode.SURPRISE,
            count=300,
            profiles=("Home",),
            product_url=UNKNOWN_URL,
        )
    )
    sandbox.at(1, lambda: engine.start_group("Crowd"))
    sandbox.run(60)
    assert all(state.is_final for state in sandbox.states("Crowd"))
