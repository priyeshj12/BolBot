import csv
import json
from pathlib import Path
from random import Random

from bolbot.events import OrderPlaced
from bolbot.models import Product
from bolbot.recording import Recorder
from bolbot.services.analytics import (
    Analytics,
    distribution,
    percentile,
    summary_lines,
)
from bolbot.services.exporter import Exporter
from bolbot.services.monitor import first_party
from bolbot.stages.register import fake_phone, random_local_part
from bolbot.store import Offer

from .conftest import RunScenario


def test_analytics_match_the_events(run_scenario: RunScenario) -> None:
    _, events = run_scenario("hyped_release")
    analytics = Analytics()
    for event in events:
        analytics(event)
    orders = [event for event in events if isinstance(event, OrderPlaced)]
    assert analytics.orders == len(orders)
    assert analytics.total_spend == sum(order.total_cents for order in orders)
    assert 0 < analytics.success_rate < 1
    counted = sum(count for _, _, count in distribution(analytics.checkout_seconds))
    assert counted == len(orders)
    assert "SIMULATION" in summary_lines(analytics, "x", 1)[0]


def test_analytics_without_any_events() -> None:
    analytics = Analytics()
    assert analytics.success_rate == 0
    assert distribution([]) == []
    assert summary_lines(analytics, "x", 1)


def test_percentiles() -> None:
    values = [4.0, 1.0, 3.0, 2.0]
    assert percentile(values, 0.5) == 2
    assert percentile(values, 0.9) == 4
    assert percentile([7.0], 0.5) == 7
    assert distribution([2.0, 2.0])[0][2] == 2


def test_export_masks_passwords(run_scenario: RunScenario, tmp_path: Path) -> None:
    _, events = run_scenario("hyped_release")
    exporter = Exporter()
    for event in events:
        exporter(event)
    orders, accounts = exporter.write(tmp_path / "new" / "folder")
    with accounts.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert rows
    assert {row["Password"] for row in rows} == {"****"}
    assert all(row["Email"].endswith("@example.com") for row in rows)
    assert "SIM-000001" in orders.read_text(encoding="utf-8")


def test_recording_is_valid_json(run_scenario: RunScenario, tmp_path: Path) -> None:
    _, events = run_scenario("quiet_restock")
    recorder = Recorder()
    for event in events:
        recorder(event)
    path = tmp_path / "run.json"
    recorder.write(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["simulation"] is True
    assert len(data["events"]) == len(events)
    assert all(event["text"] for event in data["events"])


def test_first_party_needs_the_exact_seller_name() -> None:
    product = Product("1234567890", "Example", 100)
    lookalike = Offer("a", "Bolder Deals", product, 5)
    own = Offer("b", " Bol.com ", product, 5)
    assert first_party([lookalike]) is None
    assert first_party([lookalike, own]) is own


def test_random_accounts_vary_in_length_and_use_fake_numbers() -> None:
    rng = Random(1)
    lengths = {len(random_local_part(rng)) for _ in range(500)}
    assert lengths == set(range(6, 18))
    assert all(fake_phone(rng).startswith("31600000") for _ in range(20))
