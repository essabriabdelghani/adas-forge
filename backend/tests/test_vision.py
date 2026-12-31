import math
import time

import cv2
import numpy as np
import pytest

from app.vision.analyzer import analyze_video, closing_speed, estimate_distance, select_lead
from app.vision.controller import run_controller
from app.vision.schemas import Detection, VideoParams


def det(cx, w, bottom=0.8, label="car"):
    return Detection(label=label, score=0.9, x=cx - w / 2, y=bottom - w, w=w, h=w)


def test_legacy_camera_report_requires_the_exact_historical_defaults():
    from app.vision.evaluation import verify_report
    from app.vision.validation import aggregate

    base = VideoParams()
    old = base.model_dump(exclude={"sensor_range_m", "focal_length_px", "calibration_width_px", "pressure_rise_s"})
    report = dict(manifest="original", model={}, params=old, run_id=None, revision=None,
                  clips=[], metrics=aggregate([]))
    assert verify_report(report, {}, {}, base, "original") == {}
    for changed in (VideoParams(sensor_range_m=80), VideoParams(pressure_rise_s=.5),
                    VideoParams(focal_length_px=320, calibration_width_px=640)):
        with pytest.raises(ValueError, match="Saved report differs"):
            verify_report(report, {}, {}, changed, "original")
    for partial in (dict(old, sensor_range_m=200), dict(old, calibration_width_px=None),
                    {k: v for k, v in old.items() if k != "fov_deg"}):
        with pytest.raises(ValueError, match="Saved report differs"):
            verify_report(dict(report, params=partial), {}, {}, base, "original")


def test_camera_inputs_and_range_sensitivity(tmp_path):
    video = tmp_path / "camera.mp4"
    make_video(video)
    for bad in (dict(focal_length_px=320), dict(calibration_width_px=640),
                dict(calibration_width_px=640, focal_length_px=0),
                dict(calibration_width_px=640, focal_length_px=320, fov_deg=120)):
        with pytest.raises(ValueError):
            VideoParams(**bad)
    params = VideoParams(focal_length_px=320, calibration_width_px=640, sensor_range_m=80)
    result = analyze_video(video, ScriptedDetector(), params)
    assert result.processing["camera"]["source"] == "supplied intrinsics"
    assert "horizontal FOV" not in result.processing["assumed"]
    assert result.processing["camera"]["range_scales"]["120"] == pytest.approx(1 / math.sqrt(3))
    assert result.summary.what_if["simulation"]["scenario"]["sensor_range_m"] == 80
    with pytest.raises(ValueError, match="Calibration width"):
        analyze_video(video, ScriptedDetector(), VideoParams(focal_length_px=640, calibration_width_px=1280))


def test_distance_model():
    # 1,8 m de large, caméra 90° sur 640 px : focale 320 px, boîte de 40 px -> 14,4 m
    assert estimate_distance(40 / 640, 640, 90, 1.8) == pytest.approx(14.4, rel=1e-3)
    assert estimate_distance(80 / 640, 640, 90, 1.8) == pytest.approx(7.2, rel=1e-3)


def test_lead_is_the_closest_vehicle_in_the_ego_lane():
    dets = [det(0.1, 0.3), det(0.5, 0.1), det(0.55, 0.2), det(0.5, 0.3, bottom=0.2)]
    assert select_lead(dets) == 2  # hors voie (0,1), trop petit (0,5/0,1), haut dans l'image (dernier) : on garde la boîte 2
    assert select_lead([det(0.9, 0.4)]) is None


def test_closing_speed_from_distance_track():
    track = [(t / 10, 30 - 5 * t / 10) for t in range(10)]  # se rapproche à 5 m/s
    assert closing_speed(track, 0.9) == pytest.approx(5.0, abs=1e-6)
    assert closing_speed(track[:2], 0.1) is None


