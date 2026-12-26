"""Drive LangGraph and publish stable, transactionally reviewed snapshots."""
from __future__ import annotations

import threading
import time
import uuid

from langgraph.types import Command

from app.domain.models import Requirement, ReviewDecision
from app.domain.revisions import assign_identities
from app.engineering import EngineeringStore, RunConflict
from app.graph.bus import EventBus
from app.memory.long_term import MemoryStore


class RunService:
    def __init__(self, graph, bus: EventBus, history: EngineeringStore, memory: MemoryStore):
        self.graph, self.bus, self.history, self.memory = graph, bus, history, memory
        self.runs: dict[str, dict] = {}  # local worker progress only

    def _cfg(self, run_id: str) -> dict:
        return {"configurable": {"thread_id": run_id}}

    def start(self, source: str, title: str = "Untitled", policy: str | None = None) -> str:
        run_id = uuid.uuid4().hex
        snap = {"id": run_id, "title": title, "status": "running", "created_at": time.time(),
                "revision": 0, "model": None, "model_issues": [], "requirements": [], "validation_issues": [],
                "validation_checks": [], "evidence_ids": {}, "trace": [], "memories": [], "verification": None, "adversary": [],
                "gate_reasons": [], "blockers": [], "auto": False, "policy": policy, "pending_review": None}
        self.history.start(run_id, title, source, snap)
        self.bus.emit(run_id, "run_started", "system", f"Run {run_id} started")
        init = {"run_id": run_id, "title": title, "source": source, **({"policy": policy} if policy else {})}
        self._launch(snap, init)
        return run_id

    def review(self, run_id: str, decision: dict) -> None:
        d = ReviewDecision.model_validate(decision)
        snap = self.snapshot(run_id)
        if snap["status"] != "waiting_review" or snap["revision"] != d.revision:
            raise RunConflict("This revision is no longer awaiting review. Reload the run.")
        if d.decision == "approve" and snap["blockers"]:
            raise RunConflict(" ".join(snap["blockers"]))
        if d.decision == "edit":
            assign_identities([Requirement(**q) for q in snap["requirements"]], d.requirements, human=True)
        state = self.graph.get_state(self._cfg(run_id))
        if self._pending(state) != [snap["pending_review"]]:
            raise RunConflict("The matching execution checkpoint is unavailable.")
        request = d.model_dump(mode="json")
        review_id = self.history.claim(run_id, request)
        self._launch(snap, Command(resume=request), review_id, d)

    def _launch(self, snap, payload, review_id=None, decision=None):
        rid = snap["id"]
        self.runs[rid] = {"status": "running"}
        try:
            threading.Thread(target=self._drive, args=(snap, payload, review_id, decision), daemon=True).start()
        except Exception:
            self._fail(snap, review_id, "Worker could not start.")
            raise

    def _fail(self, snap, review_id, message):
        rid = snap["id"]
        failed = {**snap, "status": "failed", "pending_review": None, "error": message}
        try:
            self.history.finish(rid, failed, review_id)
        finally:
            self.bus.emit(rid, "run_failed", "system", message)
            self.runs[rid]["status"] = "failed"

    def _drive(self, snap: dict, payload, review_id: int | None, decision: ReviewDecision | None) -> None:
        rid = snap["id"]
        try:
            for _ in self.graph.stream(payload, self._cfg(rid), stream_mode="updates"):
                pass
            state = self.graph.get_state(self._cfg(rid))
            v, pending = state.values, self._pending(state)
            status = "waiting_review" if pending else v.get("status")
            if status not in ("waiting_review", "completed", "invalid_model"):
                raise RuntimeError("Graph exited without a terminal state or review.")
            result = {**snap, **{k: v[k] for k in (*snap, "profile", "origin") if k in v},
                      "status": status, "pending_review": pending[0] if pending else None}
            if status == "completed":
                result["approval"] = {"reviewer": decision.reviewer, "revision": decision.revision,
                                      "review_id": review_id, "time": time.time()}
            self.history.finish(rid, result, review_id)
        except Exception as exc:
            self._fail(snap, review_id, f"Execution failed ({type(exc).__name__}). See engineering history.")
            return

        # Optional retrieval memory is a projection of the durable review, never its authority.
        if decision and (decision.decision != "approve" or status == "completed"):
            try:
                self._remember(result, decision)
            except Exception as exc:
                self.bus.emit(rid, "memory_error", "memory", f"Review saved. Memory update failed ({type(exc).__name__}).")
        if pending:
            self.bus.emit(rid, "interrupt", "human", "Waiting for your review", **pending[0])
        elif status == "completed":
            self.bus.emit(rid, "run_completed", "system", f"Reviewer approved revision {result['revision']}.")
        else:
            self.bus.emit(rid, "run_failed", "system", "The diagram has structural errors.")
        self.runs[rid]["status"] = status

    def _remember(self, result: dict, d: ReviewDecision):
        rid = result["id"]
        summary = f"{result['title']}: " + ", ".join(b["label"] for b in result["model"]["blocks"])
        meta = {"run_id": rid, "revision": d.revision, "decision": d.decision}
        self.memory.add("episodic", f"Diagram [{summary}] → human chose '{d.decision}'." +
                        (f" Feedback: {d.feedback}" if d.feedback else ""), meta)
        if d.save_as_rule and d.feedback:
            self.memory.add("procedural", d.feedback.strip(), meta)
            self.bus.emit(rid, "memory", "memory", "Saved the feedback as a reusable rule.")

    @staticmethod
    def _pending(state):
        return [i.value for t in state.tasks for i in t.interrupts]

    def snapshot(self, run_id: str) -> dict:
        return self.history.snapshot(run_id)
