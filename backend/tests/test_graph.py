from app.domain.models import Requirement
from tests.conftest import AEB, wait_status


def test_full_flow_pauses_then_approves(container):
    runs = container.runs
    rid = runs.start(AEB, "AEB")
    snap = wait_status(runs, rid, "waiting_review")
    assert snap["pending_review"]["kind"] == "requirements_review"
    assert len(snap["requirements"]) >= 5 and not [i for i in snap["validation_issues"] if i["severity"] == "error"]
    runs.review(rid, {"decision": "approve", "reviewer": "Alex", "revision": snap["revision"], "gate_id": snap["evidence_ids"]["gate"]})
    done = wait_status(runs, rid, "completed")
    assert done["trace"] and all(q["status"] == "approved" for q in done["requirements"])
    types = [e["type"] for e in container.bus.get(rid)]
    assert types.index("interrupt") < types.index("resumed") < types.index("run_completed")
    assert container.memory.list("episodic")  # la décision est mémorisée


def test_reject_with_rule_teaches_next_run(container):
    runs = container.runs
    rid = runs.start(AEB, "AEB")
    first = wait_status(runs, rid, "waiting_review")
    assert not any("shall not request" in q["text"] for q in first["requirements"])
    runs.review(rid, {"decision": "reject", "reviewer": "Alex", "revision": first["revision"], "gate_id": first["evidence_ids"]["gate"],
                      "feedback": "Missing the false activation requirement", "save_as_rule": True})
    again = wait_status(runs, rid, "waiting_review")
    assert any("shall not request" in q["text"] for q in again["requirements"])
    runs.review(rid, {"decision": "approve", "reviewer": "Alex", "revision": again["revision"], "gate_id": again["evidence_ids"]["gate"]})
    wait_status(runs, rid, "completed")
    assert container.memory.list("procedural")
    # nouveau run : la règle mémorisée est appliquée sans nouveau feedback
    rid2 = runs.start(AEB, "AEB again")
    second = wait_status(runs, rid2, "waiting_review")
    assert any("shall not request" in q["text"] for q in second["requirements"])


def test_invalid_human_edit_returns_to_review(container):
    runs = container.runs
    rid = runs.start(AEB, "AEB")
    snap = wait_status(runs, rid, "waiting_review")
    bad = [Requirement(**snap["requirements"][0]).model_copy(update={"text": "The radar works fast"}).model_dump(mode="json")]
    runs.review(rid, {"decision": "edit", "requirements": bad, "reviewer": "Alex", "revision": snap["revision"], "gate_id": snap["evidence_ids"]["gate"]})
    back = wait_status(runs, rid, "waiting_review")  # le juge refuse : retour à l'humain
    assert any(i["code"] == "R003" for i in back["pending_review"]["issues"])


def test_invalid_diagram_stops_early(container):
    rid = container.runs.start("flowchart LR\n A[Front Camera]:::sensor", "bad")
    snap = wait_status(container.runs, rid, "invalid_model")
    assert snap["model_issues"] and snap["requirements"] == []


def test_judge_loop_retries_bad_llm_output(container, monkeypatch):
    calls = {"n": 0}
    orig = container.llm.complete_json

    def flaky(task, system, prompt, context=None):
        out = orig(task, system, prompt, context)
        if task == "draft_requirements" and calls["n"] == 0:
            calls["n"] += 1
            out["requirements"] = out["requirements"][:1]  # couverture insuffisante
        return out

    monkeypatch.setattr(container.llm, "complete_json", flaky)
    rid = container.runs.start(AEB, "AEB")
    snap = wait_status(container.runs, rid, "waiting_review")
    assert calls["n"] == 1 and len(snap["requirements"]) >= 5  # 2e tentative corrigée par le juge


def test_simulation_acts_as_a_critic_and_fixes_the_draft(container):
    runs = container.runs
    rid = runs.start(AEB, "AEB")
    snap = wait_status(runs, rid, "waiting_review")
    ver = snap["verification"]
    assert ver["all_passed"] and ver["params"]["ttc_threshold_s"] > 1.6  # 1er brouillon (1,6 s) refusé par la simulation
    events = container.bus.get(rid)
    reports = [e for e in events if e["type"] == "verification"]
    assert len(reports) >= 2 and not reports[0]["data"]["report"]["all_passed"] and reports[-1]["data"]["report"]["all_passed"]
    assert any(e["type"] == "adversary" for e in events)


def test_gate_asks_for_critical_asil_and_always_mode(container):
    rid = container.runs.start(AEB, "AEB")  # ASIL C présent -> l'humain est sollicité
    snap = wait_status(container.runs, rid, "waiting_review")
    assert any("ASIL C" in r for r in snap["pending_review"]["reasons"])
    rid2 = container.runs.start(AEB, "AEB", "always")
    snap2 = wait_status(container.runs, rid2, "waiting_review")
    assert any("always" in r for r in snap2["pending_review"]["reasons"])


def test_gate_requires_human_even_below_asil_threshold(tmp_path):
    from app.config import Settings
    from app.deps import build_container

    c = build_container(Settings(llm_provider="mock", data_dir=str(tmp_path), checkpoint_backend="memory", hitl_min_asil="D", _env_file=None))
    rid = c.runs.start(AEB, "AEB")
    snap = wait_status(c.runs, rid, "waiting_review")
    assert not snap["auto"] and not snap["trace"] and all(q["status"] == "draft" for q in snap["requirements"])
    assert snap["pending_review"] and not c.memory.list("episodic")
