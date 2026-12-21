import pytest

from bolbot.config import load_config, load_scenario
from bolbot.release import Release
from bolbot.stats import Stats


@pytest.fixture
def config():
    return load_config()


@pytest.fixture
def make_release(config):
    """Makes a release that never waits and keeps its log in release.lines."""

    def make(scenario="hyped_release", seed=1, debug=False, speed=None):
        config.settings["debug"] = debug
        lines = []
        release = Release(config, load_scenario(scenario), Stats(), seed, speed, lines.append)
        release.lines = lines
        return release

    return make
