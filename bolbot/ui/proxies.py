"""Tab 4: the proxy tester."""

from collections import Counter
from collections.abc import Mapping
from typing import Final

from rich.text import Text
from textual.app import ComposeResult
from textual.widgets import Static

from bolbot.events import ProxyStatus
from bolbot.ui.model import DashboardModel
from bolbot.ui.widgets import LiveTable, Pane, bar

COLOURS: Final[Mapping[ProxyStatus, str]] = {
    ProxyStatus.HEALTHY: "green",
    ProxyStatus.SLOW: "yellow",
    ProxyStatus.BENCHED: "red",
}
SLOWEST_MS: Final = 400


class ProxyPane(Pane):
    label = "Proxies"

    def compose(self) -> ComposeResult:
        yield Static(
            "Simulated latency and health. Press p to test every proxy again.",
            classes="heading",
        )
        yield LiveTable("Proxy", "Status", "Latency", "Failures", "Tasks", id="proxies")

    def refresh_from(self, model: DashboardModel, now: float) -> None:
        users = Counter(row.proxy for row in model.tasks.values() if row.is_active)
        self.query_one("#proxies", LiveTable).show(
            {
                key: (
                    proxy.proxy,
                    Text(proxy.status, style=f"bold {COLOURS[proxy.status]}"),
                    bar(
                        proxy.latency_ms / SLOWEST_MS, 24, COLOURS[proxy.status]
                    ).append(f" {proxy.latency_ms} ms"),
                    str(proxy.failures),
                    str(users[proxy.proxy]),
                )
                for key, proxy in sorted(model.proxies.items())
            }
        )
