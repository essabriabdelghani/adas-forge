"""Verify correlations across real graph and video workers without exposing inputs."""
import json
import logging
import re
import secrets
import sqlite3

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.deps import set_container
from app.main import app
from app.observability import logger
from tests.conftest import AEB, wait_status
from tests.test_review_history import decision
from tests.test_road_video import wait_video
from tests.test_vision import ScriptedDetector, make_video


@pytest.fixture
def logged_client(container):
    events = []

    class Capture(logging.Handler):
        def emit(self, record):
            events.append(json.loads(record.getMessage()))

    handler = Capture()
    logger.addHandler(handler)
    set_container(container)
    try:
        with TestClient(app) as client:
            yield client, events
    finally:
        set_container(None)
        logger.removeHandler(handler)


def test_request_ids_routes_and_storage_redaction(logged_client, monkeypatch):
    client, events = logged_client
    spoof = secrets.token_hex(16)
    response = client.get("/api/runs/private-id?token=hidden-query", headers={"X-Request-ID": spoof})
    correlation = response.headers["X-Request-ID"]
    assert re.fullmatch("[a-f0-9]{32}", correlation) and correlation != spoof
    assert events[-1]["route"] == "/api/runs/{run_id}" and events[-1]["status"] == 404
    assert events[-1]["request_id"] == correlation
    count = len(events)
    assert client.get("/api/health").headers["X-Request-ID"] != correlation
    assert len(events) == count

    def unavailable(service):
        raise sqlite3.OperationalError("private-database-path")

    monkeypatch.setattr("app.api.routes.check_ready", unavailable)
    failure = client.get("/api/ready")
    assert failure.status_code == 503
    assert events[-2]["event"] == "storage.error" and events[-2]["level"] == "ERROR"
    assert events[-2]["request_id"] == events[-1]["request_id"] == failure.headers["X-Request-ID"]
    for value in (spoof, "private-id", "hidden-query", "private-database-path"):
        assert value not in json.dumps(events)


def test_workflow_and_authenticated_review_are_correlated(logged_client, container):
    client, events = logged_client
    secret = secrets.token_hex(24)
    container.settings.review_token = SecretStr(secret)
    start = client.post("/api/runs", json={"source": AEB, "title": "confidential-title"})
    rid = start.json()["run_id"]
    snap = wait_status(container.runs, rid, "waiting_review", 40)
    initial = [e for e in events if e.get("run_id") == rid]
    assert initial[0]["event"] == "workflow.started"
    assert any(e.get("node") == "human_review" and e["status"] == "waiting_review" for e in initial)
    assert {e["request_id"] for e in initial} == {start.headers["X-Request-ID"]}
    url = f"/api/runs/{rid}/review"
    body = decision(snap, reviewer="Private Reviewer")
    forbidden = client.post(url, json=body, headers={"Authorization": "Bearer bad-token"})
    assert forbidden.status_code == 403
    saved = client.post(url, json=body, headers={"Authorization": f"Bearer {secret}"})
    assert saved.status_code == 200
    final = wait_status(container.runs, rid, "completed", 40)
    audit = [e for e in events if e["event"].startswith("review.")]
    assert [e["event"] for e in audit] == ["review.denied", "review.claimed", "review.published"]
    assert audit[0]["request_id"] == forbidden.headers["X-Request-ID"]
    assert audit[1]["request_id"] == audit[2]["request_id"] == saved.headers["X-Request-ID"]
    assert audit[1]["review_id"] == audit[2]["review_id"] == final["approval"]["review_id"]
    assert audit[2]["status"] == "approved"
    for value in (secret, "bad-token", "Private Reviewer", "confidential-title", "Bearer"):
        assert value not in json.dumps(events)


def test_video_logging_is_per_phase_and_omits_filename(logged_client, container, tmp_path, monkeypatch):
    client, events = logged_client
    monkeypatch.setattr(container.videos, "detector", lambda *args: ScriptedDetector())
    path = tmp_path / "private-source.mp4"
    make_video(path, seconds=1)
    response = client.post("/api/video", files={"file": (path.name, path.read_bytes())})
    vid = response.json()["video_id"]
    job = wait_video(container.videos, vid)
    assert job.status == "done" and container.close()
    video = [e for e in events if e.get("video_id") == vid]
    assert [e["event"] for e in video] == ["video.queued", "video.started", "video.rendering", "video.published"]
    assert video[-1]["frames"] == len(job.frames)
    assert {e["request_id"] for e in video} == {response.headers["X-Request-ID"]}
    assert path.name not in json.dumps(events)


def test_simulation_logs_only_saved_batch_count(logged_client):
    client, events = logged_client
    assert client.get("/api/simulate/suite").status_code == 200
    result = client.post("/api/simulate/suite")
    assert result.status_code == 200
    saved = [e for e in events if e["event"] == "simulation.saved"]
    assert len(saved) == 1 and saved[0]["count"] == len(result.json()["results"])
    assert saved[0]["request_id"] == result.headers["X-Request-ID"]
