"""Isolated P0.4.3 replay. Development by default, frozen retrospective comparison by opt-in."""
import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.vision.evaluation import verify_report
from app.vision.events import CASES, UNOBSERVABLE
from app.vision.schemas import VideoParams
from app.vision.temporal import EDGE, Experiment, associations, replay
from scripts import evaluate_p042 as old
from scripts.collect_p042 import CACHE, PAIRED, ROOT, inputs, split

LAB = ROOT / "evaluations/p04_3"
DOCS = ROOT.parent / "docs"
TEMPORAL = Experiment(weak=True, acceleration=True, convergence=True, coherence=True, guarded=True)
COMBINED = replace(TEMPORAL, weak=False, predictive=True)
ARMS = {
    "locked": Experiment(weak=True),
    "strong": Experiment(),
    "tracking": Experiment(predictive=True),
    "temporal": TEMPORAL,
    "combined": COMBINED,
    "strong_temporal": replace(COMBINED, predictive=False),
    "responsive": replace(TEMPORAL, responsive=True),
    "responsive_combined": replace(COMBINED, responsive=True),
    "without_forecast": replace(TEMPORAL, acceleration=False),
    "without_convergence": replace(TEMPORAL, convergence=False),
    "without_coherence": replace(TEMPORAL, coherence=False),
    "without_guard": replace(TEMPORAL, guarded=False),
    "axis_only": replace(TEMPORAL, axis_only=True),
    "pilot_combined": replace(COMBINED, guarded=False),
    "pilot_strong": replace(COMBINED, guarded=False, predictive=False),
    "pilot_no_forecast": replace(COMBINED, guarded=False, acceleration=False),
    "pilot_no_convergence": replace(COMBINED, guarded=False, convergence=False),
    "pilot_no_coherence": replace(COMBINED, guarded=False, coherence=False),
}

# Chosen on the original 15 development clips. Never selected from validation rows.
PRIMARY = "temporal"
PINS = {
    "inputs": "af1220a43c6ae8c6d52431350bb52eaabe0ebcef840d0a7d07dea7d592124edb",
    "experimental-results": "ff0d21282728c086faf4329f59b269a5f7b4dc99ced00743c10b0ecfbcdf4b9d",
    "ablation-study": "4237cd92e3b46b77495b116cdbfd5091bcbda709caa2684a423278f545fd358b",
    "requests": "54a12543aa9b4a71c968f4d62170a2bc82105975b60c703f652aa12ce20b2907",
}


def pinned(name):
    raw = (DOCS / f"p04_2-{name}.csv").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != PINS[name]:
        raise ValueError("Altered P0.4.2 reference")
    return csv.DictReader(io.StringIO(raw.decode("utf8")))


def verified_clips(retrospective):
    base, entries = inputs()
    params = VideoParams(**base["params"])
    if (base["revision"] != 2 or params.confirm_frames != EDGE.confirmation
            or replace(EDGE, recover=True) != old.ARMS[old.PRIMARY]):
        raise ValueError("Unexpected replay settings")
    reports = [verify_report(r, entries, base["model"], params, base["manifest"])
               for r in (base, old.paired_report())]
    pairs = {p["clip"]: p for p in json.loads((PAIRED / "comparison.json").read_bytes())["clips"]}
    pins = {r["clip"]: r for r in pinned("inputs")}
    if pins.keys() != entries.keys():
        raise ValueError("Unpaired clips")
    for key, group in split(entries).items():
        if not retrospective and group != "development":
            continue
        data = entries[key]
        (source, sha), (archive, paired_sha) = old.archive(key, data, base, params, reports, pairs[key])
        raw = (CACHE / f"{key}.tiny").read_bytes()
        pin = pins[key]
        if (data["sha256"], sha, paired_sha, hashlib.sha256(raw).hexdigest()) != tuple(
                pin[name + "_sha256"] for name in ("video", "original", "paired", "tiny")):
            raise ValueError(f"Changed input for {key}")
        yield data, group, old.validate_cache(raw, source), archive


def scenario_evidence(readings):
    """Optical pattern comparison only. No nominal case can be assigned by this observation schema."""
    aligned = all(r["axis"] and r["offset_widths"] <= .25 and r["height_rate"] > 0 for r in readings)
    reasons = {}
    for key in CASES:
        if key in UNOBSERVABLE:
            reasons[key] = UNOBSERVABLE[key]
        elif key == "crossing":
            reasons[key] = "Vehicle evidence cannot establish pedestrian entry."
        elif key == "lead-brakes":
            reasons[key] = "No independent target deceleration or ego acceleration."
        elif key == "parallel":
            reasons[key] = "No measured steady gap or comparable velocities."
        else:
            reasons[key] = "Lane, heading, gap, stationarity and velocities unresolved."
    return dict(pattern_analogy="central vehicle expansion" if aligned else None,
                scenario="unsupported", scenario_id=None, missing_by_case=json.dumps(reasons, sort_keys=True),
                requirement_verdict="not_verifiable", simulation="withheld")


