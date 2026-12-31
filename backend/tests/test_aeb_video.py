"""The "AEB applied" video is a modeled reconstruction. It must follow the solver and never touch the evidence."""
import itertools
import threading
import time

import av
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.deps import set_container
from app.domain.models import Scenario
from app.judge.aeb_sim import simulate
from app.main import app
from app.vision import aeb_video
from app.vision.counterfactual import Plan, _caption, impact_candidates, jolts, render
from app.vision.schemas import VideoFrame, VideoParams, VideoResult
from app.vision.service import VideoService
from tests.test_vision import det, make_video

FPS = 25


class SteadyCar:
    """A car 20 m ahead that never closes in, so it cannot explain an impact."""
    def detect(self, frame):
        return [det(0.5, 1.8 * 320 / 20 / 640)]


@pytest.fixture
def client(container):
    container.videos = VideoService(container.settings, detector=SteadyCar())
    set_container(container)
    try:
        yield TestClient(app)
    finally:
        set_container(None)


def result(duration=20.0, frames=(), **params):
    return VideoResult(id="a" * 32, status="done", fps=FPS, duration_s=duration, params=VideoParams(**params),
                       frames=list(frames), validation={"requests": []}, processing={"max_seconds": 60})


def counted_video(path, seconds=8.0):
    """Every image carries its own index as eight light or dark blocks, so shown frames can be identified."""
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (640, 360))
    for i in range(int(seconds * FPS)):
        bits = np.array([210 if i >> k & 1 else 40 for k in range(8)], np.uint8)
        out.write(np.broadcast_to(bits.repeat(80)[None, :, None], (360, 640, 3)).copy())
    out.release()


def shown_frames(path):
    with av.open(str(path)) as video:
        return [sum(int(f.to_ndarray(format="gray")[150:200, 80 * k + 20:80 * k + 60].mean() > 125) << k for k in range(8))
                for f in video.decode(video=0)]


def test_plan_uses_the_acceptance_solver_and_stops_before_the_impact():
    p = Plan(result(), 12.0, "reviewer")
    s = p.sim.scenario
    assert p.basis == "stationary_obstacle" and s.obstacle_speed_kph == 0
    assert s.obstacle_distance_m == pytest.approx(50 / 3.6 * (12 - p.start_s))
    twin = simulate(Scenario(**s.model_dump()))
    assert p.sim.outcome == twin.outcome == "stopped"
    assert p.sim.metrics.remaining_gap_m == pytest.approx(twin.metrics.remaining_gap_m)
    # request at the TTC threshold plus the sensor delay, then the actuation delay
    assert p.request_s == pytest.approx(12 - 1.6 + 0.1, abs=0.02)
    assert p.onset_s == pytest.approx(p.request_s + 0.15, abs=1e-3)
    assert [p.state(t) for t in (0, p.warning_s + .01, p.onset_s + .01, p.end_s)] == \
        ["monitoring", "warning", "braking", "avoided"]


@pytest.mark.parametrize("speed,ttc,latency,decel,contact", list(itertools.product(
    (5, 50, 160), (0.3, 1.6, 4), (0, 1), (1, 8, 12), (5.0, 11.37))))
def test_every_setting_gives_a_consistent_timeline(speed, ttc, latency, decel, contact):
    p = Plan(result(ego_speed_kph=speed, ttc_threshold_s=ttc, sensor_latency_s=latency, brake_decel_mps2=decel),
             contact, "reviewer")
    clock = np.arange(0, p.end_s + 1, 0.02)
    shown = np.array([p.source_time(min(t, p.end_s)) for t in clock])
    assert (np.diff(shown) >= -1e-9).all() and (shown <= clock + 1e-9).all()  # never backwards, never ahead
    assert shown[0] == 0
    if p.collided:
        assert p.sim.impact_speed_kph > 0 and p.source_time(p.end_s) == pytest.approx(contact, abs=1e-6)
    else:
        assert shown.max() < contact
        assert contact - shown.max() == pytest.approx(p.sim.metrics.remaining_gap_m / p.closure, abs=1e-6)


def test_tracked_vehicle_is_used_only_when_it_explains_the_impact():
    def row(t, distance, speed):
        return VideoFrame(t=t, frame=round(t * FPS), distance_m=distance, visual_closing_mps=speed)

    near = Plan(result(frames=[row(11.5, 2.5, 5.0)]), 12.0, "reviewer")
    assert near.basis == "tracked_vehicle" and near.closure == 5
    assert near.sim.scenario.obstacle_speed_kph == pytest.approx(32) and near.sim.outcome == "speed_matched"
    assert Plan(result(frames=[row(11.5, 2.5, 30.0)]), 12.0, "reviewer").closure == pytest.approx(50 / 3.6)
    for other in (row(11.5, 40, 5.0), row(11.5, 1, 1.0), row(9.0, 15, 5.0), row(11.5, None, None)):
        assert Plan(result(frames=[other]), 12.0, "reviewer").basis == "stationary_obstacle"


