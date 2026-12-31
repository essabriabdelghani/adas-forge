"""Integration on the existing controlled tracker fixture and disposable SQLite files."""
from copy import deepcopy
import hashlib

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.deps import build_container, set_container
from app.main import app
from tests.conftest import AEB, wait_status
from tests.test_review_history import decision
from tests.test_road_video import wait_video
from tests.test_vision import ScriptedDetector, make_video


@pytest.fixture
def linked(tmp_path):
    settings = Settings(data_dir=str(tmp_path), llm_provider="mock", checkpoint_backend="sqlite",
                        embedding_provider="hash", nexar_mode="off", _env_file=None)
    service = build_container(settings)
    set_container(service)
    try:
        with TestClient(app) as client:
            rid = service.runs.start(AEB)
            snap = wait_status(service.runs, rid, "waiting_review", 40)
            service.videos._injected = ScriptedDetector()
            source = tmp_path / "fixture.mp4"
            make_video(source)
            data = dict(snap["verification"]["params"], run_id=rid, revision=snap["revision"], sample_fps=10)
            upload = client.post("/api/video", files={"file": ("test.mp4", source.read_bytes())}, data=data)
            result = wait_video(service.videos, upload.json()["video_id"])
            event = result.events[0]
            link = event.requirements[0]
            pick = dict(video_id=result.id, event_id=event.id, requirement_uid=link.uid,
                        requirement_version=link.version)
            yield client, service, rid, snap, pick
    finally:
        set_container(None)
        service.close()


def test_decision_checks_exact_evidence_and_keeps_gate_on_error(linked):
    client, service, rid, snap, pick = linked
    url = f"/api/runs/{rid}/review"
    for value in (None, "  "):
        assert client.post(url, json=decision(snap, "reject", feedback=value)).status_code == 422
    for bad in (dict(event_id="E999"), dict(video_id="a"*32), dict(requirement_uid="b"*32),
                dict(requirement_version=99), dict(requirement_version=None, requirement_uid=None)):
        body = decision(snap, video={**pick, **bad})
        assert client.post(url, json=body).status_code == 409
    assert client.post(url, json=decision(snap, video={**pick, "anchor_s": 0})).status_code == 422
    assert service.runs.snapshot(rid) == snap
    assert not service.runs.history.history(rid)["revisions"][-1]["reviews"]
    with service.runs.history._connection() as db:
        db.execute("UPDATE video_executions SET status='failed' WHERE id=?", (pick["video_id"],))
    assert client.post(url, json=decision(snap, video=pick)).status_code == 409
    assert client.get(f"/api/video/{pick['video_id']}/evidence").status_code == 404
    with service.runs.history._connection() as db:
        db.execute("UPDATE video_executions SET status='done' WHERE id=?", (pick["video_id"],))
    other = service.runs.start(AEB)
    another = wait_status(service.runs, other, "waiting_review", 40)
    assert client.post(f"/api/runs/{other}/review", json=decision(another, video=pick)).status_code == 409
    body = decision(snap, "reject", feedback="Review this source track.", video=pick)
    assert client.post(url, json=body).status_code == 200
    wait_status(service.runs, rid, "waiting_review", 40)
    review = service.runs.history.history(rid)["revisions"][snap["revision"]-1]["reviews"][0]
    assert review["outcome"] == "rejected" and review["request"]["video"] == pick
    assert review["video_evidence"]["event"]["id"] == pick["event_id"]


