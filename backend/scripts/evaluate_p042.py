"""Paired P0.4.2 experiments. Fresh CSV output only, with no history or graph writers."""
import argparse
import csv
import hashlib
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.paths import inside
from app.vision.anticipation import Config, STRONG, replay
from app.vision.audit import audit_links, window_diagnostics
from app.vision.evaluation import read_evidence, verify_report
from app.vision.schemas import VideoFrame, VideoParams
from app.vision.validation import aggregate, score_clip
from scripts.collect_p042 import (BASELINE, CACHE, FLOOR, LAB, PAIRED, RATE, ROOT, SCHEMA,
                                  inputs, split)

DENSE = Config(stride=3, family=True)
CONVERGING = replace(DENSE, path="converging")
SUPPORTED = replace(DENSE, path="supported")
RESOLVED = replace(SUPPORTED, scale_check=True, edge_check=True)
EDGE = replace(RESOLVED, path="closing_edge")
# Locked from development scores before scoring any validation clip.
PRIMARY = "edge_recovery"
ARMS = {
    "endpoints": Config(robust=False),
    "median": Config(),
    "family": Config(family=True),
    "wide": Config(family=True, path="corridor"),
    "axis": Config(family=True, path="axis"),
    "dense": DENSE,
    "dense_recovery": replace(DENSE, recover=True),
    "dense_axis": replace(DENSE, path="axis"),
    "converging": CONVERGING,
    "adaptive": replace(CONVERGING, adaptive=True),
    "persistence": replace(CONVERGING, confirmation=5),
    "short_release": replace(CONVERGING, release_s=.5),
    "supported": SUPPORTED,
    "supported_recovery": replace(SUPPORTED, recover=True),
    "supported_persistent": replace(SUPPORTED, confirmation=5),
    "supported_adaptive": replace(SUPPORTED, adaptive=True),
    "scale": replace(SUPPORTED, scale_check=True),
    "resolved": RESOLVED,
    "resolved_recovery": replace(RESOLVED, recover=True),
    "aligned": replace(RESOLVED, path="axis"),
    "resolved_inward": replace(RESOLVED, path="inward"),
    "closing_edge": EDGE,
    "edge_recovery": replace(EDGE, recover=True),
    "dual_rate": replace(EDGE, dual_rate=True),
    "edge_persistent": replace(EDGE, confirmation=5),
}

FROZEN_PAIR = {
    "report.json": "6ca448f59db85a29c10797fb9965e0a87ea9bb1d6cd84d40cc9618c735f874f8",
    "events.csv": "4ce7f9c3057fa0f8164287c30034fe8463357243b8bc164c544e345723ba01b8",
    "comparison.json": "234427f845711e0b82e90ec238509558541ee0c010c6b3d2d45c431392714f8a",
}


def paired_report():
    for name, digest in FROZEN_PAIR.items():
        raw = (PAIRED / name).read_bytes()
        if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != digest:
            raise ValueError("P0.4.1 fingerprint mismatch")
    return json.loads((PAIRED / "report.json").read_bytes())


def geometry(frame):
    return [(d.label, d.score, d.x, d.y, d.w, d.h, d.clipped) for d in frame.detections if d.score > STRONG]


def validate_cache(raw, base):
    payload = json.loads(raw)
    meta = payload["meta"]
    if (payload["schema"] != SCHEMA or payload["video"] != base.video_sha256
            or payload["model"] != dict(base.model_info, confidence=FLOOR)
            or meta["truncated"] or meta["requested_fps"] != RATE or meta["stride"] != 3
            or meta["width"] < meta["height"] or base.model_info["input"] != [1, 3, 416, 416]
            or any(meta[k] != base.processing[k] for k in (
                "fps", "width", "height", "decoded_frames", "source_frames", "duration_s", "opencv", "timestamp_source"))):
        raise ValueError("Unrecognized Tiny input")
    rows = [VideoFrame.model_validate(f) for f in payload["rows"]]
    if ([f.frame for f in rows] != list(range(0, meta["source_frames"], 3))
            or any(f.t >= base.duration_s or (i and f.t <= rows[i-1].t)
                   or f.lead is not None or f.track_id is not None or f.ttc_s is not None
                   or any(d.track_id is not None or d.score <= FLOOR for d in f.detections)
                   or [d.score for d in f.detections] != sorted((d.score for d in f.detections), reverse=True)
                   for i, f in enumerate(rows))):
        raise ValueError("Incomplete, attributed or mistimed observations")
    for a, b in zip(rows[::2], base.frames, strict=True):
        if a.t != b.t or a.frame != b.frame or geometry(a) != geometry(b):
            raise ValueError(f"Tiny detector divergence at {a.frame}")
    return rows


