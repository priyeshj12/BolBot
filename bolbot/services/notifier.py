"""Builds the Discord message of the original bot, as a preview that is never sent."""

from typing import Any, Final

from bolbot import endpoints
from bolbot.models import Mode, Order, format_clock, format_price

EMBED_COLOUR: Final = 5814783
MODE_LABELS: Final = {Mode.SAFE: "Normal", Mode.SURPRISE: "Surprise"}


def build_notification(order: Order, product_url: str, now: float) -> dict[str, Any]:
    """Return the webhook payload. The image URLs are plain text and never loaded."""
    cells = (
        ("Order Number", order.number, True),
        ("Product Code", order.product.code, True),
        ("Price", format_price(order.product.price_cents), True),
        ("Quantity", str(order.quantity), True),
        ("Email", order.email, False),
        ("Payment", f"{order.method} {order.payment_reference}", False),
        ("Product URL", product_url, True),
        ("Mode", MODE_LABELS[order.mode], True),
    )
    return {
        "username": "BolBot Payment Bot (SIMULATION)",
        "avatar_url": endpoints.DISCORD_AVATAR_IMAGE,
        "embeds": [
            {
                "title": "New order logged",
                "color": EMBED_COLOUR,
                "fields": [
                    {"name": name, "value": value, "inline": inline}
                    for name, value, inline in cells
                ],
                "footer": {
                    "text": f"Simulated at {format_clock(now)}, never sent",
                    "icon_url": endpoints.DISCORD_FOOTER_IMAGE,
                },
            }
        ],
    }
