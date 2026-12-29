"""P0.4.6 offline experiment 1. Input is observed image geometry and the replay clock only."""
from dataclasses import dataclass
from math import isfinite
from statistics import median
from types import FunctionType
from typing import Literal

from app.vision import p045_motion as frozen
from app.vision import temporal
from app.vision.anticipation import STRONG, Observation, Target, expansion, observe, offset
from app.vision.geometry import covers_axis
from app.vision.schemas import VideoFrame

COMBINED = frozen.Motion(lateral=True, acceleration=True, crossing=True)
MIN_FIT = 4  # P0.4.2 observation minimum and P0.4.5 recent support


@dataclass(frozen=True)
class Arm:
    mode: Literal["long", "recent", "segmented", "add"] = "add"
    support: int = MIN_FIT

    def __post_init__(self):
        if self.mode not in ("long", "recent", "segmented", "add"):
            raise ValueError("Unknown expansion comparison")
        if type(self.support) is not int or self.support not in (4, 5, 6):
            raise ValueError("Use the predeclared suffix lengths 4, 5 or 6")


def _line(samples, axis):
    """Fit reciprocal size against real time. Return rate at endpoint and absolute errors."""
    rate = expansion(samples, axis, robust=True)
    last = getattr(samples[-1].d, axis)
    # Expansion has the opposite sign to the slope of 1/size.
    residuals = [1 / getattr(o.d, axis) + rate / last * (o.t - samples[-1].t) for o in samples]
    intercept = median(residuals)
    return rate, [abs(v - intercept) for v in residuals]


def estimate(history: list[Observation], arm: Arm, threshold: float):
    """Compare two independent sizes with a common observed break. No future projection."""
    k = arm.support
    if len(history) < MIN_FIT + k - 1:
        return None
    axes = ("w", "h")
    if arm.mode == "recent":
        rates = [expansion(history[-k:], axis, robust=True) for axis in axes]
        return dict(start=history[-k].frame, post=rates, high=rates[0] > threshold and rates[1] > 0)

    # Compare like units across fits by scaling each axis by its current size.
    whole = [_line(history, axis) for axis in axes]
    current = (history[-1].d.w, history[-1].d.h)
    loss = [sum(errors) * size for (_, errors), size in zip(whole, current)]
    candidates = []
    for j in range(MIN_FIT - 1, len(history) - k + 1):
        before, after, split_loss = [], [], []
        for axis, size in zip(axes, current):
            left, a = _line(history[:j+1], axis)
            right, b = _line(history[j:], axis)
            before.append(left)
            after.append(right)
            # Both lines see the knot. Give its errors half weight each.
            split_loss.append(size * (sum(a) + sum(b) - (a[-1] + b[0]) / 2))
        candidates.append((sum(split_loss), j, before, after, split_loss))

    # Fit before classifying. Equal loss favours more post-change observations.
    _, j, pre, post, split_loss = min(candidates)
    long = [rate for rate, _ in whole]
    transition = (min(pre) <= 0
                  and all(b < a for a, b in zip(loss, split_loss))
                  and all(rate > max(0, old, full) for rate, old, full in zip(post, pre, long)))
    return dict(start=history[j].frame, pre=pre, post=post, long=long, loss=loss,
                split_loss=split_loss, transition=transition, high=transition and post[0] > threshold)


def _central(h, r):
    """Keep the established-track safeguards even in the recent-only comparison."""
    d = h[-1].d
    return (len(h) >= 7 and r["approaching"] and r["axis"] and r["inward"]
            and r["trajectory"] != "invalid_absolute_projection"
            and offset(d) <= .2 and r["offset_widths"] <= .25 and d.w * 416 >= 64
            and r["median_score"] >= .5
            and all(o.d.label == d.label and not o.d.clipped and o.d.score > STRONG
                    and covers_axis(o.d) for o in h)
            and all(b.frame - a.frame == frozen.EDGE.stride for a, b in zip(h, h[1:]))
            and all(a.d.w < b.d.w and a.d.h < b.d.h for a, b in zip(h[-4:], h[-3:])))


def reading(tr, arm, threshold, delay):
    prior = tr.streak
    r = frozen.reading(tr, COMBINED, threshold, delay)
    if not r:
        return None
    h = tr.history
    if arm.mode != "add" and r["trajectory"] in ("accelerating_axis", "two_axis_acceleration"):
        # Mechanism ablations remove only the two axis forecasts, preserving lateral decisions.
        original = observe(Target(tr.id, h), frozen.EDGE, threshold)
        r.update(hot=original["hot"], potential_risk=original["potential_risk"],
                 trajectory="axis", forecast_log_width_rate=None)

    if arm.mode != "long" and _central(h, r):
        fit = estimate(h, arm, threshold)
        if fit is not None:
            r["expansion_fit"] = fit
            if fit["high"] and not r["hot"]:
                cue = "recent_expansion" if arm.mode == "recent" else "segmented_expansion"
                r.update(hot=True, potential_risk=True, trajectory=cue)

    # Rebuild from the incoming streak exactly once, including on an ablation reset.
    tr.streak = (prior + [r])[-frozen.EDGE.confirmation:] if r["hot"] else []
    r.update(persistence=len(tr.streak), optical_eligible=temporal._confirmed(tr.streak, frozen.TEMPORAL))
    return r


# The pinned P0.4.5 function resolves 'reading' as a module global. Bind its exact
# code to a private namespace so concurrent baseline callers never see our hook.
_clock = FunctionType(frozen.replay.__code__, {**vars(frozen), "reading": reading})


def replay(rows: list[VideoFrame], arm: Arm, *, horizon_s: float, sensor_s: float, actuator_s: float):
    """No event/clip inputs. The frozen function alone emits requests and delayed onsets."""
    if not isinstance(arm, Arm):
        raise TypeError("Expected an experimental arm")
    for row in rows:
        for d in row.detections:
            # Also protect callers that mutated a validated Detection in memory.
            if (not all(map(isfinite, (d.x, d.y, d.w, d.h, d.score))) or not 0 <= d.score <= 1
                    or min(d.w, d.h) <= 0 or not isfinite(1 / min(d.w, d.h))
                    or (not d.clipped and (min(d.x, d.y) < 0 or d.x + d.w > 1 or d.y + d.h > 1))):
                raise ValueError("Invalid detection")
    out = _clock(rows, arm, horizon_s=horizon_s, sensor_s=sensor_s, actuator_s=actuator_s)
    out["schema"] = "p046/central-expansion-v1"
    return out
