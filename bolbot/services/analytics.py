"""Turns the event stream into numbers: success rate, checkout times, failures, spend."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final

from bolbot.events import AccountCreated, Event, OrderPlaced, StateChanged
from bolbot.models import TaskState, format_price

BUCKETS: Final = 6


@dataclass(slots=True)
class Analytics:
    """Feed it every event, in order. Finished runs are counted, not tasks."""

    results: Counter[TaskState] = field(default_factory=Counter)
    failures_by_stage: Counter[TaskState] = field(default_factory=Counter)
    failure_reasons: Counter[str] = field(default_factory=Counter)
    spend_by_product: Counter[str] = field(default_factory=Counter)
    units_by_product: Counter[str] = field(default_factory=Counter)
    checkout_seconds: list[float] = field(default_factory=list)
    accounts: int = 0
    captchas: int = 0
    retries: int = 0

    def __call__(self, event: Event) -> None:
        match event:
            case StateChanged(new=TaskState.CAPTCHA):
                self.captchas += 1
            case StateChanged(new=TaskState.RETRY):
                self.retries += 1
            case StateChanged() if event.new.is_final:
                self.results[event.new] += 1
                if event.new is TaskState.FAILED:
                    self.failures_by_stage[event.stage] += 1
                    self.failure_reasons[event.reason] += 1
            case OrderPlaced():
                self.spend_by_product[event.product] += event.total_cents
                self.units_by_product[event.product] += event.quantity
                self.checkout_seconds.append(event.checkout_seconds)
            case AccountCreated():
                self.accounts += 1

    @property
    def orders(self) -> int:
        return len(self.checkout_seconds)

    @property
    def finished(self) -> int:
        return self.results.total()

    @property
    def success_rate(self) -> float:
        """Share of finished runs that succeeded. Stopped runs count as not successful."""
        if not self.finished:
            return 0.0
        return self.results[TaskState.SUCCESS] / self.finished

    @property
    def total_spend(self) -> int:
        return self.spend_by_product.total()


def percentile(values: Sequence[float], share: float) -> float:
    """Return the smallest value that at least `share` of the values do not exceed."""
    ordered = sorted(values)
    rank = max(1, -int(-share * len(ordered) // 1))
    return ordered[rank - 1]


def distribution(values: Sequence[float]) -> list[tuple[float, float, int]]:
    """Divide values into equal ranges, as (from, to, how many)."""
    if not values:
        return []
    low, high = min(values), max(values)
    width = (high - low) / BUCKETS or 1.0
    counts = Counter(min(int((value - low) / width), BUCKETS - 1) for value in values)
    return [
        (low + width * index, low + width * (index + 1), counts[index])
        for index in range(BUCKETS)
    ]


def summary_lines(analytics: Analytics, scenario: str, seed: int) -> list[str]:
    """Describe a run in a few lines that are easy to share."""
    results = analytics.results
    lines = [
        f"BolBot SIMULATION: {scenario}, seed {seed}",
        f"Finished: {analytics.finished} runs, {analytics.success_rate:.0%} successful",
        f"Orders: {analytics.orders}, accounts: {analytics.accounts}, "
        f"failed: {results[TaskState.FAILED]}, stopped: {results[TaskState.STOPPED]}",
        f"Captchas: {analytics.captchas}, retries: {analytics.retries}",
    ]
    times = analytics.checkout_seconds
    if times:
        lines.append(
            f"Checkout time: fastest {min(times):.2f} s, "
            f"median {percentile(times, 0.5):.2f} s, slowest {max(times):.2f} s"
        )
    lines += [
        f"Failed in {stage}: {count}"
        for stage, count in analytics.failures_by_stage.most_common()
    ]
    lines += [
        f"Fake spend on {product}: {format_price(cents)} "
        f"for {analytics.units_by_product[product]} unit(s)"
        for product, cents in analytics.spend_by_product.most_common()
    ]
    return lines
