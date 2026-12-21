"""Tab 2: the product monitor and the release calendar."""

from rich.text import Text
from textual.app import ComposeResult
from textual.widgets import Static

from bolbot.models import TaskState, format_clock, format_price
from bolbot.ui.model import DashboardModel
from bolbot.ui.widgets import LiveTable, Pane, short_time


class MonitorPane(Pane):
    label = "Monitor"

    def compose(self) -> ComposeResult:
        yield Static("Watched products", classes="heading")
        yield LiveTable(
            "Product", "Code", "Stock", "Price", "Changed", "Waiting", id="products"
        )
        yield Static("Release calendar", classes="heading")
        yield LiveTable("Release", "Time", "Countdown", id="releases")

    def refresh_from(self, model: DashboardModel, now: float) -> None:
        waiting = [
            row.product
            for row in model.tasks.values()
            if row.state is TaskState.MONITOR
        ]
        self.query_one("#products", LiveTable).show(
            {
                product.code: (
                    product.name,
                    product.code,
                    Text(str(product.stock), style="bold green")
                    if product.stock
                    else Text("sold out", style="dim"),
                    format_price(product.price_cents),
                    format_clock(product.at),
                    f"{waiting.count(product.name)} task(s)",
                )
                for product in model.products.values()
            }
        )
        self.query_one("#releases", LiveTable).show(
            {
                f"{release.name}@{release.starts_at}": (
                    release.name,
                    format_clock(release.starts_at),
                    Text(
                        short_time(release.starts_at - now + 0.999), style="bold yellow"
                    ),
                )
                for release in model.upcoming_releases(now)
            }
        )
