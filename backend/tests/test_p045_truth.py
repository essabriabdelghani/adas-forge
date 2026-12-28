"""Synthetic adjudication records only. Tiny integer clocks exercise boundaries, not requirements."""
import hashlib
import json
from copy import deepcopy
from itertools import permutations
from random import Random

import pytest
from pydantic import ValidationError

from app.vision.p045_truth import Plan, Predictions, Truth, assign, evaluate, score
from scripts.evaluate_p043 import pinned


def digest(data):
    return hashlib.sha256(data).hexdigest()


def seal(path, data):
    raw = json.dumps(data).encode()
    pin = digest(raw)
    (path / (pin + ".json")).write_bytes(raw)
    return pin


def fixture():
    key = dict(clip="clip", video_sha256="a"*64, clock="synthetic", endpoint="warning")
    model = dict(model_sha256="1"*64, pipeline_sha256="2"*64)
    box = dict(actor="actor", label="car", xywh=[.1, .2, .2, .4])
    event = dict(id="incident", actor="actor", kind="conflict", endpoint="warning",
                 start=[30, 31], end=[40, 41], reference=[49, 50], scenario_status="unsupported")
    episode = dict(id="first", track="T", kind="conflict", endpoint="warning",
                   decision=25, response=[32, 33], release=33)
    truth = dict(**key, start=0, end=100, domain="test", annotators=["ann", "bob"], adjudicator="cam",
                 adjudication_sha256="4"*64, exposure="events", events=[event],
                 frames=[dict(t=t, uncertainty=0, boxes=[deepcopy(box)]) for t in (10, 20)])
    pred = dict(**key, **model, episodes=[episode],
                frames=[dict(t=t, uncertainty=0, boxes=[dict(deepcopy(box), actor="T", confidence=.8)])
                        for t in (11, 21)])
    policy = dict(requirement_revision="fixture", domain="test", endpoint="warning", approval_record_sha256="e"*64,
                  min_iou=.5, skew_ns=1, min_samples=2, history_ns=40, reset_ns=0)
    entry = dict(clip="clip", drive="D", recording="R", incident_group="G", actors=["actor"],
                 video_sha256=key["video_sha256"], split="development", truth_sha256="b"*64, predictions_sha256="c"*64)
    plan = dict(**model, schema_id="p045/events-v1", source="fixture", release="v1", terms_sha256="5"*64,
                rights_record_sha256="6"*64, annotation_protocol_sha256="7"*64,
                clock="synthetic", policy=policy, entries=[entry])
    return truth, pred, plan


def run(t, p, m):
    plan = Plan.model_validate_json(json.dumps(m))
    return score(Truth.model_validate_json(json.dumps(t)), Predictions.model_validate_json(json.dumps(p)),
                 plan.entries[0], plan)


def test_alignment_and_exact_event_metrics():
    result = run(*fixture())
    assert result["confirmed_only"] == dict(tp=1, fp=0, fn=0, precision=1., recall=1., f1=1.)
    assert result["identities"] == {"first": "actor"}
    assert result["pairs"][0]["lead_ns"] == [16, 18]
    assert result["frames"][0]["aligned"] == 10
    assert result["physical_verdict"] is None


@pytest.mark.parametrize("times,reason", [([29, 29], "early"), ([30, 30], "uncertain_boundary"),
                                          ([31, 40], "definite"), ([40, 41], "uncertain_boundary"),
                                          ([42, 42], "late")])
def test_uncertainty_bounds(times, reason):
    t, p, m = fixture()
    p["episodes"][0].update(response=times, release=times[-1])
    r = run(t, p, m)
    assert r["pairs"][0]["reason"] == reason
    assert r["confirmed_only"]["tp"] == int(reason == "definite")
    assert r["optimistic_bound"]["tp"] == int(reason not in ("early", "late"))


def test_wrong_actor_costs_both_and_future_cannot_repair_identity():
    t, p, m = fixture()
    t["events"][0]["actor"] = "other"
    m["entries"][0]["actors"].append("other")
    r = run(t, p, m)
    assert r["pairs"][0]["reason"] == "wrong_actor"
    assert r["confirmed_only"]["fp"] == r["confirmed_only"]["fn"] == 1
    p["episodes"][0]["decision"] = 20
    assert run(t, p, m)["identities"]["first"] is None


