"""Loads and validates everything in the config folder.

The simulation only accepts data that is safe to show: email addresses at example.com and
proxies from the documentation IP ranges. That way nobody can paste in a real account.
"""

import csv
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from ipaddress import IPv4Address, ip_network
from pathlib import Path
from typing import Any, Final

from bolbot import PROJECT_ROOT
from bolbot.engine.retry import RetryPolicy
from bolbot.errors import ConfigError
from bolbot.masking import Secret
from bolbot.models import (
    Account,
    GeneratorTemplate,
    Mode,
    Preset,
    Profile,
    Task,
    TaskOptions,
    product_code_from_url,
)
from bolbot.services.proxies import Proxy

DEFAULT_CONFIG_DIR: Final = PROJECT_ROOT / "config"
MAX_TASKS_PER_GROUP: Final = 1000

_EMAIL = re.compile(r"[A-Za-z0-9._+-]+@example\.com")
_CATCHALL = re.compile(r"@example\.com")
_BANK = re.compile(r"[A-Z]{4}NL[A-Z0-9]{2}")
_DOCUMENTATION_RANGES: Final = tuple(
    ip_network(block) for block in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")
)
_TASK_COLUMNS: Final = (
    "GROUP",
    "EMAIL",
    "PASSWORD",
    "PROFILE",
    "URL",
    "QUANTITY",
    "MAX_PRICE",
    "AFTERPAY",
    "HANDOFF",
)


@dataclass(frozen=True, slots=True)
class Settings:
    monitor_delay: float
    add_to_cart_delay: float
    retries: Mapping[Mode, RetryPolicy]
    max_rounds: int
    monitor_timeout: float
    handoff_timeout: float
    captcha_workers: int
    proxy_bench_after: int
    proxy_bench_seconds: float
    export_dir: Path


@dataclass(frozen=True, slots=True)
class Config:
    settings: Settings
    profiles: Mapping[str, Profile]
    tasks: tuple[Task, ...]
    presets: tuple[Preset, ...]
    generator: GeneratorTemplate
    proxies: tuple[Proxy, ...]


class Fields:
    """Reads one JSON object field by field and reports anything wrong with its location."""

    def __init__(self, raw: object, where: str) -> None:
        if not isinstance(raw, dict):
            raise ConfigError(f"{where}: expected an object")
        self._raw: dict[str, Any] = raw
        self._where = where
        self._used: set[str] = set()

    def _take(self, key: str, default: object = None) -> Any:
        self._used.add(key)
        if key not in self._raw:
            if default is None:
                raise ConfigError(f"{self._where}: missing field {key!r}")
            return default
        return self._raw[key]

    def error(self, key: str, problem: str) -> ConfigError:
        return ConfigError(f"{self._where}: field {key!r} {problem}")

    def has(self, key: str) -> bool:
        return self._raw.get(key) is not None

    def text(self, key: str, pattern: re.Pattern[str] | None = None) -> str:
        value = self._take(key)
        if not isinstance(value, str) or not value.strip():
            raise self.error(key, "must be a non-empty text")
        if pattern is not None and not pattern.fullmatch(value):
            raise self.error(key, f"has an unsupported value: {value!r}")
        return value.strip()

    def number(
        self, key: str, low: float, high: float, default: float | None = None
    ) -> float:
        value = self._take(key, default)
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise self.error(key, "must be a number")
        if not low <= value <= high:
            raise self.error(key, f"must be between {low} and {high}, not {value}")
        return float(value)

    def integer(self, key: str, low: int, high: int, default: int | None = None) -> int:
        value = self.number(key, low, high, default)
        if not value.is_integer():
            raise self.error(key, "must be a whole number")
        return int(value)

    def flag(self, key: str) -> bool:
        value = self._take(key, False)
        if not isinstance(value, bool):
            raise self.error(key, "must be true or false")
        return value

    def choice(self, key: str, options: Mapping[str, Any] | type[Mode]) -> Any:
        value = self.text(key)
        names = [str(option) for option in options]
        if value not in names:
            raise self.error(key, f"must be one of: {', '.join(names)}")
        return options[value] if isinstance(options, Mapping) else options(value)

    def names(self, key: str) -> tuple[str, ...]:
        value = self._take(key)
        if (
            not isinstance(value, list)
            or not value
            or not all(isinstance(name, str) for name in value)
        ):
            raise self.error(key, "must be a non-empty list of names")
        return tuple(value)

    def child(self, key: str) -> "Fields":
        return Fields(self._take(key), f"{self._where}.{key}")

    def children(self, key: str, *, required: bool = True) -> list["Fields"]:
        value = self._take(key, None if required else [])
        if not isinstance(value, list) or (required and not value):
            raise self.error(key, "must be a non-empty list")
        return [
            Fields(item, f"{self._where}.{key}[{index}]")
            for index, item in enumerate(value)
        ]

    def finish(self) -> None:
        """Refuse fields nobody read, so a typo never goes unnoticed."""
        unknown = sorted(set(self._raw) - self._used)
        if unknown:
            raise ConfigError(f"{self._where}: unknown field(s): {', '.join(unknown)}")


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigError(f"file not found: {path}") from None


