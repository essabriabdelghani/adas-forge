"""Application resource ownership, including real SQLite and graph shutdown."""
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from app import deps
from app.config import Settings
from app.main import app
from app.vision.schemas import VideoParams
from app.workers import ServiceStopping
from tests.conftest import AEB
from tests.test_vision import make_video


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=str(tmp_path), checkpoint_backend="sqlite", llm_provider="mock",
                    embedding_provider="hash", nexar_mode="off", _env_file=None)


def assert_closed(connection):
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")


def test_lifespan_drains_run_and_reopens_pending_gate(settings, monkeypatch):
    monkeypatch.setattr(deps, "get_settings", lambda: settings)
    with TestClient(app) as client:
        first = deps.get_container()
        assert first.runs.workers is first.videos.workers
        rid = client.post("/api/runs", json={"source": AEB}).json()["run_id"]
    assert_closed(first.runs.graph.checkpointer.conn)
    assert_closed(first.memory._db)
    assert first.close()
    with pytest.raises(ServiceStopping):
        first.runs.start(AEB)
    with pytest.raises(ServiceStopping):
        first.videos.start("deadbeef", "test.mp4", VideoParams())
    assert not first.runs.history.recent_videos()
    with TestClient(app) as client:
        assert deps.get_container() is not first
        snap = client.get("/api/runs/" + rid).json()
        assert snap["status"] == "waiting_review"
        assert snap["pending_review"] and not snap.get("approval")


def test_startup_exception_releases_both_handles_and_allows_retry(settings, monkeypatch):
    acquired = []

    def broken_graph(llm, memory, bus, saver, *rest):
        acquired.extend([memory._db, saver.conn])
        raise RuntimeError("graph startup failed")

    monkeypatch.setattr(deps, "get_settings", lambda: settings)
    with monkeypatch.context() as patch:
        patch.setattr(deps, "build_graph", broken_graph)
        with pytest.raises(RuntimeError, match="graph startup failed"), TestClient(app):
            pytest.fail("startup incorrectly succeeded")
    assert len(acquired) == 2
    for handle in acquired:
        assert_closed(handle)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200


def test_deadline_defers_close_until_video_worker_finishes(settings, monkeypatch):
    settings.shutdown_grace_s = 0
    container = deps.build_container(settings)
    started, release = threading.Event(), threading.Event()

    class SlowDetector:
        def detect(self, frame):
            started.set()
            release.wait(10)
            return []

    monkeypatch.setattr(container.videos, "detector", lambda *args: SlowDetector())
    vid, folder = container.videos.new_dir()
    make_video(folder / "video.mp4", seconds=1)
    try:
        container.videos.start(vid, "test.mp4", VideoParams())
        assert started.wait(5)
        assert not container.close()
        assert container.memory._db.execute("SELECT 1").fetchone() == (1,)
        assert container.runs.workers.stopping
    finally:
        release.set()
        settings.shutdown_grace_s = 10
        assert container.close()
    assert container.videos.get(vid).status == 'done'
    assert_closed(container.memory._db)
    assert_closed(container.runs.graph.checkpointer.conn)


def test_video_thread_start_failure_is_terminal(settings, monkeypatch):
    container = deps.build_container(settings)

    def unavailable(*args):
        raise RuntimeError("cannot start thread")

    try:
        monkeypatch.setattr("app.vision.service.spawn", unavailable)
        for key in ("deadbeef", "cafebabe", "aaaaaaaa"):
            with pytest.raises(RuntimeError, match="cannot start thread"):
                container.videos.start(key, "test.mp4", VideoParams())
            assert container.videos.get(key).status == "failed"
    finally:
        assert container.close()
