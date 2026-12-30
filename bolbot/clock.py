import threading
import time
from datetime import datetime

STOP_PATIENCE = 0.5  # seconds a thread gets to end by itself after a stop


class Stopped(Exception):
    """Raised inside a thread when the tasks are stopped."""


class Clock:
    """Starts the threads. All waiting goes through here, so ctrl+c can stop every task."""

    def __init__(self):
        self.stopped = False
        self._stop = threading.Event()
        self._threads = []
        self._paying = []  # threads that a stop has to wait for

    @property
    def now(self):
        return time.monotonic()

    def time(self):
        return datetime.now().strftime("%H:%M:%S.%f")[:-3]

    def date_time(self):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def start_thread(self, target, *args, delay=0.0):
        def body():
            try:
                self.sleep(delay)
                target(*args)
            except Stopped:
                pass

        thread = threading.Thread(target=body, daemon=True)
        self._threads.append(thread)
        thread.start()

    def run(self):
        """Wait until all threads are done, also the ones that start later.

        After a stop a thread can still hang in a request. It is left behind, and check_stop() ends it
        when its request is done. Only a payment is always waited for.
        """
        while is_busy(self._threads) and not self.stopped:
            time.sleep(0.1)
        give_up_at = self.now + STOP_PATIENCE
        while is_busy(self._threads) and self.now < give_up_at:
            time.sleep(0.05)
        while is_busy(self._paying):
            time.sleep(0.1)

    def stop(self):
        self.stopped = True
        self._stop.set()

    def check_stop(self):
        """Ends this thread when the tasks are stopped. Called before every request and every line in the log."""
        if self.stopped and threading.current_thread() not in self._paying:
            raise Stopped

    def must_finish(self):
        """For a payment. Ends this thread when the tasks are stopped, but after this call a stop waits for it."""
        self._paying.append(threading.current_thread())  # before the check, or run() could just miss it
        if self.stopped:
            raise Stopped

    def sleep(self, seconds):
        if threading.current_thread() in self._paying:
            time.sleep(seconds)
        elif self._stop.wait(seconds):
            raise Stopped

    def join_queue(self, queue):
        """Take a place in a queue. Use wait() after this."""
        ticket = threading.Event()
        queue.append(ticket)
        return ticket

    def wait(self, ticket):
        while not ticket.wait(0.2):
            if self.stopped:
                raise Stopped

    def wake(self, queue):
        for ticket in queue:
            ticket.set()
        queue.clear()


def is_busy(threads):
    return any(thread.is_alive() for thread in threads)