def test_controller_latency_delay_and_release():
    times = [i / 10 for i in range(30)]
    ttcs = [3.0 if t < 1.0 else 1.0 if t < 1.5 else None for t in times]
    states, first = run_controller(times, ttcs, threshold=1.6, latency=0.2, act_delay=0.3)
    assert first == pytest.approx(1.2)           # la mesure à 1,0 s n'est « vue » qu'à 1,2 s (latence)
    assert states[times.index(1.2)] == "warning" and states[times.index(1.5)] == "braking"  # +0,3 s d'actuation
    assert states[-1] == "clear"                 # la cible a disparu depuis plus d'une seconde : on relâche
    assert run_controller([0.0, 0.1], [None, 5.0], 1.6, 0.1, 0.1)[1] is None


def test_confirmation_counts_distinct_measurements_despite_latency():
    # The reading at zero remains visible for three ticks before the next one arrives.
    times = [0.0, 0.2, 0.21, 0.22, 0.4]
    assert run_controller(times, [0.5, 3, 3, 3, 3], 1.6, 0.2, 0, confirm=3)[1] is None
    # Multiple samples can become available together. A safe reading breaks the streak.
    times = [0, 0.1, 0.2, 0.4, 0.5]
    assert run_controller(times, [0.5, 3, 0.5, 3, 3], 1.6, 0.2, 0, confirm=2)[1] is None


class ScriptedDetector:
    """Voiture cible qui se rapproche de 40 m à 8 m en 4 s (8 m/s) ; image 640 px, caméra 90°."""
    def __init__(self, fps=25.0, step=2):
        self.n, self.dt = 0, step / fps

    def detect(self, frame):
        t = self.n * self.dt
        self.n += 1
        d = 40 - 8 * t
        w = (1.8 * 320 / d) / 640
        return [det(0.5, w)]


def make_video(path, seconds=4.0, fps=25):
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (640, 360))
    for _ in range(int(seconds * fps)):
        vw.write(np.zeros((360, 640, 3), np.uint8))
    vw.release()


def test_analysis_of_an_approaching_car_triggers_braking(tmp_path):
    video = tmp_path / "v.mp4"
    make_video(video)
    res = analyze_video(video, ScriptedDetector(), VideoParams(fov_deg=90, ttc_threshold_s=1.6, confirm_frames=1), max_seconds=10)
    s = res.summary
    assert res.status == "done" and s.frames_with_target == s.frames_analyzed
    assert s.first_brake_s is not None and 2.8 < s.first_brake_s < 3.7        # TTC < 1,6 s autour de 3,4 s
    assert 8 < s.distance_at_brake_m < 16 and 1.0 < s.ttc_at_brake_s < 1.8
    assert s.what_if is not None and "collided" in s.what_if
    assert s.what_if["without_aeb"]["collided"] and s.what_if["without_aeb"]["impact_speed_kph"] > s.what_if["impact_speed_kph"]  # l'AEB réduit l'impact
    assert res.frames[0].state == "clear" and res.frames[-1].state == "braking"


def test_what_if_offset_makes_a_steady_car_dangerous(tmp_path):
    class Steady:  # voiture à distance constante (~20 m)
        def detect(self, frame):
            return [det(0.5, (1.8 * 320 / 20) / 640)]
    video = tmp_path / "v.mp4"
    make_video(video, seconds=3)
    calm = analyze_video(video, Steady(), VideoParams(fov_deg=90), max_seconds=10)
    risky = analyze_video(video, Steady(), VideoParams(fov_deg=90, closing_offset_kph=50), max_seconds=10)  # 50 km/h = 13,9 m/s sur 20 m -> TTC 1,4 s
    assert calm.summary.first_brake_s is None
    assert risky.summary.first_brake_s is not None and risky.summary.min_ttc_s < 1.6


def test_unreadable_video_raises(tmp_path):
    bad = tmp_path / "x.mp4"
    bad.write_bytes(b"not a video")
    with pytest.raises(ValueError):
        analyze_video(bad, ScriptedDetector(), VideoParams())


