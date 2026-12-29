"""Exercise new submissions only. No writes to the project history or evaluation archives."""
import hashlib
import io
import secrets
from copy import deepcopy

import av
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.deps import set_container
from app.engineering import EngineeringStore
from app.main import app
from app.vision.render import STATES
from app.vision.service import VideoService
from tests.conftest import AEB, wait_status
from tests.test_review_history import decision
from tests.test_road_video import wait_video
from tests.test_vision import ScriptedDetector, make_video


@pytest.fixture
def client(container):
    set_container(container)
    try:
        with TestClient(app) as session:
            yield session
    finally:
        set_container(None)


def test_edit_access_identity_and_persisted_gate(client, container, tmp_path):
    token = secrets.token_hex(24)
    container.settings.review_token = SecretStr(token)
    assert client.get("/api/health").json()["review_token_required"]
    rid = container.runs.start(AEB)
    before = wait_status(container.runs, rid, "waiting_review", 40)
    url = f"/api/runs/{rid}/review"
    reqs = deepcopy(before["requirements"])
    reqs[0]["rationale"] = "Explicit human rationale."
    body = decision(before, "edit", requirements=reqs, feedback="Trace the decision", save_as_rule=True)
    for header in ("", "Bearer wrong"):
        assert client.post(url, json=body, headers={"Authorization": header}).status_code == 403
    client.headers["Authorization"] = f"Bearer {token}"
    for invalid in (before["requirements"], [{**reqs[0], "text": " "}], reqs + reqs[:1]):
        assert client.post(url, json={**body, "requirements": invalid}).status_code == 422
    assert container.runs.snapshot(rid) == before
    assert client.post(url, json=body).status_code == 200
    assert client.post(url, json=body).status_code == 409
    changed = wait_status(container.runs, rid, "waiting_review", 40)
    store = EngineeringStore(tmp_path / "engineering.db")
    assert store.snapshot(rid) == changed
    assert changed["revision"] == before["revision"] + 1 and changed["origin"] == "edited"
    assert changed["pending_review"]["gate_id"] != body["gate_id"]
    assert not changed.get("approval")
    updated = changed["requirements"][0]
    assert updated["rationale"] == reqs[0]["rationale"]
    assert updated["uid"] == reqs[0]["uid"] and updated["version"] == reqs[0]["version"] + 1
    reviews = [r for rev in store.history(rid)["revisions"] for r in rev["reviews"]]
    assert len(reviews) == 1 and reviews[0]["outcome"] == "edited"
    assert reviews[0]["request"]["feedback"] == body["feedback"] and token not in str(reviews)
    assert len(container.memory.list("procedural")) == 1


def upload(client, container, tmp_path, detector, seconds=4):
    container.videos = VideoService(container.settings, detector=detector)
    path = tmp_path / "source.mp4"
    make_video(path, seconds=seconds, fps=29.97)
    original = path.read_bytes()
    response = client.post("/api/video", files={"file": ("road.mp4", original)},
                           data={"sample_fps": 10, "fov_deg": 90})
    assert response.status_code == 200
    result = wait_video(container.videos, response.json()["video_id"])
    assert client.get(f"/api/video/{result.id}/file").content == original
    return result


@pytest.mark.parametrize("seconds", [4, 4.3])
def test_mp4_frames_timestamps_boxes_states_and_download(client, container, tmp_path, seconds):
    result = upload(client, container, tmp_path, ScriptedDetector(fps=29.97, step=3), seconds)
    assert result.status == "done", result.error
    assert result.summary.what_if and result.summary.what_if["simulation"]["metrics"]["peak_decel_mps2"] > 0
    assert result.summary.first_brake_s is not None
    if seconds == 4:
        # The final command has no time to actuate within this fixture.
        assert not result.validation["braking_onsets_s"]
        assert {f.state for f in result.frames} == {"clear", "warning"}
    else:
        assert {f.state for f in result.frames} == set(STATES)
        assert result.summary.first_brake_s < result.validation["braking_onsets_s"][0]
    url = f"/api/video/{result.id}/processed"
    response = client.get(url + "?download=true")
    assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
    assert response.headers["content-type"] == "video/mp4"
    assert client.get(url, headers={"Range": "bytes=0-31"}).content == response.content[:32]
    meta = result.processing["output"]
    assert meta["sha256"] == hashlib.sha256(response.content).hexdigest()
    assert meta["frames"] == len(result.frames)
    with av.open(io.BytesIO(response.content)) as video:
        assert video.streams.video[0].codec_context.name == "h264"
        for frame, row in zip(video.decode(video=0), result.frames, strict=True):
            assert abs(frame.time - row.t) < 1e-6
            image = frame.to_ndarray(format="bgr24")
            accent = np.array(STATES[row.state][1])
            assert np.max(np.abs(image[result.height+1, 300].astype(int) - accent)) < 40
            box = row.detections[row.lead]
            x, y = int(box.x * result.width), int((box.y + box.h / 2) * result.height)
            assert np.max(np.abs(image[y, x].astype(int) - accent)) < 60
            assert np.max(image[50, 50]) < 12
    saved = VideoService(container.settings).processed_path(result.id)
    saved.write_bytes(b"corrupted test copy")
    assert client.get(url).status_code == 409


def test_no_detections_never_generates_an_activation(client, container, tmp_path):
    class Empty:
        def detect(self, image):
            return []

    result = upload(client, container, tmp_path, Empty())
    assert result.status == "done" and result.summary.what_if is None
    assert not result.validation["requests"] and not result.validation["braking_onsets_s"]
    with av.open(str(container.videos.processed_path(result.id))) as video:
        for frame, row in zip(video.decode(video=0), result.frames, strict=True):
            assert row.state == "clear" and not row.detections
            image = frame.to_ndarray(format="bgr24")
            assert image[:result.height-4].max() < 15
            assert image[result.height + 1, 100, 1] > 180


def test_invalid_uploads_never_queue(client, container):
    container.settings.video_max_mb = 1
    for name, data, status in [("bad.mp4", b"wrong", 422), ("bad.webm", b"", 422),
                               ("bad.mp4", b"0000ftyp0000", 422), ("bad.txt", b"xx", 415),
                               ("long.mp4", bytes(1048577), 413)]:
        assert client.post("/api/video", files={"file": (name, data)}).status_code == status
    assert client.get("/api/video").json() == []
    assert client.get("/api/video/deadbeef/processed").status_code == 404


def test_encoder_failure_hides_partial_output(monkeypatch, client, container, tmp_path):
    def fail(path, partial, result, progress):
        partial.write_bytes(b"incomplete")
        raise ValueError("Timestamp mismatch")

    monkeypatch.setattr("app.vision.service.render", fail)
    result = upload(client, container, tmp_path, ScriptedDetector())
    assert result.status == "failed" and "Timestamp mismatch" in result.error
    assert result.processing["failure"]["phase"] == "render"
    assert client.get(f"/api/video/{result.id}/processed").status_code == 404
    assert not (container.videos.root / result.id / "processed.mp4").exists()


def test_duration_limit_applies_to_rendered_samples(client, container, tmp_path):
    container.settings.video_max_seconds = 1
    result = upload(client, container, tmp_path, ScriptedDetector(fps=29.97, step=3))
    assert result.status == "done" and result.processing["truncated"]
    assert result.duration_s == 1
    with av.open(str(container.videos.processed_path(result.id))) as video:
        assert video.duration / av.time_base == pytest.approx(1, abs=.001)
        assert all(0 <= frame.time < 1 for frame in video.decode(video=0))
