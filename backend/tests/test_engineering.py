import sqlite3

import pytest

from app.domain.models import Requirement
from app.domain.revisions import assign_identities, changes
from app.engineering import EngineeringStore, RunConflict
from app.judge.requirements_validator import validate_requirements
from tests.test_verification import MODEL, good_set


def test_regeneration_preserves_lineage_but_never_reuses_positional_identity():
    original = assign_identities([], good_set("1.6"), human=False)
    draft = good_set("1.7")
    draft.insert(0, Requirement(id="REQ-001", block_ids=["AEB"], text="The controller shall ignore false alarms."))
    for n, q in enumerate(draft, 1):
        q.id = f"REQ-{n:03d}"
    new = assign_identities(original, draft, human=False)
    assert new[0].uid not in {q.uid for q in original}
    assert new[3].uid == original[2].uid and new[3].version == 2
    assert new[-1].uid == original[-1].uid
    diff = changes([q.model_dump() for q in original], [q.model_dump() for q in new])
    assert diff[2]["fields"]["text"]["before"] == original[2].text
    assert diff[-1]["action"] == "added"
    with pytest.raises(ValueError):
        assign_identities(new, [original[2]], human=True)
    with pytest.raises(ValueError):
        assign_identities(new, [new[0], new[0]], human=True)


def test_execution_records_match_actual_scope():
    rows = []
    validate_requirements([], MODEL, checks=rows)
    assert len(rows) == 1 and rows[0]["rule"] == "R000" and not rows[0]["passed"]
    reqs = assign_identities([], good_set(), human=False)
    reqs[0].text = "The radar shall sense and shall react."
    rows = []
    issues = validate_requirements(reqs, MODEL, checks=rows)
    assert any(i.code == "R003" for i in issues)
    checks = {row["rule"]: row["passed"] for row in rows if row["requirement_uid"] == reqs[0].uid}
    assert checks["R004"] and not checks["R003"] and not checks["R007"]


def test_persistent_review_claim_and_transaction(tmp_path):
    db = tmp_path / "engineering.db"
    a, b = EngineeringStore(db), EngineeringStore(db)
    a.start("run", "t", "flowchart LR", {"created_at": 1})
    a.revision("run", 1, "generated", {}, [])
    gate = a.record("run", 1, "gate", {"blockers": []})
    a.finish("run", {"status": "waiting_review", "revision": 1, "evidence_ids": {"gate": gate}}, None)
    with pytest.raises(sqlite3.IntegrityError):
        b.record("run", 2, "validation", {})
    req = {"revision": 1, "gate_id": gate, "reviewer": "Tester", "decision": "reject"}
    review_id = b.claim("run", req)
    with pytest.raises(RunConflict):
        a.claim("run", req)
    with pytest.raises(RunConflict):
        a.finish("run", {"status": "completed", "revision": 1, "blockers": []}, review_id)
    assert b.history("run")["revisions"][0]["reviews"][0]["outcome"] == "pending"
    assert b.snapshot("run")["status"] == "running"
