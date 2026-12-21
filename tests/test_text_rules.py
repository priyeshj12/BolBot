"""House style: no emojis and no em-dashes in any text file of the project."""

import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUFFIXES = {".py", ".md", ".json", ".csv", ".txt", ".tcss", ".html", ".toml", ".yml"}
SKIPPED = {".git", ".venv", "venv", "output"}


def test_no_emojis_or_em_dashes() -> None:
    problems = []
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT)
        if path.suffix not in SUFFIXES or SKIPPED & set(relative.parts):
            continue
        for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1):
            for character in line:
                dash = character in "\u2013\u2014\u2015"
                emoji = (
                    ord(character) > 0xFFFF or unicodedata.category(character) == "So"
                )
                if dash or emoji or character == "\ufe0f":
                    problems.append(f"{relative}:{number}: U+{ord(character):04X}")
    assert problems == []
