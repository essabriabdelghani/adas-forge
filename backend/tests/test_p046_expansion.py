"""Synthetic optical fixtures exercise the estimator and timing, never real braking."""
import inspect
import json
from copy import deepcopy
from math import inf, nan

import pytest

from app.vision import p045_motion as frozen
from app.vision import p046_expansion as exp
from app.vision.anticipation import Observation
from app.vision.schemas import Detection, VideoFrame
from scripts import evaluate_p046 as lab

TIMING = dict(horizon_s=1.8, sensor_s=.1, actuator_s=.15)
PRIMARY = exp.Arm()
SEGMENTED = exp.Arm("segmented")


def series(n=15, w_rate=.65, h_rate=.30, times=None):
    """Flat through 0.5 s, then two distinct linear reciprocal-size slopes."""
    rows = []
    for i, t in enumerate(times if times is not None else [i / 10 for i in range(n)]):
        x = max(0, t - .5)
        w, h = .2 / (1 - w_rate*x), .18 / (1 - h_rate*x)
        d = Detection(x=.5-w/2, y=.3, label="car", score=.9, w=w, h=h)
        rows.append(VideoFrame(frame=3*i, t=t, detections=[d]))
    return rows


def observations(rows):
    return [Observation(f.frame, f.t, 0, f.detections[0]) for f in rows]


def run(rows, arm=PRIMARY):
    return exp.replay(rows, arm, **TIMING)


@pytest.mark.parametrize("rates", [(0, 0), (-.5, -.2), (.65, 0), (0, .65), (.65, -.1)])
def test_both_axes_required(rates):
    rows = series(w_rate=rates[0], h_rate=rates[1])
    for arm in (PRIMARY, SEGMENTED):
        assert not run(rows, arm)["requests"]


@pytest.mark.parametrize("axis", ["w", "h", "both", "alternating"])
def test_transient_extent_noise_cannot_trigger(axis):
    rows = series(w_rate=0, h_rate=0)
    for i, row in enumerate(rows):
        d = row.detections[0]
        if i == 8 or axis == "alternating" and i % 2 == 0:
            if axis != "h":
                d.w, d.x = .27, .365
            if axis != "w":
                d.h = .24
    for arm in (PRIMARY, SEGMENTED):
        out = run(rows, arm)
        assert not out["requests"]
        assert not list(lab.fits(rows, out))


def test_joint_change_has_one_observed_knot_and_unequal_axis_rates():
    rows = series()
    out = run(rows, SEGMENTED)
    fits = [out["readings"][i][0]["expansion_fit"] for i in (8, 9, 10)]
    assert [f["start"] for f in fits] == [15]*3
    for i, fit in enumerate(fits, 3):
        assert fit["transition"] and fit["high"]
        assert fit["pre"] == [0, 0]
        assert fit["post"] == pytest.approx([v/(1-v*i/10) for v in (.65, .30)])
        assert all(a < b for a, b in zip(fit["split_loss"], fit["loss"]))
    assert out["onsets"] == [1.3]
    assert run(rows, exp.Arm("long"))["requests"][0]["request_s"] == 1.3
    assert run(rows, exp.Arm("recent"))["readings"][8][0]["trajectory"] == "recent_expansion"


def test_primary_can_add_a_real_third_reading_without_advancing_the_clock():
    # Width growth slows after an initial rise. Height is recovering from a decline.
    widths = [.20]*4 + [.22, .24, .26, .268, .272, .28, .30, .33, .37, .39, .40]
    heights = [.30, .28, .26, .24, .25, .26, .27, .28, .29, .30, .32, .34, .36, .37, .38]
    rows = series()
    for frame, w, h in zip(rows, widths, heights, strict=True):
        d = frame.detections[0]
        d.x, d.w, d.h = .5-w/2, w, h
    baseline = frozen.replay(rows, exp.COMBINED, **TIMING)
    primary = run(rows)
    assert baseline["onsets"] == [1.4] and primary["onsets"] == [1.1]
    q, = primary["requests"]
    assert q["request_s"] == .9
    assert [r["persistence"] for r in q["readings"]] == [1, 2, 3]
    last = q["readings"][-1]
    assert last["trajectory"] == "segmented_expansion" and last["source_s"] == .8
    assert last["expansion_fit"]["start"] == 9
    assert run(rows[:9])["readings"][-1] == [last]
    assert run(rows[:11])["onsets"] == []
    assert run(rows[:12])["onsets"] == [1.1]
    rows[8].detections[0].score = .35
    assert not run(rows[:12])["onsets"]


