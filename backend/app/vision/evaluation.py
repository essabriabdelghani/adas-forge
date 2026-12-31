"""Validate stored detector evidence before reusing it for a separate evaluation."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from app.vision.analyzer import derive_events
from app.vision.events import CASES
from app.vision.schemas import VideoParams, VideoResult
from app.vision.validation import aggregate, diagnostics


def clip_row(result: VideoResult) -> dict:
    data = result.dataset
    if not result.validation.get("nexar"):
        raise ValueError("Cannot score incomplete or counterfactual footage.")
    return {"clip": data["clip_id"], "label": data["label"], "samples": len(result.frames),
            "detections": result.validation["detections"], "tracks": len(result.tracks),
            "events": len(result.events), "cases": [e.scenario_id for e in result.events if e.scenario_id],
            "simulations": sum(e.simulation is not None for e in result.events), **result.validation["nexar"]}


def verify_summary(source: Path, entries: dict, model: dict, params: VideoParams, manifest: str,
                   *, standard_resume: bool = False):
    path = source / "report.json"
    if not path.exists():
        return {}  # interrupted run, verify the individual files
    report = json.loads(path.read_bytes())
    if standard_resume and "baseline_commit" in report:
        raise ValueError("A paired experiment cannot be resumed as a standard evaluation.")
    return verify_report(report, entries, model, params, manifest)


def verify_report(report: dict, entries: dict, model: dict, params: VideoParams, manifest: str):
    rows = {row["clip"]: row for row in report["clips"]}
    expected = params.model_dump()
    # Frozen road-video/v1 reports predate explicit camera inputs and used the
    # solver's fixed 200 m range and 0.2 s pressure buildup. Accept only the complete legacy shape.
    additions = {"sensor_range_m": 200.0, "focal_length_px": None, "calibration_width_px": None,
                 "pressure_rise_s": 0.2}
    if additions.keys().isdisjoint(report["params"]) and all(expected[k] == v for k, v in additions.items()):
        for key in additions:
            del expected[key]
    if (report["manifest"] != manifest or report["model"] != model or report["params"] != expected
            or report["run_id"] != params.run_id or report["revision"] != params.revision
            or len(rows) != len(report["clips"]) or rows.keys() != entries.keys()
            or aggregate(report["clips"]) != report["metrics"]):
        raise ValueError("Saved report differs from run, inputs or clip totals.")
    return rows


def read_evidence(path: Path, entry: dict, model: dict, params: VideoParams, context: dict | None,
                  row=None) -> tuple[VideoResult, str]:
    """Return the stored evidence and the digest of the exact bytes parsed."""
    raw = path.read_bytes()
    result = VideoResult.model_validate_json(raw)
    meta = result.processing
    if (result.status != "done" or result.schema_version != "road-video/v1"
            or result.model_info != model or result.params != params or result.dataset != entry
            or result.revision_ref != context or result.video_sha256 != entry["sha256"]
            or meta["truncated"] or meta["source_frames"] != meta["decoded_frames"]
            or meta["requested_fps"] != params.sample_fps or not result.frames
            or [f.frame for f in result.frames] != list(range(0, meta["source_frames"], meta["stride"]))):
        raise ValueError(f"Evidence or settings mismatch for {path.name}")
    last = -1
    counts = Counter()
    for frame in result.frames:
        ids = {d.track_id for d in frame.detections}
        if (frame.t <= last or frame.t >= result.duration_s or len(ids) != len(frame.detections)
                or any(d.frame != frame.frame or d.t != frame.t or d.model_id != model["id"]
                       or d.track_id is None or d.score < model["confidence"] for d in frame.detections)
                or (frame.lead is not None and (not 0 <= frame.lead < len(frame.detections)
                    or frame.detections[frame.lead].track_id != frame.track_id))):
            raise ValueError(f"Inconsistent sample in {path.name}")
        last = frame.t
        counts.update(ids)
    if (counts != {t.id: t.hits for t in result.tracks}
            or any(result.validation.get(k) != v for k, v in diagnostics(result).items())
            or (row is not None and row != clip_row(result))):
        raise ValueError(f"Inconsistent tracks or score for {path.name}")
    return result, hashlib.sha256(raw).hexdigest()


def replay_standard(result: VideoResult) -> None:
    """Recompute the standard replay in place before reusing its detector evidence."""
    expected = result.validation["nexar"]
    saved = result.validation  # older inference caches predate request logging
    states = [f.state for f in result.frames]
    derive_events(result)
    if (expected != result.validation["nexar"] or states != [f.state for f in result.frames]
            or ("requests" in saved and saved["requests"] != result.validation["requests"])):
        raise ValueError("Controller replay diverged from stored evidence.")


def reuse_clip(path: Path, entry: dict, model: dict, params: VideoParams, context: dict | None, row=None) -> VideoResult:
    result, digest = read_evidence(path, entry, model, params, context, row)
    replay_standard(result)
    result.processing.update(source_result_sha256=digest, reused_inference=True)
    return result


def event_rows(result: VideoResult):
    """One row per event. All times are clip seconds unless explicitly relative."""
    for event in result.events:
        sim = event.simulation or {}
        yield {
            "clip": result.dataset["clip_id"], "event": event.id, "track": event.track_id,
            "kind": event.kind, "label": event.label, "start_s": event.start_s, "end_s": event.end_s,
            "anchor_frame": event.anchor_frame, "anchor_s": event.anchor_s, "confidence": event.confidence,
            "scenario": event.scenario_id, "match": event.match,
            "estimated_closure_mps": event.estimated_closure_mps, "estimated_min_ttc_s": event.estimated_min_ttc_s,
            "estimated_gap_m": sim.get("initial_gap_m"), "assumed_ego_kph": result.params.ego_speed_kph,
            "inferred_target_kph": sim.get("obstacle_kph"), "simulated_outcome": sim.get("simulation", {}).get("outcome"),
            "simulated_impact_kph": sim.get("impact_speed_kph") if sim.get("collided") else None,
            "simulated_brake_s": sim.get("predicted_braking_s"), "replay_brake_s": sim.get("replay_braking_s"),
            "difference_s": sim.get("difference_s"), "observed_brake_s": None,
            "requirements": " | ".join(f"{q.req_id} v{q.version} {q.outcome}" for q in event.requirements),
            "run_id": result.params.run_id, "revision": result.params.revision,
            "simulation_scope": event.simulation_note, "uncertainty": event.uncertainty,
            **({"proposed": event.proposed_id, "match_state": event.match_state, "geometry": event.geometry,
                "video_sha256": result.video_sha256, "execution": result.id, "evidence": event.evidence,
                "frames": " ".join(map(str, event.frames))} if event.match_state else {}),
        }


def review_totals(results: list[VideoResult]) -> dict:
    events = [e for r in results for e in r.events]
    if any(e.assessments.keys() != CASES.keys() for e in events):
        raise ValueError("Incomplete scenario assessment.")
    return {
        "source_frames": sum(r.processing["decoded_frames"] for r in results),
        "samples": sum(len(r.frames) for r in results),
        "detections": sum(r.validation["detections"] for r in results),
        "classes": Counter(d.label for r in results for f in r.frames for d in f.detections),
        "tracks": sum(len(r.tracks) for r in results),
        "multi_sample_tracks": sum(r.validation["multi_sample_tracks"] for r in results),
        "internal_missing_samples": sum(r.validation["internal_missing_samples"] for r in results),
        "events": Counter(e.kind for e in events),
        "unmatched": sum(e.scenario_id is None for e in events),
        "cases": {k: Counter(e.assessments[k].status for e in events) for k in CASES},
        "linked_events": Counter(q.req_id for e in events for q in e.requirements),
        "simulations": Counter(e.simulation["simulation"]["outcome"] for e in events if e.simulation),
        "paired_predictions": sum(e.simulation is not None and e.simulation["difference_s"] is not None
                                  for e in events),
    }
