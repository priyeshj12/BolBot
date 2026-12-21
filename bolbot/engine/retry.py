"""Retry policy with exponential backoff."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Decides how often a stage may run and how long to wait in between.

    With the default base of 2 the delays are 2, 4, 8 and so on, up to `max_delay`.
    """

    max_attempts: int
    base: float = 2.0
    max_delay: float = 30.0

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

    def allows_retry(self, attempt: int) -> bool:
        """Say whether another attempt may follow attempt number `attempt` (from 1)."""
        return attempt < self.max_attempts

    def delay_after(self, attempt: int) -> float:
        """Seconds to wait after failed attempt number `attempt` (from 1)."""
        if attempt < 1:
            raise ValueError("attempts are counted from 1")
        return min(self.base**attempt, self.max_delay)
