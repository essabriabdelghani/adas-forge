"""Visual hypotheses only. Keep guessed physical inputs out of the acceptance suite."""
from __future__ import annotations

import statistics
import time

from app.domain.models import Scenario
from app.judge.aeb_sim import ENGINEERING_SUITE, simulate
from app.vision.geometry import geometry
from app.vision.schemas import CaseAssessment, RoadEvent, VideoFrame, VideoParams

CASES = {s.id: s for s in ENGINEERING_SUITE}
NONE = "No matching scenario"
UNCERTAIN = ("Monocular scale, pose, camera motion and target association are uncertain. "
             "Ego speed and horizontal FOV are assumptions. No brake or friction telemetry.")


UNOBSERVABLE = {
    "wet": "No measured tyre-road friction.",
    "loaded": "No vehicle mass or force limit.",
    "delayed": "No measured sensor, reaction or actuator delays.",
    "descent": "No calibrated road grade.",
}


def assess_cases(kind: str, ego: float, target: float | None) -> dict[str, CaseAssessment]:
    """Compare visual patterns to the live suite. A candidate is a review aid only."""
    checks = {}
    for key, sc in CASES.items():
        status, reason = "mismatch", "Different target or motion pattern."
        if key in UNOBSERVABLE:
            status, reason = "insufficient_evidence", UNOBSERVABLE[key]
        elif key == "crossing":
            if kind == "person_entering_path":
                status = "candidate"
                reason = "Person moved into the image corridor. Path, intent and crossing geometry are unknown."
        elif key == "lead-brakes":
            if kind == "possible_lead_braking":
                status = "candidate"
                reason = "Closure accelerated after a stable gap. Ego acceleration could cause the same pattern."
        elif ((key == "parallel" and kind == "steady_gap") or
              (key in {"ccrs-30", "ccrs-50", "ccrs-80", "ccrm-50-20", "motorway"}
               and kind in {"approach", "frontal_risk"})):
            if target is None or not 0 <= target <= 160:
                status, reason = "insufficient_evidence", "No plausible forward target speed under the assumptions."
            else:
                status = ("candidate" if abs(ego - sc.ego_speed_kph) <= 5
                          and abs(target - sc.obstacle_speed_kph) <= 3 else "mismatch")
                reason = (f"Assumed ego {ego:g}, inferred target {target:.1f} km/h. "
                          f"Nominal {sc.ego_speed_kph:g} ± 5 and {sc.obstacle_speed_kph:g} ± 3 km/h. "
                          "Speed analogy only. Gap and brake staging may differ.")
        checks[key] = CaseAssessment(status=status, reason=reason)
    return checks


def match_case(kind: str, ego: float, target: float | None, boxes, anchor):
    checks = assess_cases(kind, ego, target)
    candidates = [k for k, v in checks.items() if v.status == "candidate"]
    proposed = candidates[0] if len(candidates) == 1 else None
    supported, why = geometry(boxes, anchor)
    for item in checks.values():
        if item.status == "candidate":
            item.reason += " " + why
            if not supported or not proposed:
                item.status = "uncertain"
        elif item.status == "insufficient_evidence":
            item.status = "uncertain"
        else:
            item.status = "no_match"
    key = proposed if supported else None
    unresolved = any(c.status == "uncertain" for k, c in checks.items() if k not in UNOBSERVABLE)
    state = "candidate" if key else "uncertain" if unresolved else "no_match"
    reason = checks[proposed].reason if proposed else (
        "Insufficient evidence for a nominal case." if unresolved else "No nominal pattern match under assumptions.")
    return dict(scenario_id=key, proposed_id=proposed, match_state=state, match=reason,
                assessments=checks, geometry=why), supported


