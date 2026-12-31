from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.deps import build_container, set_container
from app.engineering import RunConflict
from app.examples import EXAMPLES
from app.main import app
from tests.conftest import AEB, wait_status


def decision(snap, action="approve", **extra):
    return {"revision": snap["revision"], "gate_id": snap["pending_review"]["gate_id"], "reviewer": "Engineer A", "decision": action, **extra}


def edit_ttc(snap, value):
    rows = deepcopy(snap["requirements"])
    q = next(r for r in rows if "time-to-collision" in r["text"])
    q["text"] = f"The AEB Controller shall request braking when the time-to-collision is below {value} s."
    return decision(snap, "edit", requirements=rows)


def test_early_trigger_cannot_win_approval_with_insufficient_warning(container):
    runs = container.runs
    rid = runs.start(AEB)
    first = wait_status(runs, rid, "waiting_review", 30)
    runs.review(rid, edit_ttc(first, "2.4"))
    blocked = wait_status(runs, rid, "waiting_review", 30)
    assert blocked["verification"]["all_passed"]
    assert any("Warning lead" in b and "ccrs-80" in b for b in blocked["blockers"])
    with pytest.raises(RunConflict):
        runs.review(rid, decision(blocked))


def test_edit_must_be_rechecked_and_separately_approved(container):
    runs = container.runs
    rid = runs.start(AEB, "AEB")
    first = wait_status(runs, rid, "waiting_review")
    runs.review(rid, edit_ttc(first, "0.3"))
    failed = wait_status(runs, rid, "waiting_review")
    assert failed["revision"] == first["revision"] + 1
    assert failed["blockers"] and not any(o["passed"] for o in failed["verification"]["outcomes"])
    assert failed["adversary"][0]["scenario"]["ttc_threshold_s"] == 0.3
    assert all(q["status"] != "approved" for q in failed["requirements"])
    assert not failed["trace"] and not any(e["type"] == "run_completed" for e in container.bus.get(rid))
    with pytest.raises(RunConflict):
        runs.review(rid, decision(failed))
    runs.review(rid, edit_ttc(failed, "2.2"))
    fixed = wait_status(runs, rid, "waiting_review")
    assert not fixed["blockers"] and fixed["verification"]["all_passed"]
    with pytest.raises(RunConflict):
        runs.review(rid, decision(first))
    runs.review(rid, decision(fixed))
    done = wait_status(runs, rid, "completed")
    assert done["approval"]["revision"] == fixed["revision"]
    history = runs.history.history(rid)
    revisions = history["revisions"]
    assert [r["origin"] for r in revisions] == ["generated", "generated", "edited", "edited"]
    assert revisions[0]["provenance"]["provider"] == "mock"
    assert history["source"] == AEB and history["snapshot"]["model"]["blocks"]
    for rev in revisions:
        assert any(e["stage"] == "validation" for e in rev["evidence"])
        report = next(e["payload"] for e in rev["evidence"] if e["stage"] == "verification")
        assert report["simulator"] == "aeb-longitudinal/v2"
        for outcome in report["outcomes"]:
            assert outcome["scenario"]["step_s"] == report["step_s"]
            assert outcome["checks"] and outcome["metrics"]["duration_s"] > 0
            assert outcome["outcome"] in {"stopped", "speed_matched", "collision"}
        assert report["outcomes"][0]["scenario"]["ego_speed_kph"] == 30
        link = report["links"][0]
        assert any(q["uid"] == link["requirement_uid"] and q["version"] == link["version"]
                   for q in rev["requirements"])
    assert revisions[-1]["changes"][0]["fields"]["text"]["before"].endswith("0.3 s.")
    approval = revisions[-1]["reviews"][0]
    assert approval["outcome"] == "approved"
    assert approval["reviewed_evidence"] == fixed["evidence_ids"]
    assert approval["final_evidence"] == done["evidence_ids"]
    assert set(approval["final_evidence"].values()).isdisjoint(approval["reviewed_evidence"].values())
    assert revisions[-2]["reviews"][0]["outcome"] == "edited"
    assert len({r["requirements"][3]["uid"] for r in revisions}) == 1
    assert done["requirements"][3]["version"] == 4
    assert sum(e["type"] == "interrupt" for e in container.bus.get(rid)) == 3


