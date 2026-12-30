import csv
import signal
import subprocess
import sys
import threading
import unicodedata

import pytest

from bolbot.config import ROOT, load_config
from bolbot.export import save_checkouts
from bolbot.menu import Menu
from bolbot.menu import make_release as make_real_release
from bolbot.shop import BolShop
from bolbot.stats import Stats
from demo.__main__ import main as demo


@pytest.fixture
def play(monkeypatch, tmp_path, capsys):
    """Type these answers in the menu and return everything it printed."""

    def run(config, make_release, *answers):
        answers = iter(answers)
        monkeypatch.setattr("builtins.input", lambda question="": print(question) or next(answers))
        Menu(config, make_release, tmp_path / "orders.csv").loop()
        assert next(answers, None) is None
        return capsys.readouterr().out

    return run


@pytest.fixture
def fake(make_release):
    """Makes demo releases that use the stats of the menu."""

    def make(config, stats):
        release = make_release()
        release.stats = stats
        return release

    return make


@pytest.fixture
def menu(config, fake, tmp_path):
    return Menu(config, fake, tmp_path / "orders.csv")


@pytest.fixture
def order(make_release, config):
    release = make_release()
    release.run_safe(config.accounts)
    return release.stats.orders[0]._replace(payment_url="https://pay.example.com/1")


def saved_numbers(menu):
    with menu.output.open(encoding="utf-8", newline="") as file:
        return [row["Order Number"] for row in csv.DictReader(file)]


def test_every_option(play, config, fake, tmp_path):
    output = play(config, fake, "1", "", "2", "https://shop.example.com/p/x/1234567890/", "2", "3", "4", "5", "6")
    assert "Starting 12 safe tasks" in output
    assert "Starting 3 surprise tasks for 1234567890" in output
    assert "Left out of this version" in output
    assert "Success rate:" in output
    assert (tmp_path / "orders.csv").exists()


def test_wrong_answers(play, config, fake):
    output = play(config, fake, "9", "hello", "2", "no url", "1", "8", "2", "6")
    assert output.count("That is not a valid option!") == 3
    assert "No product code found" in output


def test_order_is_saved_before_the_last_task_is_done(menu, order, monkeypatch):
    saved = threading.Event()
    monkeypatch.setattr("bolbot.menu.save_checkouts", lambda *args: (save_checkouts(*args), saved.set()))

    def start(release):
        menu.stats.add_order(order)
        assert saved.wait(10)
        assert saved_numbers(menu) == [order.number]

    menu.run(start)
    assert saved_numbers(menu) == [order.number]


def test_tasks_do_not_wait_for_a_slow_disk(menu, order, monkeypatch):
    writing, tasks_done, in_time = threading.Event(), threading.Event(), []

    def save_slowly(orders, path):
        writing.set()
        in_time.append(tasks_done.wait(10))
        save_checkouts(orders, path)

    def start(release):
        menu.stats.add_order(order)
        assert writing.wait(10)
        release.run_safe(menu.config.accounts)
        tasks_done.set()

    monkeypatch.setattr("bolbot.menu.save_checkouts", save_slowly)
    menu.run(start)
    assert all(in_time)
    assert saved_numbers(menu) == [order.number for order in menu.stats.orders]
    assert len(menu.stats.orders) > 1


def test_every_order_is_saved_once(menu, capsys):
    amounts = []
    for _ in range(3):
        before = len(menu.stats.orders)
        menu.run(lambda release: release.run_safe(menu.config.accounts))
        amounts.append(len(menu.stats.orders) - before)
    assert saved_numbers(menu) == [order.number for order in menu.stats.orders]
    output = capsys.readouterr().out.splitlines()
    assert output == [f"Saved {amount} checkouts to {menu.output}" for amount in amounts]


def test_ctrl_c_saves_the_orders(menu, order, capsys):
    menu.run(lambda release: (menu.stats.add_order(order), signal.raise_signal(signal.SIGINT)))
    assert saved_numbers(menu) == [order.number]
    assert capsys.readouterr().out == f"Stopped all tasks\nSaved 1 checkouts to {menu.output}\n"


