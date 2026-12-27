"""P0.4 synthetic fixtures test invariants, never road performance."""
import json
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.deps import set_container
from app.engineering import EngineeringStore
from app.judge.aeb_sim import ENGINEERING_SUITE, simulate
from app.main import app
from app.vision.analyzer import analyze_video
from app.vision.controller import run_controller
from app.vision.detector import YoloxDetector, _grids
from app.vision.evaluation import reuse_clip
from app.vision.events import assess_cases, events_for, project
from app.vision.frames import samples
from app.vision.history import LEASE
from app.vision.schemas import Detection, VideoFrame, VideoParams, VideoResult
from app.vision.service import VideoService
from app.vision.tracking import Tracker
from app.vision.validation import aggregate, score_clip
from tests.conftest import AEB, wait_status
from tests.test_vision import ScriptedDetector, det, make_video


@pytest.mark.parametrize("kwargs", [{"sample_fps": 0}, {"confidence": float("nan")}, {"classes": ["plane"]},
                                    {"classes": ["car", "car"]}, {"revision": 1}, {"run_id": "a"*32}])
def test_settings_reject_invalid_inputs(kwargs):
    with pytest.raises(ValidationError):
        VideoParams(**kwargs)


def test_boxes_and_confidence(tmp_path):
    clipped = det(.01, .1)
    assert clipped.clipped and clipped.x == 0 and clipped.w == pytest.approx(.06)
    with pytest.raises(ValidationError):
        det(1.3, .1)
    with pytest.raises(ValidationError):
        Detection(label="car", x=.1, y=.1, w=.2, h=.1, score=float("nan"))

    class Mixed:
        def detect(self, image):
            return [clipped, det(.5, .1, label="person"), det(.5, .08).model_copy(update={"score": .2})]

    path = tmp_path / "clip.mp4"
    make_video(path, seconds=1)
    r = analyze_video(path, Mixed(), VideoParams(classes=["car"], confidence=.5, sample_fps=5))
    assert r.summary.labels == {"car": 5} and len(r.tracks) == 1
    assert all(f.distance_m is f.ttc_s is None for f in r.frames) and not r.events
    assert r.validation["box_ground_truth"] is r.validation["track_ground_truth"] is False
    assert r.validation["human_reviewed"] is None


@pytest.mark.parametrize("malformed", ["shape", "nan", "invalid_probability"])
def test_malformed_inference_rejected(malformed):
    model = YoloxDetector.__new__(YoloxDetector)
    model.size, model.input_name = (32, 32), "image"
    model.grids, model.strides = _grids(model.size)
    values = np.zeros((1, len(model.grids), 85 if malformed != "shape" else 84), dtype=np.float32)
    values[0, 0, 4] = np.nan if malformed == "nan" else 2
    model.sess = type("Session", (), {"run": lambda *args: [values]})()
    with pytest.raises(ValueError, match="Invalid YOLOX"):
        model.detect(np.zeros((32, 32, 3), np.uint8))


def test_clock_and_source_frames(tmp_path):
    path = tmp_path / "test.mp4"
    make_video(path, seconds=2)
    meta = {}
    rows = list(samples(path, 1, 5, meta))
    assert [i for i, _, _ in rows] == [0, 5, 10, 15, 20]
    assert [t for _, t, _ in rows] == pytest.approx([0, .2, .4, .6, .8])
    assert meta["decoded_frames"] == 25 and meta["source_frames"] == 50 and meta["truncated"]
    for name in ("empty.mp4", "bad.csv"):
        (tmp_path / name).touch()
        with pytest.raises(ValueError):
            list(samples(tmp_path / name, 1, 5, {}))


def test_tracker_associates_once_and_expires():
    tracker = Tracker(.2)
    tracker.update([det(.5, .1)], 0, 0)
    boxes = [det(.52, .1), det(.5, .1), det(.5, .1, label="person")]
    tracker.update(boxes, 6, .2)
    assert [d.track_id for d in boxes] == [2, 1, 3]
    tracker.update([], 12, .4)
    same = det(.5, .1)
    tracker.update([same], 18, .6)
    assert same.track_id == 1 and tracker.tracks[0].missed_samples == 1
    for i in range(4, 7):
        tracker.update([], i*6, i*.2)
    other = det(.5, .1)
    tracker.update([other], 42, 1.4)
    assert other.track_id == 4 and tracker.tracks[0].termination == "lost"
    with pytest.raises(ValueError):
        tracker.update([], 43, 1.4)


def test_confirmation_resets_on_target_switch():
    triggers = {}
    states, cmd = run_controller([0, .2, .4, .6], [1]*4, 1.6, .1, 0, confirm=2, targets=[1, 2, 2, 3],
                                 triggers=triggers)
    assert cmd == .6 and triggers == {.6: 2} and states[-1] == "braking"


