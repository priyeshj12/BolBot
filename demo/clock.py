"""Simulated time, to replace the real clock in the demo and the tests.

Every task has its own thread, but only one thread runs at a time. A thread that
sleeps hands over to whoever has to wake up first. That way a run with the same seed
always gives the same result, and at max speed nobody really has to wait.
"""
import heapq
import threading
import time
from itertools import count

from bolbot.clock import Stopped

START = 10 * 60 * 60  # the simulated clock starts at 10:00:00


class SimulatedClock:
    def __init__(self, speed=1.0):
        self.now = 0.0
        self.speed = speed  # 1 is real time, None is as fast as possible
        self.stopped = False
        self.error = None
        self._agenda = []  # (time, order, baton) of everyone who sleeps
        self._parked = {}  # batons of everyone who waits for something else
        self._paying = []  # threads that go on after a stop
        self._order = count()
        self._started = 0.0
        self._interrupt = threading.Event()
        self._finished = threading.Event()

    def time(self):
        milliseconds = round((START + self.now) * 1000)
        minutes, milliseconds = divmod(milliseconds, 60000)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02d}:{minutes:02d}:{milliseconds // 1000:02d}.{milliseconds % 1000:03d}"

    def date_time(self):
        return f"2025-01-01 {self.time()[:8]}"

    def start_thread(self, target, *args, delay=0.0):
        baton = self._new_baton()

        def body():
            baton.acquire()
            try:
                self.check_stop()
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

    def check_stop(self):
        if self.stopped and threading.current_thread() not in self._paying:
            raise Stopped

    def must_finish(self):
        self.check_stop()
        self._paying.append(threading.current_thread())

    def sleep(self, seconds):
        self.check_stop()
        baton = self._new_baton()
        self._plan(seconds, baton)
        self._hand_over(baton)

    def join_queue(self, queue):
        baton = self._new_baton()
        queue.append(baton)
        self._parked[baton] = True
        return baton

    def wait(self, baton):
        self._hand_over(baton)

    def wake(self, queue):
        for baton in queue:
            if self._parked.pop(baton, False):
                self._plan(0, baton)
        queue.clear()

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
        self.check_stop()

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
        # After a stop the time stands still, so a payment that has to finish does that at once
        if self.speed and not self.stopped:
            left = self._started + moment / self.speed - time.perf_counter()
            if left > 0:
                self._interrupt.wait(left)
        if not self.stopped:
            self.now = moment
        baton.release()