@pytest.mark.parametrize("k", [4, 5, 6])
def test_minimum_support_and_strict_reference_boundary(k):
    h = observations(series(9))
    arm = exp.Arm(support=k)
    assert exp.estimate(h[:k+2], arm, 1/1.8) is None
    fit = exp.estimate(h[:k+3], arm, 1/1.8)
    assert fit["start"] == h[3].frame
    high = exp.estimate(h, PRIMARY, 1/1.8)
    assert high["high"]
    assert not exp.estimate(h, PRIMARY, high["post"][0])["high"]


def test_persistent_growth_is_not_a_new_transition():
    rows = series(9)
    for f in rows:
        d = f.detections[0]
        d.w = .17/(1-.5*f.t)
        d.h = .13/(1-.4*f.t)
        d.x = .5-d.w/2
    fit = exp.estimate(observations(rows), PRIMARY, 1/1.8)
    assert min(fit["pre"]) > 0 and not fit["transition"] and not fit["high"]


@pytest.mark.parametrize("k", [3, 7, 4.0])
def test_unsupported_window(k):
    with pytest.raises(ValueError):
        exp.Arm(support=k)


def test_short_history_and_two_highs_do_not_confirm():
    assert not list(lab.fits(series(6), run(series(6))))
    for n in (9, 10):
        out = run(series(n), SEGMENTED)
        assert out["readings"][-1][0]["persistence"] == n-8
        assert not out["requests"]


@pytest.mark.parametrize("failure", ["absent", "weak", "clipped", "height_drop", "new_id"])
def test_missing_or_failed_observation_resets_persistence(failure):
    rows = series()
    d = rows[9].detections[0]
    if failure == "absent":
        rows[9].detections.clear()
    elif failure == "weak":
        d.score = .35
    elif failure == "clipped":
        d.clipped = True
    elif failure == "height_drop":
        d.h = .16
    else:
        d.label = "motorcycle"  # Cannot associate to the preceding car.
    out = run(rows, SEGMENTED)
    assert out["readings"][8][0]["persistence"] == 1
    assert not any(r["hot"] for r in out["readings"][9])
    assert out["readings"][10][0]["persistence"] == 1
    q, = out["requests"]
    assert [r["refs"][-1] for r in q["readings"]] == [(30, 0), (33, 0), (36, 0)]
    assert all(r["track"] == q["track"] for r in q["readings"])
    assert q["request_s"] == 1.3


def test_fragment_cannot_inherit_any_predecessor_highs():
    rows = series()
    for f in rows[9:]:
        f.detections[0].label = "motorcycle"
    out = run(rows, SEGMENTED)
    assert out["readings"][8][0]["track"] == 1
    assert not any(out["readings"][9:12])
    assert out["readings"][12][0]["track"] == 2
    assert out["readings"][12][0]["persistence"] <= 1
    assert not out["onsets"]


def test_irregular_time_preserves_physical_time_units():
    times = [0, .08, .17, .29, .41, .50, .57, .71, .79]
    rows = series(times=times)
    fit = run(rows)["readings"][-1][0]["expansion_fit"]
    assert fit["start"] == 15
    assert fit["post"] == pytest.approx([v/(1-v*.29) for v in (.65, .30)])


@pytest.mark.parametrize("key,bad", [("w", 0), ("h", -1), ("w", nan), ("h", inf), ("x", .97),
                                      ("y", -.1), ("score", nan), ("score", 1.1)])
def test_mutated_invalid_boxes_fail_closed(key, bad):
    rows = series()
    setattr(rows[5].detections[0], key, bad)
    with pytest.raises(ValueError, match="Invalid detection"):
        run(rows)


@pytest.mark.parametrize("bad", ["duplicate", "missing", "inf"])
def test_invalid_frame_clock(bad):
    rows = series()
    if bad == "missing":
        rows.pop(4)
    else:
        rows[5].t = rows[4].t if bad == "duplicate" else inf
    with pytest.raises(ValueError):
        run(rows)


def test_confidence_corridor_and_class_guards():
    for change in ("median", "weak", "offset", "label"):
        rows = series(9)
        for f in rows:
            d = f.detections[0]
            if change == "median":
                d.score = .4999
            if change == "offset":
                d.x += .26*d.w
        if change == "weak":
            rows[6].detections[0].score = .35
        if change == "label":
            rows[6].detections[0].label = "truck"
        assert not list(lab.fits(rows, run(rows)))
    rows = series(9)
    for f in rows:
        f.detections[0].score = .5
    assert run(rows)["readings"][8][0]["expansion_fit"]["high"]


