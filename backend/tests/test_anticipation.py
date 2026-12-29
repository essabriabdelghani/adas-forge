"""Synthetic optical invariants, including refusal to manufacture evidence in gaps."""
import json
from collections import Counter
from dataclasses import replace

import pytest
from pydantic import ValidationError

from app.vision.anticipation import Config, associate, replay
from app.vision.schemas import Detection, VideoFrame, VideoResult
from app.vision.validation import score_clip
from scripts.evaluate_p042 import ARMS, DENSE, EDGE, PRIMARY, SUPPORTED, diagnosis, export


def vehicle(w, cx=.5, h=None, label="car", score=.8, clipped=False):
    return Detection(label=label, score=score, x=cx - w / 2, y=.4, w=w, h=h or w,
                     clipped=clipped)


def series(n=12, **options):
    return [VideoFrame(t=i / 10, frame=3*i, detections=[vehicle(.04 * 1.14**i, **options)])
            for i in range(n)]


def run(rows, config=SUPPORTED):
    return replay(rows, config, horizon_s=1.8, sensor_s=.1, actuator_s=.15)


def test_approach_warning_and_optical_decision_have_distinct_evidence():
    side = run(series(cx=.8))
    assert side["counts"]["approaching"] and not side["counts"]["potential_risk"]
    assert not side["requests"]
    mild = series()
    for i, row in enumerate(mild):
        row.detections = [vehicle(.1 + i*.001)]
    warning = run(mild)
    assert warning["counts"]["potential_risk"] and not warning["requests"]
    risk = run(series())
    assert risk["onsets"] == [.8]
    assert risk["intervention"] == "unsupported" and risk["simulation"] is None
    assert risk["requests"][0]["request_s"] == .6
    assert [r["source_s"] for r in risk["requests"][0]["readings"]] == [.3, .4, .5]


@pytest.mark.parametrize("settings", [{"clipped": True}, {"score": .3}, {"h": .08},
                                      {"label": "person"}, {"label": "bicycle"}])
def test_inadequate_boxes_never_issue_optical_request(settings):
    assert not run(series(**settings), replace(DENSE, recover=True))["requests"]


def test_gap_restarts_confirmation_and_never_creates_a_detection():
    rows = series()
    rows[5].detections = []
    out = run(rows)
    assert out["counts"]["reacquired"] == 1
    assert out["readings"][5] == []
    assert out["onsets"] == [1.1]
    evidence = out["requests"][0]["readings"]
    assert [r["source_s"] for r in evidence] == [.6, .7, .8]
    assert all(15 not in [i for i, _ in r["refs"]] for r in evidence)


def test_weak_recovery_cannot_seed_chain_or_confirm():
    rows = series()
    for i in (0, 5, 6):
        rows[i].detections[0].score = .25
    out = run(rows, replace(DENSE, recover=True))
    assert out["counts"]["weak_extensions"] == 1
    assert out["readings"][5] and not out["readings"][5][0]["hot"]
    assert not out["readings"][6]
    assert out["requests"][0]["readings"][0]["source_s"] == .7


def test_track_expiry_and_one_to_one_observations():
    rows = series(6)
    rows[1].detections.append(vehicle(.05, cx=.51))
    for row in rows[2:5]:
        row.detections = []
    ids = [[t.id for t in group] for group in associate(rows, Config(stride=3), Counter())]
    assert ids == [[1], [1, 2], [], [], [], [3]]


def test_family_continuity_suppression_and_class_boundaries():
    rows = series()
    for i, row in enumerate(rows):
        d = row.detections[0]
        if i % 2:
            d.label = "truck"
        row.detections.append(vehicle(d.w, label="bus", score=.4))
    counts = Counter()
    ids = [[t.id for t in g] for g in associate(rows, DENSE, counts)]
    assert ids == [[1]] * 12 and counts["duplicates"] == 12 and counts["class_changes"] == 11
    rows[-1].detections = [vehicle(rows[-1].detections[0].w, label="motorcycle")]
    assert [[t.id for t in g] for g in associate(rows, DENSE, Counter())][-1] == [2]


