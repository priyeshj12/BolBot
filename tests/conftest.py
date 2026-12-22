import socket

import pytest

from bolbot.stats import Stats
from demo.release import load_demo_config, load_scenario, make_demo_release


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No test is allowed to go online."""

    def refuse(*args, **kwargs):
        raise AssertionError("Tried to go online")

    for name in ("connect", "connect_ex", "sendto", "bind"):
        monkeypatch.setattr(socket.socket, name, refuse)
    for name in ("create_connection", "getaddrinfo", "gethostbyname"):
        monkeypatch.setattr(socket, name, refuse)


@pytest.fixture
def config():
    return load_demo_config()


@pytest.fixture
def make_release(config):
    """The real tasks in a fake shop, without waiting. The log is in release.lines."""

    def make(scenario="hyped_release", seed=1):
        lines = []
        release = make_demo_release(config, Stats(), load_scenario(scenario), seed, None, lines.append)
        release.lines = lines
        return release

    return make
