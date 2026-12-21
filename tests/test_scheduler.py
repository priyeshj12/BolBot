import threading
import time

import pytest

from bolbot.engine.clock import Clock
from bolbot.engine.scheduler import Scheduler, Signal, Worker


def fresh(speed: float | None = None) -> Scheduler:
    return Scheduler(Clock(speed))


def test_workers_run_in_simulated_order_on_their_own_threads() -> None:
    scheduler = fresh()
    log: list[tuple[float, str]] = []
    threads = set()

    def body(worker: Worker, pause: float) -> None:
        for _ in range(2):
            scheduler.sleep(worker, pause)
            log.append((scheduler.clock.now, worker.name))
            threads.add(threading.get_ident())

    scheduler.spawn("slow", lambda worker: body(worker, 3))
    scheduler.spawn("fast", lambda worker: body(worker, 1))
    scheduler.run()
    assert log == [(1, "fast"), (2, "fast"), (3, "slow"), (6, "slow")]
    assert len(threads) == 2


def test_signal_wakes_everyone_and_timeouts_return_false() -> None:
    scheduler = fresh()
    signal = Signal()
    results: dict[str, tuple[bool, float]] = {}

    def body(worker: Worker, timeout: float) -> None:
        woken = scheduler.wait(worker, signal, timeout)
        results[worker.name] = (woken, scheduler.clock.now)

    scheduler.spawn("patient", lambda worker: body(worker, 60))
    scheduler.spawn("hasty", lambda worker: body(worker, 2))
    scheduler.call_later(5, lambda: scheduler.notify(signal))
    scheduler.run()
    assert results == {"hasty": (False, 2), "patient": (True, 5)}
    assert signal.waiting == []


def test_cancel_interrupts_a_wait_immediately() -> None:
    scheduler = fresh()
    ended: list[float] = []

    def body(worker: Worker) -> None:
        try:
            scheduler.sleep(worker, 1000)
        finally:
            ended.append(scheduler.clock.now)

    worker = scheduler.spawn("sleeper", body)
    scheduler.call_later(4, lambda: scheduler.cancel(worker))
    scheduler.run()
    assert ended == [4]
    assert worker.done


def test_no_thread_outlives_the_run() -> None:
    scheduler = fresh()
    workers = [
        scheduler.spawn(f"W{n}", lambda worker: scheduler.sleep(worker, 1000))
        for n in range(20)
    ]
    scheduler.run(finished=lambda: scheduler.clock.now >= 1)
    scheduler.call_later(1, lambda: None)
    assert all(worker.done for worker in workers)
    assert not [t for t in threading.enumerate() if t.name.startswith("W")]


def test_a_bug_in_a_worker_is_not_swallowed() -> None:
    scheduler = fresh()

    def body(worker: Worker) -> None:
        raise ZeroDivisionError

    scheduler.spawn("broken", body)
    with pytest.raises(ZeroDivisionError):
        scheduler.run()


def test_posted_actions_interrupt_real_waiting() -> None:
    scheduler = fresh(speed=1.0)
    stop: list[bool] = []
    scheduler.call_later(3600, lambda: None)
    threading.Timer(0.05, lambda: scheduler.post(lambda: stop.append(True))).start()
    started = time.perf_counter()
    scheduler.run(finished=lambda: bool(stop), keep_alive=True)
    assert time.perf_counter() - started < 5
    assert 0 < scheduler.clock.now < 5


def test_speed_scales_real_time() -> None:
    scheduler = fresh(speed=100.0)
    scheduler.call_later(10, lambda: None)
    started = time.perf_counter()
    scheduler.run()
    assert 0.09 <= time.perf_counter() - started < 2
    assert scheduler.clock.now == 10
