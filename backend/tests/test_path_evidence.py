"""Image-path invariants and replay isolation, without the private video archive."""
import json
from pathlib import Path

import pytest

from app.vision.analyzer import derive_events
from app.vision.evaluation import replay_standard, verify_summary
from app.vision.events import events_for
from app.vision.geometry import passing_evidence
from app.vision.schemas import VideoParams, VideoResult
from scripts.remediate_road_video import frozen_input, replay
from tests.test_road_video import track_frame

EVALUATIONS = Path(__file__).resolve().parents[1] / "evaluations"


def outward(side=1):
    rows = []
    for i, (offset, width) in enumerate([(.08, .06), (.11, .08), (.16, .10)]):
        f = track_frame(i, gap=10-i, speed=6)
        d = f.detections[0]
        d.x, d.w = .5 + side * offset - width / 2, width
        f.ttc_s = 1.1
        rows.append(f)
    return rows


@pytest.mark.parametrize("side", [-1, 1])
def test_image_path_needs_history_and_is_symmetric(side):
    rows = outward(side)
    assert passing_evidence(rows, 6)["frames"] == [0, 6, 12]
    assert passing_evidence(rows[-1:], 6) is None
    assert passing_evidence([rows[0], rows[2]], 6) is None


@pytest.mark.parametrize("case", ["overlap", "switch", "class", "shrink", "clip", "opposite", "cut-in", "jitter"])
def test_contradiction_cannot_defer(case):
    rows = outward()
    last = rows[-1].detections[0]
    if case == "overlap":
        last.x = .48
    elif case == "switch":
        rows[1].track_id = 2
    elif case == "class":
        last.label = "person"
    elif case == "shrink":
        last.w = .04
    elif case == "clip":
        last.clipped = True
    elif case == "opposite":
        last.x = .2
    elif case == "cut-in":
        last.w = .16
    elif case == "jitter":
        rows[1].detections[0].x = .63
    assert passing_evidence(rows, 6) is None


def test_standard_replay_keeps_request_and_experiment_rechecks_next_observation():
    rows = outward() + [track_frame(i, gap=6, speed=5) for i in range(3, 7)]
    for f in rows[3:]:
        f.ttc_s = 1.1
    r = VideoResult(id="fixture", frames=rows, params=VideoParams(sample_fps=5), processing={"stride": 6})
    derive_events(r)
    assert r.validation["requests"][0]["source_frame"] == 12
    assert not r.validation["deferred_requests"]
    derive_events(r, experimental_path_check=True)
    assert r.processing["experimental_path_check"] is True
    assert r.validation["deferred_requests"][0]["at_s"] == rows[3].t
    assert r.frames[3].state == "warning"
    assert r.validation["requests"][0]["source_frame"] == 18
    assert r.frames[5].state == "braking"
    assert all(f.ttc_s == 1.1 for f in r.frames)


@pytest.mark.parametrize("missing", ["flag", "deferrals"])
def test_standard_replay_rejects_partial_experimental_evidence(missing):
    r = VideoResult(id="fixture", frames=outward() + [track_frame(3)], processing={"stride": 6})
    derive_events(r, experimental_path_check=True)
    assert r.validation["deferred_requests"]
    if missing == "flag":
        del r.processing["experimental_path_check"]
    else:
        del r.validation["deferred_requests"]
    with pytest.raises(ValueError, match="Experimental evidence"):
        replay_standard(r)


def test_standard_replay_refuses_legacy_paired_clip_without_deferrals():
    r = VideoResult(id="legacy", frames=outward())
    derive_events(r)
    assert not r.validation["deferred_requests"]
    r.processing["baseline_commit"] = "archived-pair"
    with pytest.raises(ValueError, match="Experimental evidence"):
        replay_standard(r)


def test_standard_replay_checks_requests_even_when_onsets_are_unchanged():
    r = VideoResult(id="fixture", frames=outward() + [track_frame(3)])
    derive_events(r)
    assert not r.validation["braking_onsets_s"]
    r.validation["requests"][0]["source_frame"] = 0
    with pytest.raises(ValueError, match="diverged"):
        replay_standard(r)


@pytest.mark.parametrize("name", ["report.json", "events.csv"])
def test_frozen_baseline_allows_git_line_endings_only(tmp_path, name):
    raw = (EVALUATIONS / "p04" / name).read_bytes().replace(b"\r\n", b"\n")
    for data in (raw, raw.replace(b"\n", b"\r\n")):
        (tmp_path / name).write_bytes(data)
        assert frozen_input(tmp_path, name) == data
    (tmp_path / name).write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="frozen P0.4 baseline"):
        frozen_input(tmp_path, name)


def test_paired_report_is_inspectable_but_cannot_be_used_as_baseline(tmp_path):
    source = EVALUATIONS / "p04_1"
    report = json.loads((source / "report.json").read_bytes())
    params = VideoParams(**report["params"])
    entries = {row["clip"]: {} for row in report["clips"]}
    args = source, entries, report["model"], params, report["manifest"]
    assert len(verify_summary(*args)) == 30
    with pytest.raises(ValueError, match="paired experiment"):
        verify_summary(*args, standard_resume=True)
    with pytest.raises(ValueError, match="frozen P0.4 baseline"):
        replay(tmp_path / "data", source, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_nominal_speed_without_alignment_is_uncertain():
    rows = [track_frame(i, 25-1.6*i, 8, x=.65) for i in range(9)]
    e, = events_for(rows, VideoParams(sample_fps=5))
    assert e.proposed_id == "ccrm-50-20" and e.match_state == "uncertain"
    assert e.scenario_id is e.simulation is None
    assert e.assessments["crossing"].status == "no_match"
    assert e.assessments["wet"].status == "uncertain"
    for f in rows:
        f.detections[0].x = .46
    e, = events_for(rows, VideoParams(sample_fps=5))
    assert e.scenario_id == "ccrm-50-20" and e.match_state == "candidate"
    assert e.simulation and all(a.status != "confirmed" for a in e.assessments.values())


def test_sidewalk_motion_or_gap_does_not_establish_crossing():
    rows = [track_frame(i, x=x, label="person") for i, x in enumerate([.8, .76, .7, .65])]
    rows[-1].detections[0].h /= 2
    e, = events_for(rows, VideoParams(sample_fps=5))
    assert e.match_state == "uncertain" and e.proposed_id == "crossing"
    assert e.simulation is e.estimated_min_ttc_s is None
    rows.insert(2, track_frame(2, track=2))
    for i, f in enumerate(rows):
        f.t = i * .2
    assert not events_for(rows, VideoParams(sample_fps=5))
