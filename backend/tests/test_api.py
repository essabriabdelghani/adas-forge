import time
import pytest
from fastapi.testclient import TestClient

from app.deps import set_container
from app.main import app
from app.domain.simulation import MODEL_VERSION
from app.engineering import EngineeringStore
from app.judge.aeb_sim import ENGINEERING_SUITE
from tests.conftest import AEB, wait_status


@pytest.fixture()
def client(container):
    set_container(container)
    yield TestClient(app)
    set_container(None)


def test_health_examples_parse_sim_memory(client):
    assert client.get("/api/health").json()["status"] == "ok"
    assert len(client.get("/api/examples").json()) == 3
    p = client.post("/api/diagram/parse", json={"source": AEB}).json()
    assert len(p["model"]["blocks"]) == 7
    assert client.get("/api/simulate/suite").json()["results"][0]["passed"]
    assert client.post("/api/simulate", json={"ego_speed_kph": 60}).json()["samples"]
    item = client.post("/api/memory", json={"kind": "procedural", "text": "Always cite units."}).json()
    assert client.delete(f"/api/memory/{item['id']}").json()["ok"]
    assert client.get("/api/memory?kind=semantic").json()


def test_previews_do_not_create_engineering_records(client):
    suite = client.get("/api/simulate/suite").json()
    assert len(suite["results"]) == len(ENGINEERING_SUITE)
    result = suite["results"][1]
    preview = client.post("/api/simulate/preview", json=result["scenario"]).json()
    assert preview["samples"] == result["samples"]
    assert preview["metrics"] == result["metrics"]
    assert preview["executed_at"] > 0 and result["executed_at"] > 0
    assert "simulation_id" not in preview and "simulation_id" not in result
    assert client.get("/api/simulations").json() == []


def test_simulations_replay_from_persistent_history(client, container):
    cases = client.get("/api/simulate/scenarios").json()
    assert len(cases) == len(ENGINEERING_SUITE)
    assert client.get("/api/simulations").json() == []
    suite = client.post("/api/simulate/suite", json={}).json()
    assert suite["scenarios"] == cases
    summaries = client.get("/api/simulations").json()
    assert {s["simulation_id"] for s in summaries} == {r["simulation_id"] for r in suite["results"]}
    db = EngineeringStore(container.runs.history.path)
    for scenario, result in zip(cases, suite["results"], strict=True):
        assert result["scenario"] == scenario and result["simulator"] == MODEL_VERSION
        assert result["executed_at"] > 0 and result["checks"]
        sid = result["simulation_id"]
        assert client.get(f"/api/simulations/{sid}").json() == db.simulation(sid) == result
    prior = suite["results"][4]
    replay = client.post("/api/simulate", json=prior["scenario"]).json()
    assert replay["simulation_id"] != prior["simulation_id"]
    assert replay["samples"] == prior["samples"] and replay["metrics"] == prior["metrics"]
    assert client.get("/api/simulations/missing").status_code == 404
    assert client.post("/api/simulate", json={"mass_kg": -1}).status_code == 422
    assert len(db.recent_simulations()) == len(cases) + 1


def test_run_review_conflict_and_404(client, container):
    rid = client.post("/api/runs", json={"source": AEB, "title": "t"}).json()["run_id"]
    snap = wait_status(container.runs, rid, "waiting_review")
    assert client.get(f"/api/runs/{rid}").json()["pending_review"]
    approval = {"decision": "approve", "reviewer": "Alex", "revision": snap["revision"], "gate_id": snap["evidence_ids"]["gate"]}
    assert client.post(f"/api/runs/{rid}/review", json=approval).status_code == 200
    wait_status(container.runs, rid, "completed")
    assert client.post(f"/api/runs/{rid}/review", json=approval).status_code == 409
    assert client.get("/api/runs/nope").status_code == 404


def test_adversary_and_exports(client, container):
    m = client.post("/api/adversary", json={"ttc_threshold_s": 0.8}).json()
    assert len(m["cells"]) == 180 and m["critical_gaps"]
    assert client.post("/api/adversary", json={"ttc_threshold_s": 99}).status_code == 422
    rid = client.post("/api/runs", json={"source": AEB, "title": "t", "policy": "always"}).json()["run_id"]
    snap = wait_status(container.runs, rid, "waiting_review")
    assert client.get(f"/api/runs/{rid}/export/sysml").status_code == 409
    container.runs.review(rid, {"decision": "approve", "reviewer": "Alex", "revision": snap["revision"], "gate_id": snap["evidence_ids"]["gate"]})
    wait_status(container.runs, rid, "completed")
    sysml = client.get(f"/api/runs/{rid}/export/sysml")
    assert sysml.status_code == 200 and sysml.text.startswith("package")
    assert client.get(f"/api/runs/{rid}/export/trace").text.startswith("requirementDiagram")
    assert client.get("/api/runs/nope/export/sysml").status_code == 404


def test_video_upload_flow_with_scripted_detector(client, container, tmp_path):
    from app.vision.service import VideoService
    from tests.test_vision import ScriptedDetector, make_video

    container.videos = VideoService(container.settings, detector=ScriptedDetector())
    video = tmp_path / "clip.mp4"
    make_video(video)
    with open(video, "rb") as f:
        vid = client.post("/api/video", files={"file": ("clip.mp4", f, "video/mp4")}, data={"fov_deg": "90", "ego_speed_kph": "50"}).json()["video_id"]
    end = time.time() + 15
    while time.time() < end:
        r = client.get(f"/api/video/{vid}").json()
        if r["status"] in ("done", "failed"):
            break
        time.sleep(0.1)
    assert r["status"] == "done" and r["summary"]["first_brake_s"] is not None and r["frames"]
    assert client.get(f"/api/video/{vid}/file").status_code == 200
    assert client.post("/api/video", files={"file": ("notes.txt", b"hello", "text/plain")}).status_code == 415
    assert client.post("/api/video", files={"file": ("c.mp4", b"x", "video/mp4")}, data={"fov_deg": "5"}).status_code == 422
    for invalid in ({"confirm_frames": "0"}, {"detector": "unknown"}):
        assert client.post("/api/video", files={"file": ("c.mp4", b"x", "video/mp4")}, data=invalid).status_code == 422
    assert client.get("/api/video/nope").status_code == 404
