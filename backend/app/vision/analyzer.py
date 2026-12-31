"""Streaming video inference. All metric quantities are conditional on monocular assumptions."""
from __future__ import annotations

import math
import statistics
import hashlib
import time
from collections import deque
from collections.abc import Iterable
from contextlib import closing as release_stream
from pathlib import Path
from typing import Callable

from app.vision.frames import samples
from app.vision.tracking import Tracker, MIN_IOU, MAX_MISSES
from app.vision.events import events_for
from app.vision.geometry import passing_evidence
from app.vision.validation import diagnostics
from app.vision.controller import run_controller
from app.vision.registry import DETECTORS, resolve
from app.vision.detector import REAL_WIDTH_M, Detector
from app.vision.schemas import Detection, VideoFrame, VideoParams, VideoResult, VideoSummary

CORRIDOR = {"ego": 0.2, "any": 0.5}  # demi-largeur (fraction de l'image) de la zone où l'on cherche la cible
TTC_CAP = 30.0
MAX_BOX_W = 0.6  # une boîte plus large est un capot, un tableau de bord ou un faux positif
MIN_DISTANCE_M = 2.0  # en dessous, l'estimation n'a pas de sens physique


def focal_px(img_w: float, fov_deg: float) -> float:
    return (img_w / 2) / math.tan(math.radians(fov_deg) / 2)


def estimate_distance(box_w_norm: float, img_w: float, fov_deg: float, real_width_m: float) -> float:
    return real_width_m * focal_px(img_w, fov_deg) / max(box_w_norm * img_w, 1.0)


def select_lead(dets: list[Detection], corridor: float = 0.2) -> int | None:
    """Cible = la plus grande boîte (donc la plus proche) dont le centre est dans la voie et dans la moitié basse de l'image."""
    best, best_w = None, 0.0
    for i, d in enumerate(dets):
        if not d.clipped and d.w <= MAX_BOX_W and abs((d.x + d.w / 2) - 0.5) <= corridor and (d.y + d.h) >= 0.4 and d.w > best_w:
            best, best_w = i, d.w
    return best


def closing_speed(track: Iterable[tuple[float, float]], t: float, window: float = 1.0) -> float | None:
    """Vitesse de rapprochement (m/s) par régression linéaire de la distance sur la dernière seconde."""
    pts = [(tt, d) for tt, d in track if t - window - 1e-9 <= tt <= t]
    if len(pts) < 4:
        return None
    ts, ds = [p[0] for p in pts], [p[1] for p in pts]
    mt, md = statistics.fmean(ts), statistics.fmean(ds)
    var = sum((x - mt) ** 2 for x in ts)
    return None if var == 0 else -sum((x - mt) * (y - md) for x, y in zip(ts, ds)) / var


def video_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def analyze_video(path: Path, detector: Detector, params: VideoParams, max_seconds: float = 60,
                  on_progress: Callable[[float], None] | None = None, video_id: str = "", filename: str = "",
                  *, dataset: dict | None = None, digest: str | None = None) -> VideoResult:
    started = time.time()
    digest = digest or video_digest(path)
    if dataset and dataset["sha256"] != digest:
        raise ValueError("Dataset fingerprint mismatch")
    model = dict(getattr(detector, "info", {"id": "injected", "name": type(detector).__name__}))
    rate = params.sample_fps or DETECTORS[resolve(params.detector, params.quality)]["analysis_fps"]
    meta = {"association_iou": MIN_IOU, "max_misses": MAX_MISSES, "width_priors_m": REAL_WIDTH_M,
            "assumed": ["horizontal FOV", "ego speed", "class width", "straight image corridor"],
            "estimated": ["distance_m", "visual_closing_mps", "closing_mps", "ttc_s"],
            "unavailable": ["calibrated range", "actual brake signal", "lane geometry", "friction"],
            "ttc_cap_s": TTC_CAP}
    frames = []
    distances = deque()
    tracker = None
    previous = None
    limit = params.confidence if params.confidence is not None else model.get("confidence", 0)
    if model.get("confidence", 0) > limit:
        raise ValueError("Detector threshold exceeds requested confidence")
    model.update(confidence=limit, classes=params.classes or list(REAL_WIDTH_M))
    with release_stream(samples(path, max_seconds, rate, meta, on_progress)) as stream:
        for i, t, image in stream:
            if tracker is None:
                if params.calibration_width_px is not None and params.calibration_width_px != meta["width"]:
                    raise ValueError("Calibration width differs from the decoded video width.")
                fx = focal_px(meta["width"], params.fov_deg)
                if params.focal_length_px is not None:
                    meta["assumed"].remove("horizontal FOV")
                meta["camera"] = {
                    "source": "supplied intrinsics" if params.focal_length_px is not None else "assumed FOV",
                    "focal_length_px": fx, "width_px": meta["width"],
                    "range_scales": {str(angle): focal_px(meta["width"], angle) / fx for angle in (90, 120)},
                }
                interval = meta["stride"] / meta["fps"]
                tracker = Tracker(interval)
                meta["speed_window_s"] = max(1.0, 3 * interval)
            outputs = detector.detect(image)
            if not isinstance(outputs, list) or len(outputs) > 500:
                raise ValueError("Invalid detector output")
            dets = [d for raw in outputs if (d := Detection.model_validate(raw)).score >= limit
                    and d.label in model["classes"]]
            for d in dets:
                d.model_id = model["id"]
            tracker.update(dets, i, t)
            row = VideoFrame(frame=i, t=t, detections=dets)
            lead = select_lead(dets, CORRIDOR[params.lane_mode])
            if lead is not None:
                d = row.detections[lead]
                raw = estimate_distance(d.w, meta["width"], params.fov_deg, REAL_WIDTH_M[d.label])
                if raw >= MIN_DISTANCE_M:
                    row.lead, row.track_id = lead, d.track_id
                    if previous != d.track_id or (distances and t - distances[-1][0] > max(1., 1.6 * interval)):
                        distances.clear()
                    smooth = raw if not distances else 0.6 * raw + 0.4 * distances[-1][1]
                    distances.append((t, smooth))
                    while distances[0][0] < t - meta["speed_window_s"] - 1e-9:
                        distances.popleft()
                    velocity = closing_speed(distances, t, meta["speed_window_s"])
                    row.distance_m = round(smooth, 3)
                    if velocity is not None:
                        row.visual_closing_mps = round(velocity, 4)
                        row.closing_mps = round(velocity + params.closing_offset_kph / 3.6, 4)
                        if row.closing_mps > 0.3:
                            row.ttc_s = round(min(TTC_CAP, smooth / row.closing_mps), 4)
            previous = row.track_id
            frames.append(row)
    result = VideoResult(id=video_id, status="done", schema_version="road-video/v1", progress=1.0,
                         filename=filename or path.name, fps=meta["fps"], duration_s=meta["duration_s"],
                         width=meta["width"], height=meta["height"], params=params, frames=frames,
                         video_sha256=digest, processing=meta, tracks=tracker.tracks,
                         model_info=model, dataset=dataset, started_at=started, created_at=started)
    derive_events(result)
    result.finished_at = time.time()
    return result


