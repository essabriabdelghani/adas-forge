"""Boundaries that matter once the workbench leaves a developer's terminal."""
import os
import time

import pytest
from fastapi.testclient import TestClient

from app.deps import set_container
from app.judge.mermaid_parser import _class_statement, _inline_labels, parse_mermaid
from app.llm.client import extract_json
from app.main import app
from app.paths import BACKEND, inside
from app.vision import service
from app.vision.detector import YoloxDetector
from app.vision.service import VideoService


def test_script_paths_stay_inside_the_backend(tmp_path):
    assert inside("data/nexar") == inside(os.path.join(BACKEND, "data", "nexar"))
    assert inside("a/../data").name == "data"
    for value in ("..", ".", "", "../backend-copy", "data/../../x", str(tmp_path)):
        with pytest.raises(ValueError, match="inside"):
            inside(value)
    assert inside("child", str(tmp_path)).parent == tmp_path.resolve()


def test_container_model_is_used_only_when_no_local_model_exists(container, tmp_path, monkeypatch):
    bundled = tmp_path / "image"
    monkeypatch.setattr(service, "BUNDLED_MODELS", bundled)
    videos = VideoService(container.settings)
    writable = tmp_path / "models/yolox_tiny.onnx"
    assert videos.model_path("yolox_tiny") == writable  # missing everywhere: a download may only go here
    bundled.mkdir()
    (bundled / "yolox_tiny.onnx").write_bytes(b"image")
    assert videos.model_path("yolox_tiny") == bundled / "yolox_tiny.onnx"
    assert videos.model_path("yolox_s") == tmp_path / "models/yolox_s.onnx"
    writable.parent.mkdir(exist_ok=True)
    writable.write_bytes(b"local")
    assert videos.model_path("yolox_tiny") == writable


def test_long_hostile_diagram_text_is_parsed_in_linear_time():
    # The former expressions needed minutes for a few thousand spaces.
    lines = ("class a" + " " * 9000 + "!", "class" + " " * 9000 + "a!", "A -- " + "a " * 4000 + "x", "-- a " * 3000)
    start = time.perf_counter()
    for line in lines:
        parse_mermaid("flowchart LR\nA --> B\n" + line)
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize("line,expected", [
    ("class a,b sensor;", (["a", "b"], "sensor")), ("class a, b  sensor", (["a", "b"], "sensor")),
    ("class a sensor ;", (["a"], "sensor")), ("class sensor", None), ("classDef x fill:#fff", None),
    ("class a sen-sor", None), ("class a b,c", None)])
def test_class_statements(line, expected):
    assert _class_statement(line) == expected


@pytest.mark.parametrize("line,expected", [
    ("A -- speed 5 km/h --> B", "A -->|speed 5 km/h| B"), ("A -- x --> B -- y --> C", "A -->|x| B -->|y| C"),
    ("A ==> B -- y --> C", "A ==> B -->|y| C"), ("A --> B", "A --> B"), ("A -- x-y --> B", "A -->|x-y| B"),
    ("A -- x -->B; C --> D", "A -->|x|B; C --> D"), ("A -- open", "A -- open")])
def test_inline_edge_labels(line, expected):
    assert _inline_labels(line) == expected


def test_json_fences_are_removed():
    assert extract_json('```json\n{"a": 1}\n```') == extract_json('```\n{"a": 1}\n```') == {"a": 1}


def test_error_responses_keep_cors_headers(container):
    origin = "http://localhost:5173"
    set_container(container)
    try:
        client = TestClient(app)
        response = client.get("/api/video/not-an-id", headers={"Origin": origin})
        other = client.get("/api/video/not-an-id", headers={"Origin": "https://example.org"})
    finally:
        set_container(None)
    assert response.status_code == 404 and response.headers["access-control-allow-origin"] == origin
    assert response.headers["x-request-id"]
    assert "access-control-allow-origin" not in other.headers


def test_detection_threshold_is_checked_on_every_change():
    detector = YoloxDetector.__new__(YoloxDetector)
    detector.conf = 0.35
    for value in (0, 1, -0.1, 1.5, float("nan")):
        with pytest.raises(ValueError):
            detector.conf = value
    assert detector.conf == 0.35
