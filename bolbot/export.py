import csv
import os

HEADER = ["Time", "Order Number", "Product Code", "Price", "Quantity", "Email", "Payment URL"]


def save_checkouts(orders, path):
    """Add the orders to the CSV file. Makes the file if it is not there yet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    file = path.open("a", newline="", encoding="utf-8")
    size = file.tell()
    try:
        with file:
            writer = csv.writer(file)
            if not size:
                writer.writerow(HEADER)
            for o in orders:
                price = f"{o.price / 100:.2f}"
                payment = o.payment_url or "AfterPay"
                writer.writerow([o.time, o.number, o.product_code, price, o.quantity, o.email, payment])
    except OSError:
        os.truncate(path, size)  # a full disk can leave half an order behind
        raise