def archive(key, entry, base, params, reports, pair):
    records = []
    for root, report, side in zip((BASELINE, PAIRED), reports, ("before", "after"), strict=True):
        result, digest = read_evidence(root / f"{key}.json", entry, base["model"], params,
                                       base["revision_ref"], report[key])
        if (result.id != pair[side]["execution"] or audit_links(result, base["revision_ref"]) != pair[side]["audit"]
                or pair[side]["onsets_s"] != result.validation["braking_onsets_s"]
                or pair[side]["requests"] != result.validation["requests"]
                or bool(result.processing.get("experimental_path_check")) != (root == PAIRED)):
            raise ValueError(f"Broken control for {key}")
        records.append((result, digest))
    (original, sha), (experiment, _) = records
    if (sha != pair["source_result_sha256"] or sha != experiment.processing["source_result_sha256"]
            or any(a.frame != b.frame or a.t != b.t or a.detections != b.detections
                   for a, b in zip(original.frames, experiment.frames, strict=True))):
        raise ValueError(f"Unpaired observations for {key}")
    return records


def diagnosis(out, rows, data):
    """Post-hoc only. Keep missed windows separate from unrelated onsets."""
    if not data["label"]:
        return "normal_alarm" if out["onsets"] else "quiet"
    lo, end = data["alert_s"] - 2, data["event_s"]
    if any(lo <= t <= end for t in out["onsets"]):
        return "timely"
    if any(lo <= q["readings"][-1]["source_s"] <= end and
           (q["onset_s"] is None or q["onset_s"] > end) for q in out["requests"]):
        return "late_after_confirmation"
    readings = [r for f, group in zip(rows, out["readings"], strict=True) if lo <= f.t <= end for r in group]
    for flag, reason in [("hot", "persistence_geometry_or_latch"),
                         ("potential_risk", "insufficient_rate_or_confidence"),
                         ("approaching", "height_or_trajectory_unsupported")]:
        if any(r[flag] for r in readings):
            return reason
    return "no_growth" if readings else "insufficient_history"


def record(arm, data, group, starts, cause, partial, counts):
    score = score_clip(starts, data["label"], data["alert_s"], data["event_s"])
    return dict(arm=arm, clip=data["clip_id"], split=group, label=data["label"],
                alert_s=data["alert_s"], event_s=data["event_s"], onsets_s=" ".join(map(str, starts)),
                **score, outcome=cause, confirmed=0, partial=partial, **counts)


def summarize(rows, partition, arm):
    selected = [r for r in rows if r["arm"] == arm and (partition == "all" or r["split"] == partition)]
    m = aggregate(selected)
    whole = m["any_onset"]
    return dict(arm=arm, primary=arm == PRIMARY, split=partition, clips=len(selected), positive=m["tp"] + m["fn"],
                normal=m["fp"] + m["tn"], timely=m["tp"], missed=m["fn"], normal_alarm_clips=m["fp"],
                normal_onsets=sum(r["false_alarms"] for r in selected if not r["label"]),
                off_window_positive=m["off_window_positive"], median_lead_s=m["median_lead_s"],
                any_tp=whole["tp"], any_fp=whole["fp"], any_fn=whole["fn"], any_tn=whole["tn"],
                precision=whole["precision"], recall=whole["recall"], f1=whole["f1"],
                confirmed=sum(r["confirmed"] for r in selected), partial=sum(r["partial"] for r in selected),
                **(asdict(ARMS[arm]) if arm in ARMS else {}))


def requirement_sources(context):
    """Only timing and reference-horizon provenance. No deceleration or compliance result."""
    requirements = {q["id"]: q for q in context["requirements"]}
    return " | ".join(f"{param} {key} v{requirements[key]['version']} {requirements[key]['uid']}"
                      for param in ("ttc_threshold_s", "sensor_latency_s", "actuation_delay_s")
                      for key in context["sources"][param])


