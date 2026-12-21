"""Building blocks shared by the screens: colours, bars and a table that updates in place."""

from collections.abc import Mapping, Sequence
from typing import ClassVar, Final

from rich.text import Text
from textual.widget import Widget
from textual.widgets import DataTable

from bolbot.events import Level
from bolbot.models import TaskState
from bolbot.ui.model import DashboardModel

STATE_STYLES: Final[Mapping[TaskState, str]] = {
    TaskState.IDLE: "dim",
    TaskState.LOGIN: "cyan",
    TaskState.REGISTER: "cyan",
    TaskState.MONITOR: "blue",
    TaskState.CART: "bold cyan",
    TaskState.CHECKOUT: "bold cyan",
    TaskState.PAYMENT: "bold cyan",
    TaskState.CAPTCHA: "yellow",
    TaskState.RETRY: "yellow",
    TaskState.HANDOFF: "bold magenta",
    TaskState.SUCCESS: "bold green",
    TaskState.FAILED: "bold red",
    TaskState.STOPPED: "dim",
}
LEVEL_STYLES: Final[Mapping[Level, str]] = {
    Level.DEBUG: "dim",
    Level.INFO: "",
    Level.GOOD: "green",
    Level.WARNING: "yellow",
    Level.BAD: "red",
}


def bar(share: float, width: int, colour: str) -> Text:
    """Draw a horizontal bar from coloured spaces, so it works in every font."""
    filled = round(max(0.0, min(1.0, share)) * width)
    return Text().append(" " * filled, f"on {colour}").append(" " * (width - filled))


def short_time(seconds: float) -> str:
    """Format seconds as M:SS."""
    whole = max(0, int(seconds))
    return f"{whole // 60}:{whole % 60:02d}"


Cell = str | Text


class LiveTable(DataTable[Cell]):
    """A table that only touches the cells that changed since the last update."""

    def __init__(self, *columns: str, id: str, selectable: bool = False) -> None:
        super().__init__(
            id=id, cursor_type="row" if selectable else "none", zebra_stripes=True
        )
        self._headers = columns
        self._shown: dict[str, tuple[Cell, ...]] = {}

    def on_mount(self) -> None:
        for header in self._headers:
            self.add_column(header, key=header)

    def show(self, rows: Mapping[str, Sequence[Cell]]) -> None:
        if [key for key in self._shown if key not in rows]:
            self.clear()
            self._shown.clear()
        for key, cells in rows.items():
            old = self._shown.get(key)
            if old is None:
                self.add_row(*cells, key=key)
            else:
                for header, before, after in zip(
                    self._headers, old, cells, strict=True
                ):
                    if before != after:
                        self.update_cell(key, header, after, update_width=True)
            self._shown[key] = tuple(cells)

    @property
    def selected_key(self) -> str | None:
        """Key of the row under the cursor."""
        if not self.row_count:
            return None
        return self.coordinate_to_cell_key(self.cursor_coordinate).row_key.value


class Pane(Widget):
    """One tab of the dashboard. The app refreshes the visible one several times a second."""

    label: ClassVar[str]

    def refresh_from(self, model: DashboardModel, now: float) -> None:
        raise NotImplementedError
