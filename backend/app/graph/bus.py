"""Bus d'événements en mémoire : les agents publient, l'API les diffuse en SSE vers l'UI."""
from __future__ import annotations

import threading
import time
from collections import defaultdict


class EventBus:
    def __init__(self):
        self._events: dict[str, list[dict]] = defaultdict(list)
        self._lock = threading.Lock()

    def emit(self, run_id: str, etype: str, agent: str | None = None, message: str = "", **data) -> dict:
        with self._lock:
            evt = {"seq": len(self._events[run_id]) + 1, "ts": time.time(), "type": etype,
                   "agent": agent, "message": message, "data": data}
            self._events[run_id].append(evt)
        return evt

    def get(self, run_id: str, after: int = 0) -> list[dict]:
        with self._lock:
            return self._events[run_id][after:]
