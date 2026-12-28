"""Verify optical isolation, private trace reproducibility and US DOT source checks."""
import csv
import json

import pytest

from app.vision.p045_motion import Motion, TEMPORAL, replay, trend
from app.vision.schemas import Detection, VideoFrame
from app.vision.validation import score_clip
from scripts import evaluate_p043 as old
from scripts import evaluate_p045 as lab
from scripts import ngsim_p045 as ng

TIMING = dict(horizon_s=1.8, sensor_s=.1, actuator_s=.15)


def frames():
    return [VideoFrame(frame=3*i, t=i/10, detections=[Detection(
        label="car", x=.5-w/2, y=.3, w=w, h=w, score=.9)]) for i, w in enumerate(
        (.14, .15, .16, .17, .19, .22, .26, .31, .36, .41, .45, .5, .55))]


def test_control_and_causal_replay():
    rows = frames()
    control = old.replay(rows, TEMPORAL, **TIMING)
    assert replay(rows, Motion(), **TIMING)["onsets"] == control["onsets"]
    assert control["onsets"]
    out = replay(rows, lab.ARMS["combined"], **TIMING)
    for i, row in enumerate(rows):
        row.ttc_s, row.distance_m, row.closing_mps, row.state = .1, .1, 80., "braking"
        prefix = replay(rows[:i+1], lab.ARMS["combined"], **TIMING)
        assert prefix["readings"] == out["readings"][:i+1]
        assert prefix["onsets"] == [t for t in out["onsets"] if t <= row.t]
    assert out["simulation"] is None and out["intervention"] == "unsupported"
    assert all(not r["supported_collision"] and not r["intervention_eligible"]
               and r["ego_compensation"] == "unavailable" for group in out["readings"] for r in group)


@pytest.mark.parametrize("issue", ["reverse", "gap", "nonfinite", "delay"])
def test_bad_clock(issue):
    rows, timing = frames(), dict(TIMING)
    if issue == "reverse":
        rows[1].t = 0
    if issue == "gap":
        rows.pop(2)
    if issue == "nonfinite":
        rows[-1].t = float("inf")
    if issue == "delay":
        timing["sensor_s"] = -.1
    with pytest.raises(ValueError):
        replay(rows, Motion(), **timing)


def test_gaps_and_weak_boxes_break_confirmation():
    rows = frames()
    rows[5].detections.clear()
    rows[7].detections[0].score = .3
    out = replay(rows, lab.ARMS["combined"], **TIMING)
    assert out["requests"]
    for q in out["requests"]:
        chain = q["readings"]
        assert len(chain) == 3 and all(r["score"] > .35 for r in chain)
        assert all(b["source_s"] - a["source_s"] == pytest.approx(.1) for a, b in zip(chain, chain[1:]))
        assert all(r["source_s"] not in (.5, .7) for r in chain)


def test_isolated_export(tmp_path):
    with pytest.raises(ValueError):
        lab.export(tmp_path / "elsewhere", {})
    with pytest.raises(ValueError):
        lab.export(old.LAB / "invalid", {})