def test_citation_cannot_be_detached_reassigned_or_orphaned(linked):
    client, service, rid, snap, pick = linked
    rows = deepcopy(snap["requirements"])
    target = next(q for q in rows if q["uid"] == pick["requirement_uid"])
    citation = f"Review evidence {pick['video_id']}/{pick['event_id']}, track detail."
    target["rationale"] += " " + citation

    def submit(requirements, video):
        return client.post(f"/api/runs/{rid}/review", json=decision(
            snap, "edit", requirements=requirements, video=video))

    assert submit(rows, None).status_code == 422
    assert submit(rows, {**pick, "event_id": "E999"}).status_code == 422
    assert submit([q for q in rows if q is not target], pick).status_code == 422
    other = next(q for q in rows if q is not target)
    other["rationale"] += " " + citation
    assert submit(rows, pick).status_code == 422
    assert service.runs.snapshot(rid) == snap
    assert not service.runs.history.history(rid)["revisions"][-1]["reviews"]
    other["rationale"] = next(q["rationale"] for q in snap["requirements"] if q["uid"] == other["uid"])
    assert submit(rows, pick).status_code == 200
    new = wait_status(service.runs, rid, "waiting_review", 40)
    assert new["revision"] == snap["revision"] + 1
    # An inherited citation refers to the earlier review. No relinking to a new revision.
    after = deepcopy(new["requirements"])
    next(q for q in after if q["uid"] == pick["requirement_uid"])["rationale"] += " Follow-up."
    assert client.post(f"/api/runs/{rid}/review", json=decision(
        new, "edit", requirements=after)).status_code == 200
    wait_status(service.runs, rid, "waiting_review", 40)


def test_event_edit_requires_new_checks_and_separate_approval(linked):
    client, service, rid, snap, pick = linked
    url = f"/api/runs/{rid}/review"
    hold = decision(snap, "request_changes", feedback="Explain the event uncertainty.", video=pick)
    assert client.post(url, json=hold).status_code == 200
    held = wait_status(service.runs, rid, "waiting_review", 40)
    assert held["blockers"] and held["revision"] == snap["revision"]
    assert client.post(url, json=decision(held, video=pick)).status_code == 409
    rows = deepcopy(held["requirements"])
    next(q for q in rows if q["uid"] == pick["requirement_uid"])["rationale"] += " Check range calibration."
    edit = decision(held, "edit", video=pick, requirements=rows)
    assert client.post(url, json=edit).status_code == 200
    new = wait_status(service.runs, rid, "waiting_review", 40)
    assert new["revision"] == held["revision"] + 1 and not new.get("approval")
    assert new["evidence_ids"]["validation"] != held["evidence_ids"]["validation"]
    assert client.post(url, json=decision(new, video=pick)).status_code == 409
    assert client.post(url, json=decision(new)).status_code == 200
    wait_status(service.runs, rid, "completed", 40)
    manifest = client.get(f"/api/runs/{rid}/history").json()["video_manifest"]
    entry, = manifest["entries"]
    assert pick["event_id"] in entry["event_ids"] and entry["video_id"] == pick["video_id"]
    for artifact in entry["artifacts"].values():
        response = client.get(artifact["url"])
        assert response.status_code == 200
        assert hashlib.sha256(response.content).hexdigest() == artifact["sha256"]
    assert service.close()
    restarted = build_container(service.settings)
    try:
        history = restarted.runs.history.history(rid)
        old, final = history["revisions"][-2:]
        assert [r["outcome"] for r in old["reviews"]] == ["changes_requested", "edited"]
        assert final["provenance"]["review_id"] == old["reviews"][-1]["id"]
        assert final["provenance"]["video"] == pick
        assert final["reviews"][0]["outcome"] == "approved"
        assert final["reviews"][0]["video_evidence"] is None
        frozen = old["reviews"][-1]["video_evidence"]
        assert old["reviews"][0]["video_evidence"] == frozen
        assert frozen["artifacts"] == entry["artifacts"]
        assert frozen["requirement"]["uid"] == pick["requirement_uid"]
        assert frozen["track"]["id"] == frozen["event"]["track_id"]
        assert [f["frame"] for f in frozen["observations"]] == frozen["event"]["frames"]
        assert frozen["parameters"]["run_id"] == rid
        assert restarted.videos.get(pick["video_id"]).status == "done"
        # Losing the test job must not erase the decision's original snapshot.
        with restarted.runs.history._connection() as db:
            db.execute("DELETE FROM video_executions WHERE id=?", (pick["video_id"],))
        after = restarted.runs.history.history(rid)
        assert after["video_manifest"]["entries"] == []
        assert after["revisions"][-2]["reviews"][-1]["video_evidence"] == frozen
    finally:
        restarted.close()
