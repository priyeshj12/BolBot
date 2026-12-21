"""The replay page must stay self-contained, and its sample must match the code."""

import re
from pathlib import Path

from bolbot.__main__ import main

WEB = Path(__file__).resolve().parent.parent / "web"


def test_page_has_no_external_references() -> None:
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert "SIMULATION" in page
    assert not re.search(r"https?://|(?:src|href)=\"(?!data:)|@import|url\(", page)
    assert "default-src 'none'" in page


def test_sample_run_is_up_to_date(tmp_path: Path) -> None:
    """If this fails after a change on purpose, record the sample again (see README)."""
    fresh = tmp_path / "run.json"
    assert main(["--headless", "--speed", "max", "--record", str(fresh)]) == 0
    sample = (WEB / "sample_run.json").read_text(encoding="utf-8")
    assert fresh.read_text(encoding="utf-8") == sample