def test_changed_evidence_requires_fresh_review_even_when_suite_passes(container, monkeypatch):
    from app.graph import builder

    runs = container.runs
    rid = runs.start(AEB)
    snap = wait_status(runs, rid, "waiting_review")
    original = builder.worst_cases

    def different_search(params, **kwargs):
        return original(params, **{**kwargs, "limit": 1})

    monkeypatch.setattr(builder, "worst_cases", different_search)
    runs.review(rid, decision(snap))
    changed = wait_status(runs, rid, "waiting_review")
    assert any("Evidence changed" in r for r in changed["gate_reasons"])
    assert not changed.get("approval") and not changed["trace"]
    with pytest.raises(RunConflict):
        runs.review(rid, decision(snap))
    runs.review(rid, decision(changed))
    wait_status(runs, rid, "completed")
    reviews = runs.history.history(rid)["revisions"][-1]["reviews"]
    assert [r["outcome"] for r in reviews] == ["blocked", "approved"]


@pytest.mark.parametrize("duplicate", [False, True])
def test_partial_or_duplicate_scenario_evidence_blocks_approval(container, monkeypatch, duplicate):
    from app.judge import verification

    runs = container.runs
    rid = runs.start(AEB)
    snap = wait_status(runs, rid, "waiting_review")
    original = verification.run_suite_with

    def incomplete_results(params):
        outcomes = original(params)
        return outcomes[:-1] + (outcomes[:1] if duplicate else [])

    monkeypatch.setattr(verification, "run_suite_with", incomplete_results)
    runs.review(rid, decision(snap))
    blocked = wait_status(runs, rid, "waiting_review")
    assert blocked["blockers"] and blocked["verification"] is None
    assert not blocked.get("approval") and not blocked["trace"]
    rev = runs.history.history(rid)["revisions"][-1]
    error = next(e["payload"] for e in rev["evidence"] if e["stage"] == "verification_error")
    assert error["issue"]["code"] == "V002" and len(error["expected_ids"]) == 4
    assert len(error["partial_results"]) == (4 if duplicate else 3)
    assert rev["reviews"][-1]["outcome"] == "blocked"


def test_approval_storage_error_never_publishes_success(container, monkeypatch):
    runs = container.runs
    rid = runs.start(AEB)
    snap = wait_status(runs, rid, "waiting_review")
    finish = runs.history.finish

    def unavailable(rid, result, review_id):
        if result["status"] == "completed":
            raise RuntimeError("Could not publish revision.")
        finish(rid, result, review_id)

    monkeypatch.setattr(runs.history, "finish", unavailable)
    runs.review(rid, decision(snap))
    failed = wait_status(runs, rid, "failed")
    assert not failed.get("approval") and not failed["trace"]
    assert not container.memory.list("episodic")
    assert not any(e["type"] == "run_completed" for e in container.bus.get(rid))
    review = runs.history.history(rid)["revisions"][-1]["reviews"][0]
    assert review["outcome"] == "failed" and review["reviewed_evidence"] == snap["evidence_ids"]
    assert review["resulting_revision"] is None and review["final_evidence"] is None


def test_rejection_survives_redraft_and_restart(tmp_path):
    s = Settings(llm_provider="mock", embedding_provider="hash", data_dir=str(tmp_path),
                 checkpoint_backend="sqlite", _env_file=None)
    a = build_container(s)
    rid = a.runs.start(AEB, "AEB")
    original = wait_status(a.runs, rid, "waiting_review")
    b = build_container(s)
    assert b.runs.snapshot(rid) == original
    b.runs.review(rid, decision(original, "reject", feedback="Missing false activation", save_as_rule=True))
    changed = wait_status(b.runs, rid, "waiting_review")
    old = next(q for q in original["requirements"] if q["block_ids"] == ["HMI"])
    new = next(q for q in changed["requirements"] if q["block_ids"] == ["HMI"])
    assert old["uid"] == new["uid"] and old["id"] != new["id"]
    b.runs.review(rid, decision(changed))
    done = wait_status(b.runs, rid, "completed")
    c = build_container(s)
    assert c.runs.snapshot(rid) == done
    history = c.runs.history.history(rid)
    reviews = [d for r in history["revisions"] for d in r["reviews"]]
    assert [d["outcome"] for d in reviews] == ["rejected", "approved"]
    assert reviews[0]["request"]["feedback"] == "Missing false activation"
    assert len(c.memory.list("procedural")) == 1
    assert c.runs.history.list_runs()[0]["status"] == "completed"


