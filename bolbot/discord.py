"""The Discord webhook of the old bot. It only gets made, there is no code to send it."""
from bolbot import endpoints
from bolbot.console import format_price, format_time


def make_webhook(order):
    fields = [
        ("Order Number", order.number),
        ("Product Code", order.product_code),
        ("Price", format_price(order.total)),
        ("Quantity", str(order.quantity)),
        ("Email", order.email),
        ("Payment", order.method),
        ("Product URL", order.url),
        ("Mode", order.mode),
        ("Checkout Time", f"{order.checkout_time:.2f} sec"),
    ]
    return {
        "username": "BolBot (SIMULATION)",
        "avatar_url": endpoints.DISCORD_AVATAR_IMAGE,
        "embeds": [
            {
                "title": "New order logged!",
                "color": 5814783,
                "fields": [{"name": name, "value": value, "inline": True} for name, value in fields],
                "footer": {
                    "text": f"Made at {format_time(order.time)}, not sent",
                    "icon_url": endpoints.DISCORD_FOOTER_IMAGE,
                },
            }
        ],
    }


def preview(webhook):
    embed = webhook["embeds"][0]
    lines = [webhook["username"], embed["title"]]
    lines += [f"  {field['name'] + ':':<15}{field['value']}" for field in embed["fields"]]
    lines.append(embed["footer"]["text"])
    return lines
