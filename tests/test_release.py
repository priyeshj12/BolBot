import csv

import pytest

from bolbot.config import scenario_names
from bolbot.discord import make_webhook, preview
from bolbot.export import save_accounts, save_checkouts
from bolbot.tasks import State


def test_scenarios():
    assert scenario_names() == ["everything_goes_wrong", "hyped_release", "quiet_restock"]


@pytest.mark.parametrize("name", scenario_names())
def test_full_run(make_release, config, name):
    release = make_release(name)
    release.run_safe(config.tasks)
    states = [task.state for task in release.tasks]
    assert set(states) <= {State.SUCCESS, State.FAILED}
    assert states.count(State.SUCCESS) == len(release.stats.orders)
    assert states.count(State.FAILED) == sum(release.stats.failed.values())
    assert all("] [SIM] [" in line for line in release.lines)


@pytest.mark.parametrize("name", scenario_names())
def test_same_seed_same_log(make_release, config, name):
    first, second = make_release(name, 7), make_release(name, 7)
    first.run_safe(config.tasks)
    second.run_safe(config.tasks)
    assert first.lines == second.lines


def test_other_seed_other_log(make_release, config):
    first, second = make_release(seed=1), make_release(seed=2)
    first.run_safe(config.tasks)
    second.run_safe(config.tasks)
    assert first.lines != second.lines


def test_never_sells_more_than_the_stock(make_release, config):
    release = make_release()
    release.run_safe([config.tasks[1]] * 300)
    product = release.shop.products[config.tasks[1].product_code]
    assert 0 < len(release.stats.orders) <= 7
    assert product.stock >= 0


def test_max_price(make_release, config):
    release = make_release("quiet_restock")
    release.run_safe(config.tasks)
    for order in release.stats.orders:
        if order.product_code == config.tasks[1].product_code:
            assert order.total == 4499


def test_surprise_mode_uses_the_pasted_url(make_release, config):
    release = make_release()
    release.run_surprise(config.tasks, "https://shop.example.com/p/new/1234567890/", "1234567890")
    assert release.stats.orders
    assert {order.product_code for order in release.stats.orders} == {"1234567890"}
    assert {order.mode for order in release.stats.orders} == {"Surprise"}


def test_stop(make_release, config):
    release = make_release()
    release.clock.start_thread(lambda: (release.clock.sleep(15), release.clock.stop()))
    release.run_safe(config.tasks)
    assert release.stats.stopped > 0
    assert {task.state for task in release.tasks} <= {State.FAILED, State.STOPPED}


def test_requests_only_with_debug(make_release, config):
    quiet, loud = make_release(), make_release(debug=True)
    quiet.run_safe(config.tasks)
    loud.run_safe(config.tasks)
    assert not any("https://" in line for line in quiet.lines)
    requests = [line for line in loud.lines if "https://" in line]
    assert requests
    assert all("Simulated " in line for line in requests)


def test_no_passwords_anywhere(make_release, config, tmp_path):
    release = make_release(debug=True)
    release.run_safe(config.tasks)
    generator = make_release()
    generator.run_generator()
    save_checkouts(release.stats.orders, tmp_path)
    save_accounts(generator.stats.accounts, tmp_path)
    text = "\n".join(release.lines + generator.lines)
    text += "".join(path.read_text(encoding="utf-8") for path in tmp_path.iterdir())
    for secret in ("Password123", "RandomPassword", "demo:example", "fake-token"):
        assert secret not in text


def test_accounts_are_added_to_the_csv(make_release, tmp_path):
    release = make_release()
    release.run_generator()
    save_accounts(release.stats.accounts, tmp_path)
    save_accounts(release.stats.accounts, tmp_path)
    with (tmp_path / "generated_accounts.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 2 * len(release.stats.accounts) > 0
    assert all(row["Email"].endswith("@example.com") for row in rows)


def test_webhook(make_release, config):
    release = make_release()
    release.run_safe(config.tasks)
    order = release.stats.orders[0]
    lines = preview(make_webhook(order))
    assert "SIMULATION" in lines[0]
    assert any(order.number in line for line in lines)