@pytest.mark.parametrize("kind,ego,target,key", [
    ("frontal_risk", 30, 0, "ccrs-30"), ("approach", 50, 2, "ccrs-50"), ("approach", 80, 3, "ccrs-80"),
    ("approach", 50, 20, "ccrm-50-20"), ("frontal_risk", 120, 0, "motorway"),
    ("possible_lead_braking", 72, 60, "lead-brakes"), ("person_entering_path", 40, None, "crossing"),
    ("steady_gap", 60, 60, "parallel"), ("approach", 50, -1, None), ("frontal_risk", 50, None, None),
])
def test_live_suite_checks(kind, ego, target, key):
    checks = assess_cases(kind, ego, target)
    assert len(checks) == 12 and set(checks) == {s.id for s in ENGINEERING_SUITE}
    assert [k for k, v in checks.items() if v.status == "candidate"] == ([key] if key else [])
    for name in ("wet", "loaded", "delayed", "descent"):
        assert checks[name].status == "insufficient_evidence" and checks[name].reason


def track_frame(i, gap=None, speed=None, x=.5, label="car", track=1):
    d = det(x, .08, label=label)
    d.track_id = track
    return VideoFrame(frame=i*6, t=i*.2, detections=[d], lead=0, track_id=track,
                      distance_m=gap, visual_closing_mps=speed)


def test_events_abstain_on_gaps_and_missing_dimensions():
    p = VideoParams(sample_fps=5, ego_speed_kph=60)
    people = [track_frame(i, x=x, label="person") for i, x in enumerate([.8, .76, .7, .65])]
    e, = events_for(people, p)
    assert e.scenario_id == "crossing" and e.simulation is e.estimated_min_ttc_s is None
    people[1].detections[0].track_id = 2
    assert not events_for(people, p)
    steady = [track_frame(i, 25, 0) for i in range(12)]
    e, = events_for(steady, p)
    assert e.scenario_id == "parallel" and e.estimated_min_ttc_s is e.simulation is None
    braking = [track_frame(i, 30 - max(i-5, 0), 0 if i <= 5 else 5) for i in range(14)]
    e, = events_for(braking, p)
    assert e.scenario_id == "lead-brakes" and e.simulation is None
    assert not events_for([track_frame(i) for i in range(6)], p)
    assert project(track_frame(0), 10, p, None)[0] is None
    assert project(steady[0], -1, p, None)[0] is None


def test_projection_uses_track_gap_without_preset_substitution():
    rows = [track_frame(i, 25 - 1.6*i, 8) for i in range(9)]
    p = VideoParams(sample_fps=5)
    for f in rows:
        f.state = "braking"
    e, = events_for(rows, p)
    sim = e.simulation
    assert e.scenario_id == "ccrm-50-20" and sim["initial_gap_m"] == rows[3].distance_m
    assert sim["observed_braking_s"] is sim["difference_s"] is sim["replay_braking_s"] is None
    from app.domain.simulation import Scenario
    sc = Scenario(**sim["simulation"]["scenario"])
    assert sc.id == "custom" and sc.obstacle_speed_kph == pytest.approx(21.2)
    assert simulate(sc, record=False).model_dump(mode="json", exclude={"samples"}) == sim["simulation"]


def test_scoring_and_exclusions(tmp_path):
    assert score_clip([8, 11, 12], 1, 10, 11) == {"anticipated": True, "lead_time_s": 3, "false_alarms": 1}
    with pytest.raises(ValueError, match="annotated"):
        score_clip([8], 1, None, 11)
    assert aggregate([])["any_onset"]["precision"] is None
    from app.vision.analyzer import video_digest
    path = tmp_path / "clip.mp4"
    make_video(path, seconds=2)
    data = {"name": "Nexar", "sha256": video_digest(path), "clip_id": "00001", "label": 0,
            "alert_s": None, "event_s": None}
    for limit, offset in [(1, 0), (3, 20)]:
        r = analyze_video(path, ScriptedDetector(), VideoParams(closing_offset_kph=offset), limit, dataset=data)
        assert r.validation["nexar"] is None and r.validation["excluded"]
    with pytest.raises(ValueError, match="fingerprint"):
        analyze_video(path, ScriptedDetector(), VideoParams(), dataset={**data, "sha256": "changed"})


