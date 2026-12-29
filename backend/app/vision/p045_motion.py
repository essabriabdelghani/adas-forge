"""Offline image-space ablations. No vehicle-state estimates, controller or simulator writes."""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from math import isfinite
from statistics import median

from app.vision import temporal as base
from app.vision.anticipation import STRONG, clearance

EDGE = base.EDGE
TEMPORAL = base.Experiment(weak=True, acceleration=True, convergence=True, coherence=True, guarded=True)


@dataclass(frozen=True)
class Motion:
    lateral: bool = False
    acceleration: bool = False
    crossing: bool = False


def trend(points):
    """Median pairwise rate in the input coordinate system, on increasing timestamps."""
    if len(points) < 2 or any(b[0] <= a[0] for a, b in zip(points, points[1:])):
        raise ValueError("Invalid trend clock")
    return median((y1 - y0) / (t1 - t0) for (t0, y0), (t1, y1) in combinations(points, 2))


def reading(tr, arm, threshold, delay):
    prior = tr.streak
    r = base._reading(tr, TEMPORAL, threshold, delay)
    if not r:
        return None
    h = tr.history
    recent = h[-4:]
    d = h[-1].d
    side = 1 if d.x + d.w / 2 >= .5 else -1
    # Keep the current side fixed throughout the signed near-edge fit.
    def margin(o):
        return side * (o.d.x + o.d.w / 2 - .5) - o.d.w / 2

    edges = [(o.t, margin(o)) for o in h]
    slow, fast = trend(edges), trend(edges[-4:])
    projected = clearance(d) + delay * max(slow, fast)
    r.update(edge_rate=slow, recent_edge_rate=fast, projected_margin=projected,
             supported_collision=False, ego_compensation="unavailable")
    if (arm.lateral and r["trajectory"] == "projected_convergence"
            and r["projected_offset_widths"] < 0):
        # Extrapolation of an absolute magnitude past zero cannot establish
        # a crossing. Retain the warning but require independent path support.
        r.update(hot=False, trajectory="invalid_absolute_projection")

    clean = (len(h) >= 7 and r["median_score"] >= .5 and d.w * 416 >= 64
             and all(o.d.score > STRONG and o.d.label == d.label for o in h)
             and all(b.frame - a.frame == EDGE.stride for a, b in zip(h, h[1:])))
    if clean and r["approaching"] and not r["hot"]:
        # Permit a new growth phase only with simultaneous monotone width
        # and height, an established central track and the old rate hurdle.
        if (arm.acceleration and r["axis"] and r["inward"] and r["offset_widths"] <= .25
                and all(a.d.w < b.d.w and a.d.h < b.d.h for a, b in zip(recent, recent[1:]))):
            forecast = base._forecast(h, delay)
            if forecast is not None and forecast > threshold:
                r.update(potential_risk=True, hot=True, trajectory="two_axis_acceleration",
                         forecast_log_width_rate=forecast)
        # Two scale fits must both predict the observed inner edge reaching
        # the image axis by the configured delay. This is not lane occupancy.
        if (arm.crossing and not r["axis"] and delay > 0 and projected <= 0
                and r["width_rate"] > threshold and r["height_rate"] > 0 and d.h > h[0].d.h
                and all(y > 0 for _, y in edges[:-1])
                and all(margin(a) > margin(b) for a, b in zip(recent, recent[1:]))):
            r.update(potential_risk=True, hot=True, trajectory="edge_arrival")
    tr.streak = (prior + [r])[-EDGE.confirmation:] if r["hot"] else []
    r.update(persistence=len(tr.streak), optical_eligible=base._confirmed(tr.streak, TEMPORAL))
    return r


def replay(rows, arm, *, horizon_s, sensor_s, actuator_s):
    """Mirror the frozen two-stage sampled clock and latch without patching historical code."""
    if (not rows or not all(map(isfinite, (horizon_s, sensor_s, actuator_s))) or horizon_s <= 0
            or min(sensor_s, actuator_s) < 0 or any(not isfinite(f.t) or f.t < 0 for f in rows)):
        raise ValueError("Invalid observation clock or timing")
    counts = Counter()
    frames, requests = [], []
    cursor = 0
    active = clear_since = None
    threshold = 1 / horizon_s
    for row, targets in zip(rows, base.associations(rows, TEMPORAL, counts), strict=True):
        frame = []
        for tr in targets:
            r = reading(tr, arm, threshold, sensor_s + actuator_s)
            if r:
                frame.append((r, tuple(tr.streak)))
                for flag in ("approaching", "potential_risk", "hot", "optical_eligible", "supported_collision"):
                    counts[flag] += int(r[flag])
        frames.append(frame)
        prior = cursor
        while cursor < len(frames) and rows[cursor].t <= row.t - sensor_s + 1e-9:
            cursor += 1
        current = frames[cursor-1] if cursor else []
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
    return dict(schema="p045/optical-replay-v1", intervention="unsupported", simulation=None,
                counts=dict(counts), requests=requests, onsets=[q["onset_s"] for q in requests
                                                               if q["onset_s"] is not None],
                readings=[[r for r, _ in frame] for frame in frames])
