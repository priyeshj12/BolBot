"""The shelves of the simulated store. Every product is invented."""

from dataclasses import dataclass

from bolbot.errors import SoldOut
from bolbot.models import Product
from bolbot.sim.rng import derive

_ADJECTIVES = ("Starlight", "Pocket", "Midnight", "Golden", "Retro", "Neon")
_SERIES = ("Critters", "Dragons", "Racers", "Robots", "Wizards", "Explorers")
_KINDS = ("Trainer Box", "Card Tin", "Booster Bundle", "Figure Set", "Console Pack")


@dataclass(slots=True)
class Shelf:
    """Current stock and price of one product, plus totals for checking the books."""

    code: str
    name: str
    price_cents: int
    stock: int = 0
    delivered: int = 0
    sold_to_rivals: int = 0

    @property
    def product(self) -> Product:
        return Product(self.code, self.name, self.price_cents)

    def deliver(self, units: int) -> None:
        self.stock += units
        self.delivered += units

    def reserve(self, units: int) -> None:
        if units > self.stock:
            raise SoldOut
        self.stock -= units

    def put_back(self, units: int) -> None:
        self.stock += units

    def sell_to_rival(self) -> None:
        """Another simulated shopper buys one, if there is anything left."""
        if self.stock:
            self.stock -= 1
            self.sold_to_rivals += 1


class Catalog:
    def __init__(self, products: tuple[Product, ...], *, seed: int) -> None:
        self._seed = seed
        self._shelves = {
            product.code: Shelf(product.code, product.name, product.price_cents)
            for product in products
        }

    def __contains__(self, code: str) -> bool:
        return code in self._shelves

    @property
    def shelves(self) -> tuple[Shelf, ...]:
        return tuple(self._shelves.values())

    def shelf(self, code: str) -> Shelf:
        """Return the shelf for a product code, inventing a product if it is unknown."""
        if code not in self._shelves:
            rng = derive(self._seed, "product", code)
            name = " ".join(map(rng.choice, (_ADJECTIVES, _SERIES, _KINDS)))
            self._shelves[code] = Shelf(code, name, rng.randrange(1999, 9999, 500))
        return self._shelves[code]
