"""Check both historical controls and an independently decoded, double-rate clip."""
import json

import pytest

from app.vision.schemas import VideoResult
from scripts.remediate_road_video import frozen_input
from scripts.collect_p042 import BASELINE, CACHE, PAIRED, split
from scripts.evaluate_p042 import (ARMS, PRIMARY, paired_report, replay,
                                  trace_requests, validate_cache)


def test_historical_fingerprints_and_disjoint_development_split():
    base = json.loads(frozen_input(BASELINE, "report.json"))
    frozen_input(BASELINE, "events.csv")
    pair = paired_report()
    assert base["manifest"] == pair["manifest"]
    assert pair["approval"] is None and pair["review_status"] == "waiting_review"
    entries = {row["clip"]: row for row in base["clips"]}
    groups = split(entries)
    assert groups == split(dict(reversed(list(entries.items()))))
    for name in ("development", "validation"):
        assert sum(g == name for g in groups.values()) == 15
        assert sum(entries[k]["label"] for k, g in groups.items() if g == name) == 10


@pytest.mark.skipif(not (CACHE / "00205.tiny").exists(), reason="Private double-rate observations required")
def test_dense_video_cannot_supply_physics_or_reuse_a_scenario():
    original = VideoResult.model_validate_json((BASELINE / "00205.json").read_bytes())
    paired = VideoResult.model_validate_json((PAIRED / "00205.json").read_bytes())
    raw = (CACHE / "00205.tiny").read_bytes()
    rows = validate_cache(raw, original)
    out = replay(rows, ARMS[PRIMARY], horizon_s=1.8, sensor_s=.1, actuator_s=.15)
    traces = list(trace_requests(PRIMARY, paired.dataset, rows, out, paired))
    assert traces and out["intervention"] == "unsupported" and out["simulation"] is None
    for trace in traces:
        assert trace["simulation"] == "withheld" and trace["scenario"] == "unmatched"
        assert "REQ-004 v2" in trace["parameter_sources"]
        assert trace["revision"] == 2 and trace["video_sha256"] == original.video_sha256
        assert all(t <= trace["request_s"] for _, _, t, *_ in json.loads(trace["boxes"]))
    data = json.loads(raw)
    data["rows"][0]["t"] += .001
    with pytest.raises(ValueError, match="divergence"):
        validate_cache(json.dumps(data), original)
    data["rows"].pop(1)
    with pytest.raises(ValueError, match="Incomplete"):
        validate_cache(json.dumps(data), original)
