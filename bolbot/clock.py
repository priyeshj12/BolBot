"""Simulated time for the task threads.

Every task has its own thread, but only one thread runs at a time. A thread that
sleeps hands over to whoever has to wake up first. That way a run with the same seed
always gives the same result, and at max speed nobody really has to wait.
"""
import heapq
import threading
import time
from itertools import count


class Stopped(Exception):
    """Raised inside a thread when the run is stopped."""


class Clock:
    def __init__(self, speed=1.0):
        self.now = 0.0
        self.speed = speed  # 1 is real time, None is as fast as possible
        self.stopped = False
        self.error = None
        self._agenda = []  # (time, order, baton) of everyone who sleeps
        self._parked = {}  # batons of everyone who waits for something else
        self._order = count()
        self._started = 0.0
        self._interrupt = threading.Event()
        self._finished = threading.Event()

    def start_thread(self, target, *args, delay=0.0):
        baton = self._new_baton()

        def body():
            baton.acquire()
            try:
                target(*args)
            except Stopped:
                pass
            except Exception as error:
                self.error = error
                self.stop()
            finally:
                self._wake_next()

        self._plan(delay, baton)
        threading.Thread(target=body, daemon=True).start()

    def run(self):
        """Run all threads until the last one is done."""
        self._started = time.perf_counter()
        self._wake_next()
        while not self._finished.wait(0.2):  # short waits, so ctrl+c works on Windows
            pass
        if self.error:
            raise self.error

    def stop(self):
        self.stopped = True
        self._interrupt.set()

    def sleep(self, seconds):
        if self.stopped:
            raise Stopped
        baton = self._new_baton()
        self._plan(seconds, baton)
        self._hand_over(baton)

    def wait_in(self, queue):
        """Wait until someone calls wake() with the same queue."""
        if self.stopped:
            raise Stopped
        baton = self._new_baton()
        queue.append(baton)
        self._parked[baton] = True
        self._hand_over(baton)

    def wake(self, queue, amount=None):
        """Wake everyone in the queue, or only the first few."""
        for baton in queue[:amount]:
            if self._parked.pop(baton, False):
                self._plan(0, baton)
        del queue[:amount]

    @staticmethod
    def _new_baton():
        baton = threading.Lock()
        baton.acquire()
        return baton

    def _plan(self, seconds, baton):
        heapq.heappush(self._agenda, (round(self.now + seconds, 3), next(self._order), baton))

    def _hand_over(self, baton):
        self._wake_next()
        baton.acquire()
        if self.stopped:
            raise Stopped

    def _wake_next(self):
        if not self._agenda and self._parked:
            # Only happens after a stop: nobody is left to wake the others.
            self.stopped = True
            for baton in self._parked:
                self._plan(0, baton)
            self._parked.clear()
        if not self._agenda:
            self._finished.set()
            return
        moment, _, baton = heapq.heappop(self._agenda)
        if self.speed and not self.stopped:
            left = self._started + moment / self.speed - time.perf_counter()
            if left > 0:
                self._interrupt.wait(left)
        if not self.stopped:
            self.now = moment
        baton.release()
