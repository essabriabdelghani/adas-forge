"""Independent checks of the published ledger, scorer, split and private P0.4.3 replay."""
import csv
import json
from collections import defaultdict
from statistics import median

import pytest

from app.vision.events import CASES
from app.vision.schemas import VideoFrame
from app.vision.temporal import replay
from scripts.collect_p042 import CACHE, split
from scripts.evaluate_p043 import ARMS, DOCS, PRIMARY, pinned


def table(name):
    with (DOCS / f"p04_3-{name}.csv").open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_recompute_all_splits_and_scores():
    rows = table("experimental-results")
    old = {r["clip"]: r for r in pinned("experimental-results") if r["arm"] == "edge_recovery"}
    groups = split({key: {"label": int(r["label"])} for key, r in old.items()})
    assert len(rows) == len(ARMS) * len(old) == len({(r["arm"], r["clip"]) for r in rows})
    summaries = table("ablation-study")
    assert len(summaries) == 3 * len(ARMS)
    for s in summaries:
        assert (s["primary"] == "True") == (s["arm"] == PRIMARY)
        subset = [r for r in rows if r["arm"] == s["arm"] and s["split"] in ("all", r["split"])]
        pos = neg = hit = any_tp = fp = alarms = other = 0
        leads = []
        for r in subset:
            source = old[r["clip"]]
            assert r["split"] == groups[r["clip"]]
            assert all(r[k] == source[k] for k in ("label", "alert_s", "event_s"))
            if r["arm"] == "locked":
                assert r["onsets_s"] == source["onsets_s"]
            onsets = list(map(float, r["onsets_s"].split()))
            valid = []
            if r["label"] == "1":
                pos += 1
                any_tp += bool(onsets)
                end = float(r["event_s"])
                valid = [t for t in onsets if float(r["alert_s"]) - 2 <= t <= end]
                hit += bool(valid)
                other += len(onsets) - len(valid)
                if valid:
                    leads.append(round(end - valid[0], 2))
                    assert float(r["lead_time_s"]) == leads[-1]
            else:
                neg += 1
                fp += bool(onsets)
                alarms += len(onsets)
            assert (r["anticipated"] == "True") == bool(valid)
            assert int(r["false_alarms"]) == len(onsets) - len(valid)
        assert [int(s[k]) for k in ("positive", "normal", "timely", "missed", "normal_alarm_clips",
                                    "normal_onsets", "off_window_positive", "any_tp", "any_fn", "any_tn")] == [
            pos, neg, hit, pos-hit, fp, alarms, other, any_tp, pos-any_tp, neg-fp]
        assert float(s["f1"]) == 2 * any_tp / (pos + any_tp + fp)
        assert float(s["median_lead_s"]) == median(leads)


def test_every_request_has_a_causal_detection_chain_and_no_case_assignment():
    videos = {r["clip"]: r["video_sha256"] for r in pinned("inputs")}
    ledger = defaultdict(list)
    for e in table("requests"):
        assert e["schema"] == "p043/optical-replay-v1"
        assert e["video_sha256"] == videos[e["clip"]]
        assert e["physical_intervention"] == "unsupported" and e["simulation"] == "withheld"
        assert e["scenario"] == "unsupported" and not e["scenario_id"]
        assert json.loads(e["missing_by_case"]).keys() == CASES.keys()
        assert e["revision"] == "2" and "REQ-004 v2" in e["parameter_sources"]
        assert e["requirement_verdict"] == "not_verifiable"
        readings = json.loads(e["readings"])
        boxes = {(frame, index): (t, score) for frame, index, t, _, score, *_ in json.loads(e["boxes"])}
        # Persistence saturates at three. The spatial gate can become
        # satisfied later in an uninterrupted run of qualifying readings.
        assert len(readings) == 3 and all(r["hot"] and r["score"] > .35 for r in readings)
        assert 1 <= readings[0]["persistence"] <= 3
        for a, b in zip(readings, readings[1:]):
            assert b["refs"][-1][0] == a["refs"][-1][0] + 3
            assert b["persistence"] == min(3, a["persistence"] + 1)
        assert readings[-1]["persistence"] == 3 and readings[-1]["optical_eligible"]
        for r in readings:
            assert r["track"] == int(e["track"]) and not r["intervention_eligible"]
            assert boxes[tuple(r["refs"][-1])] == (r["source_s"], r["score"])
            assert all(boxes[tuple(ref)][0] <= r["source_s"] for ref in r["refs"])
        assert readings[-1]["source_s"] + .1 <= float(e["request_s"]) + 1e-9
        if e["onset_s"]:
            assert float(e["onset_s"]) >= float(e["request_s"]) + .15
            ledger[e["arm"], e["clip"]].append(e["onset_s"])
    for r in table("experimental-results"):
        assert ledger[r["arm"], r["clip"]] == r["onsets_s"].split()


def test_systematic_misses_and_all_locked_failure_frames():
    rows = [r for r in pinned("experimental-results") if r["label"] == "1" and r["arm"] not in ("p04", "p041")]
    never = {r["clip"] for r in rows} - {r["clip"] for r in rows if r["anticipated"] == "True"}
    assert never == {"00072", "00938", "00457", "00564", "00841", "00641", "00245"}
    expected = {r["clip"] for r in rows if r["arm"] == "edge_recovery" and r["anticipated"] == "False"}
    frames = table("window-evidence")
    assert len(expected) == 12 and {r["clip"] for r in frames} == expected
    assert len({(r["clip"], r["frame"]) for r in frames}) == 443


@pytest.mark.parametrize("key", ["00208", "00564", "00795", "00822", "01486", "00938"])
def test_replay_timing_and_repeatability(key):
    path = CACHE / f"{key}.tiny"
    if not path.exists():
        pytest.skip("Requires private pinned observations")
    frames = [VideoFrame(**f) for f in json.loads(path.read_bytes())["rows"]]
    params = dict(horizon_s=1.8, sensor_s=.1, actuator_s=.15)
    expected = next(r for r in table("experimental-results") if r["clip"] == key and r["arm"] == PRIMARY)
    out = replay(frames, ARMS[PRIMARY], **params)
    assert out["onsets"] == list(map(float, expected["onsets_s"].split()))
    assert out == replay(frames, ARMS[PRIMARY], **params)
