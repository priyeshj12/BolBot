import signal
import subprocess
import sys
import unicodedata

import pytest

from bolbot.config import ROOT, load_config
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
