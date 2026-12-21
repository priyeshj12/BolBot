"""Plain log lines for terminals without a dashboard, for CI and for speed."""

import sys

from bolbot.events import Event, TaskEvent
from bolbot.models import format_clock


class HeadlessPrinter:
    """Prints one line per event. Every line says that it is a simulation."""

    def __init__(self, *, live: bool) -> None:
        self._live = live

    def __call__(self, event: Event) -> None:
        source = event.task_id if isinstance(event, TaskEvent) else "--"
        sys.stdout.write(
            f"SIMULATION [{format_clock(event.at)}] {source:<4} {event.text}\n"
        )
        if self._live:
            sys.stdout.flush()


def print_summary(lines: list[str]) -> None:
    ruler = "-" * max(map(len, lines))
    print("\n".join(("", ruler, *lines, ruler)))
