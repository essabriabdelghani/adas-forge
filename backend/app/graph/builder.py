"""Versioned drafts and human decisions with independent, durable execution evidence."""
from __future__ import annotations

from pydantic import ValidationError
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents import parser as parser_agent
from app.agents import requirements as req_agent
from app.config import Settings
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
from app.judge.verification import IncompleteSuiteError, is_aeb_controller, verify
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
            model = parser_agent.enrich_blocks(llm, model)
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
        return END if state["status"] == "invalid_model" else "retrieve_memory"

    def memory_node(state: RunState):
        r, model = rid(state), SystemModel(**state["model"])
        bus.emit(r, "agent_started", "memory", "Searching long-term memory")
        query = " ".join(b.label for b in model.blocks) + " " + (state.get("feedback") or "") + " requirements shall"
        hits = [h.model_dump() for h in memory.search(query, k=6)]
        bus.emit(r, "memory", "memory", f"{len(hits)} relevant memory item(s)", hits=hits)
        return {"memories": hits}

    def draft_node(state: RunState):
        r, attempt = rid(state), state.get("attempts", 0) + 1
        bus.emit(r, "agent_started", "requirements", f"Drafting requirements (attempt {attempt})")
        judge = "; ".join(i["message"] for i in state.get("validation_issues", []) if i["severity"] == "error")
        parts = [state.get("feedback") or "", f"JUDGE ERRORS: {judge}" if judge else "", state.get("verify_feedback") or ""]
        full_feedback = " | ".join(p for p in parts if p) or None
        provenance = {"attempt": attempt}
        reqs = req_agent.draft(llm, SystemModel(**state["model"]), state.get("memories", []), full_feedback, provenance)
        result = new_revision(state, reqs, "generated", provenance)
        bus.emit(r, "agent_finished", "requirements", f"{len(reqs)} requirement(s) drafted", attempt=attempt)
        return {**result, "attempts": attempt, "decision": None}

    def new_revision(state, proposed, origin, provenance):
        rev = state.get("revision", 0) + 1
        reqs = assign_identities(reqs_of(state), proposed, human=origin == "edited")
        data = [q.model_dump(mode="json") for q in reqs]
        history.revision(rid(state), rev, origin, provenance, data)
        return {"revision": rev, "origin": origin, "requirements": data, "verification": None,
                "verify_feedback": None, "adversary": [], "validation_issues": [], "validation_checks": [],
                "gate_reasons": [], "blockers": [], "trace": [], "auto": False, "reviewed_evidence": None,
                "evidence_ids": {}}

    def record(state, stage, payload):
        key = history.record(rid(state), state["revision"], stage, payload)
        return {**state.get("evidence_ids", {}), stage: key}

    def can_retry(state):
        return not state.get("decision") and state["attempts"] < settings.max_validation_attempts

    def validate_node(state: RunState):
        r, checks = rid(state), []
        bus.emit(r, "agent_started", "judge", "Validating requirements")
        issues = validate_requirements(reqs_of(state), SystemModel(**state["model"]), checks=checks)
        data = [i.model_dump() for i in issues]
        ids = record(state, "validation", {"ruleset": "requirements/v1", "checks": checks, "issues": data})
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
            rep = verify(reqs_of(state), SystemModel(**state["model"]))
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
        worst = worst_cases(state["verification"]["params"], limit=3, samples=200, seed=42)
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
        d = ReviewDecision.model_validate(interrupt(payload))
        if d.revision != state["revision"] or d.gate_id != state["evidence_ids"]["gate"]:
            raise ValueError("Stale decision.")
        bus.emit(rid(state), "resumed", "human", f"Reviewer chose {d.decision}")
        return {"decision": d.model_dump(mode="json"), "status": "running"}

    def apply_node(state: RunState):
        d = ReviewDecision.model_validate(state["decision"])
        if d.decision == "approve":
            return {"reviewed_evidence": evidence(state), "evidence_ids": {}}
        if d.decision == "edit":
            return new_revision(state, d.requirements, "edited", {"reviewer": d.reviewer, "feedback": d.feedback})
        return {"feedback": d.feedback or "Rejected without comment.", "attempts": 0,
                "validation_issues": [], "verify_feedback": None, "rejected_once": True}

    def commit_node(state: RunState):
        reqs = reqs_of(state)
        for q in reqs:
            q.status = "approved"
        trace = [TraceLink(source_id=bid, target_id=q.id, relation="satisfies", requirement_uid=q.uid,
                           version=q.version).model_dump() for q in reqs for bid in q.block_ids]
        return {"requirements": [q.model_dump(mode="json") for q in reqs], "trace": trace, "status": "completed"}

    g = StateGraph(RunState)
    for name, fn in [("parse", parse_node), ("check_model", check_node), ("retrieve_memory", memory_node),
                     ("draft_requirements", draft_node), ("validate", validate_node), ("verify", verify_node),
                     ("adversary", adversary_node), ("gate", gate_node), ("human_review", review_node),
                     ("apply_decision", apply_node), ("commit", commit_node)]:
        g.add_node(name, fn)
    g.add_edge(START, "parse")
    g.add_edge("parse", "check_model")
    g.add_conditional_edges("check_model", after_check, ["retrieve_memory", END])
    g.add_edge("retrieve_memory", "draft_requirements")
    g.add_edge("draft_requirements", "validate")
    g.add_conditional_edges("validate", after_validate, ["draft_requirements", "verify", "gate"])
    g.add_conditional_edges("verify", after_verify, ["draft_requirements", "adversary", "gate"])
    g.add_edge("adversary", "gate")
    g.add_conditional_edges("gate", after_gate, ["commit", "human_review"])
    g.add_edge("human_review", "apply_decision")
    g.add_conditional_edges("apply_decision", lambda state: "retrieve_memory" if state["decision"]["decision"] == "reject"
                            else "validate", ["retrieve_memory", "validate"])
    g.add_edge("commit", END)
    return g.compile(checkpointer=checkpointer)