def derive_events(result: VideoResult, *, experimental_path_check: bool = False):
    """Replay persisted frames. Only the paired research runner opts into deferrals."""
    if experimental_path_check:
        result.processing["experimental_path_check"] = True
    elif ("baseline_commit" in result.processing or result.processing.get("experimental_path_check")
          or result.validation.get("deferred_requests")):
        raise ValueError("Experimental evidence cannot be resumed as a standard replay.")
    frames, params = result.frames, result.params
    times = [f.t for f in frames]
    triggers = {}
    deferred = []

    def defer(at, index):
        if params.lane_mode != "ego" or params.closing_offset_kph:
            return False
        span = frames[index + 1 - params.confirm_frames:index + 1]
        evidence = passing_evidence(span, result.processing["stride"])
        if evidence:
            deferred.append(dict(evidence, at_s=at))
        return bool(evidence)

    states, cmd = run_controller(times, [f.ttc_s for f in frames], params.ttc_threshold_s, params.sensor_latency_s,
                                 params.actuation_delay_s, confirm=params.confirm_frames,
                                 targets=[f.track_id for f in frames], triggers=triggers,
                                 defer=defer if experimental_path_check else None)
    for f, state in zip(frames, states):
        f.state = state
    result.events = events_for(frames, params, triggers)
    result.summary = _summary(frames, params, cmd, frames[triggers[cmd]] if cmd is not None else None)
    result.summary.what_if = next((e.simulation for e in result.events if e.simulation), None)
    result.validation = diagnostics(result)
    result.validation["deferred_requests"] = deferred
    if deferred:
        result.summary.notes.append("Warning retained during outward motion. Deferred requests are experimental.")
    result.validation["requests"] = [{"at_s": t, "source_frame": frames[i].frame, "track_id": frames[i].track_id}
                                     for t, i in triggers.items()]


def _summary(frames: list[VideoFrame], params: VideoParams, first_cmd: float | None, at: VideoFrame | None) -> VideoSummary:
    with_target = [f for f in frames if f.lead is not None]
    with_dets = [f for f in frames if f.detections]
    labels: dict[str, int] = {}
    for f in frames:
        for d in f.detections:
            labels[d.label] = labels.get(d.label, 0) + 1
    ttc_vals = [f.ttc_s for f in frames if f.ttc_s is not None]
    notes: list[str] = []
    if params.closing_offset_kph:
        notes.append("The offset affects controller replay only. Visual event estimates and simulations exclude it.")
    if not with_target and not with_dets:
        notes.append("No vehicle was detected anywhere in this footage. Cars may be too small or too far (typical of low-resolution clips). Try the Small or Medium detector, "
                     "a higher-resolution clip, or footage where a car is close ahead.")
    elif not with_target and params.lane_mode == "ego":
        notes.append(f"Vehicles were detected in {len(with_dets)} frames ({', '.join(f'{n} {k}' for k, n in labels.items())}), but none in your lane. "
                     "Set Lane to “Any vehicle ahead” to analyse the nearest one.")
    elif not with_target:
        notes.append("Vehicles were detected, but too small or too close to the edges to estimate a distance. Try the Small or Medium detector, or a higher-resolution clip.")
    elif not ttc_vals:
        notes.append("No time-to-collision estimate was available. The track may be too short or the target may not be approaching.")
    return VideoSummary(frames_analyzed=len(frames), frames_with_target=len(with_target), frames_with_detections=len(with_dets), labels=labels, min_ttc_s=min(ttc_vals) if ttc_vals else None,
                        first_brake_s=first_cmd, distance_at_brake_m=at.distance_m if at else None, ttc_at_brake_s=at.ttc_s if at else None,
                        notes=notes)
