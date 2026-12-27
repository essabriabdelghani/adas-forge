"""Local-data tests. Skip explicitly when the private files have not been provisioned."""
import csv
import hashlib
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.datasets import load_nexar
from app.deps import build_container, set_container
from app.domain.simulation import MODEL_VERSION, Scenario
from app.judge.aeb_sim import ENGINEERING_SUITE, simulate
from app.main import app
from app.vision.evaluation import clip_row, event_rows, review_totals, verify_summary
from app.engineering import EngineeringStore, RunConflict
from app.vision.provenance import nexar_index, revision_context
from app.vision.schemas import VideoParams, VideoResult
from app.vision.validation import diagnostics
from tests.test_road_video import wait_video

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WEIGHTS = DATA / "models/yolox_tiny.onnx"
OUTPUT = Path(os.environ.get("P04_EVALUATION_DIR", ROOT / "evaluations/p04"))
pytestmark = pytest.mark.skipif(not (DATA / "nexar").is_dir() or not WEIGHTS.exists(),
                                reason="Local Nexar and Tiny weights required")


def test_real_api_uses_index_and_excludes_partial_clip(tmp_path):
    settings = Settings(llm_provider="mock", data_dir=str(tmp_path), dataset_dir=str(DATA), nexar_mode="required",
                        video_max_seconds=1, vision_allow_download=False, checkpoint_backend="memory", _env_file=None)
    container = build_container(settings)
    set_container(container)
    try:
        client = TestClient(app)
        index = client.get("/api/video/nexar").json()
        assert len(index) == 30 and sum(c["label"] for c in index) == 20
        assert {c["clip_id"] for c in index} == set(nexar_index(DATA))
        assert any(m["local"] and m["name"] == "yolox_tiny" for m in client.get("/api/detectors").json()["models"])
        job = client.post("/api/video/nexar/00822", json={"sample_fps": 5, "detector": "yolox_tiny"}).json()
        result = wait_video(container.videos, job["video_id"])
        assert result.status == "done" and result.processing["truncated"] and result.frames
        assert result.validation["nexar"] is None and result.validation["detections"] > 0
        assert result.model_info["version"] == hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()
        assert result.video_sha256 == hashlib.sha256((DATA / "nexar/collision/00822.mp4").read_bytes()).hexdigest()
        assert result.dataset["clip_id"] == "00822" and not result.revision_ref
        assert all(not e.requirements for e in result.events)
        assert client.get(f"/api/video/{result.id}/file", headers={"Range": "bytes=0-11"}).status_code == 206
    finally:
        set_container(None)


