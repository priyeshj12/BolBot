"""Both clocks have to do the same: the real one and the simulated one of the demo."""
import threading
import time

import pytest

from bolbot.clock import Clock
from demo.clock import SimulatedClock


@pytest.fixture(params=[Clock, SimulatedClock])
def clock(request):
    return request.param()


def test_order_and_delay(clock):
    log = []

    def body(name, pause):
        clock.sleep(pause)
        log.append(name)

    # Big gaps, because real threads can wake up late on a busy computer
    clock.start_thread(body, "last", 1.5)
    clock.start_thread(body, "first", 0.1)
    clock.start_thread(body, "second", 0.1, delay=0.6)
    clock.run()
    assert log == ["first", "second", "last"]


def test_wake_a_queue(clock):
    queue, log = [], []

    def waiter(name):
        clock.wait(clock.join_queue(queue))
        log.append(name)

    def waker():
        clock.sleep(0.2)
        assert log == []
        clock.wake(queue)

    for name in "abc":
        clock.start_thread(waiter, name)
    clock.start_thread(waker)
    clock.run()
    assert sorted(log) == ["a", "b", "c"]
    assert queue == []


def test_stop(clock):
    clock.start_thread(clock.sleep, 1000)
    clock.start_thread(lambda: clock.wait(clock.join_queue([])))
    threading.Timer(0.1, clock.stop).start()
    started = time.perf_counter()
    clock.run()
    assert time.perf_counter() - started < 5


def test_simulated_clock_does_not_wait():
    clock = SimulatedClock(speed=None)
    clock.start_thread(clock.sleep, 3600)
    started = time.perf_counter()
    clock.run()
    assert time.perf_counter() - started < 2
    assert clock.now == 3600
    assert clock.time() == "11:00:00.000"


def test_simulated_clock_does_not_hide_bugs():
    clock = SimulatedClock(speed=None)
    clock.start_thread(lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        clock.run()
