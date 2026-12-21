import shutil

import pytest

from bolbot.config import CONFIG, get_product_code, load_config, load_scenario
from bolbot.errors import ConfigError


@pytest.fixture
def folder(tmp_path):
    return shutil.copytree(CONFIG, tmp_path / "config")


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_shipped_config_works(config):
    assert config.tasks[0].url == "https://www.bol.com/nl/nl/p/maison-martin-margiela/1001004006827830/"
    assert config.tasks[1].max_price == 5999
    assert len(config.proxies) == 8


@pytest.mark.parametrize(
    "file, old, new, message",
    [
        ("tasks.csv", "test_mail@example.com", "me@example.org", "row 1: EMAIL"),
        ("tasks.csv", ",Home,", ",Nobody,", "row 1: unknown profile"),
        ("tasks.csv", "1001004006827830", "123", "No product code"),
        ("tasks.csv", ",1,,NO", ",0,,NO", "row 1: QUANTITY"),
        ("tasks.csv", ",1,,NO", ",1,cheap,NO", "row 1: MAX_PRICE"),
        ("tasks.csv", ",1,,NO", ",1,,MAYBE", "row 1: AFTERPAY"),
        ("tasks.csv", ",1,,NO", ",1,", "row 1: should have"),
        ("tasks.csv", "GROUP,", "TEAM,", "should have these columns"),
        ("profiles.csv", "INGBNL2A", "", "empty column"),
        ("settings.json", "2000", '"fast"', "delay should be a number"),
        ("settings.json", '"debug"', '"2capkey"', "missing or unknown field: 2capkey, debug"),
        ("settings.json", "{", "", "not valid JSON"),
        ("gen.json", "@example.com", "@example.org", "catchall"),
        ("proxylist.txt", "192.0.2.10", "8.8.8.8", "line 1: only documentation"),
        ("proxylist.txt", "192.0.2.10:8080:", "", "line 1: should be host"),
    ],
)
def test_mistakes_are_explained(folder, file, old, new, message):
    replace(folder / file, old, new)
    with pytest.raises(ConfigError, match=message):
        load_config(folder)


def test_missing_file(folder):
    (folder / "gen.json").unlink()
    with pytest.raises(ConfigError, match="File not found"):
        load_config(folder)


def test_empty_proxylist_is_fine(folder):
    (folder / "proxylist.txt").write_text("", encoding="utf-8")
    assert load_config(folder).proxies == []


def test_proxy_password_is_not_in_the_error(folder):
    (folder / "proxylist.txt").write_text("8.8.8.8:80:user:hunter2", encoding="utf-8")
    with pytest.raises(ConfigError) as error:
        load_config(folder)
    assert "hunter2" not in str(error.value)


def test_unknown_scenario():
    with pytest.raises(ConfigError, match="hyped_release"):
        load_scenario("nope")


def test_product_code():
    assert get_product_code("https://shop.example.com/p/x/1234567890/") == "1234567890"
