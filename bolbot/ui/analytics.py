"""Tab 6: success rate, checkout times, failures by stage and spend per product."""

from collections.abc import Iterable

from rich.console import Group, RenderableType
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Static

from bolbot.models import TaskState, format_price
from bolbot.services.analytics import Analytics, distribution, percentile
from bolbot.ui.model import DashboardModel
from bolbot.ui.widgets import Pane, bar

BAR_WIDTH = 36


class AnalyticsPane(Pane):
    label = "Analytics"

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static(id="analytics")

    def refresh_from(self, model: DashboardModel, now: float) -> None:
        self.query_one("#analytics", Static).update(render(model.analytics))


def render(analytics: Analytics) -> RenderableType:
    results = analytics.results
    parts: list[RenderableType] = [
        Text.assemble(
            (f"{analytics.success_rate:.0%}", "bold green"),
            f" of {analytics.finished} finished runs succeeded: ",
            f"{analytics.orders} orders, {analytics.accounts} accounts, "
            f"{results[TaskState.FAILED]} failed, {results[TaskState.STOPPED]} stopped, "
            f"{analytics.captchas} captchas, {analytics.retries} retries",
        )
    ]
    times = analytics.checkout_seconds
    title = "Checkout time"
    if times:
        title += (
            f" (median {percentile(times, 0.5):.2f} s, "
            f"90% within {percentile(times, 0.9):.2f} s)"
        )
    parts += _chart(
        title,
        "cyan",
        (
            (f"{low:.1f} to {high:.1f} s", count, str(count))
            for low, high, count in distribution(times)
        ),
    )
    parts += _chart(
        "Failures by stage",
        "red",
        (
            (stage, count, str(count))
            for stage, count in analytics.failures_by_stage.most_common()
        ),
    )
    parts += _chart(
        "Fake spend per product",
        "green",
        (
            (product, cents, format_price(cents))
            for product, cents in analytics.spend_by_product.most_common()
        ),
    )
    return Group(*parts)


def _chart(
    title: str, colour: str, rows: Iterable[tuple[str, int, str]]
) -> list[RenderableType]:
    """Draw a titled bar chart from (label, value, value as text) rows."""
    data = list(rows)
    heading = Text(f"\n{title}", style="bold")
    if not data:
        return [heading, Text("nothing yet", style="dim")]
    table = Table.grid(padding=(0, 2))
    highest = max(value for _, value, _ in data)
    for label, value, shown in data:
        table.add_row(label, bar(value / highest, BAR_WIDTH, colour), shown)
    return [heading, table]
