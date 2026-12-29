"""Isolated optical ablations. All Nexar partitions here are historical."""
import argparse
import csv
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.vision.p045_motion import Motion, TEMPORAL, replay
from scripts import audit_p044 as audit
from scripts import evaluate_p043 as frozen

LAB = ROOT / "evaluations/p04_5"
PRIMARY = "combined"
ARMS = {
    "temporal": Motion(),
    "lateral": Motion(lateral=True),
    "recent_growth": Motion(acceleration=True),
    "edge_arrival": Motion(crossing=True),
    "trajectory": Motion(acceleration=True, crossing=True),
    "without_growth": Motion(lateral=True, crossing=True),
    "without_edge": Motion(lateral=True, acceleration=True),
    PRIMARY: Motion(lateral=True, acceleration=True, crossing=True),
}


def evaluate(retrospective=False):
    pins = {r["clip"]: r for r in audit.references()["experimental-results"] if r["arm"] == frozen.PRIMARY}
    results, events = [], []
    for data, group, rows, archive in frozen.verified_clips(retrospective):
        key = data["clip_id"]
        params = archive.params
        timing = dict(horizon_s=params.ttc_threshold_s, sensor_s=params.sensor_latency_s,
                      actuator_s=params.actuation_delay_s)
        assigned = {tr.history[-1].ref: tr.id for targets in frozen.associations(rows, TEMPORAL, Counter())
                    for tr in targets}
        for name, config in ARMS.items():
            out = replay(rows, config, **timing)
            if name == "temporal":
                control = frozen.replay(rows, frozen.TEMPORAL, **timing)
                if (out["onsets"] != list(map(float, pins[key]["onsets_s"].split()))
                        or group != pins[key]["split"] or out["onsets"] != control["onsets"]
                        or [(q["request_s"], q["track"]) for q in out["requests"]]
                        != [(q["request_s"], q["track"]) for q in control["requests"]]):
                    raise ValueError(f"Changed temporal control for {key}")
            trace = list(frozen.trace(name, data, rows, out, archive))
            for event in trace:
                audit.audit_event(event, rows, assigned, archive)
            events.extend(trace)
            result = frozen.old.record(name, data, group, out["onsets"],
                                       frozen.old.diagnosis(out, rows, data), 0, out["counts"])
            result.update(requests=len(trace), analogies=sum(bool(e["pattern_analogy"]) for e in trace),
                          intervention_eligible=False, schema=out["schema"], dataset="Nexar_historical")
            results.append(result)
        print(key, group, flush=True)
    summaries = []
    for group in (("development", "validation", "all") if retrospective else ("development",)):
        for name, config in ARMS.items():
            summary = frozen.old.summarize(results, group, name)
            summary.update(primary=name == PRIMARY, **asdict(config))
            summaries.append(summary)
    return {"per-video-results": results, "ablation-study": summaries, "requests": events}


def export(out, tables):
    if out.exists() or out.resolve().parent != LAB.resolve() or LAB.resolve() != ROOT / "evaluations/p04_5":
        raise ValueError("Use a fresh child of evaluations/p04_5")
    out.mkdir(parents=True)
    for name, records in tables.items():
        with (out / f"p04_5-{name}.csv").open("x", encoding="utf8", newline="") as stream:
            fields = list(dict.fromkeys(key for r in records for key in r))
            writer = csv.DictWriter(stream, fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrospective", action="store_true", help="Include the previously seen second partition")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    export(args.out, evaluate(args.retrospective))
