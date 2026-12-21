"""One full run per scenario, and the promises that hold for all of them."""

import json
from collections import Counter

import pytest

from bolbot.config import Config
from bolbot.errors import ConfigError
from bolbot.events import (
    AccountCreated,
    NotificationPrepared,
    OrderPlaced,
    RequestSimulated,
    RunFinished,
    StateChanged,
    TaskAdded,
)
from bolbot.models import TaskState
from bolbot.sim.scenario import SANDBOX, load_scenario, scenario_names

from .conftest import RunScenario

SCRIPTED = [name for name in scenario_names() if name != SANDBOX]


def test_the_three_promised_scenarios_ship() -> None:
    assert {"hyped_release", "quiet_restock", "everything_goes_wrong"} <= set(SCRIPTED)


@pytest.mark.parametrize("name", SCRIPTED)
def test_full_run(name: str, run_scenario: RunScenario) -> None:
    engine, events = run_scenario(name)
    assert isinstance(events[-1], RunFinished)
    assert [e.at for e in events] == sorted(e.at for e in events)
    assert events[-1].at <= engine.scenario.duration

    added = {e.task_id for e in events if isinstance(e, TaskAdded)}
    final = {e.task_id: e.new for e in events if isinstance(e, StateChanged)}
    assert set(final) == added
    assert all(state.is_final for state in final.values())

    succeeded = {task for task, state in final.items() if state is TaskState.SUCCESS}
    rewarded = [
        e.task_id for e in events if isinstance(e, OrderPlaced | AccountCreated)
    ]
    assert sorted(rewarded) == sorted(succeeded)


@pytest.mark.parametrize("name", SCRIPTED)
def test_no_unit_is_sold_twice(name: str, run_scenario: RunScenario) -> None:
    engine, events = run_scenario(name)
    sold: Counter[str] = Counter()
    for event in events:
        if isinstance(event, OrderPlaced):
            sold[event.product_code] += event.quantity
    for shelf in engine.catalog.shelves:
        assert shelf.stock >= 0
        assert shelf.stock + shelf.sold_to_rivals + sold[shelf.code] == shelf.delivered


@pytest.mark.parametrize("name", SCRIPTED)
def test_same_seed_gives_the_same_log(name: str, run_scenario: RunScenario) -> None:
    first, second = (
        json.dumps([event.to_dict() for event in run_scenario(name)[1]])
        for _ in range(2)
    )
    assert first == second


def test_another_seed_gives_another_log(run_scenario: RunScenario) -> None:
    assert run_scenario("hyped_release", 1)[1] != run_scenario("hyped_release", 2)[1]


def test_hyped_release_shows_the_whole_story(run_scenario: RunScenario) -> None:
    _, events = run_scenario("hyped_release")
    moves = [e for e in events if isinstance(e, StateChanged)]
    seen = {move.new for move in moves}
    assert seen == set(TaskState) - {TaskState.IDLE}
    assert any(
        move.old is TaskState.CHECKOUT and move.new is TaskState.MONITOR
        for move in moves
    )


def test_quiet_restock_respects_the_maximum_price(run_scenario: RunScenario) -> None:
    _, events = run_scenario("quiet_restock")
    orders = [e for e in events if isinstance(e, OrderPlaced)]
    bargains = [o for o in orders if o.quantity == 2]
    assert len(orders) == 5
    assert all(order.total_cents <= 2 * 2999 for order in bargains)
    assert min(order.at for order in bargains) > 24


def test_secrets_never_reach_an_event(run_scenario: RunScenario) -> None:
    for name in SCRIPTED:
        text = json.dumps([event.to_dict() for event in run_scenario(name)[1]])
        for secret in (
            "example-password",
            "RandomPassword",
            "fake-",
            "demo:example",
        ):
            assert secret not in text


def test_requests_are_labelled_and_notifications_never_sent(
    run_scenario: RunScenario,
) -> None:
    _, events = run_scenario("hyped_release")
    requests = [e for e in events if isinstance(e, RequestSimulated)]
    assert all(request.text.startswith("simulated ") for request in requests)
    assert not any("discord" in request.url for request in requests)
    previews = [e for e in events if isinstance(e, NotificationPrepared)]
    assert previews
    assert all("SIMULATION" in preview.payload["username"] for preview in previews)


def test_unknown_scenario_lists_the_choices(config: Config) -> None:
    with pytest.raises(ConfigError, match="hyped_release"):
        load_scenario("nope", config.profiles)
