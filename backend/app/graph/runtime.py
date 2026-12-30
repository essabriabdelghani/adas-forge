"""One validated, bounded execution contract for the graph's synchronous nodes."""
from __future__ import annotations

import logging
import sqlite3
import time
from copy import deepcopy
from typing import get_args

from langgraph.errors import GraphInterrupt
from pydantic import TypeAdapter

from app.datasets import DatasetContext
from app.domain.models import Issue, Requirement, ReviewAction, SystemModel, TraceLink, VerificationReport, WorstCase
from app.executions import state_key
from app.graph.state import RunState
from app.memory.long_term import MemoryHit
from app.observability import event
from app.reliability import ATTEMPT, MODEL_CALL, Failure, classify, guard

STATE = TypeAdapter(RunState)
REVISION = {"revision", "origin", "requirements", "verification", "verify_feedback", "adversary",
            "validation_issues", "validation_checks", "gate_reasons", "blockers", "trace", "auto",
            "reviewed_evidence", "evidence_ids"}
FIELDS = {
    "parse": {"profile", "model", "model_issues", "status", "attempts", "feedback", "rejected_once", "policy"},
    "check_model": {"model_issues", "status"},
    "load_dataset": {"dataset"},
    "retrieve_memory": {"memories"},
    "draft_requirements": REVISION | {"attempts", "decision"},
    "validate": {"validation_issues", "validation_checks", "verification", "adversary", "evidence_ids"},
    "verify": {"verification", "verify_feedback", "validation_issues", "evidence_ids"},
    "adversary": {"adversary", "evidence_ids"},
    "gate": {"gate_reasons", "blockers", "evidence_ids"},
    "human_review": {"decision", "status"},
    "apply_decision": REVISION | {"feedback", "attempts", "rejected_once"},
    "commit": {"requirements", "trace", "status"},
}
NAMES = {"parse": "parser", "check_model": "judge", "load_dataset": "dataset",
         "retrieve_memory": "memory", "draft_requirements": "requirements", "validate": "judge",
         "verify": "verifier", "human_review": "human", "apply_decision": "human"}


def check_state(state: RunState, node: str):
    STATE.validate_python(state, strict=True)
    if ((node not in FIELDS and node != "__end__")
            or state.keys() - RunState.__annotations__.keys() or not state.get("run_id")
            or not state.get("source", "").strip() or state.get("next_node") != node
            or state.get("step", -1) < 0 or not 1 <= state.get("attempts_limit", 0) <= 10
            or not 1 <= state.get("model_attempts_limit", 1) <= 5
            or not 1 <= state.get("steps_limit", 1) <= 500
            or not 0 <= state.get("attempts", 0) <= state["attempts_limit"]):
        raise Failure("state")
    guard(state)
    if node == "parse":
        if state["step"] or state.get("requirements"):
            raise Failure("state")
        return
    SystemModel.model_validate(state.get("model"))
    for issue in state.get("model_issues", []) + state.get("validation_issues", []):
        Issue.model_validate(issue)
    if (node == "__end__") != (state.get("status") in ("invalid_model", "completed")):
        raise Failure("state")
    if node in ("check_model", "load_dataset") or state.get("status") == "invalid_model":
        return
    context = DatasetContext.model_validate(state.get("dataset"))
    if context.status == "available" and (not context.fingerprint or not context.evaluations):
        raise Failure("state")
    for row in state.get("memories", []):
        MemoryHit.model_validate(row)
    if node in ("retrieve_memory", "draft_requirements"):
        return
    reqs = [Requirement.model_validate(q) for q in state.get("requirements", [])]
    if (not reqs or state.get("revision", 0) < 1 or any(not q.uid for q in reqs)
            or len(set(q.uid for q in reqs)) != len(reqs)):
        raise Failure("state")
    approved = state.get("status") == "completed"
    if any((q.status == "approved") != approved for q in reqs):
        raise Failure("state")
    ids = state.get("evidence_ids", {})
    if node != "validate" and not ids.get("validation"):
        raise Failure("state")
    if node in ("adversary", "commit") and not state.get("verification"):
        raise Failure("state")
    if report := state.get("verification"):
        rep = VerificationReport.model_validate(report)
        if not ids.get("verification") or not rep.outcomes or rep.all_passed != all(o.passed for o in rep.outcomes):
            raise Failure("state")
    for row in state.get("adversary", []):
        WorstCase.model_validate(row)
    if node in ("human_review", "apply_decision", "commit") and not ids.get("gate"):
        raise Failure("state")
    if node in ("apply_decision", "commit") or approved:
        decision = state.get("decision") or {}
        if (not decision.get("review_id") or decision.get("revision") != state["revision"]
                or decision.get("decision") not in get_args(ReviewAction)):
            raise Failure("state")
        if node == "apply_decision" and decision.get("gate_id") != ids["gate"]:
            raise Failure("state")
        if node == "commit" or approved:
            if (decision["decision"] != "approve" or state.get("blockers") != []
                    or not state["verification"]["all_passed"] or not state.get("reviewed_evidence")):
                raise Failure("state")
    if approved:
        expected = [TraceLink(source_id=bid, target_id=q.id, relation="satisfies",
                              requirement_uid=q.uid, version=q.version).model_dump()
                    for q in reqs for bid in q.block_ids]
        if not expected or state.get("trace") != expected:
            raise Failure("state")
    elif state.get("trace"):
        raise Failure("state")


