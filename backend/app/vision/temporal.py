"""Offline optical evidence only. No controller, engineering run or simulator interface."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from itertools import combinations
from math import isfinite, log
from statistics import median

from app.vision.anticipation import (FAMILY, STRONG, Config, Observation, Target, associate,
                                     clearance, observe, offset, trajectory_supported)
from app.vision.geometry import VEHICLES, covers_axis
from app.vision.metrics import iou
from app.vision.schemas import VideoFrame
from app.vision.tracking import box

EDGE = Config(stride=3, family=True, path="closing_edge", scale_check=True, edge_check=True)
ADAPTIVE = replace(EDGE, adaptive=True)


@dataclass(frozen=True)
class Experiment:
    predictive: bool = False
    weak: bool = False
    acceleration: bool = False
    convergence: bool = False
    coherence: bool = False
    guarded: bool = False
    responsive: bool = False
    axis_only: bool = False

    def __post_init__(self):
        if self.predictive and self.weak:
            raise ValueError("Predictive association requires strong anchors")


def _slope(h, value):
    return median((value(b.d) - value(a.d)) / (b.t - a.t) for a, b in combinations(h, 2))


def _prediction(tr, t):
    """Short centre extrapolation for matching only. Keep the measured extent."""
    h = tr.history[-4:]
    last = h[-1]
    if len(h) < 3:
        return None
    dt = min(t - last.t, h[-1].t - h[-3].t)
    dx = dt * _slope(h, lambda d: d.x + d.w / 2)
    dy = dt * _slope(h, lambda d: d.y + d.h / 2)
    d = last.d
    if abs(dx) > d.w or abs(dy) > d.h:
        return None
    return (d.x + dx, d.y + dy, d.w, d.h)


def _predictive(rows, counts):
    tracks = {}
    for row in rows:
        tracks = {k: tr for k, tr in tracks.items()
                  if row.frame - tr.history[-1].frame <= 3 * EDGE.stride
                  and row.t - tr.history[-1].t <= .65}
        candidates = []
        for i, d in sorted(enumerate(row.detections), key=lambda pair: -pair[1].score):
            if d.clipped or d.label not in VEHICLES or d.score <= STRONG:
                continue
            if d.label in FAMILY and any(o.d.label in FAMILY and iou(box(d), box(o.d)) >= .7
                                         for o in candidates):
                counts["duplicates"] += 1
                continue
            candidates.append(Observation(row.frame, row.t, i, d))

        pairs = []
        for k, tr in tracks.items():
            predicted = _prediction(tr, row.t)
            for o in candidates:
                direct = tr.affinity(o, EDGE)
                motion = iou(predicted, box(o.d)) if predicted else 0.
                # No class change from a prediction alone. Demand substantial
                # overlap to recover a displaced target after a short gap.
                if direct or (motion >= .5 and o.d.label == tr.history[-1].d.label):
                    pairs.append((-(direct + motion if predicted else 2 * direct), k, o.index, bool(direct)))
        matched, used = {}, set()
        for _, k, i, direct in sorted(pairs):
            if k not in used and i not in matched:
                used.add(k)
                matched[i] = tracks[k]
                if not direct:
                    counts["prediction_only_matches"] += 1
        updated = []
        for o in candidates:
            tr = matched.get(o.index)
            if tr is None:
                counts["tracks"] += 1
                tr = Target(counts["tracks"])
                tracks[tr.id] = tr
            else:
                prev = tr.history[-1]
                if o.frame != prev.frame + EDGE.stride:
                    counts["reacquired"] += 1
                    tr.streak.clear()
                if prev.d.label != o.d.label:
                    counts["class_changes"] += 1
            tr.history = [v for v in tr.history if o.t - v.t <= EDGE.horizon + 1e-9] + [o]
            updated.append(tr)
        yield updated


def associations(rows, arm, counts):
    if arm.predictive:
        return _predictive(rows, counts)
    return associate(rows, replace(EDGE, recover=arm.weak), counts)


def _forecast(h, delay):
    """Local linear trend of log-width growth. Reject discontinuous or ambiguous acceleration."""
    recent = h[-4:]
    if (len(h) < 7 or any(b.frame - a.frame != EDGE.stride for a, b in zip(h, h[1:]))
            or any(o.d.score <= STRONG or not covers_axis(o.d) for o in h)
            or any(b.d.w <= a.d.w for a, b in zip(recent, recent[1:]))
            or _slope(recent, lambda d: d.h) <= 0):
        return None
    slow = _slope(h, lambda d: log(d.w))
    fast = _slope(recent, lambda d: log(d.w))
    if not 0 < slow < fast:
        return None
    separation = (recent[0].t - h[0].t) / 2
    ahead = (h[-1].t - recent[0].t) / 2 + delay
    return fast + (fast - slow) * ahead / separation


def _reading(tr, arm, threshold, delay):
    # Reuse the locked optical rates without borrowing its confirmation state.
    h = tr.history
    adaptive = (arm.responsive and len(h) >= 4 and h[-1].frame - h[-4].frame == 3 * EDGE.stride
                and all(o.d.score > STRONG for o in h[-4:]))
    r = observe(Target(tr.id, h), ADAPTIVE if adaptive else EDGE, threshold)
    if not r:
        tr.streak.clear()
        return None
    d = h[-1].d
    confidence = median(o.d.score for o in h)
    projected = forecast = None
    evidence = "axis" if r["axis"] else ("closing_edge" if r["potential_risk"] else "unsupported")
    if arm.convergence and not r["axis"] and r["approaching"] and offset(d) <= .2:
        slope = _slope(h, lambda b: offset(b) / b.w)
        projected = r["offset_widths"] + EDGE.horizon * slope
        if (h[-1].t - h[0].t >= EDGE.horizon / 2 and r["approach_shift"] >= .5
                and slope < 0 and projected <= 1 and confidence >= .5
                and min(r["width_rate"], r["height_rate"]) > 2 * threshold and d.h > h[0].d.h):
            evidence = "projected_convergence"
            r["potential_risk"] = True
            r["hot"] = d.score > STRONG
    if arm.acceleration and r["axis"] and r["potential_risk"] and r["inward"] and confidence >= .5:
        forecast = _forecast(h, delay)
        if (forecast is not None and forecast > threshold and d.w * 416 >= 64
                and r["offset_widths"] <= .25 and not r["hot"]):
            evidence = "accelerating_axis"
            r["hot"] = True

    r.update(score=d.score, median_score=confidence, trajectory=evidence,
             clearance=clearance(d), clearance_gain=clearance(h[0].d) - clearance(d),
             projected_offset_widths=projected, forecast_log_width_rate=forecast,
             intervention_eligible=False)
    tr.streak = (tr.streak + [r])[-EDGE.confirmation:] if r["hot"] else []
    r["persistence"] = len(tr.streak)
    r["optical_eligible"] = _confirmed(tr.streak, arm)
    return r


def _confirmed(streak, arm):
    if len(streak) != EDGE.confirmation:
        return False
    last = streak[-1]
    if arm.axis_only and not all(r["axis"] for r in streak):
        return False
    supported = trajectory_supported(streak, EDGE)
    if (arm.convergence and last["width"] * 416 >= 32
            and all(x["trajectory"] == "projected_convergence" for x in streak)):
        supported = True
    if arm.coherence:
        if median(r["score"] for r in streak) < .5:
            return False
        # Keep distant, laterally separated objects at warning level.
        if not last["axis"] and last["offset_widths"] > 1.5:
            return False
    if arm.guarded:
        if median(r["median_score"] for r in streak) < .5:
            return False
        if last["axis"]:
            # Reject grazing overlap unless the observed track is entering the axis.
            if last["offset_widths"] > .4 and not all(a["offset_widths"] > b["offset_widths"]
                                                       for a, b in zip(streak, streak[1:])):
                return False
        elif last["trajectory"] == "projected_convergence":
            # Rapid divergence also shrinks normalized offset. Demand that
            # expansion dominate outward edge displacement during confirmation.
            gain = last["width"] - streak[0]["width"]
            if gain <= 0 or last["clearance"] - streak[0]["clearance"] > gain / 4:
                return False
        elif median(r["clearance_gain"] for r in streak) * 416 < 2:
            return False
    return supported


def replay(rows: list[VideoFrame], arm: Experiment, *, horizon_s: float, sensor_s: float, actuator_s: float):
    """Only delayed onsets enter the existing scorer. No stored physical values are consumed."""
    if (not rows or not all(map(isfinite, (horizon_s, sensor_s, actuator_s))) or horizon_s <= 0
            or sensor_s < 0 or actuator_s < 0 or any(
                f.frame != i * EDGE.stride or not isfinite(f.t) or (i and f.t <= rows[i-1].t)
                for i, f in enumerate(rows))):
        raise ValueError("Invalid observation clock or timing")
    threshold = 1 / horizon_s
    counts = Counter()
    observations, requests = [], []
    active = clear_since = None
    cursor = 0
    for row, targets in zip(rows, associations(rows, arm, counts), strict=True):
        frame = []
        for tr in targets:
            r = _reading(tr, arm, threshold, sensor_s + actuator_s)
            if r:
                frame.append((r, tuple(tr.streak)))
                for flag in ("approaching", "potential_risk", "hot", "optical_eligible"):
                    counts[flag] += int(r[flag])
        observations.append(frame)
        prior = cursor
        while cursor < len(observations) and rows[cursor].t <= row.t - sensor_s + 1e-9:
            cursor += 1
        current = observations[cursor-1] if cursor else []
        eligible = [pair for pair in current if pair[0]["optical_eligible"]]
        if cursor > prior and eligible and active is None:
            chosen, evidence = max(eligible, key=lambda pair: pair[0]["width_rate"])
            active = dict(track=chosen["track"], readings=evidence, request_s=row.t, onset_s=None)
            requests.append(active)
        if active is not None:
            if any(r["potential_risk"] and r["width_rate"] >= threshold / 1.5 for r, _ in current):
                clear_since = None
            elif clear_since is None:
                clear_since = row.t
            elif row.t - clear_since > EDGE.release_s:
                active = clear_since = None
                continue
            if active["onset_s"] is None and row.t >= active["request_s"] + actuator_s:
                active["onset_s"] = row.t
    return dict(schema="p043/optical-replay-v1", intervention="unsupported", simulation=None,
                counts=dict(counts), requests=requests, onsets=[q["onset_s"] for q in requests
                                                               if q["onset_s"] is not None],
                readings=[[r for r, _ in frame] for frame in observations])
