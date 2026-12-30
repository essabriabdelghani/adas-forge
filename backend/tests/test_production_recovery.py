"""Check recovery boundaries with real SQLite, graph transitions, HTTP and encoded video."""
import json
import sqlite3
import threading
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app import deps
from app.config import Settings
from app.main import app
from app.observability import logger
from tests.conftest import AEB, wait_status
from tests.test_review_history import decision
from tests.test_road_video import wait_video
from tests.test_vision import ScriptedDetector, make_video


@pytest.fixture
def settings(tmp_path, monkeypatch):
    config = Settings(data_dir=str(tmp_path), llm_provider="mock", checkpoint_backend="sqlite",
                      embedding_provider="hash", nexar_mode="off", hitl_policy="always",
                      review_token=None, _env_file=None)
    monkeypatch.setattr(deps, "get_settings", lambda: config)
    return config


def test_review_and_export_across_two_restarts(settings, tmp_path):
    with TestClient(app) as client:
        rid = client.post("/api/runs", json={"source": AEB}).json()["run_id"]
        url = f"/api/runs/{rid}"
        snap = wait_status(deps.get_container().runs, rid, "waiting_review", 40)
        assert client.get(url + "/export/trace").status_code == 409
    with TestClient(app) as client:
        assert client.get(url).json()["pending_review"] == snap["pending_review"]
        assert client.post(url + "/review", json=decision(snap)).status_code == 200
        final = wait_status(deps.get_container().runs, rid, "completed", 40)
    with TestClient(app) as client:
        assert client.get("/api/ready").status_code == 200
        assert client.get(url).json()["approval"] == final["approval"]
        assert client.post(url + "/review", json=decision(snap)).status_code == 409
        assert client.get(url + "/export/trace").status_code == 200
        assert client.get(url + "/export/sysml").status_code == 200
        history = client.get(url + "/history").json()
        reviews = [r for rev in history["revisions"] for r in rev["reviews"]]
        assert len(reviews) == 1 and reviews[0]["outcome"] == "approved"
    for name in ("engineering.db", "checkpoints.db", "memory.db"):
        with closing(sqlite3.connect(tmp_path / name)) as db:
            assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_failed_publication_cannot_emit_approval_or_authorize_export(settings, caplog):
    logger.addHandler(caplog.handler)
    try:
        with TestClient(app) as client:
            runs = deps.get_container().runs
            rid = runs.start(AEB)
            snap = wait_status(runs, rid, "waiting_review", 40)
            with runs.history._connection() as db:
                db.execute("""CREATE TRIGGER reject_completion BEFORE UPDATE ON runs
                              WHEN NEW.status = 'completed' BEGIN SELECT RAISE(ABORT, 'write failure'); END""")
            url = f"/api/runs/{rid}"
            assert client.post(url + "/review", json=decision(snap)).status_code == 200
            failed = wait_status(runs, rid, "failed", 40)
            assert failed["error"]["category"] == "persistence" and not failed.get("approval")
            assert client.get(url + "/export/sysml").status_code == 409
            reviews = runs.history.history(rid)["revisions"][-1]["reviews"]
            assert [r["outcome"] for r in reviews] == ["failed"]
        events = [json.loads(r.getMessage()) for r in caplog.records if r.name == logger.name]
        assert [e["status"] for e in events if e["event"] == "review.published"] == ["failed"]
    finally:
        logger.removeHandler(caplog.handler)


def test_timed_out_tool_still_owns_resources_until_return(settings, monkeypatch):
    settings.shutdown_grace_s = 0
    settings.tool_timeout_s = .5
    container = deps.build_container(settings)
    started, release, read = threading.Event(), threading.Event(), threading.Event()

    def slow_search(*args, **kwargs):
        started.set()
        release.wait(20)
        container.memory.list()
        read.set()
        return []

    monkeypatch.setattr(container.memory, "search", slow_search)
    try:
        rid = container.runs.start(AEB)
        assert started.wait(10)
        failed = wait_status(container.runs, rid, "failed")
        assert failed["error"]["category"] == "timeout"
        assert not container.close()
    finally:
        release.set()
        settings.shutdown_grace_s = 10
        assert container.close()
    assert read.is_set()
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        container.memory.list()
    assert container.runs.snapshot(rid) == failed


def test_failed_video_publication_withholds_output_and_preserves_input(settings, tmp_path, monkeypatch):
    source = tmp_path / "clip.mp4"
    make_video(source, seconds=1)
    with TestClient(app) as client:
        service = deps.get_container().videos
        monkeypatch.setattr(service, "detector", lambda *args: ScriptedDetector())
        with service.history._connection() as db:
            db.execute("""CREATE TRIGGER reject_output BEFORE UPDATE ON video_executions
                          WHEN NEW.status = 'done' BEGIN SELECT RAISE(ABORT, 'write failure'); END""")
        response = client.post("/api/video", files={"file": (source.name, source.read_bytes())})
        vid = response.json()["video_id"]
        result = wait_video(service, vid)
        assert result.status == "failed" and result.processing["failure"]["type"] == "IntegrityError"
        assert client.get(f"/api/video/{vid}/processed").status_code == 404
        assert client.get(f"/api/video/{vid}/file").content == source.read_bytes()
    assert {p.name for p in (tmp_path / "videos" / vid).iterdir()} == {"video.mp4"}
