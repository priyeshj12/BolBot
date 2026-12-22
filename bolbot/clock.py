import threading
import time
from datetime import datetime


class Stopped(Exception):
    """Raised inside a thread when the tasks are stopped."""


class Clock:
    """Starts the threads. All waiting goes through here, so ctrl+c can stop every task."""

    def __init__(self):
        self.stopped = False
        self._stop = threading.Event()
        self._threads = []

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
        """Wait until all threads are done, also the ones that start later."""
        while any(thread.is_alive() for thread in self._threads):
            time.sleep(0.1)

    def stop(self):
        self.stopped = True
        self._stop.set()

    def sleep(self, seconds):
        if self._stop.wait(seconds):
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
