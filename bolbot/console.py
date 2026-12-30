import os
import sys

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
        sys.stdout.write(f"\033]0;BolBot - {text}\007")


def format_price(cents):
    return f"EUR {cents / 100:.2f}"


class Log:
    """Prints lines like: [14:02:11.120] [Task 3] - Added 1 item(s) to cart"""

    def __init__(self, clock, write=print):
        self.clock = clock
        self.write = write

    def __call__(self, name, message, colour=INFO):
        self.clock.check_stop()
        self.write(f"[{self.clock.time()}] [{name}] {colour}- {message}{Style.RESET_ALL}")
