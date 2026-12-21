import threading
import time

import pytest

from bolbot.clock import Clock


def test_threads_run_in_order_of_time():
    clock = Clock(speed=None)
    log = []

    def body(name, pause):
        for _ in range(2):
            clock.sleep(pause)
            log.append((clock.now, name))

    clock.start_thread(body, "slow", 3)
    clock.start_thread(body, "fast", 1)
    clock.run()
    assert log == [(1, "fast"), (2, "fast"), (3, "slow"), (6, "slow")]


def test_wake_a_queue():
    clock = Clock(speed=None)
    queue, log = [], []

    def waiter(name):
        clock.wait_in(queue)
        log.append((clock.now, name))

    def waker():
        clock.sleep(5)
        clock.wake(queue, 1)
        clock.sleep(5)
        clock.wake(queue)

    for name in "abc":
        clock.start_thread(waiter, name)
    clock.start_thread(waker)
    clock.run()
    assert log == [(5, "a"), (10, "b"), (10, "c")]


def test_stop_ends_sleeping_and_waiting_threads():
    clock = Clock(speed=1.0)
    clock.start_thread(clock.sleep, 1000)
    clock.start_thread(clock.wait_in, [])
    threading.Timer(0.1, clock.stop).start()
    started = time.perf_counter()
    clock.run()
    assert time.perf_counter() - started < 5
    assert clock.now < 1000


def test_speed():
    clock = Clock(speed=100)
    clock.start_thread(clock.sleep, 10)
    started = time.perf_counter()
    clock.run()
    assert 0.09 < time.perf_counter() - started < 3


def test_bugs_are_not_hidden():
    clock = Clock(speed=None)
    clock.start_thread(lambda: 1 / 0)
    clock.start_thread(clock.sleep, 10)
    with pytest.raises(ZeroDivisionError):
        clock.run()