def read_json(path: Path) -> Fields:
    try:
        return Fields(json.loads(read_text(path)), path.name)
    except json.JSONDecodeError as problem:
        raise ConfigError(f"{path.name}: not valid JSON: {problem}") from None


def parse_price(text: str) -> int:
    """Turn a price in euros such as `49.99` into cents."""
    try:
        cents = Decimal(text) * 100
    except InvalidOperation:
        raise ConfigError(f"not a price: {text!r}") from None
    if not cents.is_finite() or cents <= 0 or cents != cents.to_integral_value():
        raise ConfigError(f"not a price: {text!r}")
    return int(cents)


def read_options(fields: Fields) -> TaskOptions:
    """Read the task options that groups and presets have in common."""
    return TaskOptions(
        quantity=fields.integer("quantity", 1, 10, 1),
        max_price_cents=(
            round(fields.number("maxPrice", 0.01, 100_000) * 100)
            if fields.has("maxPrice")
            else None
        ),
        afterpay=fields.flag("afterpay"),
        handoff=fields.flag("handoff"),
    )


def load_settings(path: Path) -> Settings:
    fields = read_json(path)
    retries = fields.child("retries")
    settings = Settings(
        monitor_delay=fields.integer("delay", 100, 60_000) / 1000,
        add_to_cart_delay=fields.integer("atcDelay", 0, 60_000) / 1000,
        retries={
            mode: RetryPolicy(max_attempts=retries.integer(mode.value, 1, 10))
            for mode in Mode
        },
        max_rounds=fields.integer("maxRounds", 1, 20),
        monitor_timeout=fields.number("monitorTimeout", 1, 86_400),
        handoff_timeout=fields.number("handoffTimeout", 1, 3600),
        captcha_workers=fields.integer("captchaWorkers", 1, 50),
        proxy_bench_after=fields.integer("proxyBenchAfter", 1, 100),
        proxy_bench_seconds=fields.number("proxyBenchSeconds", 1, 3600),
        export_dir=PROJECT_ROOT / fields.text("exportDir"),
    )
    retries.finish()
    fields.finish()
    return settings


def load_profiles(path: Path) -> dict[str, Profile]:
    root = read_json(path)
    profiles: dict[str, Profile] = {}
    for fields in root.children("profiles"):
        profile = Profile(
            name=fields.text("name"),
            first_name=fields.text("firstName"),
            last_name=fields.text("lastName"),
            street=fields.text("street"),
            house_number=fields.text("houseNumber"),
            postal_code=fields.text("postalCode"),
            city=fields.text("city"),
            phone=fields.text("phone"),
            bank=fields.text("bank", _BANK),
        )
        fields.finish()
        if profile.name in profiles:
            raise fields.error("name", f"is used twice: {profile.name!r}")
        profiles[profile.name] = profile
    root.finish()
    return profiles


def load_presets(path: Path, profiles: Mapping[str, Profile]) -> tuple[Preset, ...]:
    root = read_json(path)
    presets = []
    for fields in root.children("presets"):
        preset = Preset(
            name=fields.text("name"),
            count=fields.integer("count", 1, MAX_TASKS_PER_GROUP),
            profiles=fields.names("profiles"),
            options=read_options(fields),
        )
        fields.finish()
        require_profiles(preset.profiles, profiles, path.name)
        presets.append(preset)
    root.finish()
    return tuple(presets)


def load_generator(path: Path) -> GeneratorTemplate:
    fields = read_json(path)
    template = GeneratorTemplate(
        first_name=fields.text("first_name"),
        last_name=fields.text("last_name"),
        password=Secret(fields.text("password")),
        street=fields.text("street"),
        house_number=fields.text("house_number"),
        postal_code=fields.text("postal_code"),
        city=fields.text("city"),
        catchall=fields.text("catchall", _CATCHALL),
        quantity=fields.integer("quantity", 1, MAX_TASKS_PER_GROUP),
    )
    fields.finish()
    return template


