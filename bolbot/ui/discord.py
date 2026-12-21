"""Tab 7: a preview of the Discord messages. Nothing is ever sent."""

from typing import Any

from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.widgets import RichLog, Static

from bolbot.ui.model import DashboardModel
from bolbot.ui.widgets import Pane


class DiscordPane(Pane):
    label = "Discord"

    def __init__(self) -> None:
        super().__init__()
        self._shown = 0

    def compose(self) -> ComposeResult:
        yield Static(
            "Preview only. The original posted these to a webhook, this version cannot.",
            classes="heading",
        )
        yield RichLog(id="discord")

    def refresh_from(self, model: DashboardModel, now: float) -> None:
        log = self.query_one("#discord", RichLog)
        for notification in model.notifications[self._shown :]:
            log.write(render_message(notification.payload))
        self._shown = len(model.notifications)


def render_message(payload: dict[str, Any]) -> Panel:
    embed = payload["embeds"][0]
    table = Table.grid(padding=(0, 2))
    for field in embed["fields"]:
        table.add_row(Text(field["name"], style="bold"), Text(field["value"]))
    footer = Text(embed["footer"]["text"], style="dim")
    return Panel(
        Group(Text(embed["title"], style="bold"), table, footer),
        title=Text(payload["username"]),
        title_align="left",
        border_style=f"#{embed['color']:06x}",
        width=76,
    )
