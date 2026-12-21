"""Reads the config folder.

Only example.com addresses and documentation IP ranges are allowed, so nobody can fill
in a real account or proxy by accident.
"""
import csv
import json
import re
from collections import namedtuple
from ipaddress import ip_address, ip_network
from pathlib import Path

from bolbot.errors import ConfigError

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
SCENARIOS = ROOT / "scenarios"

FAKE_RANGES = [ip_network(r) for r in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]
TASK_COLUMNS = ["GROUP", "EMAIL", "PASSWORD", "PROFILE", "URL", "QUANTITY", "MAX_PRICE", "AFTERPAY"]
PROFILE_COLUMNS = ["NAME", "FIRST_NAME", "LAST_NAME", "STREET", "HOUSE_NUMBER", "POSTAL_CODE", "CITY", "BANK"]
GEN_FIELDS = ["first_name", "last_name", "password", "street", "house_number", "postal_code", "city", "catchall"]

Task = namedtuple("Task", "group email password profile url product_code quantity max_price afterpay")
Profile = namedtuple("Profile", [column.lower() for column in PROFILE_COLUMNS])
Proxy = namedtuple("Proxy", "host port user password")
Config = namedtuple("Config", "settings tasks profiles generator proxies")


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
    limits = {"delay": (100, 60000), "atcDelay": (0, 60000), "timeOut": (1, 3600)}
    settings = read_json(path)
    check_fields(settings, [*limits, "captchaSlots", "debug"], path.name)
    for field, (low, high) in limits.items():
        check_number(settings[field], low, high, f"{path.name}: {field}")
    check_whole(settings["captchaSlots"], 1, 50, f"{path.name}: captchaSlots")
    if not isinstance(settings["debug"], bool):
        raise ConfigError(f"{path.name}: debug should be true or false")
    return settings


def load_profiles(path):
    profiles = {}
    for row in read_csv(path, PROFILE_COLUMNS):
        profile = Profile(*row.values())
        if not all(profile):
            raise ConfigError(f"{path.name}: profile {profile.name!r} has an empty column")
        profiles[profile.name] = profile
    return profiles


def load_tasks(path, profiles):
    tasks = []
    for number, row in enumerate(read_csv(path, TASK_COLUMNS), start=1):
        name = f"{path.name}, row {number}"
        if not re.fullmatch(r"[\w.+-]+@example\.com", row["EMAIL"]):
            raise ConfigError(f"{name}: EMAIL should end with @example.com")
        if row["PROFILE"] not in profiles:
            raise ConfigError(f"{name}: unknown profile {row['PROFILE']!r}")
        if row["AFTERPAY"] not in ("YES", "NO"):
            raise ConfigError(f"{name}: AFTERPAY should be YES or NO")
        if row["MAX_PRICE"] and not re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,2})?", row["MAX_PRICE"]):
            raise ConfigError(f"{name}: MAX_PRICE should look like 59.99, or be empty")
        tasks.append(
            Task(
                group=row["GROUP"],
                email=row["EMAIL"],
                password=row["PASSWORD"],
                profile=profiles[row["PROFILE"]],
                url=row["URL"],
                product_code=get_product_code(row["URL"]),
                quantity=check_whole(row["QUANTITY"], 1, 10, f"{name}: QUANTITY"),
                max_price=round(float(row["MAX_PRICE"]) * 100) if row["MAX_PRICE"] else None,
                afterpay=row["AFTERPAY"] == "YES",
            )
        )
    if not tasks:
        raise ConfigError(f"{path.name} has no tasks")
    return tasks


def load_generator(path):
    generator = read_json(path)
    check_fields(generator, [*GEN_FIELDS, "quantity"], path.name)
    for field in GEN_FIELDS:
        if not isinstance(generator[field], str) or not generator[field]:
            raise ConfigError(f"{path.name}: {field} should be a text")
    if generator["catchall"] != "@example.com":
        raise ConfigError(f"{path.name}: catchall should be @example.com")
    check_whole(generator["quantity"], 1, 1000, f"{path.name}: quantity")
    return generator


def load_proxies(path):
    """One host:port:user:pass per line. An empty file means no proxies."""
    proxies = []
    for number, line in enumerate(read_file(path).splitlines(), start=1):
        if not line.strip():
            continue
        # Never show the line itself in an error, it has a password in it
        name = f"{path.name}, line {number}"
        parts = line.strip().split(":")
        if len(parts) != 4 or not all(parts):
            raise ConfigError(f"{name}: should be host:port:user:pass")
        check_whole(parts[1], 1, 65535, f"{name}: port")
        try:
            address = ip_address(parts[0])
        except ValueError:
            raise ConfigError(f"{name}: host should be an IP address") from None
        if not any(address in fake for fake in FAKE_RANGES):
            raise ConfigError(f"{name}: only documentation IP ranges are allowed")
        proxies.append(Proxy(*parts))
    return proxies


def load_config(folder=CONFIG):
    profiles = load_profiles(folder / "profiles.csv")
    return Config(
        settings=load_settings(folder / "settings.json"),
        tasks=load_tasks(folder / "tasks.csv", profiles),
        profiles=profiles,
        generator=load_generator(folder / "gen.json"),
        proxies=load_proxies(folder / "proxylist.txt"),
    )


def scenario_names():
    return sorted(path.stem for path in SCENARIOS.glob("*.json"))


def load_scenario(name):
    """A scenario says how the simulated release goes: stock, prices and bad luck."""
    if name not in scenario_names():
        raise ConfigError(f"Unknown scenario {name!r}, choose from: {', '.join(scenario_names())}")
    path = SCENARIOS / f"{name}.json"
    scenario = read_json(path)
    check_fields(scenario, ["description", "seed", "end", "restocks", "chances"], path.name)
    for restock in scenario["restocks"]:
        check_fields(restock, ["at", "stock", "rivals", "price"], f"{path.name}: restocks")
    check_fields(
        scenario["chances"],
        ["captcha", "captcha_fails", "proxy_error", "rate_limit", "banned", "bad_login", "declined"],
        f"{path.name}: chances",
    )
    for chance, value in scenario["chances"].items():
        check_number(value, 0, 1, f"{path.name}: {chance}")
    return scenario