def load_tasks(path: Path, profiles: Mapping[str, Profile]) -> tuple[Task, ...]:
    reader = csv.DictReader(read_text(path).splitlines())
    if tuple(reader.fieldnames or ()) != _TASK_COLUMNS:
        raise ConfigError(f"{path.name}: columns must be {','.join(_TASK_COLUMNS)}")
    tasks = []
    for number, row in enumerate(reader, start=1):
        try:
            tasks.append(_task_from_row(row, f"T{number:02d}", profiles, path.name))
        except (ConfigError, ValueError) as problem:
            raise ConfigError(f"{path.name}, task {number}: {problem}") from None
    return tuple(tasks)


def _task_from_row(
    row: Mapping[str, str | None],
    task_id: str,
    profiles: Mapping[str, Profile],
    source: str,
) -> Task:
    cells = {key: (row.get(key) or "").strip() for key in _TASK_COLUMNS}
    if None in row or any(row.get(key) is None for key in _TASK_COLUMNS):
        raise ConfigError(f"expected {len(_TASK_COLUMNS)} columns")
    for key in ("GROUP", "PASSWORD"):
        if not cells[key]:
            raise ConfigError(f"{key} is empty")
    if not _EMAIL.fullmatch(cells["EMAIL"]):
        raise ConfigError(f"EMAIL must be an example.com address: {cells['EMAIL']!r}")
    require_profiles((cells["PROFILE"],), profiles, source)
    product_code_from_url(cells["URL"])
    return Task(
        id=task_id,
        group=cells["GROUP"],
        mode=Mode.SAFE,
        profile=cells["PROFILE"],
        account=Account(cells["EMAIL"], Secret(cells["PASSWORD"])),
        product_url=cells["URL"],
        options=TaskOptions(
            quantity=parse_quantity(cells["QUANTITY"]),
            max_price_cents=(
                parse_price(cells["MAX_PRICE"]) if cells["MAX_PRICE"] else None
            ),
            afterpay=_yes_no("AFTERPAY", cells["AFTERPAY"]),
            handoff=_yes_no("HANDOFF", cells["HANDOFF"]),
        ),
    )


def parse_quantity(text: str, limit: int = 10) -> int:
    if not text.isascii() or not text.isdigit() or not 1 <= int(text) <= limit:
        raise ConfigError(f"must be a whole number from 1 to {limit}: {text!r}")
    return int(text)


def _yes_no(column: str, text: str) -> bool:
    answers = {"YES": True, "NO": False}
    if text.upper() not in answers:
        raise ConfigError(f"{column} must be YES or NO, not {text!r}")
    return answers[text.upper()]


def require_profiles(
    names: tuple[str, ...], profiles: Mapping[str, Profile], where: str
) -> None:
    for name in names:
        if name not in profiles:
            raise ConfigError(f"{where}: unknown profile {name!r}")


def load_proxies(path: Path) -> tuple[Proxy, ...]:
    """Read `host:port:user:pass` lines. An empty file is fine: tasks connect directly."""
    proxies = []
    for number, line in enumerate(read_text(path).splitlines(), start=1):
        text = line.strip()
        if text and not text.startswith("#"):
            proxies.append(_parse_proxy(text, f"{path.name}, line {number}"))
    return tuple(proxies)


def _parse_proxy(text: str, where: str) -> Proxy:
    parts = text.split(":")
    if len(parts) != 4 or not all(parts):
        raise ConfigError(f"{where}: expected host:port:user:pass")
    host, port, user, password = parts
    try:
        address = IPv4Address(host)
    except ValueError:
        raise ConfigError(f"{where}: host is not an IPv4 address") from None
    if not any(address in block for block in _DOCUMENTATION_RANGES):
        raise ConfigError(f"{where}: only documentation IP ranges are accepted")
    if not port.isascii() or not port.isdigit() or not 1 <= int(port) <= 65_535:
        raise ConfigError(f"{where}: port must be between 1 and 65535")
    return Proxy(str(address), int(port), Secret(user), Secret(password))


def load_config(folder: Path = DEFAULT_CONFIG_DIR) -> Config:
    profiles = load_profiles(folder / "profiles.json")
    return Config(
        settings=load_settings(folder / "settings.json"),
        profiles=profiles,
        tasks=load_tasks(folder / "tasks.csv", profiles),
        presets=load_presets(folder / "presets.json", profiles),
        generator=load_generator(folder / "gen.json"),
        proxies=load_proxies(folder / "proxylist.txt"),
    )