@pytest.mark.skipif(not (OUTPUT / "report.json").is_file(), reason="Run validate_road_video.py first")
def test_complete_selection_against_independent_labels_history_and_solver():
    data = load_nexar(DATA, "required")
    clips = nexar_index(DATA)
    report = json.loads((OUTPUT / "report.json").read_bytes())
    params = VideoParams(**report["params"])
    model = report["model"]
    assert model["version"] == hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()
    assert model["name"] == "yolox_tiny" and params.closing_offset_kph == 0
    rows = verify_summary(OUTPUT, clips, model, params, data.fingerprint)
    assert len(rows) == len(clips) == 30
    with closing(sqlite3.connect((OUTPUT / "engineering.db").resolve().as_uri()+"?mode=ro", uri=True)) as db:
        rid, rev = params.run_id, params.revision
        status, snapshot = db.execute("SELECT status,snapshot FROM runs WHERE id=? AND revision=?", (rid, rev)).fetchone()
        snap = json.loads(snapshot)
        assert status == "waiting_review" and not snap.get("approval") and snap["pending_review"]
        assert snap["dataset"]["fingerprint"] == data.fingerprint
        assert db.execute("SELECT count(*) FROM reviews WHERE run_id=?", (rid,)).fetchone()[0] == 0
        recorded = json.loads(db.execute("SELECT requirements FROM revisions WHERE run_id=? AND revision=?",
                                         (rid, rev)).fetchone()[0])
        assert recorded == snap["requirements"]
        requirements = {q["id"]: (q["uid"], q["version"]) for q in recorded}
        stored = dict(db.execute("SELECT id,payload FROM video_executions WHERE run_id=? AND revision=? AND status='done'",
                                 (rid, rev)))
    results = []
    for key, entry in clips.items():
        raw = (OUTPUT / f"{key}.json").read_bytes()
        r = VideoResult.model_validate_json(raw)
        assert VideoResult.model_validate_json(stored[r.id]) == r
        assert r.model_info == model and r.params == params and r.revision_ref == report["revision_ref"]
        assert r.revision_ref["sources"] == snap["verification"]["sources"]
        assert r.dataset == dict(entry, sha256=data.files[entry["file"]], manifest=data.fingerprint)
        assert r.video_sha256 == r.dataset["sha256"] and not r.processing["truncated"]
        assert r.processing["source_frames"] == r.processing["decoded_frames"]
        assert [f.frame for f in r.frames] == list(range(0, r.processing["source_frames"], r.processing["stride"]))
        assert all(a.t < b.t for a, b in zip(r.frames, r.frames[1:]))
        assert all(d.model_id == model["id"] and d.frame == f.frame and d.t == f.t
                   for f in r.frames for d in f.detections)
        assert Counter(d.track_id for f in r.frames for d in f.detections) == {t.id: t.hits for t in r.tracks}
        assert clip_row(r) == rows[key]
        assert all(r.validation[k] == v for k, v in diagnostics(r).items())
        starts = [f.t for i, f in enumerate(r.frames) if f.state == "braking" and
                  (i == 0 or r.frames[i-1].state != "braking")]
        valid = [t for t in starts if entry["label"] and entry["alert_s"]-2 <= t <= entry["event_s"]]
        assert rows[key]["anticipated"] == bool(valid)
        assert rows[key]["false_alarms"] == len(starts)-len(valid)
        assert rows[key]["lead_time_s"] == (round(entry["event_s"]-valid[0], 2) if valid else None)
        frames = {f.frame: f for f in r.frames}
        for e in r.events:
            assert set(e.assessments) == {s.id for s in ENGINEERING_SUITE}
            assert [k for k, a in e.assessments.items() if a.status == "candidate"] == (
                [e.scenario_id] if e.scenario_id else [])
            assert all(any(d.track_id == e.track_id and d.label == e.label for d in frames[i].detections)
                       for i in e.frames)
            assert e.anchor_frame in e.frames and e.anchor_s == frames[e.anchor_frame].t
            for q in e.requirements:
                assert requirements[q.req_id] == (q.uid, q.version)
                assert q.outcome in {"human_review", "not_verifiable"}
                assert any(q.req_id in ids for ids in snap["verification"]["sources"].values())
            if e.simulation:
                sim = e.simulation["simulation"]
                assert e.simulation["observed_braking_s"] is None and sim["simulator"] == MODEL_VERSION
                sc = Scenario(**sim["scenario"])
                assert sc.id == "custom" and sc.obstacle_distance_m == frames[e.anchor_frame].distance_m
                assert sc.obstacle_speed_kph == pytest.approx(params.ego_speed_kph - e.estimated_closure_mps * 3.6)
                assert all(getattr(sc, name) == value for name, value in snap["verification"]["params"].items())
                assert simulate(sc, record=False).model_dump(mode="json", exclude={"samples"}) == sim
            else:
                assert e.simulation_note
        results.append(r)
    assert len({r.id for r in results}) == 30
    assert review_totals(results) == report["review"]
    with (OUTPUT / "events.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows == [{k: "" if v is None else str(v) for k, v in row.items()}
                    for result in results for row in event_rows(result)]


@pytest.mark.skipif(not (OUTPUT / "report.json").is_file(), reason="Run validate_road_video.py first")
def test_archived_binding_and_atomic_publication(tmp_path):
    from scripts.validate_road_video import resume_run
    history, snap = resume_run(OUTPUT, tmp_path)
    r = VideoResult.model_validate_json((OUTPUT / "00208.json").read_bytes())
    entry = nexar_index(DATA)["00208"]
    assert revision_context(history, r.params, entry) == r.revision_ref
    assert entry["sha256"] == r.video_sha256
    entry["tables"]["selection.csv"] = "different"
    with pytest.raises(RunConflict):
        revision_context(history, r.params, entry)
    duplicate = r.model_copy(update={"id": "f"*32})
    with pytest.raises(sqlite3.IntegrityError):
        history.store_evaluation([duplicate, r])
    assert history.read_video(duplicate.id) is None
    history.store_evaluation([duplicate])
    assert EngineeringStore(history.path).read_video(duplicate.id) == duplicate
    assert history.snapshot(snap["id"]) == snap
