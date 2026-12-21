"""Runs one real thread per task, in an order that is the same on every run.

Threads normally race each other, which makes a run impossible to repeat. Here a thread only
runs while it holds the baton. When it waits for something, it hands the baton back and the
scheduler gives it to whoever is due next in simulated time. Ties are settled by the order in
which they were scheduled. Waiting is all a checkout bot does, so nothing is lost by this, and
shared data needs no locks because only the baton holder touches it.
"""

import heapq
from collections import deque
from collections.abc import Callable
from itertools import count
from threading import Event as Wakeup
from threading import Lock, Thread

from bolbot.engine.clock import Clock
from bolbot.errors import TaskStopped


class Signal:
    """Something workers can wait for, such as a restock or a solved captcha."""

    def __init__(self) -> None:
        self.waiting: list[Worker] = []


class Worker:
    """One task thread and the baton that lets it run."""

    def __init__(
        self, number: int, name: str, body: "Callable[[Worker], None]"
    ) -> None:
        self.number = number
        self.name = name
        self.body = body
        self.baton = Lock()
        self.baton.acquire()
        self.thread: Thread | None = None
        self.appointment = 0
        self.signalled = False
        self.cancelled = False
        self.done = False


class Scheduler:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self._returned = Lock()
        self._returned.acquire()
        self._order = count()
        self._agenda: list[tuple[float, int, int, Worker | Callable[[], None]]] = []
        self._workers: set[Worker] = set()
        self._inbox: deque[Callable[[], None]] = deque()
        self._wakeup = Wakeup()
        self._error: BaseException | None = None
        self._finished: Callable[[], bool] = lambda: False
        self._stopping = False

    # Called from the thread that holds the baton.

    def spawn(self, name: str, body: Callable[[Worker], None]) -> Worker:
        """Create a worker whose thread starts at the current simulated moment.

        The body still runs when the worker is cancelled before it started. Its first wait
        then raises TaskStopped, so it can always clean up in one place.
        """
        worker = Worker(next(self._order), name, body)
        self._workers.add(worker)
        self._make_appointment(worker, self.clock.now)
        return worker

    def call_later(self, delay: float, action: Callable[[], None]) -> None:
        moment = round(self.clock.now + delay, 3)
        heapq.heappush(self._agenda, (moment, next(self._order), 0, action))

    def sleep(self, worker: Worker, seconds: float) -> None:
        """Pause the calling worker for a number of simulated seconds."""
        self._make_appointment(worker, self.clock.now + seconds)
        self._hand_back(worker)

    def wait(self, worker: Worker, signal: Signal, timeout: float) -> bool:
        """Pause the calling worker until the signal. Return False after the timeout."""
        worker.signalled = False
        signal.waiting.append(worker)
        self._make_appointment(worker, self.clock.now + timeout)
        try:
            self._hand_back(worker)
        finally:
            if worker in signal.waiting:
                signal.waiting.remove(worker)
        return worker.signalled

    def notify(self, signal: Signal) -> None:
        """Wake every worker that waits for the signal, in the order they arrived."""
        waiting, signal.waiting = signal.waiting, []
        for worker in waiting:
            worker.signalled = True
            self._make_appointment(worker, self.clock.now)

    def cancel(self, worker: Worker) -> None:
        """Make the worker raise TaskStopped at the point where it is waiting."""
        if not worker.done and not worker.cancelled:
            worker.cancelled = True
            self._make_appointment(worker, self.clock.now)

    # Safe to call from any thread.

    def post(self, action: Callable[[], None]) -> None:
        """Queue an action from outside, such as a key press in the dashboard."""
        self._inbox.append(action)
        self._wakeup.set()

    # The main loop.

    def run(
        self,
        *,
        finished: Callable[[], bool] = lambda: False,
        keep_alive: bool = False,
    ) -> None:
        """Work through the agenda until it is empty or `finished()` says so.

        With `keep_alive` an empty agenda means waiting for `post()` instead of returning.
        """
        self._finished = finished
        try:
            while self._error is None:
                self._empty_inbox()
                self._drop_outdated()
                if finished():
                    break
                if self._agenda:
                    if self.clock.advance(self._agenda[0][0], self._wakeup):
                        self._run_next()
                elif keep_alive:
                    self.clock.idle(self._wakeup)
                elif not self._inbox:
                    break
        finally:
            self._stop_all()
        if self._error is not None:
            raise self._error

    def _empty_inbox(self) -> None:
        self._wakeup.clear()
        while self._inbox:
            self._inbox.popleft()()

    def _drop_outdated(self) -> None:
        while self._agenda and self._is_outdated(self._agenda[0]):
            heapq.heappop(self._agenda)

    @staticmethod
    def _is_outdated(
        entry: tuple[float, int, int, Worker | Callable[[], None]],
    ) -> bool:
        _, _, appointment, target = entry
        return isinstance(target, Worker) and (
            target.done or appointment != target.appointment
        )

    def _run_next(self) -> None:
        _, _, _, target = heapq.heappop(self._agenda)
        if isinstance(target, Worker):
            self._give_baton(target)
        else:
            target()

    def _make_appointment(self, worker: Worker, moment: float) -> None:
        """Schedule a worker. Any earlier appointment it had becomes outdated."""
        worker.appointment += 1
        entry = (round(moment, 3), next(self._order), worker.appointment, worker)
        heapq.heappush(self._agenda, entry)

    def _give_baton(self, worker: Worker) -> None:
        if worker.thread is None:
            worker.thread = Thread(
                target=self._thread_main, args=(worker,), name=worker.name, daemon=True
            )
            worker.thread.start()
        worker.baton.release()
        self._returned.acquire()

    def _hand_back(self, worker: Worker) -> None:
        """Let others run until this worker is due again."""
        successor = self._successor()
        if successor is None:
            self._returned.release()
        elif successor is not worker:
            successor.baton.release()
        if successor is not worker:
            worker.baton.acquire()
        if worker.cancelled:
            raise TaskStopped("stopped")

    def _successor(self) -> Worker | None:
        """Shortcut at full speed: the worker that can go next without the main loop.

        Switching threads is the most expensive thing this program does. Passing the baton
        directly saves one switch, and saves both when the same worker is due again.
        """
        if self.clock.speed is not None or self._stopping or self._inbox:
            return None
        self._drop_outdated()
        if self._finished() or not self._agenda:
            return None
        moment, _, _, target = self._agenda[0]
        if not isinstance(target, Worker) or target.thread is None:
            return None
        heapq.heappop(self._agenda)
        self.clock.advance(moment, self._wakeup)
        return target

    def _thread_main(self, worker: Worker) -> None:
        worker.baton.acquire()
        try:
            worker.body(worker)
        except TaskStopped:
            pass
        except BaseException as problem:
            self._error = self._error or problem
        finally:
            worker.done = True
            self._workers.remove(worker)
            self._returned.release()

    def _stop_all(self) -> None:
        """Stop every worker, so that no thread outlives the run."""
        self._stopping = True
        for worker in sorted(self._workers, key=lambda worker: worker.number):
            worker.cancelled = True
            while not worker.done:
                self._give_baton(worker)
            if worker.thread is not None:
                worker.thread.join()
