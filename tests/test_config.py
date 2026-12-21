import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from bolbot.config import DEFAULT_CONFIG_DIR, load_config, parse_price
from bolbot.errors import ConfigError
from bolbot.models import Mode, product_code_from_url


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return Path(shutil.copytree(DEFAULT_CONFIG_DIR, tmp_path / "config"))


def edit_json(path: Path, **changes: Any) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(data | changes), encoding="utf-8")


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_shipped_config_is_valid() -> None:
    config = load_config()
    assert config.settings.monitor_delay == 2.0
    assert config.settings.add_to_cart_delay == 1.5
    assert config.settings.retries[Mode.SURPRISE].max_attempts == 5
    assert config.tasks[0].product_code == "1001004006827830"
    assert len(config.proxies) == 8


def test_original_product_url_is_kept() -> None:
    text = (DEFAULT_CONFIG_DIR / "tasks.csv").read_text(encoding="utf-8")
    url = "https://www.bol.com/nl/nl/p/maison-martin-margiela/1001004006827830/"
    assert url in text


def test_unknown_fields_are_reported(folder: Path) -> None:
    edit_json(folder / "settings.json", capmonsterKey="abc")
    with pytest.raises(ConfigError, match=r"unknown field.*capmonsterKey"):
        load_config(folder)


@pytest.mark.parametrize(
    ("field", "value"),
    [("delay", "fast"), ("delay", 1), ("maxRounds", 1.5), ("captchaWorkers", True)],
)
def test_bad_settings_name_the_field(folder: Path, field: str, value: object) -> None:
    edit_json(folder / "settings.json", **{field: value})
    with pytest.raises(ConfigError, match=field):
        load_config(folder)


def test_missing_and_broken_files_are_explained(folder: Path) -> None:
    (folder / "gen.json").write_text("{", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"gen\.json: not valid JSON"):
        load_config(folder)
    (folder / "gen.json").unlink()
    with pytest.raises(ConfigError, match="file not found"):
        load_config(folder)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("test_mail@example.com", "someone@example.org", "example.com address"),
        (",Home,", ",Nobody,", "unknown profile"),
        ("1001004006827830", "123", "no product code"),
        (",1,,NO,NO", ",0,,NO,NO", "whole number"),
        (",1,,NO,NO", ",1,,MAYBE,NO", "AFTERPAY must be YES or NO"),
        (",1,,NO,NO", ",1,free,NO,NO", "not a price"),
        (",1,,NO,NO", ",1,,NO", "columns"),
    ],
)
def test_bad_tasks_name_the_row(folder: Path, old: str, new: str, message: str) -> None:
    replace(folder / "tasks.csv", old, new)
    with pytest.raises(ConfigError, match=f"task 1: .*{message}"):
        load_config(folder)


def test_real_looking_catchall_is_refused(folder: Path) -> None:
    edit_json(folder / "gen.json", catchall="@example.org")
    with pytest.raises(ConfigError, match="catchall"):
        load_config(folder)


def test_empty_proxy_list_is_fine(folder: Path) -> None:
    (folder / "proxylist.txt").write_text("", encoding="utf-8")
    assert load_config(folder).proxies == ()


@pytest.mark.parametrize(
    "line",
    [
        "192.0.2.1:80",
        "8.8.8.8:80:user:hunter2",
        "host:80:user:hunter2",
        "192.0.2.1:99999:user:hunter2",
    ],
)
def test_bad_proxies_are_refused_without_leaking(folder: Path, line: str) -> None:
    (folder / "proxylist.txt").write_text(line, encoding="utf-8")
    with pytest.raises(ConfigError, match=r"proxylist\.txt, line 1") as caught:
        load_config(folder)
    assert "hunter2" not in str(caught.value)


def test_product_code_needs_ten_digits() -> None:
    assert product_code_from_url("https://shop.example.com/p/x/1234567890/") == (
        "1234567890"
    )
    with pytest.raises(ConfigError):
        product_code_from_url("https://shop.example.com/p/123456789/")


def test_price_parsing() -> None:
    assert parse_price("49.99") == 4999
    for bad in ("", "0", "-5", "NaN", "Infinity", "1.999"):
        with pytest.raises(ConfigError):
            parse_price(bad)
