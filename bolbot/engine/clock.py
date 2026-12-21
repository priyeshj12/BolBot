"""Simulated time, optionally paced against the real clock."""

import time
from threading import Event as Wakeup


class Clock:
    """Virtual clock. Speed 1 is real time, 10 is ten times faster, None never waits."""

    def __init__(self, speed: float | None = 1.0) -> None:
        self._now = 0.0
        self._speed = speed
        self._anchor(0.0)

    def _anchor(self, now: float) -> None:
        self._now = now
        self._virtual_start = now
        self._real_start = time.perf_counter()

    @property
    def now(self) -> float:
        """Simulated seconds since the start, rounded to whole milliseconds."""
        return self._now

    @property
    def speed(self) -> float | None:
        return self._speed

    def estimate(self) -> float:
        """Current time for display. It also moves in between two events."""
        if self._speed is None:
            return self._now
        elapsed = (time.perf_counter() - self._real_start) * self._speed
        return max(self._now, self._virtual_start + elapsed)

    def set_speed(self, speed: float | None) -> None:
        self._anchor(round(self.estimate(), 3))
        self._speed = speed

    def advance(self, target: float, wakeup: Wakeup) -> bool:
        """Move to `target`, waiting if paced. Return False if `wakeup` was set earlier."""
        if self._speed is not None:
            wait = (target - self.estimate()) / self._speed
            if wait > 0 and wakeup.wait(wait):
                self._now = round(min(target, self.estimate()), 3)
                return False
        self._now = max(self._now, round(target, 3))
        return True

    def idle(self, wakeup: Wakeup) -> None:
        """Wait until something happens while nothing is scheduled."""
        wakeup.wait()
        self._now = round(self.estimate(), 3)
