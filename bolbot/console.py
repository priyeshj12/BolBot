import os
import sys
import threading
import time
from queue import Queue

from colorama import Fore, Style, init

LINE = "---------------------------------"

# Colour per kind of message
BUSY = Fore.YELLOW
INFO = ""
GOOD = Fore.GREEN
BAD = Fore.RED


def setup():
    init(autoreset=True)


def clear():
    if sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")


def set_title(text):
    if sys.stdout.isatty():
        printer(f"\033]0;BolBot - {text}\007", end="")


def format_price(cents):
    return f"EUR {cents / 100:.2f}"


class Printer:
    """Prints from its own thread, so no task has to wait for a terminal that is paused, with ctrl+s for example."""

    def __init__(self):
        self.queue = Queue()
        self.lock = threading.Lock()
        self.started = False

    def __call__(self, text, end="\n"):
        with self.lock:
            if not self.started:
                threading.Thread(target=self.print_all, daemon=True).start()
                self.started = True
        self.queue.put(text + end)

    def print_all(self):
        while True:
            text = self.queue.get()
            try:
                print(text, end="")
            except Exception:
                pass  # nobody can read it any more, but the tasks have to go on
            finally:
                self.queue.task_done()

    def flush(self):
        """Wait until everything is printed, however long the terminal is paused.

        In short waits, so ctrl+c works on Windows.
        """
        while self.queue.unfinished_tasks:
            time.sleep(0.01)


printer = Printer()


class Log:
    """Prints lines like: [14:02:11.120] [Task 3] - Added 1 item(s) to cart"""

    def __init__(self, clock, write=printer):
        self.clock = clock
        self.write = write

    def __call__(self, name, message, colour=INFO):
        self.clock.check_stop()
        self.write(f"[{self.clock.time()}] [{name}] {colour}- {message}{Style.RESET_ALL}")