def trace(arm, data, rows, out, archive):
    # The validated P0.4.2 join resolves original-stride indices, UIDs and timing sources.
    if out["intervention"] != "unsupported" or out["simulation"] is not None:
        raise ValueError("Unsupported physical output")
    joined = old.trace_requests(old.PRIMARY, data, rows, out, archive)
    for request, item in zip(out["requests"], joined, strict=True):
        readings = request["readings"]
        if (len(readings) != EDGE.confirmation or not readings[-1]["optical_eligible"]
                or any(r["track"] != request["track"] or r["intervention_eligible"]
                       or not r["hot"] or r["score"] <= old.STRONG
                       or r["source_s"] != rows[r["refs"][-1][0] // EDGE.stride].t
                       for r in readings)
                or any(b["refs"][-1][0] - a["refs"][-1][0] != EDGE.stride
                       for a, b in zip(readings, readings[1:]))):
            raise ValueError("Broken confirmation evidence")
        shared = set(item["shared_archive_evidence"].split())
        proposals = {e.id: e.proposed_id or e.scenario_id for e in archive.events
                     if f"{e.id}#{e.track_id}" in shared and (e.proposed_id or e.scenario_id)}
        item.update(arm=arm, driving_event=readings[-1]["trajectory"], schema=out["schema"],
                    historical_proposals=json.dumps(proposals, sort_keys=True), **scenario_evidence(readings))
        yield item


def window(data, rows, out, archive):
    """Post-scoring forensic export, including untracked and weak boxes and empty samples."""
    lo, end = data["alert_s"] - 2, data["event_s"]
    first = {}
    for f, targets, group in zip(rows, associations(rows, ARMS["locked"], Counter()), out["readings"], strict=True):
        assigned = {tr.history[-1].index: tr.id for tr in targets}
        for k in assigned.values():
            first.setdefault(k, f.frame)
        if not lo <= f.t <= end:
            continue
        by_track = {r["track"]: r for r in group}
        for i, d in enumerate(f.detections or [None]):
            k = assigned.get(i)
            r = by_track.get(k, {})
            yield dict(clip=data["clip_id"], frame=f.frame, t=f.t, index=i if d else None,
                       **({name: getattr(d, name) for name in ("label", "score", "x", "y", "w", "h", "clipped")}
                          if d else {}), track=k, first_track_frame=first.get(k),
                       **{flag: r.get(flag) for flag in ("width_rate", "height_rate", "approaching",
                          "potential_risk", "trajectory", "hot", "persistence", "optical_eligible")},
                       archive_events_at_time=" ".join(e.id for e in archive.events if e.start_s <= f.t <= e.end_s))


def evaluate(retrospective=False):
    pinned("ablation-study")
    pinned("requests")
    previous = {r["clip"]: r for r in pinned("experimental-results") if r["arm"] == old.PRIMARY}
    results, events, evidence = [], [], []
    for data, group, rows, archive in verified_clips(retrospective):
        key = data["clip_id"]
        params = archive.params
        timing = dict(horizon_s=params.ttc_threshold_s, sensor_s=params.sensor_latency_s,
                      actuator_s=params.actuation_delay_s)
        for name, config in ARMS.items():
            out = replay(rows, config, **timing)
            if name == "locked":
                reference = old.replay(rows, old.ARMS[old.PRIMARY], **timing)
                if (out["onsets"] != reference["onsets"] or previous[key]["split"] != group
                        or out["onsets"] != list(map(float, previous[key]["onsets_s"].split()))
                        or any(a["request_s"] != b["request_s"] or a["track"] != b["track"]
                               or [r["refs"] for r in a["readings"]] != [r["refs"] for r in b["readings"]]
                               for a, b in zip(out["requests"], reference["requests"], strict=True))):
                    raise ValueError(f"Locked control diverged on {key}")
                if data["label"] and previous[key]["anticipated"] == "False":
                    evidence.extend(window(data, rows, out, archive))
            traced = list(trace(name, data, rows, out, archive))
            events.extend(traced)
            result = old.record(name, data, group, out["onsets"], old.diagnosis(out, rows, data), 0, out["counts"])
            result.update(requests=len(traced), pattern_analogies=sum(bool(e["pattern_analogy"]) for e in traced),
                          eligible_for_intervention=False)
            results.append(result)
        print(key, group, "verified", flush=True)
    summaries = []
    for group in (("development", "validation", "all") if retrospective else ("development",)):
        for name, config in ARMS.items():
            summary = old.summarize(results, group, name)
            summary.update(primary=name == PRIMARY, **asdict(config))
            summaries.append(summary)
    return {"experimental-results": results, "ablation-study": summaries, "requests": events,
            "window-evidence": evidence}


def export(out, tables):
    if out.exists() or out.resolve().parent != LAB.resolve() or LAB.resolve() != ROOT / "evaluations/p04_3":
        raise ValueError("Use a fresh child directory under evaluations/p04_3")
    out.mkdir(parents=True)
    for name, records in tables.items():
        with (out / f"p04_3-{name}.csv").open("x", encoding="utf8", newline="") as stream:
            fields = list(dict.fromkeys(key for r in records for key in r))
            writer = csv.DictWriter(stream, fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrospective", action="store_true", help="Include previously inspected validation clips")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    export(args.out, evaluate(args.retrospective))
