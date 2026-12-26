"""Analyse d'une vidéo de conduite : détection → cible dans la voie → distance → vitesse de rapprochement → TTC → décision AEB.

Estimation monoculaire APPROCHÉE : distance = largeur réelle typique × focale / largeur de la boîte (sténopé).
L'erreur peut atteindre 20 à 30 % selon la caméra et le véhicule : c'est une démonstration, pas une mesure calibrée.
"""
from __future__ import annotations

import math
import statistics
import time
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from app.domain.models import Scenario
from app.judge.aeb_sim import simulate
from app.vision.controller import run_controller
from app.vision.metrics import iou
from app.vision.registry import DETECTORS, resolve
from app.vision.detector import REAL_WIDTH_M, Detector
from app.vision.schemas import Detection, VideoFrame, VideoParams, VideoResult, VideoSummary

CORRIDOR = {"ego": 0.2, "any": 0.5}  # demi-largeur (fraction de l'image) de la zone où l'on cherche la cible
TTC_CAP = 30.0
SAME_TARGET_IOU = 0.3  # en dessous, la boîte suivie n'est plus le même véhicule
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
        if d.w <= MAX_BOX_W and abs((d.x + d.w / 2) - 0.5) <= corridor and (d.y + d.h) >= 0.4 and d.w > best_w:
            best, best_w = i, d.w
    return best


def closing_speed(track: list[tuple[float, float]], t: float, window: float = 1.0) -> float | None:
    """Vitesse de rapprochement (m/s) par régression linéaire de la distance sur la dernière seconde."""
    pts = [(tt, d) for tt, d in track if t - window - 1e-9 <= tt <= t]
    if len(pts) < 4:
        return None
    ts, ds = [p[0] for p in pts], [p[1] for p in pts]
    mt, md = statistics.fmean(ts), statistics.fmean(ds)
    var = sum((x - mt) ** 2 for x in ts)
    return None if var == 0 else -sum((x - mt) * (y - md) for x, y in zip(ts, ds)) / var


