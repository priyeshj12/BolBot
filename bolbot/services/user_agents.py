"""Simulated user agent rotation: one invented identity per session.

The original sent a random agent with some requests and a hardcoded one with others. Here a
session keeps the same agent for every request.
"""

from random import Random
from typing import Final

USER_AGENTS: Final = (
    "BolBotSimulation/2.0 (Windows)",
    "BolBotSimulation/2.0 (macOS)",
    "BolBotSimulation/2.0 (Linux)",
    "BolBotSimulation/2.0 (Android)",
)


def pick_user_agent(rng: Random) -> str:
    return rng.choice(USER_AGENTS)
