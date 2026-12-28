"""Read-only P0.4.4 evidence audit. No inference, tuning, new scoring policy or database access."""
import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import evaluate_p043 as frozen
from app.vision.temporal import associations

PINS = {
    "experimental-results": "e8b220ca2564a0c541319bab66d9f0a2b0cef29813054cfafb0a048168c0d523",
    "ablation-study": "19ca310a56b4a3513ef02ea77e98a45a7df5bd1f790f91b29bb947b205336c97",
    "requests": "fce5aae52eef7ef27ae57f7a2d37cf3f95edbd21f14bef67bddaee7229dab218",
    "window-evidence": "88992c1562c874a378202019afc286a4d1b84e4f01187f089c13a1c50b88a8a2",
}
SOURCE = {
    "app/vision/temporal.py": "fdddc7496388ad7261237d3fa3642befe4059eeab7485007bea3103e6482ddfd",
    "scripts/evaluate_p043.py": "d8916a8f4fb3846c90f91e274b488b77bb9b47285cd6290fae7b7afb5ebee71c",
}


def verify(raw, expected, name):
    if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != expected:
        raise ValueError(f"Frozen reference mismatch: {name}")


def references():
    for name, digest in SOURCE.items():
        verify((ROOT / name).read_bytes(), digest, name)
    tables = {}
    for name, digest in PINS.items():
        filename = f"p04_3-{name}.csv"
        raw = (frozen.DOCS / filename).read_bytes()
        verify(raw, digest, filename)
        for run in ("run01", "run02"):
            verify((frozen.LAB / run / filename).read_bytes(), digest, run + "/" + filename)
        tables[name] = list(csv.DictReader(io.StringIO(raw.decode("utf8"))))
    return tables


def verify_replay():
    """Regenerate all 18 arms in memory without calling the historical exporter."""
    with redirect_stdout(sys.stderr):
        tables = frozen.evaluate(retrospective=True)
    if tables.keys() != PINS.keys():
        raise ValueError("Unexpected replay tables")
    for name, rows in tables.items():
        stream = io.StringIO(newline="")
        fields = list(dict.fromkeys(k for row in rows for k in row))
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        verify(stream.getvalue().encode("utf8"), PINS[name], name)


def audit_event(event, frames, assigned, archive):
    params = archive.params
    readings = json.loads(event["readings"])
    refs = {tuple(ref) for r in readings for ref in r["refs"]}
    boxes = json.loads(event["boxes"])
    if (len(boxes) != len(refs) or {(b[0], b[1]) for b in boxes} != refs
            or event["video_sha256"] != archive.video_sha256
            or event["parameter_sources"] != frozen.old.requirement_sources(archive.revision_ref)
            or event["run"] != params.run_id or int(event["revision"]) != params.revision
            or event["scenario_id"] or event["scenario"] != "unsupported"
            or event["requirement_verdict"] != "not_verifiable" or event["simulation"] != "withheld"
            or event["physical_intervention"] != "unsupported"
            or json.loads(event["missing_by_case"]).keys() != frozen.CASES.keys()):
        raise ValueError("Invalid provenance or unexpected downstream claim")
    for frame, index, t, *geometry in boxes:
        row = frames[frame // frozen.EDGE.stride]
        d = row.detections[index]
        if (row.frame != frame or row.t != t or d.clipped
                or geometry != [d.label, d.score, d.x, d.y, d.w, d.h]
                or assigned[frame, index] != int(event["track"])):
            raise ValueError("Box mismatch or identity discontinuity")
    for r in readings:
        if (not r["hot"] or r["intervention_eligible"] or r["track"] != int(event["track"])
                or any(frames[i // frozen.EDGE.stride].t > r["source_s"] for i, _ in r["refs"])):
            raise ValueError("Invalid confirmation history")
    source = readings[-1]["source_s"]
    request = next(f.t for f in frames if source <= f.t - params.sensor_latency_s + 1e-9)
    onset = next((f.t for f in frames if f.t >= request + params.actuation_delay_s), None)
    if request != float(event["request_s"]) or onset != (float(event["onset_s"]) if event["onset_s"] else None):
        raise ValueError("Request or onset clock mismatch")


def miss(data, rows, output, params):
    """Find the last source sample reachable on the actual two-stage delayed clock."""
    start, end = data["alert_s"] - 2, data["event_s"]
    last = max(f.t for f in rows if f.t <= end)
    request = max(f.t for f in rows if f.t + params.actuation_delay_s <= last)
    source = max((f for f in rows if f.t <= request - params.sensor_latency_s + 1e-9), key=lambda f: f.t)
    window = [(f, group) for f, group in zip(rows, output["readings"], strict=True) if start <= f.t <= end]
    fits = [r for _, group in window for r in group]
    return dict(window_s=[start, end], deadline_frame=source.frame, deadline_s=source.t,
                samples=len(window), boxes=sum(len(f.detections) for f, _ in window), motion_fits=len(fits),
                high=[[r["track"], r["refs"][-1][0]] for r in fits if r["hot"]],
                eligible=sum(r["optical_eligible"] for r in fits),
                eligible_by_deadline=sum(r["optical_eligible"] and r["source_s"] <= source.t for r in fits),
                onsets_s=output["onsets"])


def audit():
    tables = references()
    primary = frozen.PRIMARY
    scores = {r["clip"]: r for r in tables["experimental-results"] if r["arm"] == primary}
    events = defaultdict(list)
    for e in tables["requests"]:
        if e["arm"] == primary:
            events[e["clip"]].append(e)
    misses, alarms = {}, []
    checked = 0
    for data, group, rows, archive in frozen.verified_clips(retrospective=True):
        key, params = data["clip_id"], archive.params
        score = scores.pop(key)
        output = frozen.replay(rows, frozen.ARMS[primary], horizon_s=params.ttc_threshold_s,
                               sensor_s=params.sensor_latency_s, actuator_s=params.actuation_delay_s)
        if group != score["split"] or output["onsets"] != list(map(float, score["onsets_s"].split())):
            raise ValueError(f"Changed replay for {key}")
        assigned = {}
        for targets in associations(rows, frozen.ARMS[primary], Counter()):
            assigned.update((tr.history[-1].ref, tr.id) for tr in targets)
        fresh = frozen.trace(primary, data, rows, output, archive)
        for event, actual in zip(events.pop(key, []), fresh, strict=True):
            if event != {k: "" if v is None else str(v) for k, v in actual.items()}:
                raise ValueError(f"Trace mismatch for {key}")
            audit_event(event, rows, assigned, archive)
            checked += 1
            if not data["label"]:
                track = int(event["track"])
                later = next((r for f, fits in zip(rows, output["readings"], strict=True)
                              if f.t == actual["onset_s"] for r in fits if r["track"] == track), None)
                alarms.append(dict(clip=key, track=track, request_s=actual["request_s"], onset_s=actual["onset_s"],
                                   confirmation=[{k: r[k] for k in ("source_s", "width", "clearance",
                                                 "offset_widths", "projected_offset_widths", "trajectory")}
                                                 for r in json.loads(event["readings"])],
                                   clearance_at_onset=later["clearance"] if later else None))
        if data["label"] and score["anticipated"] == "False":
            misses[key] = miss(data, rows, output, params)
    if scores or events:
        raise ValueError("Incomplete input coverage")
    return dict(primary=primary, requests_verified=checked, missed_windows=misses, normal_onsets=alarms)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all-arms", action="store_true", help="Also verify every historical P0.4.3 export in memory")
    args = parser.parse_args()
    report = audit()
    if args.all_arms:
        verify_replay()
    print(json.dumps(report, indent=2, allow_nan=False))
