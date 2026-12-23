"""Graphe LangGraph (étapes 3 à 7).

parse → check_model → retrieve_memory → draft ⇄ validate → verify ⇄ draft → adversary → gate
gate → (auto) apply_decision   |   (humain requis) human_review → apply_decision / reject_prep → draft
apply_decision → reverify → commit

Deux critiques automatiques renvoient le brouillon à l'agent : le juge de forme (étape 2) et la simulation (étape 5).
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents import parser as parser_agent
from app.agents import requirements as req_agent
from app.config import Settings
from app.domain.models import Issue, ReviewDecision, Requirement, SystemModel, TraceLink
from app.graph.bus import EventBus
from app.graph.gate import gate_reasons
from app.graph.state import RunState
from app.judge.adversary import worst_cases
from app.judge.mermaid_parser import parse_mermaid
from app.judge.model_checker import check_model
from app.judge.requirements_validator import errors, validate_requirements
from app.judge.verification import verify
from app.llm.client import LLMClient
from app.memory.long_term import MemoryStore


def build_graph(llm: LLMClient, memory: MemoryStore, bus: EventBus, checkpointer, settings: Settings):
    def rid(state: RunState) -> str:
        return state["run_id"]

    def reqs_of(state: RunState) -> list[Requirement]:
        return [Requirement(**q) for q in state["requirements"]]

    # ---------- étapes 2-3 : parser, juge de forme, mémoire, agent exigences ----------
    def parse_node(state: RunState):
        r = rid(state)
        bus.emit(r, "agent_started", "parser", "Reading the diagram")
        model, issues = parse_mermaid(state["source"], state.get("title", "Untitled"))
        if not errors(issues):
            model = parser_agent.enrich_blocks(llm, model)
        bus.emit(r, "agent_finished", "parser", f"{len(model.blocks)} blocks, {len(model.links)} links", model=model.model_dump(mode="json"))
        return {"model": model.model_dump(mode="json"), "model_issues": [i.model_dump() for i in issues],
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
        reqs = req_agent.draft(llm, SystemModel(**state["model"]), state.get("memories", []), full_feedback)
        bus.emit(r, "agent_finished", "requirements", f"{len(reqs)} requirement(s) drafted", attempt=attempt)
        return {"requirements": [q.model_dump(mode="json") for q in reqs], "attempts": attempt, "verify_feedback": None}

    def validate_node(state: RunState):
        r = rid(state)
        bus.emit(r, "agent_started", "judge", "Validating requirements")
        issues = validate_requirements(reqs_of(state), SystemModel(**state["model"]))
        errs = errors(issues)
        bus.emit(r, "judge", "judge", f"{len(errs)} error(s), {len(issues) - len(errs)} warning(s)", issues=[i.model_dump() for i in issues])
        return {"validation_issues": [i.model_dump() for i in issues]}

    def after_validate(state: RunState):
        has_errors = any(i["severity"] == "error" for i in state["validation_issues"])
        return "draft_requirements" if has_errors and state["attempts"] < settings.max_validation_attempts else "verify"

    # ---------- étape 5 : vérification par simulation ----------
    def verify_node(state: RunState):
        r = rid(state)
        bus.emit(r, "agent_started", "verifier", "Simulating the worst-case system the requirements allow")
        rep = verify(reqs_of(state), SystemModel(**state["model"]))
        n_bad = sum(not o.passed for o in rep.outcomes)
        bus.emit(r, "verification", "verifier", "All scenarios pass" if rep.all_passed else f"{n_bad} scenario(s) fail: {rep.suggestion}",
                 report=rep.model_dump(mode="json"))
        retry = (not rep.all_passed) and rep.suggested_ttc_s is not None and state.get("attempts", 0) < settings.max_validation_attempts
        fb = f"VERIFICATION FAILED: {rep.suggestion} SUGGESTED_TTC_S={rep.suggested_ttc_s}" if retry else None
        return {"verification": rep.model_dump(mode="json"), "verify_feedback": fb}

    def after_verify(state: RunState):
        return "draft_requirements" if state.get("verify_feedback") else "adversary"

    # ---------- étape 6 : agent adversaire ----------
    def adversary_node(state: RunState):
        r = rid(state)
        bus.emit(r, "agent_started", "adversary", "Hunting for scenarios that break the system")
        params = (state.get("verification") or {}).get("params", {})
        worst = worst_cases(params, limit=3)
        msg = (f"{len(worst)} failing scenario(s), worst impact {worst[0].impact_speed_kph:.0f} km/h" if worst
               else "No failing scenario found in the sampled space")
        bus.emit(r, "adversary", "adversary", msg, worst=[w.model_dump(mode="json") for w in worst])
        return {"adversary": [w.model_dump(mode="json") for w in worst]}

    # ---------- étape 7 : gate conditionnel ----------
    def gate_node(state: RunState):
        r = rid(state)
        reasons = gate_reasons(state["requirements"], state.get("validation_issues", []), state.get("verification"),
                               settings.hitl_min_asil, state.get("policy") or settings.hitl_policy, state.get("rejected_once", False))
        if reasons:
            bus.emit(r, "gate", "gate", f"Your review is needed ({len(reasons)} reason(s))", reasons=reasons)
            return {"gate_reasons": reasons, "auto": False}
        bus.emit(r, "gate", "gate", "Nothing critical: approved automatically", reasons=[])
        return {"gate_reasons": [], "auto": True,
                "decision": {"decision": "approve", "requirements": None, "feedback": None, "save_as_rule": False}}

    def after_gate(state: RunState):
        return "apply_decision" if state.get("auto") else "human_review"

    # ---------- étape 3 : human-in-the-loop ----------
    def review_node(state: RunState):
        r = rid(state)
        payload = {"kind": "requirements_review", "requirements": state["requirements"],
                   "issues": state.get("validation_issues", []), "reasons": state.get("gate_reasons", []),
                   "verification": state.get("verification"), "adversary": state.get("adversary", [])}
        bus.emit(r, "interrupt", "human", "Waiting for your review", **payload)
        decision = interrupt(payload)  # ← pause : reprise via Command(resume=...)
        bus.emit(r, "resumed", "human", f"You chose: {decision.get('decision')}")
        return {"decision": decision, "status": "running"}

    def route_decision(state: RunState):
        return "reject_prep" if state["decision"]["decision"] == "reject" else "apply_decision"

    def remember(r: str, state: RunState, d: ReviewDecision):
        model = SystemModel(**state["model"])
        summary = f"{model.title}: {', '.join(b.label for b in model.blocks)}"
        who = "policy auto-approved the draft" if state.get("auto") else f"human chose '{d.decision}'"
        memory.add("episodic", f"Diagram [{summary}] → {who}." + (f" Feedback: {d.feedback}" if d.feedback else ""),
                   {"run_id": r, "decision": "auto" if state.get("auto") else d.decision})
        if d.save_as_rule and d.feedback:
            memory.add("procedural", d.feedback.strip(), {"run_id": r})
            bus.emit(r, "memory", "memory", "Saved your feedback as a reusable rule", saved_rule=d.feedback.strip())

    def reject_prep(state: RunState):
        remember(rid(state), state, ReviewDecision.model_validate(state["decision"]))
        return {"feedback": state["decision"].get("feedback") or "Rejected without comment.", "attempts": 0,
                "validation_issues": [], "verify_feedback": None, "rejected_once": True}

    def apply_node(state: RunState):
        r, d = rid(state), ReviewDecision.model_validate(state["decision"])
        reqs = d.requirements or reqs_of(state)
        for q in reqs:
            q.status = "edited" if d.decision == "edit" else "approved"
        issues = validate_requirements(reqs, SystemModel(**state["model"]))
        bus.emit(r, "judge", "judge", f"Re-checked the final version: {len(errors(issues))} error(s)", issues=[i.model_dump() for i in issues])
        return {"requirements": [q.model_dump(mode="json") for q in reqs], "validation_issues": [i.model_dump() for i in issues]}

    def after_apply(state: RunState):
        return "human_review" if errors([Issue(**i) for i in state["validation_issues"]]) else "reverify"

    def reverify_node(state: RunState):  # la version finale (éditée ou non) est re-simulée et tracée
        r = rid(state)
        rep = verify(reqs_of(state), SystemModel(**state["model"]))
        bus.emit(r, "verification", "verifier", "Final version simulated: " + ("all scenarios pass" if rep.all_passed else "some scenarios fail"),
                 report=rep.model_dump(mode="json"))
        return {"verification": rep.model_dump(mode="json")}

    def commit_node(state: RunState):
        r, d = rid(state), ReviewDecision.model_validate(state["decision"])
        reqs = reqs_of(state)
        remember(r, state, d)
        trace = [TraceLink(source_id=q.id, target_id=bid, relation="satisfies").model_dump() for q in reqs for bid in q.block_ids]
        bus.emit(r, "run_completed", "system", f"{len(reqs)} requirements approved, {len(trace)} trace links")
        return {"trace": trace, "status": "completed"}

    g = StateGraph(RunState)
    for name, fn in [("parse", parse_node), ("check_model", check_node), ("retrieve_memory", memory_node),
                     ("draft_requirements", draft_node), ("validate", validate_node), ("verify", verify_node),
                     ("adversary", adversary_node), ("gate", gate_node), ("human_review", review_node),
                     ("reject_prep", reject_prep), ("apply_decision", apply_node), ("reverify", reverify_node),
                     ("commit", commit_node)]:
        g.add_node(name, fn)
    g.add_edge(START, "parse")
    g.add_edge("parse", "check_model")
    g.add_conditional_edges("check_model", after_check, ["retrieve_memory", END])
    g.add_edge("retrieve_memory", "draft_requirements")
    g.add_edge("draft_requirements", "validate")
    g.add_conditional_edges("validate", after_validate, ["draft_requirements", "verify"])
    g.add_conditional_edges("verify", after_verify, ["draft_requirements", "adversary"])
    g.add_edge("adversary", "gate")
    g.add_conditional_edges("gate", after_gate, ["apply_decision", "human_review"])
    g.add_conditional_edges("human_review", route_decision, ["reject_prep", "apply_decision"])
    g.add_edge("reject_prep", "draft_requirements")
    g.add_conditional_edges("apply_decision", after_apply, ["human_review", "reverify"])
    g.add_edge("reverify", "commit")
    g.add_edge("commit", END)
    return g.compile(checkpointer=checkpointer)
