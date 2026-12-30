"""What a shop gives to the tasks. In its own file, because shop.py is slow to load."""
from collections import namedtuple

SHOP = "bol.com"

Offer = namedtuple("Offer", "seller uid")
PaymentPlan = namedtuple("PaymentPlan", "id order_hash price")


def find_shop_offer(offers):
    """The offer of the shop itself. The name has to match completely, "Bolder Deals" is not it."""
    for offer in offers:
        if offer.seller.lower() == SHOP:
            return offer
    return None