def trace_requests(arm, data, rows, result, archived):
    # Strong detections at the original stride have already been compared exactly by index.
    old = {f.frame: f for f in archived.frames}
    for seq, q in enumerate(result["requests"], 1):
        points = sorted({ref for r in q["readings"] for ref in r["refs"]})
        refs, links = [], set()
        for frame, index in points:
            f = rows[frame // ARMS[arm].stride]
            d = f.detections[index]
            if f.frame != frame or f.t > q["readings"][-1]["source_s"] or d.clipped:
                raise ValueError("Non-causal source")
            refs.append([frame, index, f.t, d.label, d.score, d.x, d.y, d.w, d.h])
            if frame in old and d.score > STRONG:
                source = old[frame].detections[index]
                for event in archived.events:
                    if frame in event.frames and source.track_id == event.track_id:
                        links.add(f"{event.id}#{event.track_id}")
        yield dict(arm=arm, clip=data["clip_id"], video_sha256=data["sha256"], event=f"optical-{seq}",
                   track=q["track"], request_s=q["request_s"], onset_s=q["onset_s"],
                   decision="experimental_only", physical_intervention=result["intervention"],
                   scenario="unmatched", simulation="withheld", shared_archive_evidence=" ".join(sorted(links)),
                   run=archived.params.run_id, revision=archived.params.revision,
                   parameter_sources=requirement_sources(archived.revision_ref),
                   readings=json.dumps(q["readings"], separators=(",", ":")),
                   boxes=json.dumps(refs, separators=(",", ":")))


def evaluate(development=False):
    base, entries = inputs()
    reports = [verify_report(r, entries, base["model"], VideoParams(**base["params"]), base["manifest"])
               for r in (base, paired_report())]
    params = VideoParams(**base["params"])
    pairs = {p["clip"]: p for p in json.loads((PAIRED / "comparison.json").read_bytes())["clips"]}
    results, requests, sources = [], [], []
    manifest = ROOT.parent / "docs/p04_2-inputs.csv"
    pinned = {}
    if manifest.exists():
        with manifest.open(encoding="utf8", newline="") as stream:
            pinned = {row["clip"]: row for row in csv.DictReader(stream)}
        if pinned.keys() != entries.keys():
            raise ValueError("Incomplete P0.4.2 input pins")
    for key, group in split(entries).items():
        if development and group != "development":
            continue
        data = entries[key]
        controls = archive(key, data, base, params, reports, pairs[key])
        (original, original_sha), (exp, exp_sha) = controls
        raw = (CACHE / f"{key}.tiny").read_bytes()
        dense = validate_cache(raw, original)
        sources.append(dict(clip=key, video_sha256=data["sha256"], original_sha256=original_sha,
                            paired_sha256=exp_sha, tiny_sha256=hashlib.sha256(raw).hexdigest(),
                            samples=len(dense), boxes=sum(len(f.detections) for f in dense),
                            strong=sum(len(geometry(f)) for f in dense)))
        if pinned and pinned[key] != {k: str(v) for k, v in sources[-1].items()}:
            raise ValueError(f"Fresh input differs from P0.4.2 manifest for {key}")
        for arm, (control, _) in zip(("p04", "p041"), controls, strict=True):
            starts = control.validation["braking_onsets_s"]
            cause = window_diagnostics(control)
            partial = sum(bool(e.proposed_id or e.scenario_id) for e in control.events)
            if any(e.match_state == "confirmed" for e in control.events):
                raise ValueError("Unexpected confirmed scenario in control")
            results.append(record(arm, data, group, starts, cause["diagnosis"] if cause else
                                  ("normal_alarm" if starts else "quiet"), partial, {}))
        for arm, c in ARMS.items():
            rows = dense[::c.stride // 3]
            out = replay(rows, c, horizon_s=params.ttc_threshold_s, sensor_s=params.sensor_latency_s,
                         actuator_s=params.actuation_delay_s)
            results.append(record(arm, data, group, out["onsets"], diagnosis(out, rows, data), 0, out["counts"]))
            requests.extend(trace_requests(arm, data, rows, out, exp))
        print(key, group, "verified", flush=True)
    summary = [summarize(results, part, arm)
               for part in (("development",) if development else ("all", "development", "validation"))
               for arm in ("p04", "p041", *ARMS)]
    return {"inputs": sources, "experimental-results": results, "requests": requests, "ablation-study": summary}


def export(out: Path, tables):
    if out.exists() or out.resolve().parent != LAB.resolve() or LAB.resolve() != ROOT / "evaluations/p04_2":
        raise ValueError("Choose a new child directory of evaluations/p04_2")
    out = inside(out.name, str(LAB))
    out.mkdir()
    for name, rows in tables.items():
        with (out / f"p04_2-{name}.csv").open("x", newline="", encoding="utf8") as stream:
            fields = list(dict.fromkeys(k for r in rows for k in r))
            writer = csv.DictWriter(stream, fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    export(args.out, evaluate(args.development))
