"""Drives the real dashboard without a screen, by pressing its keys."""

import asyncio
import socket
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Input, Label, Static, TabbedContent

from bolbot.config import Config
from bolbot.engine.engine import Engine
from bolbot.sim.scenario import SANDBOX, load_scenario
from bolbot.ui.app import BolBotApp
from bolbot.ui.dialogs import Dialog
from bolbot.ui.groups import NewGroupDialog, ScheduleDialog
from bolbot.ui.quick_task import QuickTaskDialog
from bolbot.ui.results import ResultsDialog
from bolbot.ui.widgets import LiveTable

Steps = Callable[[BolBotApp, Pilot[None]], Awaitable[None]]


@pytest.fixture(autouse=True)
def only_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse connections. Windows needs loopback for the event loop itself."""
    connect = socket.socket.connect

    def guarded(self: socket.socket, address: Any) -> None:
        assert address[0] in ("127.0.0.1", "::1"), "the dashboard went online"
        connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)


@pytest.fixture
def drive(config: Config, tmp_path: Path) -> Callable[..., BolBotApp]:
    def run(
        steps: Steps, *, scenario: str = SANDBOX, speed: float | None = 30.0
    ) -> BolBotApp:
        settings = replace(config.settings, export_dir=tmp_path)
        engine = Engine(
            replace(config, settings=settings),
            load_scenario(scenario, config.profiles),
            speed=speed,
        )
        app = BolBotApp(engine, scripted=scenario != SANDBOX)

        async def session() -> None:
            async with app.run_test(size=(150, 45)) as pilot:
                await steps(app, pilot)

        asyncio.run(asyncio.wait_for(session(), timeout=60))
        assert app.crash is None
        return app

    return run


async def wait_until(pilot: Pilot[None], condition: Callable[[], bool]) -> None:
    for _ in range(600):
        if condition():
            return
        await pilot.pause(0.02)
    raise AssertionError("the dashboard never got there")


async def dialog_opened(
    app: BolBotApp, pilot: Pilot[None], kind: type[Dialog[Any]]
) -> None:
    await wait_until(
        pilot,
        lambda: isinstance(app.screen, kind) and bool(app.screen.query("#cancel")),
    )
    await pilot.pause()


def rows(app: BolBotApp, table: str) -> int:
    return app.query_one(f"#{table}", LiveTable).row_count


def test_demo_ends_on_the_results(
    drive: Callable[..., BolBotApp], tmp_path: Path
) -> None:
    async def steps(app: BolBotApp, pilot: Pilot[None]) -> None:
        await dialog_opened(app, pilot, ResultsDialog)
        assert app.screen_stack[0].query_one("#tabs", TabbedContent).active == "tab-6"
        await pilot.click("#confirm")
        await pilot.press("e")
        await pilot.pause()

    drive(steps, scenario="hyped_release", speed=None)
    names = {path.name for path in tmp_path.iterdir()}
    assert names == {
        "summary.txt",
        "successful_checkouts.csv",
        "generated_accounts.csv",
    }


def test_q_quits_from_the_results(drive: Callable[..., BolBotApp]) -> None:
    async def steps(app: BolBotApp, pilot: Pilot[None]) -> None:
        await dialog_opened(app, pilot, ResultsDialog)
        await pilot.press("q")
        await wait_until(pilot, lambda: not app.is_running)

    drive(steps, scenario="quiet_restock", speed=None)


def test_every_tab_opens_and_the_label_stays(drive: Callable[..., BolBotApp]) -> None:
    async def steps(app: BolBotApp, pilot: Pilot[None]) -> None:
        for number in "1234567":
            await pilot.press(number)
            await pilot.pause(0.15)
            assert app.query_one("#tabs", TabbedContent).active == f"tab-{number}"
            assert "SIMULATION" in str(app.query_one("#banner", Static).render())
        assert rows(app, "proxies") == 8
        assert rows(app, "profiles") == 3

    drive(steps)


def test_groups_from_the_keyboard(drive: Callable[..., BolBotApp]) -> None:
    async def steps(app: BolBotApp, pilot: Pilot[None]) -> None:
        await wait_until(pilot, lambda: rows(app, "groups") == 4)
        before = rows(app, "tasks")
        await pilot.press("down", "d")
        await wait_until(pilot, lambda: rows(app, "groups") == 5)
        assert rows(app, "tasks") == before + 3
        await pilot.press("s")
        tasks = app.query_one("#tasks", LiveTable)
        await wait_until(pilot, lambda: str(tasks.get_row("T02")[1]) != "IDLE")
        await pilot.press("x")
        final = {"SUCCESS", "FAILED", "STOPPED"}
        await wait_until(pilot, lambda: str(tasks.get_row("T02")[1]) in final)

    drive(steps)


def test_quick_task_dialog(drive: Callable[..., BolBotApp]) -> None:
    async def steps(app: BolBotApp, pilot: Pilot[None]) -> None:
        await wait_until(pilot, lambda: rows(app, "groups") == 4)
        await pilot.press("t")
        await dialog_opened(app, pilot, QuickTaskDialog)
        app.screen.query_one("#url", Input).value = "https://shop.example.com/none"
        await pilot.click("#confirm")
        await pilot.pause()
        problem = app.screen.query_one("#problem", Label)
        assert "no product code" in str(problem.render())
        url = "https://shop.example.com/p/1234567890/"
        app.screen.query_one("#url", Input).value = url
        # Textual ignores a button for a moment after it was pressed.
        button = app.screen.query_one("#confirm")
        await wait_until(pilot, lambda: not button.has_class("-active"))
        await pilot.click("#confirm")
        await wait_until(pilot, lambda: rows(app, "groups") == 5)

    drive(steps)


def test_new_group_and_schedule(drive: Callable[..., BolBotApp]) -> None:
    async def steps(app: BolBotApp, pilot: Pilot[None]) -> None:
        await wait_until(pilot, lambda: rows(app, "groups") == 4)
        await pilot.press("n")
        await dialog_opened(app, pilot, NewGroupDialog)
        app.screen.query_one("#name", Input).value = "[red]Mine[/red]"
        app.screen.query_one("#confirm").focus()
        await pilot.press("enter")
        await wait_until(pilot, lambda: rows(app, "groups") == 5)
        await pilot.press("a")
        await dialog_opened(app, pilot, ScheduleDialog)
        app.screen.query_one("#delay", Input).value = "300"
        await pilot.click("#confirm")
        await pilot.press("2")
        releases = app.query_one("#releases", LiveTable)
        await wait_until(
            pilot,
            lambda: any("start of" in str(key.value) for key in releases.rows),
        )

    drive(steps, speed=1.0)
