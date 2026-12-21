"""Proof that nothing goes online: with every connection blocked, all demos still work."""

import ast
import socket
import sys
from pathlib import Path
from typing import NoReturn

import pytest

from bolbot.__main__ import main

PACKAGE = Path(__file__).resolve().parent.parent / "bolbot"
ALLOWED_PACKAGES = {"bolbot", "rich", "textual"}
NETWORK_MODULES = {"asyncio", "ftplib", "http", "smtplib", "socket", "ssl", "urllib"}


@pytest.fixture
def blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("the simulation tried to use the network")

    for name in ("connect", "connect_ex", "sendto", "bind"):
        monkeypatch.setattr(socket.socket, name, refuse)
    for name in ("create_connection", "getaddrinfo", "gethostbyname"):
        monkeypatch.setattr(socket, name, refuse)


@pytest.mark.usefixtures("blocked")
@pytest.mark.parametrize(
    "scenario", ["hyped_release", "quiet_restock", "everything_goes_wrong"]
)
def test_full_demo_without_network(
    scenario: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = ["--headless", "--speed", "max", "--scenario", scenario]
    record, export = str(tmp_path / "run.json"), str(tmp_path)
    assert main([*arguments, "--record", record, "--export", export]) == 0
    log, _, summary = capsys.readouterr().out.partition("\n\n")
    assert all(line.startswith("SIMULATION ") for line in log.splitlines())
    assert "SIMULATION" in summary


def test_no_module_imports_a_network_library() -> None:
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                package = name.partition(".")[0]
                assert package not in NETWORK_MODULES, f"{path.name}: {name}"
                assert package in ALLOWED_PACKAGES | sys.stdlib_module_names