def checked_update(before, node, output, target):
    if not isinstance(output, dict) or not output or output.keys() - FIELDS[node]:
        raise Failure("state")
    if "revision" in output and output["revision"] != before.get("revision", 0) + 1:
        raise Failure("state")
    if node == "draft_requirements" and output.get("attempts") != before["attempts"] + 1:
        raise Failure("state")
    patch = {**output, "step": before["step"] + 1, "next_node": target}
    check_state({**before, **patch}, target)
    return patch


def assessment(node, state):
    if node == "check_model" and state["status"] == "invalid_model":
        return "invalid_input"
    if node == "load_dataset":
        return state["dataset"]["status"]
    if node == "validate" and any(i["severity"] == "error" for i in state["validation_issues"]):
        return "engineering"
    if node == "verify":
        report = state.get("verification")
        if not report or not report["all_passed"] or any(
                v["status"] in ("failed", "incomplete") for v in report["verdicts"]):
            return "engineering"
    if node == "gate" and state["blockers"]:
        return "engineering"
    return "proposal" if node == "draft_requirements" else "valid"


def references(state):
    dataset = state.get("dataset") or {}
    refs = {"dataset": dataset.get("fingerprint"), "memory_ids": [m["id"] for m in state.get("memories", [])],
            "evidence_ids": state.get("evidence_ids", {})}
    if call := MODEL_CALL.get():
        refs["model_call"] = dict(call)
    return refs


def instrument(node, fn, route, destinations, history, settings, bus):
    agent = NAMES.get(node, node)
    model_call = node in ("parse", "draft_requirements")

    def execute(state: RunState, config):
        rid = config["configurable"]["thread_id"]
        step = state.get("step", 0) + 1
        limit = min(settings.llm_max_attempts, state.get("model_attempts_limit", settings.llm_max_attempts))
        first = history.model_attempt(rid, step, node, limit) if model_call else 1
        for attempt in range(first, max(first, limit) + 1):
            started = time.monotonic()

            def report(status, category=None):
                level = logging.WARNING if category else logging.INFO
                event("agent.execution", level, run_id=rid, node=node, agent=agent, step=step,
                      attempt=attempt, status=status, category=category,
                      duration_ms=round((time.monotonic() - started) * 1000, 1))

            key = history.start_step(rid, step, node, agent, attempt, state.get("revision", 0))
            valid = False
            checked = None
            token = ATTEMPT.set(attempt)
            call_token = MODEL_CALL.set({})
            default = "state"
            try:
                if rid != state.get("run_id"):
                    raise Failure("state")
                check_state(state, node)
                if step > min(settings.max_graph_steps, state.get("steps_limit", settings.max_graph_steps)):
                    raise Failure("limit")
                valid = True
                cached = history.cached_step(rid, step, node, state)
                if cached is not None:
                    checked = False
                    output = {k: v for k, v in cached.items() if k not in ("next_node", "step")}
                    target = route({**state, **output})
                    if target not in destinations or cached != checked_update(state, node, output, target):
                        raise Failure("checkpoint")
                    history.end_step(rid, key, "reused", valid=True, checked=True, next_node=target,
                                     refs=references({**state, **cached}), validation="recovered",
                                     revision=cached.get("revision", state.get("revision", 0)))
                    report("reused")
                    return cached
                if attempt > limit:
                    raise Failure("limit")
                default = "llm_api" if model_call else "tool"
                with history.node_transaction():
                    output = fn(deepcopy(state))
                    default = "state"
                    checked = False
                    merged = {**state, **output}
                    target = route(merged)
                    if target not in destinations:
                        raise Failure("state")
                    patch = checked_update(state, node, output, target)
                    checked = True
                    result = assessment(node, merged)
                    error = Failure(result).info() if result in ("invalid_input", "engineering") else None
                    refs = {**references(merged), "state_sha256": state_key({**state, **patch})}
                    history.end_step(rid, key, "succeeded", valid=True, checked=True, validation=result,
                                     next_node=target, refs=refs, input_key=state_key(state), output=patch,
                                     error=error, revision=merged.get("revision", 0))
                report("succeeded")
                return patch
            except GraphInterrupt:
                history.end_step(rid, key, "waiting_review", valid=True, validation="pending",
                                 refs=references(state))
                report("waiting_review")
                raise
            except Exception as exc:
                failure = classify(exc, default)
                retry = (model_call and failure.transient and failure.category in ("timeout", "llm_api")
                         and attempt < limit)
                history.end_step(rid, key, "retry" if retry else "failed", valid=valid, checked=checked,
                                 refs=references(state) if valid else {}, error=failure.info())
                report("retry" if retry else "failed", failure.category)
                if not retry:
                    raise failure from None
                delay = settings.retry_backoff_s * 2 ** (attempt - 1)
                bus.emit(rid, "retry", agent, f"{failure} Retrying in {delay:g} s.", attempt=attempt)
                time.sleep(delay)
            finally:
                ATTEMPT.reset(token)
                MODEL_CALL.reset(call_token)

    def run(state: RunState, config):
        try:
            return execute(state, config)
        except sqlite3.Error as exc:
            event("storage.error", logging.ERROR, phase="journal", node=node, sqlite_code=getattr(exc, "sqlite_errorcode", None))
            # Journal failures must not be mistaken for LangGraph saver outages.
            raise Failure("persistence") from None

    return run
