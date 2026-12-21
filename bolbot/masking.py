"""Keeps passwords, tokens and proxy credentials out of logs, exports and recordings."""

from typing import Final

MASK: Final = "****"


class Secret:
    """A string that never shows its value.

    There is no way to read it back, because nothing in a simulation needs the real thing.
    """

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def __str__(self) -> str:
        return MASK

    __repr__ = __str__

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Secret) and other._value == self._value

    def __hash__(self) -> int:
        return hash(self._value)
