"""Export both archived event chains to a new CSV. Never submit a review or rewrite a replay."""
import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.datasets import load_nexar
from app.domain.simulation import Scenario
from app.judge.aeb_sim import simulate
from app.paths import inside
from app.vision.analyzer import video_digest
from app.vision.audit import audit_links
from app.vision.evaluation import read_evidence, verify_report
from app.vision.provenance import nexar_index
from app.vision.schemas import VideoParams
from scripts.remediate_road_video import BASE, frozen_input


def check_projection(result, event, frames):
    sim = event.simulation
    if sim is None:
        return {}
    # Reconstruct the inputs from the saved observations, independently of the adapter.
    closing = [frames[i].visual_closing_mps for i in event.frames[3:]
               if frames[i].visual_closing_mps is not None and frames[i].visual_closing_mps > .5]
    ego = result.params.ego_speed_kph
    gap = frames[event.anchor_frame].distance_m
    if not closing or gap is None or event.label == "person":
        raise ValueError(f"Missing longitudinal inputs for {event.id}")
    speed = statistics.median(closing)
    target = ego - 3.6 * speed
    expected = Scenario(name="Video constant-speed sensitivity case", ego_speed_kph=ego,
                        obstacle_speed_kph=target, obstacle_distance_m=gap, **result.revision_ref["params"])
    output = simulate(expected, record=False).model_dump(mode="json", exclude={"samples"})
    relative = output["metrics"]["brake_onset_s"]
    predicted = None if relative is None else event.anchor_s + relative
    replay = sim["replay_braking_s"]
    if replay is not None:
        request = max((r for r in result.validation["requests"] if r["at_s"] <= replay),
                      key=lambda r: r["at_s"], default=None)
        if (replay not in result.validation["braking_onsets_s"] or replay < event.anchor_s
                or not request or request["track_id"] != event.track_id or request["source_frame"] not in event.frames):
            raise ValueError(f"Unrelated onset for {event.id}")
    difference = None if predicted is None or replay is None else round(predicted - replay, 4)
    if (output != sim["simulation"] or predicted != sim["predicted_braking_s"]
            or difference != sim["difference_s"] or speed != event.estimated_closure_mps):
        raise ValueError(f"Solver mismatch for {event.id}")
    return dict(solver=output["simulator"], input_case=expected.id, estimated_gap_m=gap,
                assumed_ego_kph=ego, estimated_closure_mps=speed, inferred_target_kph=target,
                modeled_outcome=output["outcome"], modeled_brake_s=predicted,
                paired_replay_brake_s=replay, solver_minus_replay_s=difference)


def trace(data: Path, source: Path, experiment: Path):
    base = json.loads(frozen_input(source, "report.json"))
    frozen_input(source, "events.csv")
    report = json.loads((experiment / "report.json").read_bytes())
    comparison = json.loads((experiment / "comparison.json").read_bytes())
    context = base["revision_ref"]
    params = VideoParams(**base["params"])
    inputs = load_nexar(data, "required")
    entries = nexar_index(data)
    if (report["baseline_commit"] != BASE or comparison["baseline_commit"] != BASE
            or report["revision_ref"] != context or report["approval"] is not None
            or report["physical_ground_truth"] is not None or report["review_status"] != "waiting_review"
            or video_digest(data / "models/yolox_tiny.onnx") != base["model"]["version"]
            or [c["clip"] for c in comparison["clips"]] != list(entries)):
        raise ValueError("Unrecognized comparison or evidence context")
    scores = [verify_report(r, entries, base["model"], params, inputs.fingerprint) for r in (base, report)]
    for pair in comparison["clips"]:
        key = pair["clip"]
        entry = entries[key]
        entry.update(sha256=inputs.files[entry["file"]], manifest=inputs.fingerprint)
        original, digest = read_evidence(source / f"{key}.json", entry, base["model"], params, context, scores[0][key])
        updated, _ = read_evidence(experiment / f"{key}.json", entry, base["model"], params, context, scores[1][key])
        if (digest != pair["source_result_sha256"] or digest != updated.processing["source_result_sha256"]
                or original.id != updated.processing["source_video_id"] or original.id == updated.id
                or original.processing.get("experimental_path_check") or not updated.processing["experimental_path_check"]
                or pair["video_sha256"] != entry["sha256"]):
            raise ValueError(f"Broken input pair for {key}")
        for side, result in (("before", original), ("after", updated)):
            if result.id != pair[side]["execution"] or audit_links(result, context) != pair[side]["audit"]:
                raise ValueError(f"Broken audit for {key} {side}")
            frames = {f.frame: f for f in result.frames}
            for event in result.events:
                refs = [f"{i}:{j}" for i in event.frames for j, d in enumerate(frames[i].detections)
                        if d.track_id == event.track_id]
                links = [f"{q.req_id} v{q.version} {q.uid} {q.outcome}" for q in event.requirements]
                yield dict(replay=side, clip=key, file=entry["file"], video_sha256=result.video_sha256,
                           execution=result.id, frame_detection_index=" ".join(refs), track=event.track_id,
                           label=event.label, event=event.id, kind=event.kind, start_s=event.start_s,
                           end_s=event.end_s, anchor_frame=event.anchor_frame, anchor_s=event.anchor_s,
                           match_state=event.match_state or ("candidate" if event.scenario_id else "legacy_unmatched"),
                           proposed=event.proposed_id, scenario=event.scenario_id, rationale=event.match,
                           run_id=params.run_id, revision=params.revision, links=" | ".join(links),
                           scope=event.simulation_note, observed_brake_s=None,
                           **check_projection(result, event, frames))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--source", type=Path, default=ROOT / "evaluations/p04")
    parser.add_argument("--experiment", type=Path, default=ROOT / "evaluations/p04_1")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.data = inside(args.data)
    if args.out.exists() or any(args.out.resolve().is_relative_to(p.resolve())
                                for p in (args.data, args.source, args.experiment)):
        parser.error("Choose a new CSV outside the data and evaluation directories.")
    rows = list(trace(args.data, args.source, args.experiment))
    with args.out.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for side in ("before", "after"):
        records = [r for r in rows if r["replay"] == side]
        print(side, len(records), "events,", sum("solver" in r for r in records), "reproduced projections")