@pytest.mark.parametrize("contact", [0.5, 1.69, 20.01])
def test_impact_outside_usable_footage_is_rejected(contact):
    with pytest.raises(ValueError, match="between 1.7 s and 20.00 s"):
        Plan(result(), contact, "reviewer")


def test_rendered_images_follow_the_model_and_never_show_the_impact(tmp_path):
    counted_video(tmp_path / "in.mp4")
    p = Plan(result(8.0), 6.0, "reviewer")
    steps = []
    out = render(tmp_path / "in.mp4", tmp_path / "out.mp4", FPS, 60, p, steps.append)
    shown = shown_frames(tmp_path / "out.mp4")
    assert len(shown) == out["frames"] == int((p.end_s + 2.5) * FPS) + 1
    assert shown == [int(p.source_time(min(k / FPS, p.end_s)) * FPS + 1e-4) for k in range(len(shown))]
    assert shown[-1] / FPS == pytest.approx(out["last_source_s"]) and max(shown) < 6.0 * FPS
    assert steps == sorted(steps) and 0 <= steps[0] and steps[-1] <= 1


def test_a_late_system_shows_the_remaining_collision(tmp_path):
    counted_video(tmp_path / "in.mp4")
    r = result(8.0, ttc_threshold_s=0.5)
    p = Plan(r, 6.0, "reviewer")
    summary = p.summary(r)
    assert summary["collided"] and 0 < summary["impact_speed_kph"] < summary["unbraked_impact_kph"] == 50
    assert p.state(p.end_s) == "collision"
    out = render(tmp_path / "in.mp4", tmp_path / "out.mp4", FPS, 60, p, lambda v: None)
    assert out["last_source_s"] == pytest.approx(6.0, abs=1 / FPS + 1e-6)
    assert shown_frames(tmp_path / "out.mp4")[-1] in (149, 150)


@pytest.mark.parametrize("size", [(320, 180), (180, 320), (1280, 720), (1920, 1080)])
def test_caption_stays_below_the_scene(size):
    w, h = size
    p = Plan(result(), 12.0, "reviewer")
    for t in (0, p.onset_s + .1, p.end_s):
        view = _caption(np.zeros((h, w, 3), np.uint8), p, t)
        assert view.shape[1] >= 640 and not view.shape[0] % 2 and not view.shape[1] % 2
        strip = view[-94:]
        assert (strip[:, -8:] == strip[0, -1]).all()  # no text runs into the right edge


def test_a_clear_jolt_is_found_and_an_ambiguous_one_is_only_suggested(tmp_path):
    rng = np.random.default_rng(4)
    texture = cv2.GaussianBlur(rng.integers(0, 255, (480, 640, 3), np.uint8), (0, 0), 4)
    texture = cv2.normalize(texture, None, 0, 255, cv2.NORM_MINMAX)

    def film(path, hits):
        out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (640, 360))
        for i in range(8 * FPS):
            shift = sum(size * (1 if (i - at) % 2 else -1) for at, size in hits if at <= i < at + 6)
            out.write(texture[60 + shift:420 + shift])
        out.release()
        return impact_candidates(*jolts(path, 60))

    times, clear = film(tmp_path / "one.mp4", [(130, 24)])
    assert clear and times[0] == pytest.approx(130 / FPS, abs=0.2)
    times, clear = film(tmp_path / "two.mp4", [(60, 24), (130, 24)])
    assert not clear and sorted(times[:2]) == pytest.approx([60 / FPS, 130 / FPS], abs=0.2)
    assert film(tmp_path / "none.mp4", []) == ([], False)
    assert impact_candidates(np.arange(5.), np.zeros(5)) == ([], False)


def wait(client, vid, path=""):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        state = client.get(f"/api/video/{vid}{path}").json()
        if state["status"] not in ("queued", "running"):
            return state
        time.sleep(.05)
    pytest.fail("Job did not finish")


def upload(client, tmp_path, seconds=8.0):
    make_video(tmp_path / "crash.mp4", seconds)
    with open(tmp_path / "crash.mp4", "rb") as f:
        vid = client.post("/api/video", files={"file": ("crash.mp4", f, "video/mp4")}).json()["video_id"]
    assert wait(client, vid)["status"] == "done"
    return vid


