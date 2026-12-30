"""The log has to come out complete and in order, whatever the terminal does."""
import threading
import time
from contextlib import redirect_stdout

import pytest

from bolbot.clock import Clock
from bolbot.console import Log, printer
from bolbot.stats import Stats
from demo.release import load_scenario, make_demo_release


class Terminal:
    """Takes nothing until it goes on, like a real one after ctrl+s."""

    def __init__(self):
        self.writes = []
        self.goes_on = threading.Event()
        self.closed = False

    def isatty(self):
        return True

    def write(self, text):
        if not self.goes_on.wait(10):
            self.goes_on.set()  # only once, or a broken test takes minutes
            raise AssertionError("A task waited for a terminal that is paused")
        if self.closed:
            raise BrokenPipeError
        if text:
            time.sleep(0.0002)  # slow, so the menu would come first if it did not wait for the log
            self.writes.append(text)


@pytest.mark.parametrize(
    "start", [lambda release, accounts: release.run_safe(accounts), lambda release, accounts: release.test_proxies()]
)
def test_paused_terminal(make_release, config, start):
    expected = make_release(seed=7)
    start(expected, config.accounts)
    with redirect_stdout(Terminal()) as terminal:
        release = make_demo_release(config, Stats(), load_scenario("hyped_release"), 7, speed=None)
        # Long after the last task is done. The clock only gets there when no task waits for the terminal.
        release.clock.start_thread(terminal.goes_on.set, delay=3600)
        start(release, config.accounts)
        print("Back in the menu")
    titles = [text for text in terminal.writes if text.startswith("\033]0;")]
    assert len(titles) == len(release.stats.orders) + sum(release.stats.failed.values())
    lines = "".join(text for text in terminal.writes if text not in titles).splitlines()
    assert lines == [*expected.lines, "Back in the menu"]


def test_lines_of_many_threads_stay_whole():
    clock = Clock()
    log = Log(clock)

    def body(name):
        for number in range(20):
            log(name, number)

    with redirect_stdout(Terminal()) as terminal:
        terminal.goes_on.set()
        for number in range(20):
            clock.start_thread(body, f"Task {number}")
        clock.run()
        printer.flush()
    assert len(terminal.writes) == 400
    assert all(text.count("Task") == 1 and text.endswith("\n") for text in terminal.writes)


def test_closed_terminal():
    with redirect_stdout(Terminal()) as terminal:
        terminal.goes_on.set()
        terminal.closed = True
        printer("Nobody can read this")
        printer.flush()
        terminal.closed = False
        printer("But the next line is fine")
        printer.flush()
    assert terminal.writes == ["But the next line is fine\n"]