def test_resume_rejects_inconsistent_evidence(tmp_path):
    from app.vision.analyzer import video_digest
    path = tmp_path / "clip.mp4"
    make_video(path, seconds=1)
    data = {"name": "Nexar", "sha256": video_digest(path), "clip_id": "00001", "label": 0,
            "alert_s": None, "event_s": None}
    p = VideoParams(sample_fps=5)
    r = analyze_video(path, ScriptedDetector(), p, dataset=data)
    f = tmp_path / "clip.json"
    f.write_text(r.model_dump_json())
    assert reuse_clip(f, data, r.model_info, p, None).processing["reused_inference"]
    with pytest.raises(ValueError, match="mismatch"):
        reuse_clip(f, data, r.model_info, VideoParams(sample_fps=4), None)
    raw = json.loads(f.read_bytes())
    raw["frames"][0]["detections"][0]["model_id"] = "different"
    f.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="sample"):
        reuse_clip(f, data, r.model_info, p, None)


@pytest.fixture
def client(container):
    set_container(container)
    try:
        yield TestClient(app)
    finally:
        set_container(None)


def wait_video(videos, vid):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        job = videos.get(vid)
        if job.status not in ("queued", "running"):
            return job
        time.sleep(.05)
    pytest.fail("Video job did not finish")


def test_revision_bound_upload_preserves_review_gate(client, container, tmp_path):
    rid = container.runs.start(AEB)
    before = wait_status(container.runs, rid, "waiting_review", 30)
    video = tmp_path / "in.mp4"
    make_video(video)
    container.videos = VideoService(container.settings, detector=ScriptedDetector())
    params = dict(before["verification"]["params"], run_id=rid, revision=before["revision"],
                  confidence=.4, classes="car", sample_fps=10)
    files = {"file": ("clip.mp4", video.read_bytes(), "video/mp4")}
    for change in (dict(revision=before["revision"]+1), dict(ttc_threshold_s=3.9)):
        assert client.post("/api/video", files=files, data={**params, **change}).status_code == 409
    vid = client.post("/api/video", files=files, data=params).json()["video_id"]
    job = wait_video(container.videos, vid)
    assert job.status == "done" and job.params.classes == ["car"] and job.events
    assert job.revision_ref["run_id"] == rid and job.params.revision == before["revision"]
    ids = {(q["id"], q["uid"], q["version"]) for q in before["requirements"]}
    for e in job.events:
        assert e.requirements and all((q.req_id, q.uid, q.version) in ids for q in e.requirements)
        assert all(q.outcome in {"human_review", "not_verifiable"} for q in e.requirements)
    assert client.get("/api/video").json()[0]["id"] == vid
    assert client.get(f"/api/runs/{rid}/history").json()["videos"][0]["id"] == vid
    assert client.get(f"/api/runs/{rid}/export/trace").status_code == 409
    assert container.runs.snapshot(rid) == before and not before.get("approval")
    assert VideoService(container.settings).get(vid) == job
    assert client.post(f"/api/video/{vid}/interrupt").status_code == 409
    container.videos.video_path(vid).write_bytes(b"altered test fixture")
    assert client.get(f"/api/video/{vid}/file").status_code == 409


def test_interrupt_and_expiry_preserve_terminal_state(container, client):
    unblock, entered = threading.Event(), threading.Event()

    class Slow:
        def detect(self, frame):
            entered.set()
            unblock.wait(10)
            return []

    container.videos = v = VideoService(container.settings, detector=Slow())
    vid, folder = v.new_dir()
    make_video(folder / "video.mp4", seconds=1)
    v.start(vid, "test", VideoParams())
    try:
        assert entered.wait(5)
        late = v.get(vid)
        assert client.post(f"/api/video/{vid}/interrupt").status_code == 200
        assert not v.history.publish_video(late)
        assert v.get(vid).status == "interrupted"
    finally:
        unblock.set()
    expired = VideoResult(id="deadbeef", created_at=time.time())
    v.history.queue_video(expired)
    with v.history._connection() as db:
        db.execute("UPDATE video_executions SET updated_at=? WHERE id=?", (time.time()-LEASE-1, expired.id))
    store = EngineeringStore(v.history.path)
    assert store.read_video(expired.id).status == "interrupted"
    assert not store.publish_video(expired)


def test_missing_detector_and_dataset_fail_closed(container, client):
    v = container.videos
    assert client.get("/api/video/nexar").json() == []
    assert client.post("/api/video/nexar/00001", json={}).status_code == 404
    assert client.post("/api/video/nexar/00001", json={"file": "untrusted"}).status_code == 422
    assert client.post("/api/video", files={"file": ("empty.mp4", b"")}).status_code == 422
    vid, folder = v.new_dir()
    make_video(folder / "video.mp4", seconds=1)
    v.start(vid, "missing", VideoParams())
    result = wait_video(v, vid)
    assert result.status == "failed" and result.processing["failure"]["phase"] == "model"
    assert not Path(v.s.data_dir, "models").exists() and not result.frames