def project(anchor: VideoFrame, target: float, params: VideoParams, scenario_id: str | None):
    # Never substitute a preset gap, infer negative speed as stationary or guess lead deceleration.
    if anchor.distance_m is None or not 0 <= target <= 160 or not 2 <= anchor.distance_m <= 300:
        return None, "Estimated speed or gap outside the longitudinal model."
    sc = Scenario(id="custom", name="Video constant-speed sensitivity case",
                  ego_speed_kph=params.ego_speed_kph, obstacle_distance_m=anchor.distance_m,
                  obstacle_speed_kph=target, ttc_threshold_s=params.ttc_threshold_s,
                  sensor_range_m=params.sensor_range_m, sensor_latency_s=params.sensor_latency_s,
                  actuation_delay_s=params.actuation_delay_s, pressure_rise_s=params.pressure_rise_s,
                  brake_decel_mps2=params.brake_decel_mps2)
    result = simulate(sc, record=False)
    return {"executed_at": time.time(), "simulation": result.model_dump(mode="json", exclude={"samples"}),
            "reference_case": scenario_id, "initial_gap_m": sc.obstacle_distance_m,
            "ego_kph": sc.ego_speed_kph, "obstacle_kph": round(target, 2),
            "collided": result.collided, "impact_speed_kph": result.impact_speed_kph,
            "min_ttc_s": result.min_ttc_s, "without_aeb": {"collided": result.metrics.baseline_collision,
            "impact_speed_kph": result.metrics.baseline_impact_kph},
            "anchor_s": anchor.t, "track_id": anchor.track_id,
            "uncertainty": UNCERTAIN}, "What-if only. Constant target speed, default road and vehicle dynamics."


def _vehicle(rows, params, onsets):
    if len(rows) < 4 or rows[-1].t - rows[0].t < 0.35:
        return
    # Require a sustained distance trend on one uninterrupted, central motor-vehicle track.
    # Require the regression to have at least four samples inside this segment.
    boxes = [r.detections[r.lead] for r in rows]
    measured = [r for r in rows[3:] if r.visual_closing_mps is not None]
    if (rows[-1].t - rows[0].t >= 2 and len(measured) >= 5
            and all(abs(r.visual_closing_mps) <= .5 for r in measured)
            and max(r.distance_m for r in rows) <= 1.05 * min(r.distance_m for r in rows)):
        speed = statistics.median(r.visual_closing_mps for r in measured)
        anchor = min(measured, key=lambda r: abs(r.visual_closing_mps - speed))
        match, _ = match_case("steady_gap", params.ego_speed_kph, params.ego_speed_kph - speed * 3.6,
                              boxes, anchor.detections[anchor.lead])
        return RoadEvent(id="", kind="steady_gap", track_id=anchor.track_id, label=anchor.detections[anchor.lead].label,
                         frames=[r.frame for r in rows], start_s=rows[0].t, end_s=rows[-1].t,
                         anchor_s=anchor.t, anchor_frame=anchor.frame, estimated_closure_mps=speed,
                         evidence="Central track with at most 5% apparent gap variation for at least 2 s.",
                         **match, confidence="low", uncertainty=UNCERTAIN,
                         simulation_note="No reliable closure. Equal speeds cannot be established from these images.")
    closing = [r for r in measured if r.visual_closing_mps > 0.5]
    if not closing or rows[-1].distance_m > 0.85 * rows[0].distance_m:
        return
    if sum(b.distance_m < a.distance_m for a, b in zip(rows, rows[1:])) < (len(rows) - 1) * 0.55:
        return
    speed = statistics.median(r.visual_closing_mps for r in closing)
    anchor = min(closing, key=lambda r: abs(r.visual_closing_mps - speed))
    target = params.ego_speed_kph - speed * 3.6
    visual_ttc = min(r.distance_m / r.visual_closing_mps for r in closing)
    kind = "frontal_risk" if visual_ttc < params.ttc_threshold_s else "approach"
    initial = [r.visual_closing_mps for r in rows if r.t <= rows[0].t + 1 and r.visual_closing_mps is not None]
    final = [r.visual_closing_mps for r in rows if r.t >= rows[-1].t - 0.5 and r.visual_closing_mps is not None]
    if (len(initial) >= 3 and len(final) >= 3 and rows[-1].t - rows[0].t >= 2
            and max(map(abs, initial)) < 1 and min(final) > 4):
        kind = "possible_lead_braking"
    match, supported = match_case(kind, params.ego_speed_kph, target, boxes, anchor.detections[anchor.lead])
    if kind == "possible_lead_braking":
        sim, note = None, "Lead deceleration and ego acceleration unavailable."
    elif not supported:
        sim, note = None, "No longitudinal projection. " + match["geometry"]
    else:
        sim, note = project(anchor, target, params, match["scenario_id"])
        if sim:
            # Compare two predictions on a shared time base. Neither is an observed brake signal.
            replay = next((t for t, trigger in onsets if trigger in {r.frame for r in rows}
                           and t >= anchor.t and not params.closing_offset_kph), None)
            onset = sim["simulation"]["metrics"]["brake_onset_s"]
            predicted = anchor.t + onset if onset is not None else None
            sim.update(replay_braking_s=replay, predicted_braking_s=predicted,
                       difference_s=round(predicted - replay, 4) if predicted is not None and replay is not None else None,
                       observed_braking_s=None)
    d = anchor.detections[anchor.lead]
    return RoadEvent(id="", kind=kind, track_id=d.track_id, label=d.label, frames=[r.frame for r in rows],
                     start_s=rows[0].t, end_s=rows[-1].t, anchor_s=anchor.t, anchor_frame=anchor.frame,
                     evidence=(f"Central track, apparent gap {rows[0].distance_m:g} to {rows[-1].distance_m:g} m. "
                               f"Median positive closure {speed:.2f} m/s. Minimum visual TTC {visual_ttc:.2f} s."),
                     **match, confidence="low", uncertainty=UNCERTAIN,
                     estimated_closure_mps=speed, estimated_min_ttc_s=visual_ttc,
                     simulation=sim, simulation_note=note)


