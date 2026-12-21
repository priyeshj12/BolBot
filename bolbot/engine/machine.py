"""The one state machine that every task follows, whatever its mode."""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from bolbot.errors import InvalidTransition
from bolbot.models import TaskState as S

_ENDINGS: Final = frozenset({S.FAILED, S.STOPPED})

TRANSITIONS: Final[Mapping[S, frozenset[S]]] = MappingProxyType(
    {
        S.IDLE: frozenset({S.LOGIN, S.REGISTER, S.STOPPED}),
        S.LOGIN: _ENDINGS | {S.MONITOR, S.CAPTCHA, S.RETRY},
        S.REGISTER: _ENDINGS | {S.SUCCESS, S.CAPTCHA, S.RETRY},
        S.MONITOR: _ENDINGS | {S.CART},
        S.CART: _ENDINGS | {S.CHECKOUT, S.MONITOR, S.RETRY},
        S.CHECKOUT: _ENDINGS | {S.PAYMENT, S.MONITOR, S.RETRY},
        S.PAYMENT: _ENDINGS | {S.SUCCESS, S.RETRY, S.HANDOFF},
        S.CAPTCHA: _ENDINGS | {S.LOGIN, S.REGISTER},
        S.RETRY: _ENDINGS | {S.LOGIN, S.REGISTER, S.CART, S.CHECKOUT, S.PAYMENT},
        S.HANDOFF: _ENDINGS | {S.PAYMENT},
        S.SUCCESS: frozenset({S.IDLE}),
        S.FAILED: frozenset({S.IDLE}),
        S.STOPPED: frozenset({S.IDLE}),
    }
)

INTERRUPTIONS: Final = frozenset({S.CAPTCHA, S.RETRY, S.HANDOFF})
"""States that pause a stage and must return to exactly that stage."""

Listener = Callable[[S, S, str], None]


class TaskMachine:
    """Holds the state of one task and refuses moves that are not in the table."""

    def __init__(self, listener: Listener | None = None) -> None:
        self._state = S.IDLE
        self._stage = S.IDLE
        self._listener = listener

    @property
    def state(self) -> S:
        return self._state

    @property
    def stage(self) -> S:
        """The stage that is running, also while a retry or captcha interrupts it."""
        return self._stage

    def move(self, target: S, reason: str = "") -> None:
        if target not in TRANSITIONS[self._state]:
            raise InvalidTransition(f"{self._state} cannot move to {target}")
        returning = self._state in INTERRUPTIONS and not target.is_final
        if returning and target is not self._stage:
            raise InvalidTransition(
                f"{self._state} interrupted {self._stage}, so it cannot move to {target}"
            )
        previous, self._state = self._state, target
        if target not in INTERRUPTIONS and not target.is_final:
            self._stage = target
        if self._listener is not None:
            self._listener(previous, target, reason)

    def resume(self) -> None:
        """Go back from an interruption to the stage it interrupted."""
        self.move(self._stage)
