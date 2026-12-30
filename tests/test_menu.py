import unicodedata

import pytest

from bolbot.config import ROOT, load_config
from bolbot.menu import Menu
from bolbot.menu import make_release as make_real_release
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
