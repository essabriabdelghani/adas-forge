"""Exercise the CI probe against real local API snapshots without invoking Docker."""
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.deps import build_container, set_container
from app.main import app
from scripts import check_compose_restart as probe


def test_probe_rejects_non_ci_stack(monkeypatch):
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "development")
    with pytest.raises(SystemExit, match="disposable Actions stack"):
        probe.main()


def test_probe_after_service_reconstruction(tmp_path, monkeypatch):
    settings = Settings(llm_provider="mock", data_dir=str(tmp_path), nexar_mode="off",
                        embedding_provider="hash", checkpoint_backend="sqlite", _env_file=None)
    service = build_container(settings)
    set_container(service)
    client = TestClient(app)

    def request(path, payload=None):
        url = "/api/" + path
        response = client.post(url, json=payload) if payload is not None else client.get(url)
        response.raise_for_status()
        return response.json()

    def restart():
        nonlocal service
        assert service.close()
        service = build_container(settings)
        set_container(service)

    monkeypatch.setattr(probe, "request", request)
    try:
        probe.check_persistence(restart)
    finally:
        client.close()
        service.close()
        set_container(None)
