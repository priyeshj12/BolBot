import os
import sys

from colorama import Fore, Style, init

LINE = "---------------------------------"

# Colour per kind of message
BUSY = Fore.YELLOW
INFO = ""
GOOD = Fore.GREEN
BAD = Fore.RED
SITE = Fore.BLUE

START_OF_DAY = 10 * 60 * 60  # the simulated clock starts at 10:00:00


def setup():
    init(autoreset=True)


def clear():
    if sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")


def set_title(text):
    if sys.stdout.isatty():
        sys.stdout.write(f"\033]0;BolBot SIMULATION - {text}\007")


def format_time(seconds):
    milliseconds = round((START_OF_DAY + seconds) * 1000)
    minutes, milliseconds = divmod(milliseconds, 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{milliseconds // 1000:02d}.{milliseconds % 1000:03d}"


def format_price(cents):
    return f"EUR {cents / 100:.2f}"


class Log:
    """Prints lines like: [10:00:04.120] [SIM] [Task 3] - Product added to cart"""

    def __init__(self, clock, write=print, debug=False):
        self.clock = clock
        self.write = write
        self.debug = debug

    def __call__(self, name, message, colour=INFO):
        self.write(
            f"[{format_time(self.clock.now)}] [SIM] [{name}] {colour}- {message}{Style.RESET_ALL}"
        )

    def request(self, name, method, url, answer):
        if self.debug:
            self(name, f"Simulated {method} {url} -> {answer}", SITE)