def table(name):
    with (old.DOCS / f"p04_5-{name}.csv").open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_all_published_scores_recomputed_on_unchanged_labels():
    results = table("per-video-results")
    controls = {r["clip"]: r for r in csv.DictReader(
        (old.DOCS / "p04_3-experimental-results.csv").read_text(encoding="utf8").splitlines())
        if r["arm"] == old.PRIMARY}
    assert len(results) == len({(r["arm"], r["clip"]) for r in results}) == len(lab.ARMS)*len(controls)
    for r in results:
        old_row = controls[r["clip"]]
        assert all(r[k] == old_row[k] for k in ("split", "label", "alert_s", "event_s"))
        if r["arm"] == "temporal":
            assert r["onsets_s"] == old_row["onsets_s"]
        times = list(map(float, r["onsets_s"].split()))
        scored = score_clip(times, int(r["label"]), float(r["alert_s"]) if r["alert_s"] else None,
                            float(r["event_s"]) if r["event_s"] else None)
        assert all(r[k] == ("" if v is None else str(v)) for k, v in scored.items())
        assert r["confirmed"] == r["supported_collision"] == "0" and r["intervention_eligible"] == "False"
    summaries = table("ablation-study")
    assert len(summaries) == 3 * len(lab.ARMS)
    for s in summaries:
        group = [r for r in results if r["arm"] == s["arm"] and s["split"] in ("all", r["split"])]
        assert len(group) == int(s["clips"])
        assert int(s["timely"]) == sum(r["anticipated"] == "True" for r in group)
        positives = [r for r in group if r["label"] == "1"]
        any_tp = sum(bool(r["onsets_s"]) for r in positives)
        fp = sum(bool(r["onsets_s"]) for r in group if r["label"] == "0")
        assert fp == int(s["normal_alarm_clips"])
        assert int(s["normal_onsets"]) == sum(len(r["onsets_s"].split()) for r in group if r["label"] == "0")
        assert int(s["off_window_positive"]) == sum(int(r["false_alarms"]) for r in positives)
        assert float(s["f1"]) == 2 * any_tp / (len(positives)+any_tp+fp)


@pytest.mark.parametrize("key", ["00822", "00245", "01486", "00208", "01904"])
def test_private_replay_against_published(key):
    path = old.CACHE / (key + ".tiny")
    if not path.exists():
        pytest.skip("Private detector cache absent")
    rows = [VideoFrame(**row) for row in json.loads(path.read_bytes())["rows"]]
    expected = next(r for r in table("per-video-results") if r["clip"] == key and r["arm"] == "combined")
    actual = replay(rows, lab.ARMS["combined"], **TIMING)
    assert actual["onsets"] == list(map(float, expected["onsets_s"].split()))
    if key == "01486":
        assert not actual["onsets"]
        assert any(r["trajectory"] == "invalid_absolute_projection" and r["approaching"] and not r["hot"]
                   for group in actual["readings"] for r in group)
    if key == "00245":
        assert all(r["trajectory"] == "edge_arrival" and r["projected_margin"] <= 0
                   for r in actual["requests"][0]["readings"])
    if key == "00822":
        assert actual["requests"][0]["readings"][0]["trajectory"] == "two_axis_acceleration"


def test_signed_rate_and_causal_relative_motion():
    assert trend([(1, 5), (2, 4), (3, 3)]) == -1
    with pytest.raises(ValueError):
        trend([(1, 5), (1, 4)])
    actors = {k: {i: (i+1, i*2+k) for i in range(9)} for k in (1, 3)}
    batch = list(ng.predictions(actors, 8))
    assert ("relative", 3, 1, (0, 2), (0, 2)) in batch
    actors[3][10] = (200, 600)
    assert batch == list(ng.predictions(actors, 8))


def test_ngsim_integrity_checks(tmp_path, monkeypatch):
    rows = [dict(location="i-80", frame_id=f, global_time=100*f, vehicle_id=1, local_x=1, local_y=2)
            for f in range(1000, 1050)]
    assert len(ng.normalize(rows, "i-80", 51)) == 1
    for bad in [rows[:-1], rows + [rows[0]], rows + [dict(rows[0], local_x="nan", vehicle_id=2)]]:
        with pytest.raises(ValueError):
            ng.normalize(bad, "i-80", 100)
    with pytest.raises(ValueError):
        ng.normalize(rows, "i-80", 50)
    monkeypatch.setattr(ng, "STORE", tmp_path)
    (tmp_path / "i80.json").write_bytes(b"[]")
    with pytest.raises(ValueError):
        ng.load("development")


@pytest.mark.parametrize("split,n", [("development", 17181), ("validation", 20489)])
def test_external_diagnostic_is_separate_and_repeatable(split, n):
    if not (ng.STORE / ng.SLICES[split][1]).exists():
        pytest.skip("Optional private NGSIM slice absent")
    report = ng.diagnostic(split)
    assert report == ng.diagnostic(split)
    assert report["observations"] == n and report["blocks"] == 3
    assert report["collision_labels"] is None and report["intervention"] is None
    assert len(report["scores"]) == 4
    assert all(s["count"] > 0 for s in report["scores"])
