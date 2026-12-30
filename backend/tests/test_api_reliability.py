"""End-to-end HTTP failures on disposable local stores."""
import errno
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.deps import build_container, set_container
from app.main import app


@pytest.fixture
def service(tmp_path):
    container = build_container(Settings(data_dir=str(tmp_path), checkpoint_backend="sqlite",
                                         llm_provider="mock", embedding_provider="hash",
                                         nexar_mode="off", _env_file=None))
    set_container(container)
    try:
        with TestClient(app) as client:
            yield client, container
    finally:
        set_container(None)
        container.close()


def test_readiness_detects_busy_writer_and_recovers(service):
    client, container = service
    assert client.get("/api/ready").json() == {"status": "ready"}
    with closing(sqlite3.connect(container.runs.history.path)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        unavailable = client.get("/api/ready")
        assert unavailable.status_code == 503 and unavailable.json()["code"] == "unavailable"
        assert client.get("/api/health").json()["status"] == "ok"
        writer.rollback()
    assert client.get("/api/ready").status_code == 200
    assert client.get("/api/runs").json() == []


def test_missing_engineering_storage_is_not_created_by_probe(service, tmp_path):
    client, container = service
    path = container.runs.history.path
    saved = tmp_path / "saved.db"
    path.rename(saved)
    try:
        assert client.get("/api/ready").status_code == 503
        assert not path.exists()
    finally:
        saved.rename(path)
    assert client.get("/api/ready").status_code == 200
    assert container.close()
    assert client.get("/api/ready").status_code == 503


def test_full_upload_storage_returns_safe_error(service, monkeypatch):
    client, container = service

    def full():
        raise OSError(errno.ENOSPC, "private file system detail")

    monkeypatch.setattr(container.videos, "new_dir", full)
    response = client.post("/api/video", files={"file": ("clip.mp4", b"test")})
    assert response.status_code == 507 and response.json()["code"] == "storage_full"
    assert "private" not in response.text
    assert client.get("/api/video").json() == []


def test_errors_keep_detail_and_omit_validation_payloads(service):
    client, _ = service
    missing = client.get("/api/runs/missing")
    assert missing.status_code == 404 and missing.json()["detail"] == "Unknown run"
    invalid = client.post("/api/runs", json={"source": "flowchart LR", "policy": "private-submitted-value"})
    assert invalid.status_code == 422 and invalid.json()["code"] == "invalid_input"
    assert invalid.json()["detail"][0]["loc"] == ["body", "policy"]
    assert "private-submitted-value" not in invalid.text
    assert client.post("/api/memory", json={"text": "    "}).status_code == 422
    assert client.get("/api/memory?kind=unknown").status_code == 422
    assert client.get("/api/runs/missing/events?after=-1").status_code == 422
    assert client.get("/api/runs").json() == []


def test_ambiguous_multipart_never_allocates_job(service):
    client, container = service
    upload = ("file", ("clip.mp4", b"invalid"))
    for other in ([upload], [("fov_deg", (None, "80")), ("fov_deg", (None, "81"))],
                  [("misspelled_limit", (None, "2"))]):
        result = client.post("/api/video", files=[upload, *other])
        assert result.status_code == 422
        assert "video parameter" in result.json()["detail"].lower()
    assert not container.videos.root.exists()
    assert client.get("/api/video").json() == []
