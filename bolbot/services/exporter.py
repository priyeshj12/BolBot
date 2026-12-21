"""Writes orders and generated accounts to CSV, with the file names of the original."""

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Final

from bolbot.events import AccountCreated, Event, OrderPlaced
from bolbot.models import format_clock

CHECKOUT_FILE: Final = "successful_checkouts.csv"
ACCOUNT_FILE: Final = "generated_accounts.csv"
CHECKOUT_COLUMNS: Final = (
    "Simulated Time",
    "Order Number",
    "Product Code",
    "Total",
    "Quantity",
    "Email",
    "Payment Reference",
)
ACCOUNT_COLUMNS: Final = (
    "Email",
    "Password",
    "First Name",
    "Last Name",
    "Street",
    "House Number",
    "Postal Code",
    "City",
    "Phone Number",
    "Simulated Time",
)


class Exporter:
    """Collects results while the run is going and writes them in one go."""

    def __init__(self) -> None:
        self._orders: list[OrderPlaced] = []
        self._accounts: list[AccountCreated] = []

    def __call__(self, event: Event) -> None:
        if isinstance(event, OrderPlaced):
            self._orders.append(event)
        elif isinstance(event, AccountCreated):
            self._accounts.append(event)

    def write(self, folder: Path) -> list[Path]:
        """Write both files, replacing those of an earlier run, and return their paths."""
        folder.mkdir(parents=True, exist_ok=True)
        orders = (
            (
                format_clock(order.at),
                order.number,
                order.product_code,
                f"{order.total_cents / 100:.2f}",
                order.quantity,
                order.email,
                order.payment_reference,
            )
            for order in self._orders
        )
        accounts = (
            (
                account.email,
                account.password,
                account.first_name,
                account.last_name,
                account.street,
                account.house_number,
                account.postal_code,
                account.city,
                account.phone,
                format_clock(account.at),
            )
            for account in self._accounts
        )
        return [
            _write_csv(folder / CHECKOUT_FILE, CHECKOUT_COLUMNS, orders),
            _write_csv(folder / ACCOUNT_FILE, ACCOUNT_COLUMNS, accounts),
        ]


def _write_csv(
    path: Path, columns: Sequence[str], rows: Iterable[Sequence[object]]
) -> Path:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)
    return path
