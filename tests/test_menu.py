import ast
import socket
import unicodedata

import pytest

from bolbot.config import ROOT, load_scenario
from bolbot.menu import Menu, main


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Tried to go online")

    for name in ("connect", "connect_ex", "sendto", "bind"):
        monkeypatch.setattr(socket.socket, name, refuse)
    for name in ("create_connection", "getaddrinfo", "gethostbyname"):
        monkeypatch.setattr(socket, name, refuse)


@pytest.fixture
def play(config, monkeypatch, tmp_path, capsys):
    """Type these answers in the menu and return everything it printed."""

    def run(*answers):
        answers = iter(answers)
        monkeypatch.setattr("builtins.input", lambda question="": print(question) or next(answers))
        Menu(config, load_scenario("hyped_release"), 2021, None, tmp_path).loop()
        assert next(answers, None) is None
        return capsys.readouterr().out

    return run


def test_exit(play):
    assert "1. Start safe tasks" in play("7")


def test_every_option(play, tmp_path):
    output = play("1", "", "2", "https://shop.example.com/p/x/1234567890/", "2", "3", "4", "5", "6", "7")
    assert "Starting 12 safe tasks" in output
    assert "Starting 8 surprise tasks for 1234567890" in output
    assert "Successfully made account!" in output
    assert "Testing 192.0.2.10:8080" in output
    assert "Success rate:" in output
    assert "BolBot (SIMULATION)" in output
    assert {path.name for path in tmp_path.iterdir()} == {"successful_checkouts.csv", "generated_accounts.csv"}


def test_wrong_answers(play):
    output = play("9", "hello", "2", "no url", "1", "8", "3", "6", "7")
    assert output.count("That is not a valid option!") == 3
    assert "No product code found" in output


def test_demo(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr("bolbot.menu.OUTPUT", tmp_path)
    main(["--demo", "--speed", "max"])
    output = capsys.readouterr().out
    assert "BolBot | V2.0.0 | SIMULATION" in output
    assert "Checkouts:" in output


def test_wrong_scenario():
    with pytest.raises(SystemExit, match="Unknown scenario"):
        main(["--demo", "--scenario", "nope"])


def test_code_has_no_network_imports():
    for path in (ROOT / "bolbot").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                names = [node.module]
            for name in names:
                assert name.split(".")[0] not in ("socket", "http", "urllib", "ssl", "asyncio", "requests")


def test_no_emojis_or_long_dashes():
    for folder in ("", "bolbot", "config", "scenarios", "docs", "tests"):
        for path in (ROOT / folder).iterdir():
            if path.suffix not in (".py", ".md", ".json", ".csv", ".txt"):
                continue
            for character in path.read_text(encoding="utf-8"):
                assert character not in "\u2013\u2014" and unicodedata.category(character) != "So", path
