"""Seeded randomness.

Every task, proxy and product gets its own generator, derived from the run seed and a name.
Adding one task therefore never changes the luck of another.
"""

from hashlib import sha256
from random import Random


def derive(seed: int, *names: object) -> Random:
    """Return a generator that depends only on the seed and the given names."""
    key = "/".join([str(seed), *map(str, names)])
    return Random(int.from_bytes(sha256(key.encode()).digest()[:8]))
