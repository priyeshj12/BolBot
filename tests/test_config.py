import shutil

import pytest

from bolbot.config import ROOT, get_product_code, load_config
from bolbot.errors import ConfigError


@pytest.fixture
def folder(tmp_path):
    return shutil.copytree(ROOT / "demo" / "config", tmp_path / "config")


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_example_config():
    config = load_config()
    account = config.accounts[0]
    assert account.email == "test_mail@example.com"
    assert account.url == "https://www.bol.com/nl/nl/p/maison-martin-margiela/1001004006827830/"
    assert account.product_code == "1001004006827830"
    assert account.max_price is None
    assert config.proxies == []


def test_demo_config(config):
    assert len(config.accounts) == 12
    assert config.accounts[0].max_price == 5999
    assert len(config.proxies) == 8
    assert all(account.email.endswith("@example.com") for account in config.accounts)


@pytest.mark.parametrize(
    "file, old, new, message",
    [
        ("tasks.csv", "collector01@example.com", "collector01", "row 1: EMAIL"),
        ("tasks.csv", "9900000000000001", "123", "No product code"),
        ("tasks.csv", "INGBNL2A", "ING", "row 1: BANK"),
        ("tasks.csv", ",1,NO,59.99", ",0,NO,59.99", "row 1: QUANTITY"),
        ("tasks.csv", ",1,NO,59.99", ",1,2,59.99", "row 1: AFTERPAY"),
        ("tasks.csv", ",1,NO,59.99", ",1,NO,cheap", "row 1: MAX_PRICE"),
        ("tasks.csv", ",1,NO,59.99", ",1,NO", "row 1: should have"),
        ("tasks.csv", "GROUP,", "TEAM,", "should have these columns"),
        ("settings.json", "2000", '"fast"', "delay should be a number"),
        ("settings.json", '"webHook": ""', '"webHook": "hello"', "webHook should start"),
        ("settings.json", '"webHook"', '"2capkey"', "missing or unknown field: 2capkey, webHook"),
        ("settings.json", "{", "", "not valid JSON"),
        ("proxylist.txt", "192.0.2.10:8080:", "", "line 1: should be host"),
    ],
)
def test_mistakes_are_explained(folder, file, old, new, message):
    replace(folder / file, old, new)
    with pytest.raises(ConfigError, match=message):
        load_config(folder)


def test_missing_file(folder):
    (folder / "tasks.csv").unlink()
    with pytest.raises(ConfigError, match="File not found"):
        load_config(folder)


def test_proxy_password_is_not_in_the_error(folder):
    (folder / "proxylist.txt").write_text("192.0.2.1:user:hunter2", encoding="utf-8")
    with pytest.raises(ConfigError) as error:
        load_config(folder)
    assert "hunter2" not in str(error.value)


def test_product_code():
    assert get_product_code("https://shop.example.com/p/x/1234567890/") == "1234567890"
    with pytest.raises(ConfigError):
        get_product_code("https://shop.example.com/p/x/123456789/")
