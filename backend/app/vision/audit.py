"""Validate revision-bound visual evidence. Never issue an engineering verdict."""
import math
from itertools import groupby

from app.domain.simulation import MODEL_VERSION
from app.vision.events import CASES
from app.vision.schemas import VideoResult


def _check_scenario(event, frames, params):
    checks = event.assessments
    accepted = [key for key, case in checks.items() if case.status in ("candidate", "confirmed")]
    if (checks.keys() != CASES.keys() or any(not case.reason.strip() for case in checks.values())
            or accepted != ([event.scenario_id] if event.scenario_id else [])
            or (event.proposed_id is not None and event.proposed_id not in CASES)):
        raise ValueError(f"Unresolved scenario for {event.id}")
    if event.match_state is not None:
        if event.scenario_id:
            if event.match_state != checks[event.scenario_id].status or not event.geometry:
                raise ValueError(f"Unsupported scenario match for {event.id}")
        elif (event.match_state in ("candidate", "confirmed") or (event.proposed_id and
              (event.match_state != "uncertain" or checks[event.proposed_id].status != "uncertain"))):
            raise ValueError(f"Inconsistent scenario disposition for {event.id}")
    if event.simulation is None:
        return
    sim = event.simulation
    output = sim["simulation"]
    sc = output["scenario"]
    gap = frames[event.anchor_frame].distance_m
    speed = event.estimated_closure_mps
    if (output["simulator"] != MODEL_VERSION or sc["id"] != "custom" or sc["target"] != "vehicle"
            or sim["track_id"] != event.track_id or sim["anchor_s"] != event.anchor_s
            or sim["reference_case"] != event.scenario_id or sim["observed_braking_s"] is not None
            or gap is None or sc["obstacle_distance_m"] != gap or sim["initial_gap_m"] != gap
            or sc["ego_speed_kph"] != params.ego_speed_kph or speed is None
            or not math.isclose(sc["obstacle_speed_kph"], params.ego_speed_kph - 3.6 * speed, abs_tol=1e-9)
            or any(sc[k] != getattr(params, k) for k in (
                "ttc_threshold_s", "sensor_latency_s", "actuation_delay_s", "brake_decel_mps2",
                "sensor_range_m", "pressure_rise_s"))):
        raise ValueError(f"Inconsistent simulation inputs for {event.id}")


def audit_links(result: VideoResult, context: dict) -> list[dict]:
    """Resolve every link to its source samples and the published parameter sources."""
    if (result.revision_ref != context or result.params.run_id != context["run_id"]
            or result.params.revision != context["revision"]
            or not result.video_sha256 or result.video_sha256 != result.dataset["sha256"]):
        raise ValueError("Unbound video or revision")
    requirements = {q["id"]: q for q in context["requirements"]}
    frames = {f.frame: f for f in result.frames}
    tracks = {t.id: t for t in result.tracks}
    if (len(frames) != len(result.frames) or len(tracks) != len(result.tracks)
            or len(requirements) != len(context["requirements"])
            or len({event.id for event in result.events}) != len(result.events)):
        raise ValueError("Ambiguous evidence identity")
    audit = []
    for event in result.events:
        track = tracks.get(event.track_id)
        if (not track or track.label != event.label or not event.evidence or not event.uncertainty
                or not event.frames or event.frames != sorted(set(event.frames))
                or event.anchor_frame not in event.frames
                or any(i not in frames for i in event.frames)
                or frames[event.frames[0]].t != event.start_s or frames[event.frames[-1]].t != event.end_s
                or frames[event.anchor_frame].t != event.anchor_s):
            raise ValueError(f"Inconsistent event {event.id}")
        _check_scenario(event, frames, result.params)
        refs = []
        for i in event.frames:
            f = frames[i]
            indices = [j for j, d in enumerate(f.detections) if d.track_id == track.id]
            if len(indices) != 1:
                raise ValueError("Missing or ambiguous supporting detection")
            d = f.detections[indices[0]]
            if (d.label != track.label or d.frame != i or d.t != f.t or d.model_id != result.model_info["id"]
                    or not track.first <= i <= track.last
                    or (event.label != "person" and (f.lead != indices[0] or f.track_id != track.id))):
                raise ValueError("Inconsistent supporting detection")
            refs.append([i, indices[0]])
        links = []
        for q in event.requirements:
            req = requirements.get(q.req_id)
            sources = [k for k, ids in context["sources"].items() if q.req_id in ids]
            if (not sources or not req or req["uid"] != q.uid or req["version"] != q.version or not q.reason
                    or q.outcome not in {"human_review", "not_verifiable"}
                    or any(getattr(result.params, k) != context["params"][k] for k in sources)):
                raise ValueError(f"Unresolved requirement {q.req_id}")
            links.append({**q.model_dump(), "requirement_status": req["status"], "source_parameters": sources})
        if links:
            audit.append({"event": event.id, "kind": event.kind, "track": track.id, "label": track.label,
                          "start_s": event.start_s, "end_s": event.end_s, "anchor_s": event.anchor_s,
                          "anchor_frame": event.anchor_frame, "frame_detection_index": refs,
                          "scenario": event.scenario_id, "proposal": event.proposed_id,
                          "state": event.match_state or ("candidate" if event.scenario_id else "legacy_unmatched"),
                          "confidence": event.confidence, "uncertainty": event.uncertainty,
                          "evidence": event.evidence, "links": links})
    return audit


def window_diagnostics(result: VideoResult) -> dict | None:
    """Post-hoc timing explanation only. Annotation times never enter replay."""
    data, p = result.dataset, result.params
    if not data["label"]:
        return None
    start, end = data["alert_s"] - 2, data["event_s"]
    rows = [f for f in result.frames if start <= f.t <= end]
    estimates = [f.ttc_s for f in rows if f.ttc_s is not None]
    leads = [f.track_id for f in rows if f.track_id is not None]

    def low(f):
        return f.track_id if f.ttc_s is not None and f.ttc_s < p.ttc_threshold_s else None

    streak = max((len(list(g)) for k, g in groupby(rows, low) if k is not None), default=0)
    if result.validation["nexar"]["anticipated"]:
        cause = "timely"
    elif not estimates:
        cause = "no_usable_ttc"
    elif not streak:
        cause = "no_low_ttc"
    elif streak < p.confirm_frames:
        cause = "short_streak"
    else:
        cause = "no_timely_onset_after_streak"
    return {"start_s": start, "end_s": end, "samples": len(rows), "lead_samples": len(leads),
            "selected_tracks": sorted(set(leads)), "finite_ttc": len(estimates),
            "min_estimated_ttc_s": min(estimates, default=None), "max_in_window_low_streak": streak,
            "overlapping_events": [e.id for e in result.events if e.start_s <= end and e.end_s >= start],
            "diagnosis": cause}
