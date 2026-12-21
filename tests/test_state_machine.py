import pytest

from bolbot.engine.machine import INTERRUPTIONS, TRANSITIONS, TaskMachine
from bolbot.errors import InvalidTransition
from bolbot.models import TaskState as S

HAPPY_PATH = [S.LOGIN, S.MONITOR, S.CART, S.CHECKOUT, S.PAYMENT, S.SUCCESS]


def machine_at(*path: S) -> TaskMachine:
    machine = TaskMachine()
    for state in path:
        machine.move(state)
    return machine


def test_happy_path_reports_every_move() -> None:
    moves: list[tuple[S, S]] = []
    machine = TaskMachine(lambda old, new, _reason: moves.append((old, new)))
    for state in HAPPY_PATH:
        machine.move(state)
    assert moves == list(zip([S.IDLE, *HAPPY_PATH], HAPPY_PATH, strict=False))


def test_every_state_is_in_the_table_and_reachable() -> None:
    assert set(TRANSITIONS) == set(S)
    assert set().union(*TRANSITIONS.values()) == set(S)


@pytest.mark.parametrize("state", [s for s in S if not s.is_final])
def test_every_active_state_can_be_stopped(state: S) -> None:
    assert S.STOPPED in TRANSITIONS[state]


@pytest.mark.parametrize("state", [s for s in S if s.is_final])
def test_final_states_only_lead_back_to_idle(state: S) -> None:
    assert TRANSITIONS[state] == {S.IDLE}


@pytest.mark.parametrize("target", [S.CART, S.PAYMENT, S.SUCCESS, S.RETRY])
def test_skipping_ahead_is_refused_and_changes_nothing(target: S) -> None:
    machine = TaskMachine()
    with pytest.raises(InvalidTransition):
        machine.move(target)
    assert machine.state is S.IDLE


def test_an_interruption_returns_to_the_stage_it_interrupted() -> None:
    machine = machine_at(S.LOGIN, S.CAPTCHA)
    assert (machine.state, machine.stage) == (S.CAPTCHA, S.LOGIN)
    machine.resume()
    assert machine.state is S.LOGIN


def test_an_interruption_cannot_jump_to_another_stage() -> None:
    machine = machine_at(S.LOGIN, S.MONITOR, S.CART, S.RETRY)
    assert S.PAYMENT in TRANSITIONS[S.RETRY]
    with pytest.raises(InvalidTransition):
        machine.move(S.PAYMENT)


def test_sold_out_goes_back_to_the_monitor() -> None:
    machine = machine_at(S.LOGIN, S.MONITOR, S.CART, S.CHECKOUT, S.MONITOR)
    assert machine.stage is S.MONITOR


def test_failure_remembers_the_stage() -> None:
    assert machine_at(S.LOGIN, S.RETRY, S.FAILED).stage is S.LOGIN


def test_only_known_states_interrupt() -> None:
    assert {S.CAPTCHA, S.RETRY, S.HANDOFF} == INTERRUPTIONS
