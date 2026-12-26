"""Deterministic longitudinal AEB. See docs/aeb-physics.md for scope and units."""
from __future__ import annotations

import math

from app.domain.simulation import Metrics, Outcome, PhysicsCheck, Scenario, SimResult, SimSample
from app.judge.aeb_control import Controller, ttc
from app.judge.dynamics import EPS, KPH, Target, contact_time, force_limits

TTC_CAP = 99.0  # legacy display sentinel, never used in control decisions


def simulate(sc: Scenario, dt: float | None = None, max_t: float | None = None,
             sample_every: float = 0.05, record: bool = True) -> SimResult:
    """Sample the sensor at fixed ticks. Split motion at actuator and target events."""
    sc = Scenario.model_validate(sc.model_copy(update={
        "step_s": sc.step_s if dt is None else dt, "horizon_s": sc.horizon_s if max_t is None else max_t}))
    dt, horizon = sc.step_s, sc.horizon_s
    if not math.isfinite(sample_every) or sample_every <= 0:
        raise ValueError("Sample interval must be finite and positive")
    target, controller = Target.from_scenario(sc), Controller(sc)
    available, grade = force_limits(sc)
    full_force = min(available, sc.mass_kg * sc.brake_decel_mps2)
    v0 = v = sc.ego_speed_kph * KPH
    t = x = peak_force = peak_decel = delta_v = 0.0
    min_gap, min_ttc = sc.obstacle_distance_m, math.inf
    onset = brake_x = None
    outcome: Outcome | None = None
    samples: list[SimSample] = []
    tick, next_sample = 0, 0.0
    events = sorted({target.brake, target.stop, target.entry, target.exit, horizon}, reverse=True)

    def capture() -> None:
        nonlocal next_sample
        ox, ov, _ = target.at(t)
        gap = max(0.0, ox - x)
        in_path = target.entry <= t < target.exit
        fraction = controller.pressure(t)
        force = fraction * full_force
        acc = -force / sc.mass_kg - grade if t + EPS >= min(controller.partial_on, controller.emergency_on) else 0.0
        lateral = ((t - target.entry) * sc.pedestrian_speed_mps - sc.crossing_width_m / 2
                   if sc.target == "pedestrian" else None)
        data = SimSample(t=t, gap_m=gap, ego_kph=v / KPH, obstacle_kph=ov / KPH,
                         ego_x_m=x, obstacle_x_m=ox, target_in_path=in_path, lateral_m=lateral,
                         ttc_s=min(TTC_CAP, ttc(gap, v - ov)) if in_path else TTC_CAP, braking=force > 0,
                         phase=controller.phase(t), acceleration_mps2=acc, pressure=fraction, brake_force_n=force)
        if samples and abs(samples[-1].t - t) <= EPS:
            samples[-1] = data
        else:
            samples.append(data)
        if t >= next_sample - EPS:
            next_sample = (math.floor((t + EPS) / sample_every) + 1) * sample_every

    while outcome is None:
        ox, ov, oa = target.at(t)
        gap, closing = ox - x, v - ov
        in_path = target.entry <= t < target.exit
        if in_path:
            min_ttc = min(min_ttc, ttc(gap, closing))
        event = False
        if t >= tick * dt - EPS:
            tick += 1
            if in_path and controller.emergency == math.inf:
                previous = (controller.warning, controller.partial, controller.emergency)
                controller.observe(t, gap, closing, target.exit)
                if previous != (controller.warning, controller.partial, controller.emergency):
                    events = sorted(set(events).union(controller.boundaries()), reverse=True)
                event = controller.detection == t
        while events and events[-1] <= t + EPS:
            events.pop()
            event = True
        if gap <= EPS:
            outcome = "collision" if in_path else "cleared"
        elif v <= EPS:
            outcome = "stopped"
        elif t >= target.exit:
            outcome = "cleared"
        elif not math.isfinite(target.brake) and closing <= EPS:
            outcome = "non_closing" if t == 0 else "speed_matched"
        elif t >= horizon - EPS:
            outcome = "horizon"
        if record and (event or outcome or t >= next_sample - EPS):
            capture()
        if outcome:
            break

        end = min(tick * dt, events[-1])
        h = end - t
        # Cruise holds the initial speed until actuation. Afterwards propulsion is cut.
        active = t + EPS >= min(controller.partial_on, controller.emergency_on)
        force = full_force * controller.pressure(t + h / 2) if active else 0.0
        acc = -force / sc.mass_kg - grade if active else 0.0
        if force > 0 and onset is None:
            onset, brake_x = t, x
        if acc < 0:
            h = min(h, -v / acc)
        rel_acc = acc - oa
        if closing > EPS and rel_acc < 0 and not math.isfinite(target.brake):
            h = min(h, -closing / rel_acc)
        contact = contact_time(gap, closing, rel_acc, h)
        if contact is not None:
            h = contact
        # Include the interior closest approach even if the target brakes again later.
        closest = min(h, max(0.0, -closing / rel_acc)) if rel_acc < 0 else h
        min_gap = max(0.0, min(min_gap, gap - closing * closest - rel_acc * closest**2 / 2))
        if active:
            x += v * h + 0.5 * acc * h**2
        else:
            x = v0 * (t + h)  # exact cruise avoids accumulating range threshold error
        v = max(0.0, v + acc * h)
        delta_v += acc * h
        t = end if abs(t + h - end) < EPS else t + h
        if active:
            peak_force = max(peak_force, full_force * controller.pressure(t if sc.pressure_rise_s else t - h / 2))
            peak_decel = max(peak_decel, peak_force / sc.mass_kg + grade)
        if contact is not None:
            outcome = "collision" if target.entry - EPS <= t < target.exit - EPS else "cleared"
            if record:
                capture()

    collided = outcome == "collision"
    ox, ov, _ = target.at(t)
    impact = max(0.0, v - ov) / KPH if collided else 0.0
    if collided:
        min_gap = min_ttc = 0.0
    baseline, reference = target.baseline(v0, horizon)
    reduction = reference - impact if baseline and outcome != "horizon" else None

    def reached(instant: float) -> float | None:
        return instant if instant <= t + EPS else None

    first_request = reached(min(controller.partial, controller.emergency))
    metrics = Metrics(
        initial_speed_mps=v0, initial_speed_kph=sc.ego_speed_kph,
        detection_s=reached(controller.detection),
        detection_ttc_s=controller.detection_ttc if math.isfinite(controller.detection_ttc) else None,
        warning_s=reached(controller.warning), partial_request_s=reached(controller.partial),
        emergency_request_s=reached(controller.emergency), brake_onset_s=onset,
        brake_response_s=onset - first_request if onset is not None and first_request is not None else None,
        peak_decel_mps2=peak_decel, available_brake_force_n=available, peak_brake_force_n=peak_force,
        min_gap_m=min_gap, remaining_gap_m=0.0 if collided else max(0.0, ox - x), distance_m=x,
        braking_distance_m=x - brake_x if brake_x is not None else 0.0,
        stopping_distance_m=x if outcome == "stopped" else None,
        stopping_time_s=t if outcome == "stopped" else None, duration_s=t, final_speed_kph=v / KPH,
        baseline_collision=baseline, baseline_impact_kph=reference, impact_reduction_kph=reduction,
        effectiveness_pct=100 * reduction / reference if reduction is not None and reference > EPS else None)
    checks = [
        PhysicsCheck(rule="force_limit", passed=0 <= peak_force <= available + EPS),
        PhysicsCheck(rule="velocity_balance", passed=math.isclose(v, v0 + delta_v, abs_tol=1e-7)),
        PhysicsCheck(rule="contact_geometry", passed=not collided or abs(ox - x) < 1e-6),
        PhysicsCheck(rule="actuation_delay", passed=onset is None or (first_request is not None
                     and abs(onset - first_request - sc.actuation_delay_s) < 1e-7)),
        PhysicsCheck(rule="resolved", passed=outcome != "horizon"),
    ]
    return SimResult(scenario=sc, step_s=dt, horizon_s=horizon, sample_every_s=sample_every,
                     outcome=outcome, collided=collided, impact_speed_kph=impact,
                     min_ttc_s=min(min_ttc, TTC_CAP), brake_start_s=first_request,
                     passed=not collided and all(c.passed for c in checks),
                     metrics=metrics, checks=checks, samples=samples)

