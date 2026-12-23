"""Service d'exécution : lance le graphe dans un thread, gère pause/reprise humaine, expose des instantanés."""
from __future__ import annotations

import threading
import time
import uuid

from langgraph.types import Command

from app.graph.bus import EventBus


class RunNotFound(KeyError):
    pass


class RunConflict(RuntimeError):
    pass


class RunService:
    def __init__(self, graph, bus: EventBus):
        self.graph, self.bus = graph, bus
        self.runs: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _cfg(self, run_id: str) -> dict:
        return {"configurable": {"thread_id": run_id}}

    def start(self, source: str, title: str = "Untitled", policy: str | None = None) -> str:
        run_id = uuid.uuid4().hex[:8]
        self.runs[run_id] = {"id": run_id, "title": title, "status": "running", "created_at": time.time()}
        self.bus.emit(run_id, "run_started", "system", f"Run {run_id} started")
        init = {"run_id": run_id, "title": title, "source": source, **({"policy": policy} if policy else {})}
        threading.Thread(target=self._drive, args=(run_id, init), daemon=True).start()
        return run_id

    def review(self, run_id: str, decision: dict) -> None:
        with self._lock:
            run = self.runs.get(run_id)
            if not run:
                raise RunNotFound(run_id)
            if run["status"] != "waiting_review":
                raise RunConflict(f"Run is {run['status']}, not waiting for review.")
            run["status"] = "running"
        threading.Thread(target=self._drive, args=(run_id, Command(resume=decision)), daemon=True).start()

    def _drive(self, run_id: str, payload) -> None:
        run = self.runs[run_id]
        try:
            for _ in self.graph.stream(payload, self._cfg(run_id), stream_mode="updates"):
                pass
            state = self.graph.get_state(self._cfg(run_id))
            run["status"] = "waiting_review" if self._pending(state) else state.values.get("status", "completed")
            if run["status"] == "invalid_model":
                self.bus.emit(run_id, "run_failed", "system", "The diagram has structural errors: fix it and run again.")
        except Exception as exc:  # noqa: BLE001 — on remonte l'erreur à l'UI au lieu de tuer le thread en silence
            run["status"] = "failed"
            self.bus.emit(run_id, "run_failed", "system", f"{type(exc).__name__}: {exc}")

    @staticmethod
    def _pending(state):
        return [i.value for t in state.tasks for i in t.interrupts]

    def snapshot(self, run_id: str) -> dict:
        run = self.runs.get(run_id)
        if not run:
            raise RunNotFound(run_id)
        state = self.graph.get_state(self._cfg(run_id))
        v = state.values or {}
        pending = self._pending(state)
        return {**run, "model": v.get("model"), "model_issues": v.get("model_issues", []),
                "requirements": v.get("requirements", []), "validation_issues": v.get("validation_issues", []),
                "trace": v.get("trace", []), "memories": v.get("memories", []),
                "verification": v.get("verification"), "adversary": v.get("adversary", []),
                "gate_reasons": v.get("gate_reasons", []), "auto": v.get("auto", False), "policy": v.get("policy"),
                "pending_review": pending[0] if pending else None}
