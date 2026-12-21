"""Tab 1: task groups, the task table, running totals and the log."""

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import RichLog, Static

from bolbot.events import Event, Level, TaskEvent
from bolbot.models import TaskState, format_clock, format_price
from bolbot.ui.model import DashboardModel, TaskRow
from bolbot.ui.widgets import LEVEL_STYLES, STATE_STYLES, LiveTable, Pane, short_time


class DashboardPane(Pane):
    label = "Dashboard"

    def __init__(self) -> None:
        super().__init__()
        self.verbose = False

    def compose(self) -> ComposeResult:
        yield Static(id="totals")
        with Horizontal(id="tables"):
            with Vertical(id="group-side"):
                yield LiveTable("Group", "Busy", "Done", id="groups", selectable=True)
            yield LiveTable(
                "Task",
                "Status",
                "Stage",
                "Time",
                "Product",
                "Profile",
                "Proxy",
                id="tasks",
            )
        yield RichLog(id="log", max_lines=2000, wrap=False, highlight=False)

    @property
    def selected_group(self) -> str | None:
        return self.query_one("#groups", LiveTable).selected_key

    def log_event(self, event: Event) -> None:
        if event.severity is Level.DEBUG and not self.verbose:
            return
        source = event.task_id if isinstance(event, TaskEvent) else "--"
        line = Text(f"{format_clock(event.at)}  {source:<4} ", style="dim")
        line.append(event.text, style=LEVEL_STYLES[event.severity] or "not dim")
        self.query_one("#log", RichLog).write(line)

    def refresh_from(self, model: DashboardModel, now: float) -> None:
        self.query_one("#totals", Static).update(_totals(model, now))
        self.query_one("#groups", LiveTable).show(
            {name: _group_cells(name, rows) for name, rows in model.groups.items()}
        )
        self.query_one("#tasks", LiveTable).show(
            {row.id: _task_cells(row, now) for row in model.tasks.values()}
        )


def _group_cells(name: str, rows: list[TaskRow]) -> tuple[str, str, str]:
    busy = sum(row.is_active for row in rows)
    done = sum(row.state is TaskState.SUCCESS for row in rows)
    return name, f"{busy}/{len(rows)}", str(done)


def _task_cells(row: TaskRow, now: float) -> tuple[str | Text, ...]:
    return (
        row.id,
        Text(row.state, style=STATE_STYLES[row.state]),
        "" if row.stage is TaskState.IDLE else row.stage.value,
        short_time(row.elapsed(now)),
        row.product or "new account",
        row.profile,
        row.proxy,
    )


def _totals(model: DashboardModel, now: float) -> Text:
    results = model.analytics.results
    active = sum(row.is_active for row in model.tasks.values())
    text = Text(no_wrap=True, overflow="ellipsis")
    for caption, value, style in (
        ("tasks", len(model.tasks), "bold"),
        ("busy", active, "bold cyan"),
        ("success", results[TaskState.SUCCESS], "bold green"),
        ("failed", results[TaskState.FAILED], "bold red"),
        ("stopped", results[TaskState.STOPPED], "bold"),
        ("fake spend", format_price(model.analytics.total_spend), "bold"),
    ):
        text.append(f"{value}", style=style).append(f" {caption}   ", style="dim")
    releases = model.upcoming_releases(now)
    if releases and model.finished_at is None:
        countdown = short_time(releases[0].starts_at - now + 0.999)
        text.append(f"next: {releases[0].name} in ", style="dim")
        text.append(countdown, style="bold yellow")
    return text
