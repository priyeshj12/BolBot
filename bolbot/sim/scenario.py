"""Scenarios describe a simulated release: products, restocks, failures and task groups."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from bolbot import PROJECT_ROOT
from bolbot.config import (
    MAX_TASKS_PER_GROUP,
    Fields,
    read_json,
    read_options,
    require_profiles,
)
from bolbot.errors import ConfigError
from bolbot.models import GroupSpec, Mode, Product, Profile, product_code_from_url

SCENARIO_DIR: Final = PROJECT_ROOT / "scenarios"
SANDBOX: Final = "sandbox"
DEFAULT_DEMO: Final = "hyped_release"

_CODE = re.compile(r"\d{10,}")
_DAY: Final = 86_400


@dataclass(frozen=True, slots=True, kw_only=True)
class Rates:
    """How often things go wrong, as chances between 0 and 1."""

    captcha: float
    captcha_failure: float
    captcha_seconds: tuple[float, float]
    proxy_failure: float
    rate_limit: float
    forbidden: float
    server_error: float
    login_rejected: float
    payment_declined: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Restock:
    product_code: str
    at: float
    stock: int
    rivals: int
    rival_seconds: float
    announced: bool
    repeat_every: float
    times: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PriceChange:
    product_code: str
    at: float
    price_cents: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PlannedGroup:
    start_at: float
    spec: GroupSpec


@dataclass(frozen=True, slots=True, kw_only=True)
class Scenario:
    name: str
    description: str
    seed: int
    duration: float
    handoff_confirmed_after: float
    rates: Rates
    products: tuple[Product, ...]
    restocks: tuple[Restock, ...]
    price_changes: tuple[PriceChange, ...]
    groups: tuple[PlannedGroup, ...]


def scenario_names(folder: Path = SCENARIO_DIR) -> tuple[str, ...]:
    return tuple(sorted(path.stem for path in folder.glob("*.json")))


def demo_names() -> tuple[str, ...]:
    """Return the scenarios that bring their own tasks and can be played as a demo."""
    return tuple(name for name in scenario_names() if name != SANDBOX)


def load_scenario(
    name: str, profiles: Mapping[str, Profile], folder: Path = SCENARIO_DIR
) -> Scenario:
    if name not in scenario_names(folder):
        choices = ", ".join(scenario_names(folder))
        raise ConfigError(f"unknown scenario {name!r}, choose from: {choices}")
    fields = read_json(folder / f"{name}.json")
    products = tuple(_read_product(item) for item in fields.children("products"))
    codes = {product.code for product in products}
    scenario = Scenario(
        name=name,
        description=fields.text("description"),
        seed=fields.integer("seed", 0, 2**31),
        duration=fields.number("duration", 1, _DAY),
        handoff_confirmed_after=fields.number("handoffConfirmedAfter", 0, 3600, 3),
        rates=_read_rates(fields.child("rates")),
        products=products,
        restocks=tuple(
            _read_restock(item, codes) for item in fields.children("restocks")
        ),
        price_changes=tuple(
            _read_price_change(item, codes)
            for item in fields.children("priceChanges", required=False)
        ),
        groups=tuple(
            _read_group(item, codes, profiles)
            for item in fields.children("groups", required=False)
        ),
    )
    fields.finish()
    return scenario


def _read_product(fields: Fields) -> Product:
    product = Product(
        code=fields.text("code", _CODE),
        name=fields.text("name"),
        price_cents=round(fields.number("price", 0.01, 100_000) * 100),
    )
    fields.finish()
    return product


def _read_code(fields: Fields, codes: set[str]) -> str:
    code = fields.text("product", _CODE)
    if code not in codes:
        raise fields.error("product", f"is not in this scenario: {code}")
    return code


def _read_restock(fields: Fields, codes: set[str]) -> Restock:
    restock = Restock(
        product_code=_read_code(fields, codes),
        at=fields.number("at", 0, _DAY),
        stock=fields.integer("stock", 1, 100_000),
        rivals=fields.integer("rivals", 0, 10_000, 0),
        rival_seconds=fields.number("rivalSeconds", 0.1, 3600, 5),
        announced=fields.flag("announced"),
        repeat_every=fields.number("repeatEvery", 1, _DAY, 60),
        times=fields.integer("times", 1, 10_000, 1),
    )
    fields.finish()
    return restock


def _read_price_change(fields: Fields, codes: set[str]) -> PriceChange:
    change = PriceChange(
        product_code=_read_code(fields, codes),
        at=fields.number("at", 0, _DAY),
        price_cents=round(fields.number("price", 0.01, 100_000) * 100),
    )
    fields.finish()
    return change


def _read_group(
    fields: Fields, codes: set[str], profiles: Mapping[str, Profile]
) -> PlannedGroup:
    mode: Mode = fields.choice("mode", Mode)
    generates = mode is Mode.GENERATOR
    group = PlannedGroup(
        start_at=fields.number("startAt", 0, _DAY, 0),
        spec=GroupSpec(
            name=fields.text("name"),
            mode=mode,
            count=fields.integer("count", 1, MAX_TASKS_PER_GROUP),
            profiles=() if generates else fields.names("profiles"),
            product_url="" if generates else fields.text("url"),
            options=read_options(fields),
        ),
    )
    fields.finish()
    if not generates:
        if product_code_from_url(group.spec.product_url) not in codes:
            raise fields.error("url", "points to a product outside this scenario")
        require_profiles(group.spec.profiles, profiles, group.spec.name)
    return group


def _read_rates(fields: Fields) -> Rates:
    low = fields.number("captchaSecondsMin", 0, 600)
    rates = Rates(
        captcha=fields.number("captcha", 0, 1),
        captcha_failure=fields.number("captchaFailure", 0, 1),
        captcha_seconds=(low, fields.number("captchaSecondsMax", low, 600)),
        proxy_failure=fields.number("proxyFailure", 0, 1),
        rate_limit=fields.number("rateLimit", 0, 1),
        forbidden=fields.number("forbidden", 0, 1),
        server_error=fields.number("serverError", 0, 1),
        login_rejected=fields.number("loginRejected", 0, 1),
        payment_declined=fields.number("paymentDeclined", 0, 1),
    )
    fields.finish()
    return rates