def test_request_changes_holds_draft_across_restart_until_an_actual_edit(tmp_path):
    settings = Settings(llm_provider="mock", embedding_provider="hash", data_dir=str(tmp_path),
                        checkpoint_backend="sqlite", _env_file=None)
    service = build_container(settings).runs
    rid = service.start(AEB, "Disposable change request")
    first = wait_status(service, rid, "waiting_review", 30)
    assert not first["blockers"]
    comment = "Clarify the controller trigger."
    for extra in ({"feedback": " "}, {"feedback": comment, "requirements": first["requirements"]}):
        with pytest.raises(ValueError):
            service.review(rid, decision(first, "request_changes", **extra))
    service.review(rid, decision(first, "request_changes", feedback=comment, reviewer="Reviewer B"))
    held = wait_status(service, rid, "waiting_review", 30)
    assert held["blockers"] and comment in held["pending_review"]["reasons"]
    assert held["revision"] == first["revision"] and not held.get("approval")
    assert held["requirements"] == first["requirements"] and held["verification"] == first["verification"]
    assert held["evidence_ids"]["gate"] != first["evidence_ids"]["gate"]
    for stage in ("validation", "verification", "adversary"):
        assert held["evidence_ids"][stage] == first["evidence_ids"][stage]

    service = build_container(settings).runs
    assert service.snapshot(rid) == held
    with pytest.raises(RunConflict):
        service.review(rid, decision(held))
    with pytest.raises(RunConflict):
        service.review(rid, edit_ttc(first, "2.2"))
    with pytest.raises(ValueError, match="at least one"):
        service.review(rid, decision(held, "edit", requirements=held["requirements"]))
    service.review(rid, edit_ttc(held, "2.2"))
    changed = wait_status(service, rid, "waiting_review", 30)
    assert changed["revision"] == first["revision"] + 1 and not changed.get("approval")
    assert not changed["blockers"] and changed["evidence_ids"]["verification"] != held["evidence_ids"]["verification"]
    revs = service.history.history(rid)["revisions"]
    request, edit = revs[-2]["reviews"]
    assert (request["reviewer"], request["decision"], request["outcome"], request["request"]["feedback"]) == (
        "Reviewer B", "request_changes", "changes_requested", comment)
    assert request["resulting_revision"] == first["revision"] and request["reviewed_evidence"] == first["evidence_ids"]
    assert request["final_evidence"] == edit["reviewed_evidence"] == held["evidence_ids"]
    assert 0 < request["created_at"] <= request["finished_at"] <= edit["created_at"] <= edit["finished_at"]
    assert edit["outcome"] == "edited" and not revs[-1]["reviews"]


def test_invalid_parameters_and_unsupported_diagrams_never_pass(container):
    runs = container.runs
    rid = runs.start(AEB)
    snap = wait_status(runs, rid, "waiting_review")
    runs.review(rid, edit_ttc(snap, "5.0"))
    invalid = wait_status(runs, rid, "waiting_review")
    assert invalid["verification"] is None and invalid["adversary"] == []
    assert invalid["validation_issues"][0]["code"] == "V001" and invalid["blockers"]
    rid = runs.start(next(e["source"] for e in EXAMPLES if e["id"] == "lka"))
    other = wait_status(runs, rid, "waiting_review")
    assert other["profile"] == "unsupported" and other["verification"] is None and other["blockers"]


def test_review_api_rejects_stale_unattributed_and_invalid_decisions(container):
    set_container(container)
    try:
        client = TestClient(app)
        rid = client.post("/api/runs", json={"source": AEB}).json()["run_id"]
        snap = wait_status(container.runs, rid, "waiting_review")
        url = f"/api/runs/{rid}"
        assert client.get("/api/runs").json()[0]["id"] == rid
        assert client.get("/api/runs/missing/history").status_code == 404
        for invalid in [{"decision": "approve"}, decision(snap, reviewer=" "),
                        decision(snap, "edit", requirements=[]), decision(snap, requirements=snap["requirements"]),
                        decision(snap, "edit", requirements=[{**snap["requirements"][0], "uid": "unknown"}])]:
            assert client.post(url + "/review", json=invalid).status_code == 422
        assert client.post(url + "/review", json=decision(snap, revision=1)).status_code == 409
        assert client.post(url + "/review", json=edit_ttc(snap, "0.3")).status_code == 200
        bad = wait_status(container.runs, rid, "waiting_review")
        assert client.post(url + "/review", json=decision(bad)).status_code == 409
        assert client.get(url + "/export/trace").status_code == 409
        h = client.get(url + "/history").json()
        assert h["revisions"][-2]["reviews"][0]["reviewer"] == "Engineer A"
        assert h["snapshot"]["status"] == "waiting_review"
    finally:
        set_container(None)