@pytest.mark.parametrize("sensor,actuator,request_s,onset", [
    (0, 0, 1., 1.), (.1, 0, 1.1, 1.1), (0, .15, 1., 1.2),
    (.1, .15, 1.1, 1.3), (.12, .24, 1.2, 1.5)])
def test_exactly_one_sampled_delay_per_stage(sensor, actuator, request_s, onset):
    out = exp.replay(series(17), SEGMENTED, horizon_s=1.8, sensor_s=sensor, actuator_s=actuator)
    q, = out["requests"]
    assert [r["source_s"] for r in q["readings"]] == [.8, .9, 1.]
    assert q["request_s"] == request_s and out["onsets"] == [onset]
    assert out["simulation"] is None and out["intervention"] == "unsupported"


def test_sampled_duration_and_censored_release():
    rows = series()
    out = run(rows)
    assert lab.durations(rows, out, TIMING)[1.1]["duration_s"] is None
    rows.extend(VideoFrame(t=i/10, frame=i*3, detections=[]) for i in range(15, 30))
    out = run(rows)
    duration = lab.durations(rows, out, TIMING)[1.1]
    assert duration["release_s"] == 2.7  # First clear at 1.6, strictly more than 1 s.
    assert duration["duration_s"] == pytest.approx(1.4)


@pytest.mark.parametrize("arm", [PRIMARY, SEGMENTED])
def test_prefix_causality_metadata_and_isolation(arm):
    rows = series()
    original = deepcopy(rows)
    baseline = frozen.replay(rows, exp.COMBINED, **TIMING)
    out = run(rows, arm)
    assert rows == original
    assert exp._clock.__code__ is frozen.replay.__code__
    assert frozen.replay.__globals__["reading"] is frozen.reading
    assert frozen.replay(rows, exp.COMBINED, **TIMING) == baseline
    for i, row in enumerate(rows):
        row.state, row.distance_m, row.ttc_s, row.track_id = "braking", 1., 0., 12345
        prefix = run(rows[:i+1], arm)
        assert prefix["readings"] == out["readings"][:i+1]
        assert prefix["onsets"] == [t for t in out["onsets"] if t <= row.t]
    assert run(rows, arm) == out
    assert set(inspect.signature(exp.replay).parameters) == {
        "rows", "arm", "horizon_s", "sensor_s", "actuator_s"}
    for label, event in [(0, None), (1, 1.4), (1, 1.2)]:
        data = dict(clip_id="any", label=label, alert_s=event, event_s=event)
        scored = lab.score(data, "development", out)
        assert scored["anticipated"] == (event == 1.4)
        assert scored["onsets_s"] == [1.3]
    assert run(rows, arm) == out


def test_control_guard_and_output_isolation(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="Incomplete control"):
        lab.verify_control([], [])
    with pytest.raises(ValueError):
        lab.export(tmp_path / "unrelated", {})
    monkeypatch.setattr(lab, "LAB", tmp_path)
    out = tmp_path / "fresh"
    lab.export(out, {"clips": []})
    assert json.loads((out / "clips.json").read_bytes()) == []
    with pytest.raises(ValueError):
        lab.export(out, {"clips": [1]})
    assert json.loads((out / "clips.json").read_bytes()) == []


def test_timing_metrics_preserve_inclusive_boundary_and_separate_false_episodes():
    rows = []
    for i, (label, starts) in enumerate([(1, [.1, 3., 4.]), (1, [1.]), (0, [1., 2.])]):
        data = dict(clip_id=str(i), label=label, alert_s=3. if label else None,
                    event_s=3. if label else None)
        out = dict(onsets=starts, requests=[dict(onset_s=t, track=j) for j, t in enumerate(starts)])
        rows.append(lab.score(data, "development", out))
    summary = lab.summary(rows, {r["clip"]: r for r in rows})
    assert rows[0]["raw_lead_s"] == 0 and rows[0]["track"] == 1
    assert summary["tp"] == 2 and summary["strictly_before"] == 1
    assert summary["normal_episodes"] == 2 and summary["fp"] == 1
    assert summary["off_window_positive"] == 2
    assert summary["mean_raw_lead_s"] == summary["median_lead_s"] == 1.
    assert summary["verified_wrong_actor_count"] is None


def test_cached_invalid_projection_still_vetoed():
    cache = lab.history.CACHE / "00884.tiny"
    if not cache.exists():
        pytest.skip("Private detector cache absent")
    rows = [VideoFrame(**r) for r in json.loads(cache.read_bytes())["rows"][:200]]
    out = run(rows)
    r = next(r for r in out["readings"][199] if r["track"] == 151)
    assert r["trajectory"] == "invalid_absolute_projection" and not r["hot"]
    assert not r["persistence"] and not r["optical_eligible"]
