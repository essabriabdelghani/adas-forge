import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.deps import set_container
from app.main import app
from app.vision.metrics import evaluate, iou
from app.vision.registry import DETECTORS, resolve

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from evaluate_nexar import onsets, score_clip  # noqa: E402
from fetch_dataset import parse_commons  # noqa: E402


def test_resolve_keeps_old_quality_setting():
    assert resolve(None) == "yolox_tiny" and resolve(None, "accurate") == "yolox_s" and resolve("yolox_m", "fast") == "yolox_m"
    assert all(m["url"].endswith(m["file"]) for m in DETECTORS.values())


def test_iou_and_metrics():
    assert iou((0, 0, 1, 1), (0, 0, 1, 1)) == 1 and iou((0, 0, .1, .1), (.5, .5, .1, .1)) == 0
    truths = [[("car", (0.1, 0.1, 0.2, 0.2)), ("car", (0.6, 0.6, 0.2, 0.2))]]
    preds = [[("car", 0.9, (0.1, 0.1, 0.2, 0.2)), ("car", 0.8, (0.4, 0.1, 0.1, 0.1)), ("car", 0.1, (0.6, 0.6, 0.2, 0.2))]]
    r = evaluate(preds, truths, conf=0.35)
    assert r["precision"] == 0.5 and r["recall"] == 0.5          # au seuil : 1 bonne sur 2 prédites
    assert r["map50"] == pytest.approx(0.833, abs=0.001)          # toute la courbe : 0,5*1 + 0,5*2/3
    assert evaluate([[]], truths)["recall"] == 0


def test_braking_onsets_and_scoring():
    assert onsets([0, 1, 2, 3, 4], ["clear", "braking", "braking", "clear", "braking"]) == [1, 4]
    assert score_clip([18.5], 1, 19.3, 20.4) == {"anticipated": True, "false_alarms": 0, "lead_time_s": 1.9}
    assert score_clip([3.0], 1, 19.3, 20.4) == {"anticipated": False, "false_alarms": 1, "lead_time_s": None}
    assert score_clip([5.0, 9.0], 0, None, None)["false_alarms"] == 2
    assert score_clip([18.5, 21.0], 1, 19.3, 20.4)["false_alarms"] == 1


def test_commons_parser_keeps_only_free_small_videos():
    def page(lic, mime="video/webm", size=5_000_000):
        return {"title": "File:x", "imageinfo": [{"mime": mime, "size": size, "url": "u", "descriptionurl": "p",
                "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "<a>Ann</a>"}}}]}
    pages = {str(i): p for i, p in enumerate([page("CC BY-SA 4.0"), page("CC BY-NC 4.0"), page("Fair use"),
                                              page("CC0", "image/png"), page("Public domain", size=900_000_000)])}
    got = parse_commons({"query": {"pages": pages}}, max_mb=60)
    assert [g["license"] for g in got] == ["CC BY-SA 4.0"] and got[0]["author"] == "Ann"
    assert parse_commons({}, 60) == []


def test_detectors_endpoint(container):
    set_container(container)
    body = TestClient(app).get("/api/detectors").json()
    set_container(None)
    assert [m["name"] for m in body["models"]] == list(DETECTORS)


def test_confirmation_ignores_a_single_spike():
    from app.vision.controller import run_controller

    times = [i / 10 for i in range(20)]
    spike = [3.0] * 5 + [0.5] + [3.0] * 14
    assert run_controller(times, spike, 1.6, 0.0, 0.1)[1] == 0.5
    assert run_controller(times, spike, 1.6, 0.0, 0.1, confirm=3)[1] is None
    assert run_controller(times, [3.0] * 5 + [0.5] * 15, 1.6, 0.0, 0.1, confirm=3)[1] == 0.7


def test_switching_to_another_vehicle_is_not_a_closing_speed(tmp_path):
    from app.vision.analyzer import analyze_video
    from app.vision.schemas import VideoParams
    from tests.test_vision import det, make_video

    class Switch:  # voiture lointaine à gauche de la voie, puis une autre, proche, à droite ; aucune ne se rapproche
        n = 0

        def detect(self, frame):
            self.n += 1
            return [det(0.40, 0.05)] if self.n <= 15 else [det(0.62, 0.20)]

    video = tmp_path / "v.mp4"
    make_video(video, seconds=3)
    assert analyze_video(video, Switch(), VideoParams(fov_deg=90), max_seconds=10).summary.first_brake_s is None
