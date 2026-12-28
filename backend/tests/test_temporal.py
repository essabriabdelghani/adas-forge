"""P0.4.3 only. Synthetic data exercises optical invariants, never measured braking."""
import json
from collections import Counter
from math import exp

import pytest
from pydantic import ValidationError

from app.vision.events import CASES
from app.vision.schemas import Detection, VideoFrame, VideoResult
from app.vision.temporal import Experiment, associations, replay
from app.vision.validation import score_clip
from scripts.evaluate_p043 import ARMS, COMBINED, LAB, TEMPORAL, export, scenario_evidence


def car(w, cx=.5, h=None, **kwargs):
    return Detection(label="car", x=cx-w/2, y=.3, w=w, h=h or w, score=.8, **kwargs)


def series(n=12):
    return [VideoFrame(frame=3*i, t=i/10, detections=[car(.17 * exp(.0045 * i**2))]) for i in range(n)]


def run(rows, arm=TEMPORAL):
    return replay(rows, arm, horizon_s=1.8, sensor_s=.1, actuator_s=.15)


def test_acceleration_keeps_observed_refs_and_delays():
    rows = series()
    out = run(rows)
    q, = out["requests"]
    assert out["onsets"] == [1.1] and q["request_s"] == .9
    assert not run(rows, ARMS["without_forecast"])["onsets"]
    assert not score_clip(out["onsets"], 1, .75, 1.)["anticipated"]
    for index, r in enumerate(q["readings"], 1):
        assert r["persistence"] == index
        assert r["forecast_log_width_rate"] > 1 / 1.8 > r["width_rate"]
        assert r["trajectory"] == "accelerating_axis"
        assert r["refs"][-1] == ((index + 5) * 3, 0)
        assert r["optical_eligible"] == (index == 3)
        assert not r["intervention_eligible"]


@pytest.mark.parametrize("mode", ["weak", "gap", "clipped", "flat_height", "off_axis", "low_median"])
def test_forecast_never_replaces_missing_support(mode):
    rows = series()
    if mode == "weak":
        rows[6].detections[0].score = .3
    if mode == "gap":
        rows[6].detections.clear()
    if mode == "clipped":
        rows[6].detections[0].clipped = True
    for f in rows:
        if mode == "flat_height":
            f.detections[0].h = .12
        if mode == "off_axis":
            f.detections = [car(f.detections[0].w, .8)]
        if mode == "low_median":
            f.detections[0].score = .45
    assert not run(rows)["onsets"]


@pytest.mark.parametrize("arm", [TEMPORAL, COMBINED, ARMS["responsive"]])
def test_causal_replay_isolated_from_legacy_estimates(arm):
    rows = series()
    out = run(rows, arm)
    for f in rows:
        f.ttc_s, f.distance_m, f.closing_mps, f.state, f.lead = .1, 1., 5., "braking", 0
    before = [f.model_dump() for f in rows]
    assert out == run(rows, arm)
    for i in range(1, len(rows)):
        part = run(rows[:i], arm)
        assert part["readings"] == out["readings"][:i]
        assert part["onsets"] == [t for t in out["onsets"] if t <= rows[i-1].t]
    assert before == [f.model_dump() for f in rows]
    assert out["simulation"] is None and out["intervention"] == "unsupported"
    assert not any(key in json.dumps(out) for key in ("distance_m", "ttc_s", "speed_kph", "closing_mps"))
    with pytest.raises(ValidationError):
        VideoResult.model_validate(out)


def test_gap_recovery_by_motion_never_synthesizes_a_box_or_a_streak():
    rows = [VideoFrame(frame=3*i, t=i/10, detections=[car(.10, .30 + .035*i)]) for i in range(7)]
    rows[4].detections = []
    counts = Counter()
    track_ids = [[tr.id for tr in ts] for ts in associations(rows, COMBINED, counts)]
    assert track_ids == [[1], [1], [1], [1], [], [1], [1]]
    assert counts["prediction_only_matches"] == counts["reacquired"] == 1
    assert [[tr.id for tr in ts] for ts in associations(rows, Experiment(), Counter())][-1] == [2]
    out = run(rows, COMBINED)
    assert not out["readings"][4] and not out["requests"]
    assert (12, 0) not in out["readings"][5][0]["refs"]


def test_cross_class_and_unobserved_motion_cannot_extend_a_stale_track():
    with pytest.raises(ValueError):
        Experiment(predictive=True, weak=True)
    rows = series(8)
    rows[2].detections.append(car(.1, .2))
    rows[3].detections[0].label = "motorcycle"
    for f in rows[4:7]:
        f.detections.clear()
    ids = [[tr.id for tr in ts] for ts in associations(rows, COMBINED, Counter())]
    assert ids[2] == [1, 2] and ids[3] == [3] and ids[-1] == [4]


@pytest.mark.parametrize("bad", ["sample", "clock", "latency"])
def test_incomplete_input_fails_closed(bad):
    rows = series()
    if bad == "sample":
        rows.pop(2)
    if bad == "clock":
        rows[3].t = rows[2].t
    with pytest.raises(ValueError):
        replay(rows, TEMPORAL, horizon_s=1.8, sensor_s=-.1 if bad == "latency" else .1, actuator_s=.15)


def test_pattern_does_not_grant_a_case_or_a_simulation():
    q, = run(series())["requests"]
    record = scenario_evidence(q["readings"])
    assert record["pattern_analogy"] and record["scenario_id"] is None
    assert record["simulation"] == "withheld" and record["requirement_verdict"] == "not_verifiable"
    assert json.loads(record["missing_by_case"]).keys() == CASES.keys()


def test_exclusive_export_under_new_root(tmp_path, monkeypatch):
    import scripts.evaluate_p043 as runner
    assert LAB.name == "p04_3"
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "LAB", tmp_path / "evaluations/p04_3")
    tables = {"experimental-results": [{"clip": "test"}]}
    for root in ("p04", "p04_1", "p04_2"):
        with pytest.raises(ValueError):
            export(tmp_path / "evaluations" / root / "test", tables)
    out = runner.LAB / "test"
    export(out, tables)
    assert [f.name for f in out.iterdir()] == ["p04_3-experimental-results.csv"]
    with pytest.raises(ValueError):
        export(out, tables)