def test_upload_to_aeb_video_and_restart(client, container, tmp_path):
    vid = upload(client, tmp_path)
    url = f"/api/video/{vid}/aeb"
    frozen = client.get(f"/api/video/{vid}/evidence").content
    assert client.get(url).json() == {"status": "none", "progress": 0, "error": None, "candidates": [], "result": None}
    assert client.get(url + "/file").status_code == 404
    for body in ({"contact_s": 0.2}, {"contact_s": 9}, {"contact_s": -1}, {"contact_s": "x"}, {"other": 1}):
        assert client.post(url, json=body).status_code == 422
    assert client.get(url).json()["status"] == "none"

    # Black test images carry no jolt, so the app must ask instead of guessing.
    assert client.post(url, json={}).status_code == 202
    asked = wait(client, vid, "/aeb")
    assert asked["status"] == "failed" and "Set the impact time" in asked["error"] and asked["result"] is None

    assert client.post(url, json={"contact_s": 6}).json()["status"] == "running"
    done = wait(client, vid, "/aeb")
    r = done["result"]
    assert done["status"] == "done" and not r["collided"] and r["contact_source"] == "reviewer"
    assert r["last_source_s"] < 6 and r["source_sha256"] == client.get(f"/api/video/{vid}").json()["video_sha256"]
    file = client.get(url + "/file?download=true")
    assert file.headers["content-type"] == "video/mp4" and "aeb-applied-" in file.headers["content-disposition"]
    assert client.get(url + "/file", headers={"Range": "bytes=0-99"}).status_code == 206

    # The analysis stays byte for byte the same, and the video survives a new process.
    assert client.get(f"/api/video/{vid}/evidence").content == frozen
    container.videos = VideoService(container.settings, detector=SteadyCar())
    assert client.get(url).json()["result"] == r and client.get(url + "/file").content == file.content

    # A second build replaces the first one. A failed build keeps the last good video.
    client.post(url, json={"contact_s": 5})
    second = wait(client, vid, "/aeb")["result"]
    folder = container.videos.root / vid
    assert second["contact_s"] == 5 and [p.name for p in folder.glob("aeb-*")] == [second["output"]["file"]]
    client.post(url, json={})
    kept = wait(client, vid, "/aeb")
    assert kept["status"] == "failed" and kept["result"] == second
    assert client.get(url + "/file").status_code == 200

    with open(folder / second["output"]["file"], "ab") as f:
        f.write(b"changed")
    assert client.get(url + "/file").status_code == 409
    (folder / "aeb.json").write_text("{", encoding="utf-8")
    assert client.get(url + "/file").status_code == 409


def test_dataset_annotation_is_the_default_impact(client, container, tmp_path, monkeypatch):
    vid = upload(client, tmp_path)
    videos = container.videos
    annotated = videos.get(vid).model_copy(update={"dataset": {"clip_id": "00001", "event_s": 6.5}})
    monkeypatch.setattr(videos, "get", lambda _: annotated)
    monkeypatch.setattr(videos, "video_path", lambda _: tmp_path / "crash.mp4")
    videos.aeb.start(vid)
    r = wait(client, vid, "/aeb")["result"]
    assert (r["contact_s"], r["contact_source"]) == (6.5, "dataset")


def test_one_build_at_a_time_and_unfinished_analyses_are_refused(client, container, tmp_path, monkeypatch):
    vid = upload(client, tmp_path)
    release, real = threading.Event(), aeb_video.render
    monkeypatch.setattr(aeb_video, "render", lambda *a: release.wait(30) and real(*a))
    url = f"/api/video/{vid}/aeb"
    assert client.post(url, json={"contact_s": 6}).status_code == 202
    try:
        again = client.post(url, json={"contact_s": 5})
        assert again.status_code == 409 and "already" in again.json()["detail"]
    finally:
        release.set()
    assert wait(client, vid, "/aeb")["result"]["contact_s"] == 6

    pending = container.videos.get(vid).model_copy(update={"status": "running"})
    monkeypatch.setattr(container.videos, "get", lambda _: pending)
    assert client.post(url, json={"contact_s": 6}).status_code == 409
    assert client.get(f"/api/video/{'0' * 32}x/aeb").status_code in (404, 409)


def test_storage_failure_is_reported_without_details_and_leaves_no_file(client, container, tmp_path, monkeypatch):
    vid = upload(client, tmp_path)

    def broken(path, target, *args):
        target.write_bytes(b"partial")
        raise OSError(28, "No space left on device", str(target))

    monkeypatch.setattr(aeb_video, "render", broken)
    client.post(f"/api/video/{vid}/aeb", json={"contact_s": 6})
    state = wait(client, vid, "/aeb")
    assert state["status"] == "failed" and str(tmp_path) not in state["error"] and state["result"] is None
    assert not list((container.videos.root / vid).glob("aeb*"))
    # Both slots are free again.
    monkeypatch.undo()
    assert client.post(f"/api/video/{vid}/aeb", json={"contact_s": 6}).status_code == 202
    assert wait(client, vid, "/aeb")["status"] == "done"
