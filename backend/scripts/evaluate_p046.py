"""P0.4.6 experiment 1. Retrospective, offline only. No historical or review writers."""
import argparse
import csv
import hashlib
import io
import json
import sys
from bisect import bisect_right
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.vision import p045_motion, p046_expansion
from app.vision.validation import aggregate, score_clip
from scripts import audit_p044 as audit
from scripts import evaluate_p043 as history
from scripts.evaluate_p045 import ARMS as CONTROL

LAB = ROOT / "evaluations/p04_6"
ARMS = {
    "long": p046_expansion.Arm("long"),
    "recent": p046_expansion.Arm("recent"),
    "segmented": p046_expansion.Arm("segmented"),
    "primary": p046_expansion.Arm(),
    "support5": p046_expansion.Arm(support=5),
    "support6": p046_expansion.Arm(support=6),
}
VIDEO_PIN = "a822276e745148dab73bff36be63f4b1ca497af444a0c9e8a17fa56bca7b58e9"
# Canonical JSON of the 19 combined CSV records (all fields as strings) from the pinned ledger.
TRACE_PIN = "25c86947aa4f9a2cb1d4f8927de6e51793af8cf8103abef677c7539977a7b4f0"


def durations(rows, out, timing):
    """Post-hoc sampled onset-to-release durations. Never supply onsets to the scorer."""
    times = [row.t for row in rows]
    active = {}
    for q in out["requests"]:
        first_clear = release = None
        for t in times[bisect_right(times, q["request_s"]) - 1:]:
            i = bisect_right(times, t - timing["sensor_s"] + 1e-9) - 1
            frame = out["readings"][i] if i >= 0 else ()
            if any(r["potential_risk"] and r["width_rate"] >= 1 / timing["horizon_s"] / 1.5
                   for r in frame):
                first_clear = None
            elif first_clear is None:
                first_clear = t
            elif t - first_clear > p045_motion.EDGE.release_s:
                release = t
                break
        onset = q["onset_s"]
        active[q["request_s"]] = dict(release_s=release, duration_s=(
            release - onset if release is not None and onset is not None else None))
    return active


def fits(rows, out):
    """Audit eligible windows, including fits which contributed no new high."""
    for frame, readings in zip(rows, out["readings"], strict=True):
        for r in readings:
            fit = r.get("expansion_fit")
            if fit:
                yield dict(frame=frame.frame, track=r["track"], trajectory=r["trajectory"],
                           high=fit["high"], eligible=r["optical_eligible"], fit=fit)


def score(data, group, out):
    """Apply labels only after the whole observation stream has been replayed."""
    y, alert, event = data["label"], data["alert_s"], data["event_s"]
    metrics = score_clip(out["onsets"], y, alert, event)
    first = None
    if metrics["anticipated"]:
        first = next(q for q in out["requests"] if q["onset_s"] is not None
                     and alert - 2 <= q["onset_s"] <= event)
    return dict(clip=data["clip_id"], split=group, label=y, alert_s=alert, event_s=event,
                **metrics, onsets_s=out["onsets"], track=first["track"] if first else None,
                first_s=first["onset_s"] if first else None,
                raw_lead_s=event-first["onset_s"] if first else None)


def summary(videos, control):
    m = aggregate(videos)
    leads = [r["raw_lead_s"] for r in videos if r["anticipated"]]
    paired = [(control[r["clip"]], r) for r in videos if control[r["clip"]]["anticipated"]]
    retained = [(a, b) for a, b in paired if b["anticipated"]]
    return dict(**m, strictly_before=sum(x > 0 for x in leads),
                mean_raw_lead_s=mean(leads) if leads else None,
                normal_episodes=sum(r["false_alarms"] for r in videos if r["label"] == 0),
                lost=len(paired)-len(retained),
                earlier=sum(b["first_s"] < a["first_s"] for a, b in retained),
                later=sum(b["first_s"] > a["first_s"] for a, b in retained),
                changed_track=sum(a["track"] != b["track"] for a, b in retained),
                verified_wrong_actor_count=None)