def test_huge_boxes_and_absurd_distances_never_crash(tmp_path):
    class Hood:  # boîte énorme (capot / tableau de bord) puis boîte plausible mais très proche
        n = 0

        def detect(self, frame):
            Hood.n += 1
            return [det(0.5, 0.9)] if Hood.n < 8 else [det(0.5, 0.55)]  # 0,55 de large avec 90° -> ~3,2 m
    video = tmp_path / "v.mp4"
    make_video(video, seconds=2)
    res = analyze_video(video, Hood(), VideoParams(fov_deg=90, closing_offset_kph=30), max_seconds=10)
    assert res.status == "done" and all(f.distance_m is None or f.distance_m >= 2 for f in res.frames)


def test_distance_below_two_metres_is_ignored(tmp_path):
    class TooClose:
        def detect(self, frame):
            return [det(0.5, 0.59)]  # 1,8 m * 320 px / 377 px = 1,5 m : absurde
    video = tmp_path / "v.mp4"
    make_video(video, seconds=2)
    res = analyze_video(video, TooClose(), VideoParams(fov_deg=90, closing_offset_kph=30), max_seconds=10)
    assert res.summary.frames_with_target == 0 and res.summary.what_if is None


def test_lane_mode_any_finds_a_vehicle_outside_the_ego_lane(tmp_path):
    class Adjacent:  # voiture dans la voie voisine (centre à 0,75)
        def detect(self, frame):
            return [det(0.75, 0.06)]
    video = tmp_path / "v.mp4"
    make_video(video, seconds=2)
    ego = analyze_video(video, Adjacent(), VideoParams(fov_deg=90), max_seconds=10)
    assert ego.summary.frames_with_target == 0 and ego.summary.frames_with_detections > 0
    assert any("none in your lane" in n for n in ego.summary.notes) and ego.summary.labels == {"car": ego.summary.frames_with_detections}
    anyv = analyze_video(video, Adjacent(), VideoParams(fov_deg=90, lane_mode="any"), max_seconds=10)
    assert anyv.summary.frames_with_target > 0


def test_nothing_detected_gives_an_actionable_note(tmp_path):
    class Nothing:
        def detect(self, frame):
            return []
    video = tmp_path / "v.mp4"
    make_video(video, seconds=2)
    res = analyze_video(video, Nothing(), VideoParams(), max_seconds=10)
    assert res.summary.frames_with_detections == 0 and any("No vehicle was detected anywhere" in n for n in res.summary.notes)


def test_confirmation_delays_braking_slightly(tmp_path):
    video = tmp_path / "v.mp4"
    make_video(video)
    one = analyze_video(video, ScriptedDetector(), VideoParams(fov_deg=90, confirm_frames=1), max_seconds=10).summary.first_brake_s
    three = analyze_video(video, ScriptedDetector(), VideoParams(fov_deg=90, confirm_frames=3), max_seconds=10).summary.first_brake_s
    assert one is not None and three is not None
    assert 0 < three - one <= 0.35


def test_medium_sampling_estimates_speed_at_fractional_frame_rate(tmp_path):
    video = tmp_path / "medium.mp4"
    make_video(video, fps=29.97)
    params = VideoParams(detector="yolox_m")
    result = analyze_video(video, ScriptedDetector(fps=29.97, step=10), params)
    assert result.summary.min_ttc_s is not None
    assert any(f.closing_mps and f.closing_mps > 5 for f in result.frames)


def test_video_store_only_accepts_generated_ids_and_keeps_legacy_files(container):
    from app.vision.service import VideoNotFound

    videos = container.videos
    vid, folder = videos.new_dir()
    assert len(vid) == 32
    for identifier in (vid, "deadbeef"):
        path = folder.parent / identifier / "video.mp4"
        path.parent.mkdir(exist_ok=True)
        path.touch()
        assert videos.video_path(identifier) == path
    for invalid in ("", ".", "..", "not-an-id"):
        with pytest.raises(VideoNotFound):
            videos._folder(invalid)
