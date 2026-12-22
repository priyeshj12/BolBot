import csv

HEADER = ["Time", "Order Number", "Product Code", "Price", "Quantity", "Email", "Payment URL"]


def save_checkouts(orders, path):
    """Add the orders to the CSV file. Makes the file if it is not there yet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if is_new:
            writer.writerow(HEADER)
        for o in orders:
            price = f"{o.price / 100:.2f}"
            writer.writerow([o.time, o.number, o.product_code, price, o.quantity, o.email, o.payment_url or "AfterPay"])
