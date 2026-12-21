"""Saves results to CSV, with the same file names as the old bot."""
import csv

from bolbot.config import ROOT
from bolbot.console import format_time

OUTPUT = ROOT / "output"


def append_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if is_new:
            writer.writerow(header)
        writer.writerows(rows)


def save_checkouts(orders, folder=OUTPUT):
    header = ["Time", "Order Number", "Product Code", "Total", "Quantity", "Email", "Payment"]
    append_csv(
        folder / "successful_checkouts.csv",
        header,
        [
            [format_time(o.time), o.number, o.product_code, f"{o.total / 100:.2f}", o.quantity, o.email, o.method]
            for o in orders
        ],
    )


def save_accounts(accounts, folder=OUTPUT):
    header = ["Email", "Password", "First Name", "Last Name", "Street", "House Number", "Postal Code", "City", "Phone"]
    append_csv(
        folder / "generated_accounts.csv",
        header,
        [account._replace(password="********") for account in accounts],
    )
