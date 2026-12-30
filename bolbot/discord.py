from bolbot import endpoints
from bolbot.console import format_price
from bolbot.errors import SiteError


def make_webhook(order):
    payment = f"[Click to pay]({order.payment_url})" if order.payment_url else "Paid with AfterPay"
    fields = [
        ("Order Number", order.number),
        ("Product Code", order.product_code),
        ("Price", format_price(order.price)),
        ("Quantity", str(order.quantity)),
        ("Email", order.email),
        ("Payment", payment),
        ("Product URL", f"[Click to see]({order.product_url})"),
        ("Mode", order.mode),
        ("Checkout Time", f"{order.checkout_time:.2f} sec"),
    ]
    return {
        "username": "BolBot",
        "avatar_url": endpoints.DISCORD_AVATAR_IMAGE,
        "embeds": [
            {
                "title": "New order logged!",
                "color": 5814783,
                "fields": [{"name": name, "value": value, "inline": True} for name, value in fields],
                "footer": {"text": f"Sent at {order.time}", "icon_url": endpoints.DISCORD_FOOTER_IMAGE},
            }
        ],
    }


def send_webhook(url, order):
    import requests  # slow to load, so only when there is something to send

    try:
        response = requests.post(url, json=make_webhook(order), timeout=10)
    except requests.RequestException as error:
        # Only the type, the full text has the webhook URL in it
        raise SiteError(type(error).__name__) from None
    if response.status_code == 429:
        raise SiteError("rate limited")
    if not response.ok:
        raise SiteError(f"status {response.status_code}")