def test_orders_are_not_lost_when_the_file_does_not_open(menu, order, capsys):
    menu.output.mkdir()  # a folder does not open as a file
    menu.run(lambda release: menu.stats.add_order(order))
    output = capsys.readouterr().out
    assert "Could not save 1 checkouts" in output and order.payment_url in output
    assert "Saved" not in output
    menu.output.rmdir()
    menu.run(lambda release: menu.stats.add_order(order))
    assert saved_numbers(menu) == [order.number] * 2
    assert capsys.readouterr().out == f"Saved 2 checkouts to {menu.output}\n"


class CountedList(list):
    """Counts how often someone goes through it."""

    passes = 0

    def __iter__(self):
        self.passes += 1
        return super().__iter__()


def test_choose_group(monkeypatch, capsys, config):
    names = ["Tin", "Box", "Tin", "Pack", "Box", "Tin"]
    accounts = CountedList(config.accounts[0]._replace(group=name, email=f"{i}@x") for i, name in enumerate(names))
    menu = Menu(config._replace(accounts=accounts), None, None)

    def choose(*answers):
        answers = iter(answers)
        monkeypatch.setattr("builtins.input", lambda question: next(answers))
        return menu.choose_group()

    assert choose("") is accounts
    assert capsys.readouterr().out == "1. Tin (3 tasks)\n2. Box (2 tasks)\n3. Pack (1 tasks)\n"
    assert accounts.passes == 1  # and not once more for every group
    assert choose("1") == [accounts[0], accounts[2], accounts[5]]
    assert choose("0", "4", "01", "-1", "Box", "2") == [accounts[1], accounts[4]]


def test_example_accounts_are_never_sent_to_the_shop(play):
    output = play(load_config(), make_real_release, "1", "", "6")
    assert "tasks.csv still has the example accounts" in output


def test_the_menu_does_not_wait_for_the_slow_libraries():
    """They take longer to load than everything else together. In a new process, because the tests load them too."""
    code = "import sys, bolbot.menu, demo.__main__; bolbot.menu.main(); print(*sys.modules, sep='\\n')"
    command = [sys.executable, "-c", code]
    output = subprocess.run(command, cwd=ROOT, input="6\n", capture_output=True, text=True, check=True).stdout
    assert "Please select" in output
    assert not {"requests", "bs4", "lxml"} & set(output.splitlines())


def test_real_release_uses_the_real_shop(config):
    accounts = [account._replace(email="me@shop.test") for account in config.accounts]
    assert make_real_release(config._replace(accounts=accounts), Stats()).make_shop is BolShop


def test_ctrl_c_while_the_release_is_made(play, config, fake):
    """The first one has to load the slow libraries, so there is time to press it."""

    def make(config, stats):
        signal.raise_signal(signal.SIGINT)
        return fake(config, stats)

    output = play(config, make, "1", "", "1", "", "6")
    assert output.count("Stopped all tasks") == 2
    assert "Saved" not in output


def test_demo(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr("demo.__main__.OUTPUT", tmp_path / "orders.csv")
    demo(["--auto", "--speed", "max"])
    output = capsys.readouterr().out
    assert "SIMULATION, nothing goes online" in output
    assert "Checkouts:" in output


def test_wrong_scenario():
    with pytest.raises(SystemExit, match="Unknown scenario"):
        demo(["--scenario", "nope"])


def test_the_bot_does_not_need_the_demo():
    for path in [ROOT / "main.py", *(ROOT / "bolbot").glob("*.py")]:
        assert "demo" not in path.read_text(encoding="utf-8")


def test_no_emojis_or_long_dashes():
    for path in ROOT.rglob("*"):
        parts = path.relative_to(ROOT).parts
        if parts[0] in (".git", "venv", ".venv") or path.suffix not in (".py", ".md", ".json", ".csv", ".txt", ".yml"):
            continue
        for character in path.read_text(encoding="utf-8"):
            assert character not in "\u2013\u2014" and unicodedata.category(character) != "So", path