def events_for(frames: list[VideoFrame], params: VideoParams,
               triggers: dict[float, int] | None = None) -> list[RoadEvent]:
    events, segment, people = [], [], {}
    onsets = []
    source = None
    for i, row in enumerate(frames):
        if triggers and row.t in triggers:
            source = frames[triggers[row.t]].frame
        if row.state == "braking" and (i == 0 or frames[i-1].state != "braking") and source is not None:
            onsets.append((row.t, source))
    interval = max(0.5, 1.6 / (params.sample_fps or 3))

    def flush():
        if event := _vehicle(segment, params, onsets):
            events.append(event)
        segment.clear()

    for index, row in enumerate(frames):
        for d in row.detections:
            if d.label == "person" and not d.clipped and d.track_id is not None and d.y + d.h >= 0.45:
                people.setdefault(d.track_id, []).append((index, row, d))
        lead = row.detections[row.lead] if row.lead is not None else None
        if (not lead or lead.clipped or row.distance_m is None or row.track_id is None
                or lead.label not in ("car", "truck", "bus", "motorcycle")
                or abs(lead.x + lead.w / 2 - 0.5) > 0.2 or lead.x <= 0 or lead.x + lead.w >= 0.99999):
            flush()
            continue
        if segment and (row.track_id != segment[-1].track_id or row.t - segment[-1].t > interval
                        or row.distance_m > segment[-1].distance_m * 1.1
                        or row.distance_m < segment[-1].distance_m * 0.65):
            flush()
        segment.append(row)
    flush()
    for key, positions in people.items():
        start = 0
        for idx, (index, last, end_box) in enumerate(positions):
            if idx:
                prev_index, prev, _ = positions[idx-1]
                if index != prev_index + 1 or not 0 < last.t - prev.t <= interval:
                    start = idx
            span = positions[max(start, idx - 10):idx + 1]
            _, first, box = span[0]
            x0, x1 = box.x + box.w / 2, end_box.x + end_box.w / 2
            if len(span) < 4 or abs(x0 - .5) < .23 or abs(x1 - .5) > .17 or last.t - first.t < .25:
                continue
            match, _ = match_case("person_entering_path", params.ego_speed_kph, None,
                                  [d for _, _, d in span], end_box)
            events.append(RoadEvent(id="", kind="person_entering_path", track_id=key, label="person",
                          frames=[r.frame for _, r, _ in span], start_s=first.t, end_s=last.t,
                          anchor_s=last.t, anchor_frame=last.frame, **match,
                          evidence=f"Person centre moved from {x0:.3f} to {x1:.3f} of image width.",
                          confidence="low", uncertainty=UNCERTAIN,
                          simulation_note="Metric crossing speed, width and longitudinal gap unavailable."))
            break
    events.sort(key=lambda e: (e.start_s, e.track_id))
    for i, event in enumerate(events, 1):
        event.id = f"E{i:03d}"
    return events
