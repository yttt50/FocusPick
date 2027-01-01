"""Cancellable serial queues. Stale callbacks never update a new selection or photo group."""

import threading
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Qt, Signal, Slot

from .analysis import Canceled


class Ticket:
    def __init__(self, runner, lane, finished, failed, progress):
        self.runner, self.lane = runner, lane
        self.done, self.failed, self.progress = finished, failed, progress
        self.stop = threading.Event()

    def check(self):
        if self.stop.is_set():
            raise Canceled()

    def report(self, *values):
        self.check()
        self.runner.event.emit(self, "progress", values)

    def run(self, func):
        try:
            self.check()
            result = func(self)
            self.check()
        except Canceled:
            return
        except Exception as exc:
            if not self.stop.is_set():
                self.runner.event.emit(self, "failed", (exc,))
        else:
            self.runner.event.emit(self, "done", (result,))


class Jobs(QObject):
    event = Signal(object, str, object)

    def __init__(self):
        super().__init__()
        self.pools = {}
        self.current = {}
        self.closing = False
        self.event.connect(self.receive, Qt.QueuedConnection)

    @Slot(object, str, object)
    def receive(self, ticket, action, data):
        if self.closing or self.current.get(ticket.lane) is not ticket:
            return
        if action != "progress":
            self.current.pop(ticket.lane, None)
        cb = getattr(ticket, action)
        if cb:
            cb(*data)

    def cancel(self, *lanes):
        for lane in lanes:
            ticket = self.current.pop(lane, None)
            if ticket:
                ticket.stop.set()

    def start(self, lane, func, done=None, failed=None, progress=None):
        if self.closing:
            return
        self.cancel(lane)
        if lane not in self.pools:
            self.pools[lane] = ThreadPoolExecutor(1, thread_name_prefix=lane)
        job = Ticket(self, lane, done, failed, progress)
        self.current[lane] = job
        self.pools[lane].submit(job.run, func)

    def shutdown(self):
        self.closing = True
        self.cancel(*list(self.current))
        for pool in self.pools.values():
            pool.shutdown(wait=False, cancel_futures=True)