@pytest.mark.parametrize("stream", ["truth", "prediction"])
@pytest.mark.parametrize("boundary", ["history", "decision"])
def test_actor_support_requires_both_clock_intervals_inside_history(stream, boundary):
    t, p, m = fixture()
    # The inclusive evidence window is [9, 22]. All joins remain unique and within skew.
    p["episodes"][0]["decision"] = 22
    m["policy"].update(history_ns=13, skew_ns=4)
    frames = (t if stream == "truth" else p)["frames"]
    frame = frames[0 if boundary == "history" else 1]
    frame["uncertainty"] = min(frame["t"] - 9, 22 - frame["t"])
    assert run(t, p, m)["confirmed_only"]["tp"] == 1

    frame["uncertainty"] += 1
    result = run(t, p, m)
    audit = result["frames"][0 if boundary == "history" else 1]
    key = "aligned_uncertainty" if stream == "truth" else "uncertainty"
    assert audit[key] == frame["uncertainty"]
    assert result["identities"]["first"] is None
    assert result["pairs"][0]["reason"] == "uncertain_actor"
    assert result["confirmed_only"]["fp"] == result["confirmed_only"]["fn"] == 1
    assert result["optimistic_bound"]["tp"] == 1


def test_reference_before_history_cannot_supply_an_extra_sample():
    t, p, m = fixture()
    m["policy"]["history_ns"] = 14  # First output at 11, reference at 10.
    assert run(t, p, m)["identities"]["first"] is None
    m["policy"]["min_samples"] = 1
    assert run(t, p, m)["identities"]["first"] == "actor"


def test_history_stops_at_start_of_reviewed_exposure():
    t, p, m = fixture()
    t["start"] = 10
    t["frames"][0]["uncertainty"] = 1
    m["policy"]["skew_ns"] = 2
    assert run(t, p, m)["identities"]["first"] is None


def test_boundary_uncertainty_cannot_hide_an_actor_change():
    t, p, m = fixture()
    t["frames"][1]["boxes"][0]["actor"] = "other"
    m["entries"][0]["actors"].append("other")
    m["policy"].update(min_samples=1, skew_ns=2)
    p["episodes"][0]["decision"] = 21
    p["frames"][1]["uncertainty"] = 1
    assert run(t, p, m)["identities"]["first"] is None


def test_later_reference_cannot_repair_an_unmatched_observation():
    t, p, m = fixture()
    m["policy"]["min_samples"] = 1
    p["episodes"][0]["decision"] = 21
    t["frames"].pop()
    assert run(t, p, m)["identities"]["first"] is None
    t["frames"].append(dict(t["frames"][0], t=22))
    assert run(t, p, m)["identities"]["first"] is None


@pytest.mark.parametrize("error", ["class", "extent", "clock", "missing", "switch"])
def test_no_credit_for_broken_actor_support(error):
    t, p, m = fixture()
    f = p["frames"][1]
    if error == "class":
        f["boxes"][0]["label"] = "person"
    if error == "extent":
        f["boxes"][0]["xywh"][0] = .7
    if error == "clock":
        f["uncertainty"] = 1
    if error == "missing":
        p.update(frames=[], episodes=[])
    if error == "switch":
        f["boxes"][0]["actor"] = "another"
    r = run(t, p, m)
    assert r["confirmed_only"]["fn"] == 1
    assert r["switches"] == int(error == "switch")
    if error == "missing":
        assert r["missing_prediction_stream"] and r["confirmed_only"]["precision"] is None


def test_duplicates_and_incomplete_exposure():
    t, p, m = fixture()
    p["episodes"].append(dict(p["episodes"][0], id="second", decision=35, response=[39, 39], release=40))
    r = run(t, p, m)
    assert r["confirmed_only"]["fp"] == 1 and r["uncredited"] == ["first"]
    t.update(exposure="incomplete")
    r = run(t, p, m)
    assert r["confirmed_only"] is None and r["unresolved_exposure_episodes"] == 2
    p["episodes"][1]["decision"] = 33
    with pytest.raises(ValueError):
        run(t, p, m)


def test_equal_overlap_is_not_a_confirmed_identity():
    t, p, m = fixture()
    for f in t["frames"]:
        f["boxes"].append(dict(f["boxes"][0], actor="other"))
    m["entries"][0]["actors"].append("other")
    r = run(t, p, m)
    assert r["confirmed_only"]["tp"] == 0 and r["frames"][0]["ambiguous"] == ["T"]
    assert r["pairs"][0]["reason"] == "uncertain_actor"


