"""Offline P0.4.2 optical replay. No label, lead estimate, physical TTC or actuator interface."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
from math import isfinite
from statistics import median

from app.vision.geometry import VEHICLES, covers_axis
from app.vision.metrics import iou
from app.vision.schemas import Detection, VideoFrame
from app.vision.tracking import MIN_IOU, box

STRONG = .35
RECOVERY = .20
FAMILY = {"car", "truck", "bus"}


@dataclass(frozen=True)
class Config:
    stride: int = 6
    robust: bool = True
    family: bool = False
    recover: bool = False
    path: str = "inward"
    confirmation: int = 3
    horizon: float = .8
    release_s: float = 1.
    adaptive: bool = False
    scale_check: bool = False
    edge_check: bool = False
    dual_rate: bool = False

    def __post_init__(self):
        paths = {"axis", "inward", "corridor", "converging", "supported", "closing_edge"}
        if (self.stride not in (3, 6) or self.path not in paths
                or self.confirmation < 3 or not .6 <= self.horizon <= 1 or not 0 < self.release_s <= 1):
            raise ValueError("Unsupported optical replay setting")


def trajectory_supported(readings, config):
    """Retain small-box history for warnings. Check spatial support at decision time."""
    last = readings[-1]
    # Tiny fits the long image edge to 416 pixels. Four cells of its finest
    # stride (8 px) limit sensitivity to single-cell shifts on landscape video.
    if config.scale_check and last["width"] * 416 < 4 * 8:
        return False
    if not config.edge_check:
        return True
    if last["axis"]:
        return last["inward"]
    return last["inward"] or all(a["offset_widths"] > b["offset_widths"]
                                 for a, b in zip(readings, readings[1:]))


@dataclass(frozen=True)
class Observation:
    frame: int
    t: float
    index: int
    d: Detection

    @property
    def ref(self):
        return self.frame, self.index


@dataclass
class Target:
    id: int
    history: list[Observation] = field(default_factory=list)
    streak: list[dict] = field(default_factory=list)

    def affinity(self, obs: Observation, config: Config):
        """Weak boxes can extend a fresh, strong same-class track once, never start one."""
        prev = self.history[-1]
        a, b = prev.d, obs.d
        overlap = iou(box(a), box(b))
        if b.score <= STRONG:
            if (not config.recover or a.label not in FAMILY or a.label != b.label or a.score <= STRONG
                    or obs.frame - prev.frame != config.stride or overlap < .5):
                return 0.
        elif a.label != b.label:
            if not config.family or not {a.label, b.label} <= FAMILY or overlap < .6:
                return 0.
        return overlap if overlap >= MIN_IOU else 0.


def associate(rows: list[VideoFrame], config: Config, counts: Counter):
    """Deterministic one-to-one, high-score first. Never update on a prediction."""
    tracks = {}
    last_t = -1.
    for pos, row in enumerate(rows):
        if row.frame != pos * config.stride or row.t <= last_t:
            raise ValueError("Missing frame or non-monotonic time")
        last_t = row.t
        tracks = {k: tr for k, tr in tracks.items() if row.frame - tr.history[-1].frame <= 3 * config.stride
                  and row.t - tr.history[-1].t <= .65}
        candidates = []
        for i, d in sorted(enumerate(row.detections), key=lambda pair: -pair[1].score):
            if d.clipped or d.label not in VEHICLES or d.score <= (RECOVERY if config.recover else STRONG):
                continue
            if config.family and d.label in FAMILY and any(
                    o.d.label in FAMILY and iou(box(d), box(o.d)) >= .7 for o in candidates):
                counts["duplicates"] += 1
                continue
            candidates.append(Observation(row.frame, row.t, i, d))

        pairs = [(o.d.score <= STRONG, -score, k, o.index) for o in candidates
                 for k, tr in tracks.items() if (score := tr.affinity(o, config))]
        taken, matches = set(), {}
        for _, _, k, i in sorted(pairs):
            if k not in taken and i not in matches:
                taken.add(k)
                matches[i] = k
        updated = []
        for o in candidates:
            if o.index not in matches:
                if o.d.score <= STRONG:
                    continue
                counts["tracks"] += 1
                tr = Target(counts["tracks"])
                tracks[tr.id] = tr
            else:
                tr = tracks[matches[o.index]]
                prev = tr.history[-1]
                if o.frame != prev.frame + config.stride:
                    counts["reacquired"] += 1
                    tr.streak.clear()
                if o.d.score <= STRONG:
                    counts["weak_extensions"] += 1
                if prev.d.label != o.d.label:
                    counts["class_changes"] += 1
            tr.history = [x for x in tr.history if o.t - x.t <= config.horizon + 1e-9] + [o]
            updated.append(tr)
        yield updated


def expansion(history: list[Observation], axis: str, robust: bool):
    """Fractional optical expansion per second. No object size, range or pose assumption."""
    last = getattr(history[-1].d, axis)
    pairs = combinations(history, 2) if robust else [(history[0], history[-1])]
    return median(last * (1 / getattr(a.d, axis) - 1 / getattr(b.d, axis)) / (b.t - a.t)
                  for a, b in pairs)


def offset(d):
    return abs(d.x + d.w / 2 - .5)


def clearance(d):
    return offset(d) - d.w / 2


def observe(tr: Target, config: Config, threshold: float):
    h = tr.history
    if len(h) < 4:
        tr.streak.clear()
        return None
    first, last = h[0].d, h[-1].d
    width = expansion(h, "w", config.robust)
    height = expansion(h, "h", config.robust)
    used = h
    # A shorter response is allowed for an aligned, already growing target
    # when both dimensions corroborate the acceleration over real samples.
    if config.adaptive and covers_axis(last) and width > 0 and height > 0:
        recent = [o for o in h if h[-1].t - o.t <= config.horizon / 2 + 1e-9]
        if len(recent) >= 4:
            quick = expansion(recent, "w", config.robust)
            vertical = expansion(recent, "h", config.robust)
            if quick > width and vertical > height and last.w > recent[0].d.w and last.h > recent[0].d.h:
                width, height, used = quick, vertical, recent
    approaching = width > 0 and last.w > first.w
    # Require an expanding second dimension and a plausible image trajectory.
    axis = covers_axis(last)
    inward = clearance(last) < clearance(first)
    # Allow off-axis convergence by at least one apparent half-width only
    # with rapid growth on both axes. This does not establish true path overlap.
    shift = offset(first) / first.w - offset(last) / last.w
    converging = shift >= .5 and height > threshold
    supported = (h[-1].t - h[0].t >= config.horizon / 2 and height > threshold
                 and (inward or converging))
    relevant = offset(last) <= .2 and (axis or config.path == "corridor" or
                                       (config.path == "inward" and inward) or
                                       (config.path == "converging" and converging) or
                                       (config.path == "supported" and supported) or
                                       (config.path == "closing_edge" and supported and inward))
    risk = approaching and height > 0 and last.h > first.h and relevant
    hot = risk and width > threshold and last.score > STRONG and (not config.dual_rate or height > threshold)
    reading = dict(track=tr.id, source_s=h[-1].t, refs=[o.ref for o in h], width_rate=width,
                   height_rate=height, axis=axis, inward=inward, approach_shift=shift,
                   width=last.w, offset_widths=offset(last) / last.w,
                   fit_start=used[0].frame, approaching=approaching,
                   potential_risk=risk, hot=hot)
    tr.streak = (tr.streak + [reading])[-config.confirmation:] if hot else []
    return reading


def replay(rows: list[VideoFrame], config: Config, *, horizon_s: float, sensor_s: float, actuator_s: float):
    """Causal visual comparator. Only delayed, latched experimental onsets enter scoring."""
    if (not rows or not all(map(isfinite, (horizon_s, sensor_s, actuator_s)))
            or horizon_s <= 0 or sensor_s < 0 or actuator_s < 0):
        raise ValueError("Incomplete replay or invalid timing")
    threshold = 1 / horizon_s
    counts = Counter()
    observations = []
    for targets in associate(rows, config, counts):
        frame = []
        for tr in targets:
            reading = observe(tr, config, threshold)
            if reading:
                frame.append((reading, tuple(tr.streak)))
                for name in ("approaching", "potential_risk", "hot"):
                    counts[name] += int(reading[name])
        observations.append(frame)

    requests = []
    active = clear_since = None
    cursor = 0
    for row in rows:
        fresh = False
        while cursor < len(rows) and rows[cursor].t <= row.t - sensor_s + 1e-9:
            cursor += 1
            fresh = True
        current = observations[cursor - 1] if cursor else []
        eligible = [pair for pair in current if len(pair[1]) == config.confirmation
                    and trajectory_supported(pair[1], config)]
        if fresh and eligible and active is None:
            chosen, evidence = max(eligible, key=lambda pair: pair[0]["width_rate"])
            active = dict(track=chosen["track"], readings=evidence, request_s=row.t, onset_s=None)
            requests.append(active)
        if active is not None:
            if any(r["potential_risk"] and r["width_rate"] >= threshold / 1.5 for r, _ in current):
                clear_since = None
            elif clear_since is None:
                clear_since = row.t
            elif row.t - clear_since > config.release_s:
                active = clear_since = None
                continue
            if active["onset_s"] is None and row.t >= active["request_s"] + actuator_s:
                active["onset_s"] = row.t

    return dict(schema="p042/optical-replay-v1", intervention="unsupported", simulation=None,
                counts=dict(counts), requests=requests, onsets=[q["onset_s"] for q in requests
                                                            if q["onset_s"] is not None],
                readings=[[r for r, _ in frame] for frame in observations])