def analyze_video(path: Path, detector: Detector, params: VideoParams, max_seconds: float = 60,
                  on_progress: Callable[[float], None] | None = None, video_id: str = "", filename: str = "") -> VideoResult:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("Cannot read this video. Use an H.264 MP4 file.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or int(max_seconds * fps)
    limit = min(total, int(max_seconds * fps))
    step = max(1, round(fps / DETECTORS[resolve(params.detector, params.quality)]["analysis_fps"]))
    # Four observations need three full sampling intervals, even at 29.97 fps.
    speed_window = max(1.0, 3 * step / fps)
    corridor = CORRIDOR[params.lane_mode]

    frames: list[VideoFrame] = []
    track: list[tuple[float, float]] = []
    ttcs: list[float | None] = []
    last_d, last_t, i = None, -9.0, 0
    last_box: tuple[float, float, float, float] | None = None
    while i < limit and cap.grab():
        if i % step == 0:
            ok, img = cap.retrieve()
            if ok:
                t = i / fps
                dets = detector.detect(img)
                lead = select_lead(dets, corridor)
                raw = None
                if lead is not None:
                    d = dets[lead]
                    raw = estimate_distance(d.w, width, params.fov_deg, REAL_WIDTH_M.get(d.label, 1.8))
                    if raw < MIN_DISTANCE_M:  # estimation absurde : on ignore cette cible
                        lead, raw = None, None
                dist = closing = ttc = None
                if lead is not None and raw is not None:
                    box = (dets[lead].x, dets[lead].y, dets[lead].w, dets[lead].h)
                    if t - last_t > 1.0 or (last_box is not None and iou(last_box, box) < SAME_TARGET_IOU):
                        track.clear()
                        last_d = None
                    last_box = box
                    dist = raw if last_d is None else 0.6 * raw + 0.4 * last_d  # lissage
                    last_d, last_t = dist, t
                    track.append((t, dist))
                    measured = closing_speed(track, t, window=speed_window)
                    closing = (measured if measured is not None else 0.0) + params.closing_offset_kph / 3.6  # what-if éventuel
                    if closing > 0.3:
                        ttc = min(TTC_CAP, dist / closing)
                elif t - last_t > 1.0:
                    track.clear()
                frames.append(VideoFrame(t=round(t, 3), detections=dets, lead=lead, distance_m=None if dist is None else round(dist, 2),
                                         closing_mps=None if closing is None else round(closing, 2), ttc_s=None if ttc is None else round(ttc, 2)))
                ttcs.append(ttc)
        i += 1
        if on_progress and i % 15 == 0:
            on_progress(min(0.99, i / max(limit, 1)))
    cap.release()

    states, first_cmd = run_controller([f.t for f in frames], ttcs, params.ttc_threshold_s, params.sensor_latency_s, params.actuation_delay_s,
                                       confirm=params.confirm_frames)
    for f, s in zip(frames, states):
        f.state = s  # type: ignore[assignment]
    summary = _summary(frames, params, first_cmd)
    return VideoResult(id=video_id, status="done", progress=1.0, filename=filename, fps=round(fps, 2), duration_s=round(i / fps, 2),
                       width=width, height=height, params=params, frames=frames, summary=summary)


def _summary(frames: list[VideoFrame], params: VideoParams, first_cmd: float | None) -> VideoSummary:
    with_target = [f for f in frames if f.lead is not None]
    with_dets = [f for f in frames if f.detections]
    labels: dict[str, int] = {}
    for f in frames:
        for d in f.detections:
            labels[d.label] = labels.get(d.label, 0) + 1
    ttc_vals = [f.ttc_s for f in frames if f.ttc_s is not None]
    seen = [f for f in frames if first_cmd is not None and f.t <= first_cmd and f.ttc_s is not None]
    at = seen[-1] if seen else None  # dernière mesure disponible quand le freinage a été demandé
    notes: list[str] = []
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
    what_if = None
    start = next((f for f in frames if f.distance_m and f.closing_mps and f.closing_mps > 0.5), None)
    if start:
        closing_kph = statistics.median([f.closing_mps for f in frames if f.closing_mps and f.closing_mps > 0.5]) * 3.6
        gap = min(max(start.distance_m, MIN_DISTANCE_M), 300.0)
        obstacle = min(max(0.0, params.ego_speed_kph - closing_kph), 160.0)
        try:
            sc = Scenario(ego_speed_kph=params.ego_speed_kph, obstacle_distance_m=gap, obstacle_speed_kph=obstacle).model_copy(update={
                "ttc_threshold_s": params.ttc_threshold_s, "sensor_latency_s": params.sensor_latency_s,
                "actuation_delay_s": params.actuation_delay_s, "brake_decel_mps2": params.brake_decel_mps2})
            r = simulate(sc, record=False)
            what_if = {"executed_at": time.time(), "simulation": r.model_dump(mode="json", exclude={"samples"}),
                       "initial_gap_m": round(gap, 1), "ego_kph": params.ego_speed_kph, "obstacle_kph": round(obstacle, 1),
                       "collided": r.collided, "impact_speed_kph": r.impact_speed_kph, "min_ttc_s": r.min_ttc_s,
                       "without_aeb": {"collided": r.metrics.baseline_collision,
                                       "impact_speed_kph": r.metrics.baseline_impact_kph}}
        except ValueError:
            notes.append("The physics check could not be computed from this footage.")
    return VideoSummary(frames_analyzed=len(frames), frames_with_target=len(with_target), frames_with_detections=len(with_dets), labels=labels, min_ttc_s=min(ttc_vals) if ttc_vals else None,
                        first_brake_s=first_cmd, distance_at_brake_m=at.distance_m if at else None, ttc_at_brake_s=at.ttc_s if at else None,
                        what_if=what_if, notes=notes)