# The four P0.1 acceptance cases retain their IDs and independent timing oracle.
SUITE = [
    Scenario(id="ccrs-30", name="Stationary target, 30 km/h", ego_speed_kph=30, obstacle_distance_m=40),
    Scenario(id="ccrs-50", name="Stationary target, 50 km/h", ego_speed_kph=50, obstacle_distance_m=60),
    Scenario(id="ccrm-50-20", name="Slower target 20 km/h, ego 50 km/h", ego_speed_kph=50, obstacle_speed_kph=20, obstacle_distance_m=45),
    Scenario(id="ccrs-80", name="Stationary target, 80 km/h", ego_speed_kph=80, obstacle_distance_m=70),
]

ENGINEERING_SUITE = [
    *SUITE,
    Scenario(id="lead-brakes", name="Lead brakes at 1 s", target="braking_vehicle",
             ego_speed_kph=72, obstacle_speed_kph=72, obstacle_distance_m=24, lead_decel_mps2=7),
    Scenario(id="crossing", name="Pedestrian crossing", target="pedestrian", ego_speed_kph=40,
             obstacle_distance_m=30, crossing_start_s=1.1, pedestrian_speed_mps=1.3, partial_lead_s=0.5),
    Scenario(id="wet", name="Wet road", ego_speed_kph=80, obstacle_distance_m=70, friction_mu=0.4),
    Scenario(id="loaded", name="Force-limited load", ego_speed_kph=80, obstacle_distance_m=70, mass_kg=3000),
    Scenario(id="delayed", name="Slow response", obstacle_distance_m=60, sensor_latency_s=0.35,
             reaction_time_s=0.25, actuation_delay_s=0.4),
    Scenario(id="motorway", name="High speed · staged", ego_speed_kph=120, obstacle_distance_m=120,
             partial_lead_s=0.8, warning_lead_s=1.4, ttc_threshold_s=2.5),
    Scenario(id="descent", name="Downhill · 8%", grade_pct=-8, ego_speed_kph=80, obstacle_distance_m=70),
    Scenario(id="parallel", name="Matched speeds", ego_speed_kph=60, obstacle_speed_kph=60),
]


def run_suite(suite: list[Scenario] | None = None) -> list[SimResult]:
    return [simulate(s) for s in (ENGINEERING_SUITE if suite is None else suite)]
