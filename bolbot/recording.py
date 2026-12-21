"""Saves a run as JSON, for the replay page in `web/index.html`."""

import json
from pathlib import Path
from typing import Any, Final

from bolbot.events import Event

FORMAT: Final = 1


class Recorder:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def __call__(self, event: Event) -> None:
        self.events.append(event.to_dict())

    def write(self, path: Path) -> None:
        """Write one event per line, so two recordings are easy to compare."""
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = ",\n".join(json.dumps(event) for event in self.events)
        path.write_text(
            f'{{"format": {FORMAT}, "simulation": true, "events": [\n{lines}\n]}}\n',
            encoding="utf-8",
            newline="\n",
        )
