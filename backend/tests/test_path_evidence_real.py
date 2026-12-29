"""Archived alarms and paired evaluation. Never write to either original store."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.config import Settings
from app.deps import build_container
from app.vision.analyzer import derive_events, video_digest
from app.vision.audit import audit_links
from app.vision.evaluation import replay_standard, reuse_clip, review_totals
from app.vision.provenance import attach_revision
from app.vision.schemas import VideoResult
from scripts.remediate_road_video import paired_clip, summary, verify_checkpoint
from scripts.validate_road_video import resume_run

ROOT = Path(__file__).resolve().parents[1] / "evaluations"
BASE = ROOT / "p04"
OUT = Path(os.environ.get("P041_EVALUATION_DIR", ROOT / "p04_1"))
pytestmark = pytest.mark.skipif(not (BASE / "engineering.db").is_file(), reason="Private P0.4 cache required")


def load(root, key):
    return VideoResult.model_validate_json((root / (key + ".json")).read_bytes())


@pytest.mark.parametrize("clip,track,source,deferred", [
    ("01429", 55, 450, False), ("01429", 78, 606, False), ("01429", 96, 732, False),
    ("01486", 135, 840, False), ("01518", 39, 648, True), ("01267", 25, 192, False),
])
def test_each_normal_alarm(clip, track, source, deferred):
    r = load(BASE, clip)
    request = next(x for x in r.validation["requests"] if x["source_frame"] == source)
    assert request["track_id"] == track
    derive_events(r, experimental_path_check=True)
    assert (request in r.validation["requests"]) is not deferred
    if deferred:
        check, = r.validation["deferred_requests"]
        assert check["frames"] == [636, 642, 648] and check["track_id"] == track
        assert next(f.state for f in r.frames if f.t == check["at_s"]) == "warning"
        assert not r.validation["braking_onsets_s"]


def test_original_checkpoint_rejects_changed_gate_and_extra_history(tmp_path):
    history, snap = resume_run(BASE, tmp_path)
    report = json.loads((BASE / "report.json").read_bytes())
    verify_checkpoint(history, snap, report)
    changed = dict(snap, pending_review=dict(snap["pending_review"], gate_id=7))
    with pytest.raises(ValueError, match="review gate"):
        verify_checkpoint(history, changed, report)
    history.store_evaluation([load(BASE, "01518").model_copy(update={"id": "f"*32})])
    with pytest.raises(ValueError, match="video history"):
        verify_checkpoint(history, snap, report)


@pytest.mark.skipif(not (OUT / "01518.json").is_file(), reason="Run remediate_road_video.py first")
def test_standard_resume_keeps_the_original_01518_onset():
    r = load(BASE, "01518")
    args = r.dataset, r.model_info, r.params, r.revision_ref
    assert reuse_clip(BASE / "01518.json", *args).validation["braking_onsets_s"] == [22.0]
    with pytest.raises(ValueError, match="Experimental evidence"):
        reuse_clip(OUT / "01518.json", *args)


def test_broken_link_or_detection_fails_audit():
    r = load(BASE, "00208")
    event = next(e for e in r.events if e.requirements)
    q = event.requirements[0]
    q.version += 1
    with pytest.raises(ValueError, match="requirement"):
        audit_links(r, r.revision_ref)
    q.version -= 1
    next(f for f in r.frames if f.frame == event.anchor_frame).detections.clear()
    with pytest.raises(ValueError, match="detection"):
        audit_links(r, r.revision_ref)


@pytest.mark.parametrize("defect", ["unknown_case", "wrong_case", "wrong_track", "wrong_units", "observed"])
def test_scenario_and_physics_joins_fail_closed(defect):
    r = load(BASE, "00208")
    e = next(e for e in r.events if e.scenario_id and e.simulation)
    if defect == "unknown_case":
        e.assessments["unknown"] = e.assessments.pop(e.scenario_id)
    elif defect == "wrong_case":
        e.scenario_id = "crossing"
    elif defect == "wrong_track":
        e.simulation["track_id"] += 1
    elif defect == "wrong_units":
        e.simulation["simulation"]["scenario"]["obstacle_speed_kph"] /= 3.6
    else:
        e.simulation["observed_braking_s"] = e.simulation["predicted_braking_s"]
    with pytest.raises(ValueError, match="scenario|simulation"):
        audit_links(r, r.revision_ref)


@pytest.mark.skipif(not (ROOT.parent / ".pytest_cache/p04-nexar/checkpoints.db").is_file(),
                    reason="Original private graph checkpoint required")
def test_original_review_interrupt_on_disposable_copy(tmp_path):
    source = ROOT.parent / ".pytest_cache/p04-nexar"
    for name in ("engineering.db", "checkpoints.db", "memory.db"):
        with closing(sqlite3.connect((source / name).as_uri() + "?mode=ro", uri=True)) as original, \
                closing(sqlite3.connect(tmp_path / name)) as copy:
            original.backup(copy)
    runs = build_container(Settings(data_dir=str(tmp_path), llm_provider="mock", embedding_provider="hash",
                                    checkpoint_backend="sqlite", _env_file=None)).runs
    rid = json.loads((BASE / "report.json").read_bytes())["run_id"]
    try:
        snap = runs.snapshot(rid)
        checkpoint = runs._checkpoint(rid)
        assert checkpoint.next == ("human_review",) and runs._pending(checkpoint) == [snap["pending_review"]]
        assert snap["status"] == "waiting_review" and not snap.get("approval") and not snap["auto"]
        assert snap["revision"] == 2 and snap["pending_review"]["gate_id"] == 6
        assert len(snap["requirements"]) == 6 and all(q["status"] == "draft" for q in snap["requirements"])
        assert not any(rev["reviews"] for rev in runs.history.history(rid)["revisions"])
        assert runs.snapshot(rid) == snap
    finally:
        runs.graph.checkpointer.conn.close()


@pytest.mark.skipif(not (OUT / "engineering.db").is_file(), reason="Run remediate_road_video.py first")
def test_standard_replay_isolated_from_every_paired_execution():
    for c in json.loads((OUT / "comparison.json").read_bytes())["clips"]:
        old, new = load(BASE, c["clip"]), load(OUT, c["clip"])
        assert new.id != old.id and new.processing["source_video_id"] == old.id
        assert new.processing["experimental_path_check"] and not old.processing.get("experimental_path_check")
        with pytest.raises(ValueError, match="Experimental evidence"):
            replay_standard(new)
        replay_standard(old)
        assert old.validation["requests"] == c["before"]["requests"]
        assert old.validation["braking_onsets_s"] == c["before"]["onsets_s"]
        assert not old.validation["deferred_requests"]


@pytest.mark.skipif(not (OUT / "engineering.db").is_file(), reason="Run remediate_road_video.py first")
def test_paired_replay_against_archived_samples_and_history():
    report = json.loads((OUT / "report.json").read_bytes())
    delta = json.loads((OUT / "comparison.json").read_bytes())
    assert report["source_report_sha256"] == video_digest(BASE / "report.json")
    assert report["source_events_sha256"] == video_digest(BASE / "events.csv")
    assert report["revision"] == 2 and report["review_status"] == "waiting_review"
    assert report["approval"] is None and report["physical_ground_truth"] is None
    context = report["revision_ref"]
    with closing(sqlite3.connect((OUT / "engineering.db").resolve().as_uri()+"?mode=ro", uri=True)) as db:
        assert db.execute("SELECT count(*) FROM reviews").fetchone() == (0,)
        stored = dict(db.execute("SELECT id,payload FROM video_executions WHERE run_id=? AND revision=2",
                                 (report["run_id"],)))
    assert len(stored) == 60
    before, after = [], []
    assert len(set(report["reused_clips"])) == len(delta["clips"]) == 30
    for c in delta["clips"]:
        key = c["clip"]
        old, new = load(BASE, key), load(OUT, key)
        for r in (old, new):
            assert r == VideoResult.model_validate_json(stored[r.id])
        assert old.params == new.params and old.model_info == new.model_info
        assert old.tracks == new.tracks and old.dataset == new.dataset
        assert old.video_sha256 == new.video_sha256
        assert new.processing["source_result_sha256"] == video_digest(BASE / (key + ".json"))
        copy = old.model_copy(deep=True)
        derive_events(copy, experimental_path_check=True)
        attach_revision(copy, context)
        assert new.frames == copy.frames and new.validation == copy.validation
        for a, b in zip(new.events, copy.events, strict=True):
            assert a.match_state in {"no_match", "uncertain", "candidate"}
            assert len(a.assessments) == 12
            if b.simulation:
                b.simulation["executed_at"] = a.simulation["executed_at"]
            assert a == b
        assert c == paired_clip(old, new, context)
        before.append(old)
        after.append(new)
    assert delta["before"] == summary(before) and delta["before"]["links"] == 221
    assert delta["after"] == summary(after) == report["totals"]
    assert review_totals(after) == report["review"]
    assert {r.dataset["clip_id"] for r in after if r.validation["nexar"]["anticipated"]} == {
        "00208", "00948", "00171"}
    assert {(r.dataset["clip_id"], e.id, e.proposed_id, e.match_state) for r in after for e in r.events
            if e.proposed_id} == {("00208", "E003", "ccrm-50-20", "uncertain"),
                                  ("00208", "E006", "ccrs-50", "uncertain"),
                                  ("00128", "E003", "ccrm-50-20", "uncertain"),
                                  ("00408", "E001", "crossing", "uncertain")}