def test_assignment_maximum_then_cost_and_ties():
    assert assign({("a","x"): 0, ("a","y"): 2, ("b","x"): 3}) == {"a":"y", "b":"x"}
    rng = Random(45)
    for _ in range(50):
        costs = {(a, b): rng.randrange(10) for a in range(4) for b in range(4) if rng.random() > .3}
        chosen = assign(costs)
        assert chosen == assign(dict(reversed(list(costs.items()))))
        possibilities = [[costs[a, b] for a, b in enumerate(order) if (a, b) in costs]
                         for order in permutations(range(4))]
        assert (-len(chosen), sum(costs[i] for i in chosen.items())) == min(
            (-len(c), sum(c)) for c in possibilities)


def holdout(m):
    e = dict(m["entries"][0], clip="other", split="test", recording="B", drive="E", actors=["B"],
             incident_group="B", video_sha256="9"*64, truth_sha256="d"*64, predictions_sha256="f"*64)
    m["entries"].append(e)
    return e


@pytest.mark.parametrize("field", ["clip", "recording", "drive", "incident_group", "actors",
                                   "video_sha256", "truth_sha256", "predictions_sha256"])
def test_split_leaks_rejected(field):
    t, p, m = fixture()
    holdout(m)[field] = m["entries"][0][field]
    with pytest.raises(ValidationError):
        run(t, p, m)


@pytest.mark.parametrize("role,other", [
    ("truth_sha256", "predictions_sha256"),
    ("predictions_sha256", "truth_sha256"),
    ("truth_sha256", "video_sha256"),
    ("video_sha256", "predictions_sha256"),
])
def test_cross_role_reuse_rejected_before_opening_payloads(tmp_path, role, other):
    _, _, m = fixture()
    holdout(m)[role] = m["entries"][0][other]
    # No ledger files exist. Reject the plan before the first payload read.
    with pytest.raises(ValidationError, match="Duplicate payload"):
        evaluate(tmp_path, seal(tmp_path, m))


def test_same_entry_cannot_share_truth_and_predictions():
    t, p, m = fixture()
    entry = m["entries"][0]
    entry["truth_sha256"] = entry["predictions_sha256"]
    with pytest.raises(ValidationError, match="Duplicate payload"):
        run(t, p, m)


def test_sealed_inputs_split_isolation_and_reviewed_negative(tmp_path):
    t, p, m = fixture()
    t.update(exposure="negative", events=[])
    entry = m["entries"][0]
    entry.update(truth_sha256=seal(tmp_path, t), predictions_sha256=seal(tmp_path, p))
    holdout(m)  # no test payload present
    key = seal(tmp_path, m)
    report = evaluate(tmp_path, key)
    assert report["negative_episodes"] == report["negative_affected"] == 1
    assert report["per_negative_hour"] == pytest.approx(3.6e10)
    assert report["confirmed_only"]["recall"] is None
    with pytest.raises(ValueError, match="Sealed test"):
        evaluate(tmp_path, key, "test")
    (tmp_path / (entry["predictions_sha256"] + ".json")).write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed"):
        evaluate(tmp_path, key)
    entry["video_sha256"] = next(pinned("inputs"))["video_sha256"]
    with pytest.raises(ValueError, match="Historical"):
        evaluate(tmp_path, seal(tmp_path, m))


@pytest.mark.parametrize("error", ["window", "annotator", "epoch", "duplicate", "extent", "obligation",
                                  "endpoint", "ambiguous", "scenario", "confidence"])
def test_reject_bad_annotations_or_clocks(error):
    t, p, m = fixture()
    if error == "window":
        t["events"][0]["end"] = [30, 50]
    if error == "annotator":
        t["adjudicator"] = "ann"
    if error == "epoch":
        p["clock"] = "different"
    if error == "duplicate":
        t["frames"].append(t["frames"][-1])
    if error == "extent":
        t["frames"][0]["boxes"][0]["xywh"][2] = 0
    if error == "obligation":
        t["exposure"] = "negative"
    if error == "endpoint":
        p["episodes"][0]["endpoint"] = "measured_response"
    if error == "ambiguous":
        m["policy"]["skew_ns"] = 20
    if error == "scenario":
        t["events"][0]["scenario_status"] = "confirmed"
    if error == "confidence":
        p["frames"][0]["boxes"][0]["confidence"] = float("nan")
    with pytest.raises(ValueError):
        run(t, p, m)
