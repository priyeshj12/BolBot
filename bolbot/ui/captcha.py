"""Tab 3: the queue of simulated captcha challenges."""

from collections.abc import Mapping
from typing import Final

from rich.text import Text
from textual.app import ComposeResult
from textual.widgets import Static

from bolbot.events import CaptchaChanged, CaptchaStatus
from bolbot.services.captcha import TOKEN_LIFETIME
from bolbot.ui.model import DashboardModel
from bolbot.ui.widgets import LiveTable, Pane, bar

STYLES: Final[Mapping[CaptchaStatus, str]] = {
    CaptchaStatus.WAITING: "dim",
    CaptchaStatus.SOLVING: "yellow",
    CaptchaStatus.READY: "bold green",
    CaptchaStatus.USED: "green",
    CaptchaStatus.EXPIRED: "red",
    CaptchaStatus.FAILED: "red",
    CaptchaStatus.CANCELLED: "dim",
}


class CaptchaPane(Pane):
    label = "Captchas"

    def compose(self) -> ComposeResult:
        yield Static(
            "Simulated challenges. Tokens are fake and expire after 120 seconds.",
            classes="heading",
        )
        yield LiveTable("Ticket", "Task", "For", "Status", "Token left", id="captchas")

    def refresh_from(self, model: DashboardModel, now: float) -> None:
        self.query_one("#captchas", LiveTable).show(
            {
                key: (
                    ticket.ticket,
                    ticket.task_id,
                    ticket.site,
                    Text(ticket.status, style=STYLES[ticket.status]),
                    _time_left(ticket, now),
                )
                for key, ticket in model.captchas.items()
            }
        )


def _time_left(ticket: CaptchaChanged, now: float) -> Text:
    if ticket.status is not CaptchaStatus.READY or ticket.expires_at is None:
        return Text()
    left = max(0.0, ticket.expires_at - now)
    return bar(left / TOKEN_LIFETIME, 24, "green").append(f" {left:3.0f} s")
