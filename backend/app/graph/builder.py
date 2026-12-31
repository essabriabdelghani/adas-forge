"""Versioned drafts and human decisions with independent, durable execution evidence."""
from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents import parser as parser_agent
from app.agents import requirements as req_agent
from app.config import Settings
from app.datasets import DatasetContext, load_nexar
from app.graph.runtime import instrument
from app.reliability import Failure, bounded, guard
from app.domain.models import Issue, ReviewDecision, Requirement, SystemModel, TraceLink
from app.graph.bus import EventBus
from app.domain.revisions import assign_identities
from app.domain.simulation import MODEL_VERSION
from app.engineering import EngineeringStore
from app.graph.gate import approval_blockers, gate_reasons
from app.graph.state import RunState
from app.judge.adversary import worst_cases
from app.judge.mermaid_parser import parse_mermaid
from app.judge.model_checker import check_model
from app.judge.requirements_validator import errors, validate_requirements
from app.judge.param_extractor import is_aeb_controller
from app.judge.verification import IncompleteSuiteError, verify
from app.llm.client import LLMClient
from app.memory.long_term import MemoryStore


def build_graph(llm: LLMClient, memory: MemoryStore, bus: EventBus, checkpointer, settings: Settings, history: EngineeringStore):
    def rid(state: RunState) -> str:
        return state["run_id"]

    def reqs_of(state: RunState) -> list[Requirement]:
        return [Requirement(**q) for q in state.get("requirements", [])]

    # ---------- étapes 2-3 : parser, juge de forme, mémoire, agent exigences ----------
    def parse_node(state: RunState):
        r = rid(state)
        bus.emit(r, "agent_started", "parser", "Reading the diagram")
        model, issues = parse_mermaid(state["source"], state.get("title", "Untitled"))
        if not errors(issues):
            model = bounded(lambda: parser_agent.enrich_blocks(llm, model), settings.llm_timeout_s)
        bus.emit(r, "agent_finished", "parser", f"{len(model.blocks)} blocks, {len(model.links)} links", model=model.model_dump(mode="json"))
        aeb = any(is_aeb_controller(b) for b in model.blocks)
        return {"profile": "aeb" if aeb else "unsupported", "model": model.model_dump(mode="json"), "model_issues": [i.model_dump() for i in issues],
                "status": "running", "attempts": 0, "feedback": None, "rejected_once": False,
                "policy": state.get("policy") or settings.hitl_policy}

    def check_node(state: RunState):
        r = rid(state)
        bus.emit(r, "agent_started", "judge", "Checking the model structure")
        issues = state.get("model_issues", []) + [i.model_dump() for i in check_model(SystemModel(**state["model"]))]
        errs = [i for i in issues if i["severity"] == "error"]
        bus.emit(r, "judge", "judge", f"{len(errs)} error(s), {len(issues) - len(errs)} warning(s)", issues=issues)
        return {"model_issues": issues, "status": "invalid_model" if errs else "running"}

    def after_check(state: RunState):
        return END if state["status"] == "invalid_model" else "load_dataset"

    def dataset_node(state: RunState):
        if state["profile"] == "aeb":
            root = Path(settings.dataset_dir or settings.data_dir)
            dataset = bounded(lambda: load_nexar(root, settings.nexar_mode), settings.tool_timeout_s)
        else:
            dataset = DatasetContext(status="not_applicable", note="No AEB controller in this diagram.")
        bus.emit(rid(state), "dataset", "memory", dataset.note, status=dataset.status,
                 fingerprint=dataset.fingerprint, observations=dataset.observations())
        return {"dataset": dataset.model_dump(mode="json")}

    def memory_node(state: RunState):
        r, model = rid(state), SystemModel(**state["model"])
        bus.emit(r, "agent_started", "memory", "Searching long-term memory")
        query = " ".join(b.label for b in model.blocks) + " " + (state.get("feedback") or "") + " requirements shall"
        found = bounded(lambda: memory.search(query, k=6), settings.tool_timeout_s)
        hits = [{**h.model_dump(), "meta": {}} for h in found]
        guard(hits)
        bus.emit(r, "memory", "memory", f"{len(hits)} relevant memory item(s)", hits=hits)
        return {"memories": hits}

    def draft_node(state: RunState):
        r, attempt = rid(state), state.get("attempts", 0) + 1
        bus.emit(r, "agent_started", "requirements", f"Drafting requirements (attempt {attempt})")
        judge = "; ".join(i["message"] for i in state.get("validation_issues", []) if i["severity"] == "error")
        parts = [state.get("feedback") or "", f"JUDGE ERRORS: {judge}" if judge else "", state.get("verify_feedback") or ""]
        full_feedback = " | ".join(p for p in parts if p) or None
        dataset = DatasetContext.model_validate(state["dataset"])
        provenance = {"attempt": attempt, "dataset": dataset.fingerprint, "step": state["step"] + 1}
        reqs = bounded(lambda: req_agent.draft(llm, SystemModel(**state["model"]), state.get("memories", []),
                                               full_feedback, provenance, dataset), settings.llm_timeout_s)
        result = new_revision(state, reqs, "generated", provenance)
        bus.emit(r, "agent_finished", "requirements", f"{len(reqs)} requirement(s) drafted", attempt=attempt)
        return {**result, "attempts": attempt, "decision": None}

    def new_revision(state, proposed, origin, provenance):
        rev = state.get("revision", 0) + 1
        reqs = assign_identities(reqs_of(state), proposed, human=origin == "edited")
        data = [q.model_dump(mode="json") for q in reqs]
        guard(data)
        provenance["dataset"] = state["dataset"]["fingerprint"]
        provenance["step"] = state["step"] + 1
        history.revision(rid(state), rev, origin, provenance, data)
        return {"revision": rev, "origin": origin, "requirements": data, "verification": None,
                "verify_feedback": None, "adversary": [], "validation_issues": [], "validation_checks": [],
                "gate_reasons": [], "blockers": [], "trace": [], "auto": False, "reviewed_evidence": None,
                "evidence_ids": {}}

    def record(state, stage, payload):
        key = history.record(rid(state), state["revision"], stage, payload)
        return {**state.get("evidence_ids", {}), stage: key}

    def can_retry(state):
        return not state.get("decision") and state["attempts"] < state["attempts_limit"]

    def validate_node(state: RunState):
        r, checks = rid(state), []
        bus.emit(r, "agent_started", "judge", "Validating requirements")
        issues = validate_requirements(reqs_of(state), SystemModel(**state["model"]), checks=checks)
        data = [i.model_dump() for i in issues]
        ids = record(state, "validation", {"ruleset": "requirements/v2", "checks": checks, "issues": data})
        bus.emit(r, "judge", "judge", f"{len(errors(issues))} error(s)", issues=data)
        return {"validation_issues": data, "validation_checks": checks, "verification": None, "adversary": [],
                "evidence_ids": ids}

    def after_validate(state: RunState):
        if any(i["severity"] == "error" for i in state["validation_issues"]):
            return "draft_requirements" if can_retry(state) else "gate"
        return "verify" if state["profile"] == "aeb" else "gate"

    def verify_node(state: RunState):
        r = rid(state)
        bus.emit(r, "agent_started", "verifier", "Running the AEB suite and applicable requirement tests")
        try:
            rep = bounded(lambda: verify(reqs_of(state), SystemModel(**state["model"])), settings.tool_timeout_s)
        except (ValidationError, IncompleteSuiteError) as exc:
            if isinstance(exc, IncompleteSuiteError):
                issue = Issue(code="V002", message=str(exc)).model_dump()
                details = exc.evidence
            else:
                issue = Issue(code="V001", message=f"Invalid simulation parameter: {exc.errors()[0]['loc']}").model_dump()
                details = {}
            ids = record(state, "verification_error", {"issue": issue, **details})
            return {"validation_issues": [*state["validation_issues"], issue], "verification": None, "evidence_ids": ids}
        data = rep.model_dump(mode="json")
        ids = record(state, "verification", data)
        bus.emit(r, "verification", "verifier", "Scenario suite passed" if rep.all_passed else "Scenario suite failed",
                 report=data)
        retry = not rep.all_passed and rep.suggested_ttc_s is not None and can_retry(state)
        fb = f"VERIFICATION FAILED: {rep.suggestion} SUGGESTED_TTC_S={rep.suggested_ttc_s}" if retry else None
        return {"verification": data, "verify_feedback": fb, "evidence_ids": ids}

    def after_verify(state: RunState):
        if not state.get("verification"):
            return "gate"
        return "draft_requirements" if state.get("verify_feedback") else "adversary"

    def adversary_node(state: RunState):
        r = rid(state)
        bus.emit(r, "agent_started", "adversary", "Exploring failure scenarios")
        worst = bounded(lambda: worst_cases(state["verification"]["params"], limit=3, samples=200, seed=42),
                        settings.tool_timeout_s)
        data = [w.model_dump(mode="json") for w in worst]
        ids = record(state, "adversary", {"simulator": MODEL_VERSION, "seed": 42, "samples": 200, "limit": 3, "worst": data})
        bus.emit(r, "adversary", "adversary", f"{len(worst)} counterexamples retained", worst=data)
        return {"adversary": data, "evidence_ids": ids}

    def evidence(state):
        return {k: state.get(k) for k in ("validation_checks", "validation_issues", "verification", "adversary")}

    def gate_node(state: RunState):
        issues, report = state["validation_issues"], state.get("verification")
        blockers = approval_blockers(issues, report, state["profile"])
        reasons = gate_reasons(state["requirements"], issues, report, settings.hitl_min_asil,
                               state["policy"], state.get("rejected_once", False))
        if (state.get("decision") or {}).get("decision") == "request_changes":
            blockers.append("Changes requested. Edit the requirements or reject this draft for a redraft.")
            reasons.append(state["feedback"])
        dataset = DatasetContext.model_validate(state["dataset"])
        reasons.append(dataset.note)
        for item in dataset.observations():
            reasons.append(f"{item['source']}: {item['anticipated']}/{item['collisions']} anticipated, "
                           f"alarms on {item['normal_with_alarm']}/{item['normal']} normal clips.")
        if state.get("adversary"):
            reasons.append("Exploratory search found collisions outside the acceptance suite. Review their relevance.")
        if state.get("reviewed_evidence") and state["reviewed_evidence"] != evidence(state):
            reasons.append("Evidence changed during the final check. Review the new results.")
        ids = record(state, "gate", {"blockers": blockers, "reasons": reasons})
        bus.emit(rid(state), "gate", "gate", "Checked approval conditions", reasons=reasons, blockers=blockers)
        return {"gate_reasons": reasons, "blockers": blockers, "evidence_ids": ids}

    def after_gate(state: RunState):
        d = state.get("decision") or {}
        if (d.get("decision") == "approve" and d["revision"] == state["revision"]
                and not state["blockers"] and state.get("reviewed_evidence") == evidence(state)):
            return "commit"
        return "human_review"

    def review_node(state: RunState):
        payload = {"kind": "requirements_review", "requirements": state["requirements"],
                   "revision": state["revision"], "gate_id": state["evidence_ids"]["gate"], "blockers": state["blockers"],
                   "issues": state["validation_issues"], "reasons": state["gate_reasons"],
                   "verification": state.get("verification"), "adversary": state.get("adversary", [])}
        review_id = interrupt(payload)
        d = ReviewDecision.model_validate(history.pending_decision(rid(state), review_id))
        if d.revision != state["revision"] or d.gate_id != state["evidence_ids"]["gate"]:
            raise ValueError("Stale decision.")
        bus.emit(rid(state), "resumed", "human", f"Reviewer chose {d.decision}")
        return {"decision": {"review_id": review_id, "decision": d.decision,
                             "revision": d.revision, "gate_id": d.gate_id}, "status": "running"}

    def apply_node(state: RunState):
        record = history.pending_decision(rid(state), state["decision"]["review_id"])
        d = ReviewDecision.model_validate(record)
        if d.revision != state["revision"] or d.gate_id != state["evidence_ids"]["gate"]:
            raise Failure("state")
        if d.decision == "approve":
            return {"reviewed_evidence": evidence(state), "evidence_ids": {}, "verification": None,
                    "validation_checks": [], "validation_issues": [], "adversary": []}
        if d.decision == "edit":
            provenance = {"reviewer": d.reviewer, "feedback": d.feedback,
                          "review_id": state["decision"]["review_id"], "input_revision": d.revision}
            if d.video:
                provenance["video"] = d.video.model_dump()
            return new_revision(state, d.requirements, "edited", provenance)
        if d.decision == "request_changes":
            # Keep the reviewed evidence and revision. The gate gets a new ID so stale approvals fail.
            return {"feedback": d.feedback.strip(), "reviewed_evidence": None}
        return {"feedback": d.feedback or "Rejected without comment.", "attempts": 0,
                "validation_issues": [], "verify_feedback": None, "rejected_once": True}

    def commit_node(state: RunState):
        reqs = reqs_of(state)
        for q in reqs:
            q.status = "approved"
        trace = [TraceLink(source_id=bid, target_id=q.id, relation="satisfies", requirement_uid=q.uid,
                           version=q.version).model_dump() for q in reqs for bid in q.block_ids]
        return {"requirements": [q.model_dump(mode="json") for q in reqs], "trace": trace, "status": "completed"}

    def after_decision(state):
        if state["decision"]["decision"] == "request_changes":
            return "gate"
        return "retrieve_memory" if state["decision"]["decision"] == "reject" else "validate"

    # Decide exactly once. The recorded next_node is also the edge LangGraph follows.
    g = StateGraph(RunState)
    nodes = [
        ("parse", parse_node, None, ["check_model"]),
        ("check_model", check_node, after_check, ["load_dataset", END]),
        ("load_dataset", dataset_node, None, ["retrieve_memory"]),
        ("retrieve_memory", memory_node, None, ["draft_requirements"]),
        ("draft_requirements", draft_node, None, ["validate"]),
        ("validate", validate_node, after_validate, ["draft_requirements", "verify", "gate"]),
        ("verify", verify_node, after_verify, ["draft_requirements", "adversary", "gate"]),
        ("adversary", adversary_node, None, ["gate"]),
        ("gate", gate_node, after_gate, ["commit", "human_review"]),
        ("human_review", review_node, None, ["apply_decision"]),
        ("apply_decision", apply_node, after_decision, ["retrieve_memory", "validate", "gate"]),
        ("commit", commit_node, None, [END]),
    ]
    for name, fn, route, destinations in nodes:
        select = route or (lambda state, target=destinations[0]: target)
        g.add_node(name, instrument(name, fn, select, destinations, history, settings, bus))
        g.add_conditional_edges(name, lambda state: state["next_node"], destinations)
    g.add_edge(START, "parse")
    return g.compile(checkpointer=checkpointer)
