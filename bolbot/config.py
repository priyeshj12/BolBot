import csv
import json
import re
from collections import namedtuple
from pathlib import Path

from bolbot.errors import ConfigError

ROOT = Path(__file__).resolve().parent.parent
TASK_COLUMNS = ["GROUP", "EMAIL", "PASSWORD", "URL", "BANK", "QUANTITY", "AFTERPAY", "MAX_PRICE"]

Account = namedtuple("Account", "group email password url product_code bank quantity afterpay max_price")
Config = namedtuple("Config", "settings accounts proxies")


def get_product_code(url):
    """The product code is the long number in a product URL."""
    match = re.search(r"\d{10,}", url)
    if not match:
        raise ConfigError(f"No product code found in URL: {url}")
    return match.group()


def read_file(path):
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigError(f"File not found: {path}") from None


def read_json(path):
    try:
        data = json.loads(read_file(path))
    except json.JSONDecodeError as error:
        raise ConfigError(f"{path.name} is not valid JSON: {error}") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} should contain one object")
    return data


def read_csv(path, columns):
    reader = csv.DictReader(read_file(path).splitlines())
    if reader.fieldnames != columns:
        raise ConfigError(f"{path.name} should have these columns: {','.join(columns)}")
    rows = list(reader)
    for number, row in enumerate(rows, start=1):
        if None in row or None in row.values():
            raise ConfigError(f"{path.name}, row {number}: should have {len(columns)} columns")
    return rows


def check_fields(data, expected, name):
    if set(data) != set(expected):
        wrong = ", ".join(sorted(set(data) ^ set(expected)))
        raise ConfigError(f"{name}: missing or unknown field: {wrong}")


def check_number(value, low, high, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ConfigError(f"{name} should be a number from {low} to {high}, not {value!r}")


def check_whole(text, low, high, name):
    if not re.fullmatch(r"[0-9]{1,9}", str(text)) or not low <= int(text) <= high:
        raise ConfigError(f"{name} should be a whole number from {low} to {high}, not {text!r}")
    return int(text)


def load_settings(path):
    limits = {"delay": (100, 60000), "atcDelay": (0, 60000), "timeOut": (1, 86400)}
    settings = read_json(path)
    check_fields(settings, ["webHook", *limits], path.name)
    for field, (low, high) in limits.items():
        check_number(settings[field], low, high, f"{path.name}: {field}")
    if not re.fullmatch(r"(https://.+)?", str(settings["webHook"])):
        raise ConfigError(f"{path.name}: webHook should start with https://, or be empty")
    return settings


def load_accounts(path):
    accounts = []
    for number, row in enumerate(read_csv(path, TASK_COLUMNS), start=1):
        name = f"{path.name}, row {number}"
        if "@" not in row["EMAIL"] or not row["PASSWORD"]:
            raise ConfigError(f"{name}: EMAIL or PASSWORD is not filled in")
        if not re.fullmatch(r"[A-Z]{4}NL[A-Z0-9]{2}", row["BANK"]):
            raise ConfigError(f"{name}: BANK should look like INGBNL2A")
        if row["AFTERPAY"] not in ("YES", "NO"):
            raise ConfigError(f"{name}: AFTERPAY should be YES or NO")
        if not re.fullmatch(r"([0-9]{1,6}(\.[0-9]{1,2})?)?", row["MAX_PRICE"]):
            raise ConfigError(f"{name}: MAX_PRICE should look like 59.99, or be empty")
        accounts.append(
            Account(
                group=row["GROUP"],
                email=row["EMAIL"],
                password=row["PASSWORD"],
                url=row["URL"],
                product_code=get_product_code(row["URL"]),
                bank=row["BANK"],
                quantity=check_whole(row["QUANTITY"], 1, 10, f"{name}: QUANTITY"),
                afterpay=row["AFTERPAY"] == "YES",
                max_price=round(float(row["MAX_PRICE"]) * 100) if row["MAX_PRICE"] else None,
            )
        )
    if not accounts:
        raise ConfigError(f"{path.name} has no tasks")
    return accounts


def load_proxies(path):
    """One host:port:user:pass per line. An empty file means no proxies."""
    proxies = []
    for number, line in enumerate(read_file(path).splitlines(), start=1):
        if not line.strip():
            continue
        parts = line.strip().split(":")
        if len(parts) != 4 or not all(parts) or not parts[1].isdigit():
            # Do not show the line itself, it has a password in it
            raise ConfigError(f"{path.name}, line {number}: should be host:port:user:pass")
        proxies.append(parts)
    return proxies


def load_config(folder=ROOT / "config"):
    return Config(
        settings=load_settings(folder / "settings.json"),
        accounts=load_accounts(folder / "tasks.csv"),
        proxies=load_proxies(folder / "proxylist.txt"),
    )
