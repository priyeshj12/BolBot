"""Full runs of the real tasks in the fake shop."""
import csv
from types import SimpleNamespace

import pytest

from bolbot.discord import make_webhook
from bolbot.export import save_checkouts
from bolbot.tasks import State
from demo.release import scenario_names


def test_scenarios():
    assert scenario_names() == ["everything_goes_wrong", "hyped_release", "quiet_restock"]


@pytest.mark.parametrize("name", scenario_names())
def test_full_run(make_release, config, name):
    release = make_release(name)
    release.run_safe(config.accounts)
    states = [task.state for task in release.tasks]
    assert set(states) <= {State.SUCCESS, State.FAILED}
    assert states.count(State.SUCCESS) == len(release.stats.orders)
    assert states.count(State.FAILED) == sum(release.stats.failed.values())
    assert all(line.startswith("[SIM] [") for line in release.lines)


@pytest.mark.parametrize("name", scenario_names())
def test_same_seed_same_log(make_release, config, name):
    first, second, other = make_release(name, 7), make_release(name, 7), make_release(name, 8)
    for release in (first, second, other):
        release.run_safe(config.accounts)
    assert first.lines == second.lines
    assert first.lines != other.lines


def test_never_buys_more_than_the_stock(make_release, config):
    release = make_release()
    release.run_safe([config.accounts[0]] * 300)
    assert 0 < len(release.stats.orders) <= 8


def test_max_price(make_release, config):
    release = make_release("quiet_restock")
    release.run_safe(config.accounts)
    prices = {order.price for order in release.stats.orders if order.quantity == 1}
    assert prices == {4499}
    assert any("Too expensive: EUR 64.99" in line for line in release.lines)


def test_afterpay_skips_ideal(make_release, config):
    release = make_release("quiet_restock")
    release.run_safe([account._replace(afterpay=True) for account in config.accounts])
    assert release.stats.orders
    assert all(order.payment_url is None for order in release.stats.orders)
    assert not any("iDEAL" in line for line in release.lines)


def test_surprise_mode_uses_the_pasted_url(make_release, config):
    release = make_release()
    release.run_surprise(config.accounts, "https://shop.example.com/p/new/1234567890/", "1234567890")
    assert release.stats.orders
    assert {order.product_code for order in release.stats.orders} == {"1234567890"}
    assert {order.mode for order in release.stats.orders} == {"Surprise"}


def test_stop(make_release, config):
    release = make_release()
    release.clock.start_thread(lambda: (release.clock.sleep(15), release.clock.stop()))
    release.run_safe(config.accounts)
    assert release.stats.stopped > 0
    assert {task.state for task in release.tasks} <= {State.FAILED, State.STOPPED}


def test_no_passwords_anywhere(make_release, config, tmp_path):
    release = make_release()
    release.run_safe(config.accounts)
    save_checkouts(release.stats.orders, tmp_path / "orders.csv")
    text = "\n".join(release.lines) + (tmp_path / "orders.csv").read_text(encoding="utf-8")
    assert "Password123" not in text
    assert "demo:example" not in text


def test_csv_gets_longer(make_release, config, tmp_path):
    release = make_release()
    release.run_safe(config.accounts)
    path = tmp_path / "new" / "orders.csv"
    save_checkouts(release.stats.orders, path)
    save_checkouts(release.stats.orders, path)
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 2 * len(release.stats.orders) > 0


class FullDisk:
    """A csv writer that runs out of space halfway through the first row."""

    def __init__(self, file):
        self.file = file

    def writerow(self, row):
        self.file.write("half a r")
        self.file.flush()
        raise OSError("No space left on device")


def test_full_disk_leaves_no_half_order(make_release, config, monkeypatch, tmp_path):
    release = make_release()
    release.run_safe(config.accounts)
    first, *others = release.stats.orders
    for orders in ([first], others):
        with monkeypatch.context() as patch, pytest.raises(OSError, match="No space"):
            patch.setattr("csv.writer", FullDisk)
            save_checkouts(orders, tmp_path / "orders.csv")
        save_checkouts(orders, tmp_path / "orders.csv")
    save_checkouts(release.stats.orders, tmp_path / "expected.csv")
    assert (tmp_path / "orders.csv").read_bytes() == (tmp_path / "expected.csv").read_bytes()


@pytest.fixture
def discord(monkeypatch):
    """Catches the webhooks. Change discord.status to let them fail."""
    discord = SimpleNamespace(sent=[], status=204)

    def post(url, json, timeout):
        discord.sent.append((url, json))
        return SimpleNamespace(status_code=discord.status, ok=discord.status < 400)

    monkeypatch.setattr("requests.post", post)
    return discord


def test_webhook(make_release, config, discord):
    release = make_release()
    release.settings["webHook"] = "https://discord.example.com/hook"
    release.run_safe(config.accounts)
    orders = release.stats.orders
    assert discord.sent == [("https://discord.example.com/hook", make_webhook(order)) for order in orders]
    assert any("Sent webhook" in line for line in release.lines)


def test_failed_webhook_does_not_lose_the_order(make_release, config, discord):
    discord.status = 429
    release = make_release()
    release.settings["webHook"] = "https://discord.example.com/hook"
    release.run_safe(config.accounts)
    assert release.stats.orders
    assert any("rate limited" in line for line in release.lines)
