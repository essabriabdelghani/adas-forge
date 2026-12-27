"""Safe workflow errors and time bounds for calls that do not publish run state."""
from __future__ import annotations

import contextvars
import json
import re
import sqlite3
import threading
from concurrent.futures import Future

from pydantic import ValidationError

from app.datasets import DatasetError

MESSAGES = {
    "invalid_input": "Invalid workflow input or potentially sensitive content.",
    "dataset": "Project data failed validation. Check the selected clips, labels and result tables.",
    "llm_api": "Model request failed. Check provider configuration and availability.",
    "llm_output": "The model returned an invalid or incomplete proposal.",
    "tool": "A workflow tool failed. Inspect the failing stage before starting a new run.",
    "timeout": "An external call or tool exceeded its time limit.",
    "graph": "Workflow execution stopped unexpectedly.",
    "limit": "The maximum workflow step count was reached.",
    "state": "Invalid workflow state, transition or output.",
    "checkpoint": "Checkpoint unavailable or inconsistent. Verify the durable store.",
    "persistence": "Could not persist engineering history.",
    "engineering": "The deterministic engineering checks did not pass.",
}
ATTEMPT = contextvars.ContextVar("provider_attempt", default=1)
MODEL_CALL = contextvars.ContextVar("model_call", default=None)


class Failure(RuntimeError):
    def __init__(self, category: str, transient: bool = False, detail: str | None = None):
        self.category, self.transient = category, transient
        super().__init__(detail or MESSAGES[category])

    def info(self):
        return {"category": self.category, "message": str(self), "transient": self.transient}


def classify(exc: Exception, default: str = "graph") -> Failure:
    if isinstance(exc, Failure):
        return exc
    if isinstance(exc, DatasetError):
        return Failure("dataset", detail=str(exc))
    if isinstance(exc, (TimeoutError,)) or "timeout" in type(exc).__name__.lower():
        return Failure("timeout", True)
    if isinstance(exc, sqlite3.Error):
        return Failure("persistence")
    if isinstance(exc, ValidationError):
        return Failure("state")
    code = getattr(exc, "status_code", None)
    transient = isinstance(exc, ConnectionError) or type(exc).__name__ in {"APIConnectionError", "RateLimitError"}
    transient = transient or code in (408, 429, 500, 502, 503, 504)
    if default == "llm_api" and isinstance(code, int) and 400 <= code <= 599:
        return Failure(default, transient, detail=f"Model request failed (HTTP {int(code)}).")
    return Failure(default, transient)


# Do not serialize provider exceptions, credentials or settings in LangGraph writes.
_SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|://[^/\s:@]+:[^/\s@]+@|"
    r"(?:api[_-]?key|password|secret|access[_-]?token|authorization|client_secret)[\"']?\s*[:=]\s*\S+|"
    r"bearer\s+\S+|(?:sk-|gsk_|gh[pousr]_|github_pat_|AIza|AKIA)[A-Za-z0-9_\-]{12,}", re.I)


def guard(value) -> None:
    if _SECRET.search(json.dumps(value, ensure_ascii=False, allow_nan=False, default=str)):
        raise Failure("invalid_input")


# Backends can disregard a timeout. Bound outstanding work, discard late results and
# never run evidence writes, interrupt(), or graph transitions in these threads.
_slots = threading.BoundedSemaphore(12)


def bounded(fn, seconds: float):
    if not _slots.acquire(blocking=False):
        raise Failure("timeout")
    future = Future()
    context = contextvars.copy_context()

    def invoke():
        try:
            future.set_result(context.run(fn))
        except Exception as exc:
            future.set_exception(exc)
        finally:
            _slots.release()

    try:
        threading.Thread(target=invoke, daemon=True).start()
    except Exception:
        _slots.release()
        raise
    return future.result(timeout=seconds)