def verify_control(videos, traces):
    raw = (history.DOCS / "p04_5-per-video-results.csv").read_bytes()
    audit.verify(raw, VIDEO_PIN, "P0.4.5 publication")
    pins = {r["clip"]: r for r in csv.DictReader(io.StringIO(raw.decode("utf8"))) if r["arm"] == "combined"}
    if len(videos) != 30 or {r["clip"] for r in videos} != pins.keys():
        raise ValueError("Incomplete control")
    for r in videos:
        ref = pins[r["clip"]]
        if (r["onsets_s"] != list(map(float, ref["onsets_s"].split()))
                or any(ref[k] != ("" if r[k] is None else str(r[k])) for k in (
                    "split", "label", "alert_s", "event_s", "anticipated", "false_alarms", "lead_time_s"))):
            raise ValueError(f"Changed control for {r['clip']}")
    records = [{k: "" if v is None else str(v) for k, v in e.items()} for e in traces]
    payload = json.dumps(records, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(payload).hexdigest() != TRACE_PIN:
        raise ValueError("Changed P0.4.5 confirmation, actor or request evidence")
    m = summary(videos, {v["clip"]: v for v in videos})
    if (m["tp"], m["fn"], m["strictly_before"], m["median_lead_s"], m["fp"], m["tn"],
            m["off_window_positive"], m["any_onset"]["f1"]) != (13, 7, 12, .23, 1, 9, 5, .8):
        raise ValueError("Unexpected baseline metrics")


def evaluate():
    """First verify the entire baseline. Then run all predeclared arms without selection."""
    audit.references()
    videos, events, windows = [], [], []
    control = {}
    for phase in ("control", "experiment"):
        for data, group, rows, archive in history.verified_clips(retrospective=True):
            params = archive.params
            timing = dict(horizon_s=params.ttc_threshold_s, sensor_s=params.sensor_latency_s,
                          actuator_s=params.actuation_delay_s)
            assigned = {tr.history[-1].ref: tr.id for targets in history.associations(
                rows, p045_motion.TEMPORAL, Counter()) for tr in targets}
            for name, arm in ({"combined": CONTROL["combined"]} if phase == "control" else ARMS).items():
                replay = p045_motion.replay if phase == "control" else p046_expansion.replay
                out = replay(rows, arm, **timing)
                result = score(data, group, out)
                clip = result["clip"]
                if phase == "control":
                    control[clip] = result
                before, after = control[clip]["raw_lead_s"], result["raw_lead_s"]
                delta = after-before if before is not None and after is not None else None
                videos.append(dict(arm=name, **result, delta_s=delta))
                windows.extend(dict(arm=name, clip=clip, **item) for item in fits(rows, out))
                times = durations(rows, out, timing)
                for e in history.trace(name, data, rows, out, archive):
                    audit.audit_event(e, rows, assigned, archive)
                    # These fields are added only after the original control trace is checked.
                    events.append((e, times[e["request_s"]]))
            print(phase, data["clip_id"], flush=True)
        if phase == "control":
            verify_control(videos, [e for e, _ in events])
            print("Verified all 30 baseline clips and 19 requests", flush=True)

    report = {}
    for name in ("combined", *ARMS):
        selected = [r for r in videos if r["arm"] == name]
        if len(selected) != len(control) or {r["clip"] for r in selected} != control.keys():
            raise ValueError("Unpaired clips")
        report[name] = summary(selected, control)
    return {"summary": report, "clips": videos, "requests": [dict(**e, **t) for e, t in events],
            "fits": windows}


def destination(out):
    if (out.exists() or out.is_symlink() or out.resolve().parent != LAB or LAB.resolve() != LAB):
        raise ValueError("Use a fresh child of evaluations/p04_6")


def export(out, tables):
    destination(out)
    out.mkdir(parents=True)
    for name, records in tables.items():
        payload = json.dumps(records, sort_keys=True, allow_nan=False, indent=2).encode("utf8")
        with (out / (name + ".json")).open("xb") as stream:
            stream.write(payload)
        print(name, hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    destination(args.out)
    tables = evaluate()
    export(args.out, tables)
    print(json.dumps(tables["summary"], indent=2))
