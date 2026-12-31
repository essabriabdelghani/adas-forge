"""Drive LangGraph and publish stable, transactionally reviewed snapshots."""
from __future__ import annotations

import logging
import sqlite3
import time
import uuid

from langgraph.types import Command

from app.config import Settings
from app.graph.runtime import check_state
from app.reliability import Failure, classify, guard
from app.domain.models import Requirement, ReviewDecision
from app.domain.revisions import assign_identities, changes
from app.engineering import EngineeringStore, RunConflict
from app.graph.bus import EventBus
from app.memory.long_term import MemoryStore
from app.observability import event
from app.workers import Workers, admitted, spawn


class RunService:
    def __init__(self, graph, bus: EventBus, history: EngineeringStore, memory: MemoryStore, settings: Settings,
                 workers: Workers | None = None):
        self.workers = workers or Workers()
        self.settings = settings
        self.graph, self.bus, self.history, self.memory = graph, bus, history, memory
        self.runs: dict[str, dict] = {}  # local worker progress only

    def _cfg(self, run_id: str) -> dict:
        return {"configurable": {"thread_id": run_id}, "recursion_limit": self.settings.max_graph_steps + 3}

    @admitted
    def start(self, source: str, title: str = "Untitled", policy: str | None = None) -> str:
        if (not isinstance(source, str) or not 5 <= len(source.strip()) <= 20000 or
                not isinstance(title, str) or len(title) > 256 or policy not in ("conditional", "always", None)):
            raise Failure("invalid_input")
        guard([source, title])
        run_id = uuid.uuid4().hex
        snap = {"id": run_id, "title": title, "status": "running", "created_at": time.time(),
                "checkpoint_backend": self.settings.checkpoint_backend,
                "revision": 0, "model": None, "model_issues": [], "requirements": [], "validation_issues": [],
                "validation_checks": [], "evidence_ids": {}, "trace": [], "memories": [], "verification": None, "adversary": [],
                "gate_reasons": [], "blockers": [], "auto": False, "policy": policy, "pending_review": None}
        owner = self.history.start(run_id, title, source, snap)
        event("workflow.started", run_id=run_id)
        self.bus.emit(run_id, "run_started", "system", f"Run {run_id} started")
        init = {"run_id": run_id, "title": title, "source": source, "step": 0, "next_node": "parse",
                "model_attempts_limit": self.settings.llm_max_attempts, "steps_limit": self.settings.max_graph_steps,
                "attempts_limit": self.settings.max_validation_attempts, "policy": policy or self.settings.hitl_policy}
        self._launch(snap, init, owner=owner)
        return run_id

    @admitted
    def review(self, run_id: str, decision: dict) -> None:
        d = ReviewDecision.model_validate(decision)
        # Validate new submissions here so previously claimed reviews can still resume.
        if d.decision == "reject" and not (d.feedback or "").strip():
            raise ValueError("Explain why the revision was rejected.")
        guard(d.model_dump(mode="json"))
        snap = self.snapshot(run_id)
        if snap["status"] != "waiting_review" or snap["revision"] != d.revision:
            raise RunConflict("This revision is no longer awaiting review. Reload the run.")
        if d.decision == "approve" and snap["blockers"]:
            raise RunConflict(" ".join(snap["blockers"]))
        try:
            state = self._checkpoint(run_id)
        except Exception:
            raise RunConflict("Cannot read review checkpoint. Restore access to the checkpoint store.") from None
        if (state.values.get("next_node") != "human_review"
                or self._pending(state) != [snap["pending_review"]]):
            raise RunConflict("The matching execution checkpoint is unavailable.")
        if d.decision == "edit":
            proposed = assign_identities([Requirement(**q) for q in snap["requirements"]], d.requirements, human=True)
            if not changes(snap["requirements"], [q.model_dump(mode="json") for q in proposed]):
                raise ValueError("Change at least one requirement before resubmitting.")
        request = d.model_dump(mode="json")
        owner = uuid.uuid4().hex
        review_id = self.history.claim(run_id, request, owner=owner)
        event("review.claimed", run_id=run_id, review_id=review_id, revision=d.revision, decision=d.decision)
        self._launch(snap, Command(resume=review_id), review_id, d, owner=owner)

    def recovery_blocker(self, snap: dict) -> str | None:
        if snap["status"] != "interrupted":
            return "Only an interrupted worker can be recovered."
        if snap.get("checkpoint_backend") == "memory":
            return "This run used in-memory checkpoints and cannot be recovered after a restart."
        if self.settings.checkpoint_backend != "sqlite":
            return "Recovery requires durable SQLite checkpoints."
        if snap["recoveries"] >= self.settings.max_recoveries:
            return "The recovery limit for this run has been reached."
        return None

    @admitted
    def recover(self, run_id: str):
        snap = self.snapshot(run_id)
        if blocker := self.recovery_blocker(snap):
            raise RunConflict(blocker)
        try:
            claim = self.history.reclaim(run_id, self.settings.max_recoveries)
        except Failure:
            raise RunConflict("The stored review is inconsistent. Restore the matching engineering history.") from None
        if not claim:
            raise RunConflict("Already claimed or recovery limit reached.")
        owner, (review_id, decision) = claim
        event("workflow.recovering", run_id=run_id, review_id=review_id)
        self._launch(snap, None, review_id, decision, owner=owner, recovering=True)

    def _launch(self, snap, payload, review_id=None, decision=None, *, owner, recovering=False):
        rid = snap["id"]
        self.runs[rid] = {"status": "running"}
        args = (snap, payload, review_id, decision, owner, recovering)
        try:
            spawn(self._drive, *args)
        except Exception:
            self._fail(snap, review_id, Failure("graph"))
            raise

    def _fail(self, snap, review_id, failure):
        rid = snap["id"]
        failed = {**snap, "status": "failed", "pending_review": None, "error": failure.info()}
        event("workflow.failed", logging.ERROR, run_id=rid, category=failure.category)
        try:
            self.history.finish(rid, failed, review_id)
        except Exception:
            event("storage.error", logging.ERROR, run_id=rid, phase="publication")
        self.bus.emit(rid, "run_failed", "system", str(failure))
        self.runs[rid]["status"] = "failed"

    def _checkpoint(self, rid):
        try:
            state = self.graph.get_state(self._cfg(rid))
        except Exception as exc:
            event("storage.error", logging.ERROR, run_id=rid, phase="checkpoint", category=type(exc).__name__)
            raise Failure("checkpoint", True) from None
        v = state.values
        if not v or v.get("run_id") != rid or not v.get("next_node"):
            raise Failure("checkpoint")
        check_state(v, v["next_node"])
        try:
            self.history.verify_checkpoint(rid, v)
        except sqlite3.Error as exc:
            event("storage.error", logging.ERROR, run_id=rid, phase="verify", category=type(exc).__name__)
            raise Failure("persistence") from None
        # SqliteSaver can persist a task's writes before the following checkpoint.
        # LangGraph folds those writes into values while next is still empty.
        pending_writes = not state.next and state.tasks and all(
            t.result is not None and not t.error and not t.interrupts for t in state.tasks)
        expected = () if v["next_node"] == "__end__" else (v["next_node"],)
        if tuple(state.next) != expected and not pending_writes:
            raise Failure("checkpoint")
        return state

    def _resume(self, rid, review_id, decision):
        state = self._checkpoint(rid)
        pending = self._pending(state)
        if pending and decision and pending[0]["gate_id"] == decision.gate_id:
            if decision.revision != pending[0]["revision"]:
                raise Failure("checkpoint")
            return True, Command(resume=review_id)
        if review_id and (state.values.get("decision") or {}).get("review_id") != review_id:
            # A rejected draft clears the decision once its replacement is generated.
            if decision.decision != "reject" or state.values.get("revision", 0) <= decision.revision:
                raise Failure("checkpoint")
        return not pending and state.values["next_node"] != "__end__", None

    def _drive(self, snap, payload, review_id, decision, owner, recovering):
        rid = snap["id"]
        self.history.bind(owner, max(self.settings.tool_timeout_s, self.settings.llm_timeout_s) + 120)
        phase = "graph"
        try:
            execute = True
            if recovering:
                execute, payload = self._resume(rid, review_id, decision)
                self.bus.emit(rid, "recovering", "system", "Resuming the saved execution.")
            if execute:
                for _ in self.graph.stream(payload, self._cfg(rid), stream_mode="updates", durability="sync"):
                    pass
            state = self._checkpoint(rid)
            v, pending = state.values, self._pending(state)
            status = "waiting_review" if pending else v.get("status")
            if status not in ("waiting_review", "completed", "invalid_model") or len(pending) > 1:
                raise Failure("state")
            result = {**snap, **{k: v[k] for k in (*snap, "profile", "origin", "dataset", "step") if k in v},
                      "status": status, "pending_review": pending[0] if pending else None}
            if status == "completed":
                if not decision or v["decision"]["review_id"] != review_id:
                    raise Failure("state")
                result["approval"] = {"reviewer": decision.reviewer, "revision": decision.revision,
                                      "review_id": review_id, "time": time.time()}
            phase = "persistence"
            if recovering:
                self.history.finish(rid, result, review_id, recovered=True)
            else:
                self.history.finish(rid, result, review_id)
        except Exception as exc:
            failure = classify(exc, phase)
            if phase == "graph" and isinstance(exc, (sqlite3.Error, OSError)):
                failure = Failure("checkpoint", True)
            if (failure.category == "checkpoint" and failure.transient and
                    self.settings.checkpoint_backend == "sqlite" and
                    snap.get("recoveries", 0) + int(recovering) < self.settings.max_recoveries):
                try:
                    self.history.suspend(rid, failure.info())
                except Exception:
                    event("storage.error", logging.ERROR, run_id=rid, phase="suspend")
                event("workflow.interrupted", logging.WARNING, run_id=rid, category=failure.category)
                self.bus.emit(rid, "interrupted", "system", str(failure))
                self.runs[rid]["status"] = "interrupted"
            else:
                self._fail(snap, review_id, failure)
            return

        event("workflow.published", run_id=rid, revision=result["revision"], status=status)
        # Optional retrieval memory is a projection of the durable review, never its authority.
        if decision and (decision.decision != "approve" or status == "completed"):
            try:
                self._remember(result, decision)
            except Exception as exc:
                event("memory.failed", logging.WARNING, run_id=rid, category=type(exc).__name__)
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