def test_no_priorities_from_secondary_track_or_borrowed_streak():
    rows = series(8)
    for i, row in enumerate(rows):
        row.detections.append(vehicle(.21, cx=.72))
        if i == 5:
            row.detections[0].label = "motorcycle"
    assert not run(rows)["requests"]
    rows[5].detections[0].label = "car"
    assert run(rows)["requests"][0]["track"] == 1


@pytest.mark.parametrize("setting", [DENSE, SUPPORTED, replace(SUPPORTED, adaptive=True)])
def test_prefix_causality_and_no_mutation(setting):
    rows = series()
    original = [r.model_dump() for r in rows]
    out = run(rows, setting)
    for n in range(1, len(rows)):
        prefix = run(rows[:n], setting)
        assert out["readings"][:n] == prefix["readings"]
        assert prefix["onsets"] == [t for t in out["onsets"] if t <= rows[n-1].t]
    assert [r.model_dump() for r in rows] == original


def test_persistence_hysteresis_and_rearm_are_separate():
    assert run(series(), replace(DENSE, confirmation=5))["onsets"] == [1.]
    rows = series(10)
    rows.extend(VideoFrame(frame=3*i, t=i/10) for i in range(10, 24))
    rows.extend(f.model_copy(update=dict(frame=72+3*i, t=(24+i)/10)) for i, f in enumerate(series()))
    assert run(rows)["onsets"] == [.8, 3.2]


def test_shifted_boxes_and_mirrors_have_same_path_rule():
    for sign in (1, -1):
        away = series()
        for row in away:
            w = row.detections[0].w
            row.detections = [vehicle(w, cx=.5 + sign * w)]
        assert not run(away)["requests"]
        assert run(away, replace(DENSE, path="corridor"))["requests"]


def test_delayed_source_cannot_replace_real_onset_in_score():
    rows = series()
    out = run(rows)
    data = dict(label=1, alert_s=.3, event_s=.7)
    assert diagnosis(out, rows, data) == "late_after_confirmation"
    assert not score_clip(out["onsets"], 1, .3, .7)["anticipated"]
    assert score_clip(out["onsets"], 1, .3, .8)["anticipated"]


def test_missing_sample_and_invalid_clock_rejected():
    rows = series()
    with pytest.raises(ValueError):
        run(rows[:3]+rows[4:])
    rows[2].t = rows[1].t
    with pytest.raises(ValueError):
        run(rows)
    with pytest.raises(ValueError):
        replay(series(), DENSE, horizon_s=float("nan"), sensor_s=.1, actuator_s=.15)


def test_no_physical_values_or_archived_fields_enter_decision():
    rows = series()
    expected = run(rows)
    for f in rows:
        f.distance_m, f.ttc_s, f.closing_mps, f.state = 1., .05, 15., "braking"
    assert run(rows) == expected
    encoded = json.dumps(expected)
    assert not any(k in encoded for k in ("ttc_s", "closing_mps", "distance_m", "speed_kph", "braking"))
    with pytest.raises(ValidationError):
        VideoResult.model_validate(expected)


def test_isolated_export_refuses_arbitrary_output_and_overwrite(tmp_path):
    for folder in (tmp_path, tmp_path / "fresh"):
        with pytest.raises(ValueError, match="new child"):
            export(folder, {})
    assert not (tmp_path / "fresh").exists()


def test_primary_resolution_and_path_checks_preserve_warning():
    rows = series()
    for i, f in enumerate(rows):
        f.detections = [vehicle(.009 * 1.14**i)]
    out = run(rows, ARMS[PRIMARY])
    assert out["counts"]["hot"] and not out["requests"]
    rows = series()
    for f in rows:
        w = f.detections[0].w
        f.detections = [vehicle(w, cx=.5 + w / 2 - .01 + .005 * f.t)]
    assert run(rows, DENSE)["onsets"]
    assert not run(rows, EDGE)["requests"]


def test_primary_rejects_weak_confirmations_and_records_only_past_sources():
    rows = series()
    rows[5].detections[0].score = .30
    outcome = run(rows, ARMS[PRIMARY])
    q, = outcome["requests"]
    for reading in q["readings"]:
        assert reading["source_s"] <= q["request_s"] - .1 + 1e-9
        assert rows[reading["refs"][-1][0]//3].detections[0].score > .35
        assert all(rows[i//3].t <= reading["source_s"] for i, _ in reading["refs"])
    assert q["onset_s"] >= q["request_s"] + .15
