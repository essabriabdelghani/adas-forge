"""Track admitted submissions and their child calls, even after a tool timeout."""
from __future__ import annotations

import contextvars
import threading
from collections.abc import Callable
from functools import wraps

_current: contextvars.ContextVar[Workers | None] = contextvars.ContextVar("workers", default=None)


class ServiceStopping(RuntimeError):
    pass


class Workers:
    def __init__(self, dispose: Callable[[], None] = lambda: None):
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self._active = 0
        self._stopping = False
        self._dispose = dispose

    @property
    def stopping(self) -> bool:
        with self._lock:
            return self._stopping

    def _enter(self, *, child=False):
        with self._lock:
            if self._stopping and not (child and self._active):
                raise ServiceStopping("Service is shutting down.")
            self._active += 1

    def _leave(self):
        with self._lock:
            self._active -= 1
            last = self._stopping and not self._active
        if last:
            self._finish()

    def _finish(self):
        try:
            self._dispose()
        finally:
            self._closed.set()

    def shutdown(self, timeout: float) -> bool:
        """Close admission. The last worker disposes shared handles if the grace period expires."""
        with self._lock:
            idle = not self._stopping and not self._active
            self._stopping = True
        if idle:
            self._finish()
        return self._closed.wait(timeout)


def admitted(method):
    """Reserve before any durable claim, so shutdown cannot strand a claimed job."""
    @wraps(method)
    def submit(self, *args, **kwargs):
        workers = self.workers
        workers._enter()
        token = _current.set(workers)
        try:
            return method(self, *args, **kwargs)
        finally:
            _current.reset(token)
            workers._leave()
    return submit


def spawn(target, *args):
    workers = _current.get()
    context = contextvars.copy_context()

    def execute():
        try:
            context.run(target, *args)
        finally:
            if workers:
                workers._leave()

    if workers:
        workers._enter(child=True)
    try:
        threading.Thread(target=execute, daemon=True).start()
    except BaseException:
        if workers:
            workers._leave()
        raise
