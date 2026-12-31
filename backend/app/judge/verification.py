"""Run the system suite and separately evaluate supported requirement assertions."""
from __future__ import annotations

from dataclasses import replace

from pydantic import ValidationError

from app.domain.models import Requirement, ReqVerdict, Scenario, ScenarioOutcome, SystemModel, VerificationReport
from app.judge.aeb_sim import SUITE, simulate
from app.judge.param_extractor import extract_worst_case, parse_clause

STEP_S = 0.01
HORIZON_S = 20.0


class IncompleteSuiteError(RuntimeError):
    def __init__(self, outcomes: list[ScenarioOutcome]):
        super().__init__("Expected exactly one result for every AEB scenario.")
        self.evidence = {"expected_ids": [sc.id for sc in SUITE],
                         "partial_results": [o.model_dump(mode="json") for o in outcomes]}


def run_suite_with(params: dict[str, float]) -> list[ScenarioOutcome]:
    out = []
    for base in SUITE:
        sc = Scenario.model_validate({**base.model_dump(), **params})
        r = simulate(sc, dt=STEP_S, max_t=HORIZON_S, sample_every=HORIZON_S)
        # Event samples include the end of the pressure ramp, even between ticks. Periodic samples add nothing here.
        # Keep only the first observed attainment. Never assume it from the input delay.
        reached = next((s.t for s in r.samples if s.braking and
                        -s.acceleration_mps2 >= sc.brake_decel_mps2 - 1e-9), None)
        out.append(ScenarioOutcome(scenario=r.scenario, scenario_id=sc.id, name=sc.name, passed=r.passed,
                                   outcome=r.outcome, metrics=r.metrics, decel_attained_s=reached, checks=r.checks,
                                   brake_request_s=r.brake_start_s, impact_speed_kph=r.impact_speed_kph,
                                   min_ttc_s=r.min_ttc_s))
    return out


def _checked_suite(params: dict[str, float]) -> list[ScenarioOutcome]:
    outcomes = run_suite_with(params)
    expected = {sc.id for sc in SUITE}
    actual = {o.scenario_id for o in outcomes if o.scenario_id == o.scenario.id}
    if not expected or len(outcomes) != len(SUITE) or len(actual) != len(outcomes) or actual != expected:
        raise IncompleteSuiteError(outcomes)
    return outcomes


def _check_trigger(req: Requirement, threshold: float, outcome: ScenarioOutcome) -> dict | None:
    # Before the first request the trajectory is unaccelerated. Compute the
    # threshold crossing analytically, independently of the simulator's buffer.
    sc = outcome.scenario
    closing = (sc.ego_speed_kph - sc.obstacle_speed_kph) / 3.6
    if closing <= 0 or sc.target != "vehicle" or sc.partial_lead_s:
        return None
    crossing = sc.obstacle_distance_m / closing - threshold
    expected = crossing + sc.sensor_latency_s + sc.reaction_time_s
    if crossing < 0 or expected > HORIZON_S:
        return None  # initial sensor history or time horizon prevents observation
    observed = outcome.brake_request_s
    return {"test": "aeb.ttc-request/v1", "scenario_id": sc.id, "req_id": req.id,
            "requirement_uid": req.uid, "version": req.version, "threshold_s": threshold,
            "expected_s": expected, "observed_s": observed, "tolerance_s": STEP_S,
            "passed": observed is not None and abs(observed - expected) <= STEP_S + 1e-9}


def _check_response(req, clause, outcome):
    metrics = outcome.metrics
    if not metrics or metrics.emergency_request_s is None or metrics.partial_request_s is not None:
        return None
    request = metrics.emergency_request_s
    row = {"scenario_id": outcome.scenario_id, "req_id": req.id, "requirement_uid": req.uid,
           "version": req.version, "tolerance_s": 0.0}
    if clause.kind == "warning":
        lead = request - metrics.warning_s if metrics.warning_s is not None else None
        minimum, = clause.values
        return dict(row, test="aeb.warning-lead/v1", expected_s=minimum, observed_s=lead,
                    passed=lead is not None and lead + 1e-9 >= minimum)
    if clause.kind == "actuator":
        onset, target, deadline = clause.values
        response = metrics.brake_response_s
        attained = outcome.decel_attained_s
        elapsed = attained - request if attained is not None else None
        # An early collision or stop can terminate observation before the deadline.
        if elapsed is None and metrics.duration_s < request + deadline - 1e-9:
            if response is None and metrics.duration_s < request + onset - 1e-9:
                return None
            if response is not None and response <= onset + 1e-9:
                return None
        return dict(row, test="aeb.actuator/v1", expected_s=deadline, observed_s=elapsed,
                    onset_limit_s=onset, observed_onset_s=response, target_mps2=target,
                    peak_mps2=metrics.peak_decel_mps2,
                    passed=(response is not None and 0 <= response <= onset + 1e-9 and
                            elapsed is not None and response <= elapsed + 1e-9 and elapsed <= deadline + 1e-9 and
                            outcome.scenario.brake_decel_mps2 == target and metrics.peak_decel_mps2 >= target - 1e-9))
    return None


def _stale_data_failures(rate_hz: float, params: dict[str, float]) -> list[str]:
    """Repeat the suite with fused data one full update interval old. Return the cases that fail."""
    delayed = {**params, "sensor_latency_s": round(params["sensor_latency_s"] + 1 / rate_hz, 9)}
    try:
        return [o.scenario_id for o in _checked_suite(delayed) if not o.passed]
    except ValidationError:
        return [s.id for s in SUITE]  # the total delay exceeds the range supported by the model


def _requirement_checks(clause, req, outcome):
    if clause.kind == "trigger":
        return _check_trigger(req, clause.values[0], outcome)
    return _check_response(req, clause, outcome)


def _threshold_problem(ttc: float, params: dict[str, float], clauses) -> str | None:
    """Explain why a candidate threshold cannot be recommended. None when every check still passes."""
    params = {**params, "ttc_threshold_s": ttc}
    outcomes = _checked_suite(params)
    if not all(o.passed for o in outcomes):
        return "collision"
    for req, clause in clauses:
        if clause.kind == "rate":
            if clause.values[0] > 0 and _stale_data_failures(clause.values[0], params):
                return req.id
        elif req.verification == "simulation" and clause.kind in ("trigger", "warning", "actuator"):
            if clause.kind == "trigger":
                clause = replace(clause, values=(ttc,))
            rows = [_requirement_checks(clause, req, o) for o in outcomes]
            if not all(row and row["passed"] for row in rows):
                return req.id
    return None


def verify(reqs: list[Requirement], model: SystemModel) -> VerificationReport:
    ex = extract_worst_case(reqs, model)
    outcomes = _checked_suite(ex.params)
    failed = [o for o in outcomes if not o.passed]
    suggestion, suggested = None, None
    clauses = [(r, clause) for r in reqs if (clause := parse_clause(r, model))]
    if failed:
        base = ex.params["ttc_threshold_s"]
        conflict = None
        t = round(base + 0.1, 1)
        while t <= 4.0 and suggested is None:
            problem = _threshold_problem(t, ex.params, clauses)
            if problem is None:
                suggested = t
            elif problem != "collision" and conflict is None:
                conflict = (t, problem)
            t = round(t + 0.1, 1)
        if suggested:
            suggestion = f"Raise the braking threshold from {base:g} s to at least {suggested:g} s and check unwanted braking."
        elif conflict:
            suggestion = (f"A {conflict[0]:g} s threshold avoids these collisions but {conflict[1]} then fails its own check. "
                          "Review delays, deceleration and warning lead together.")
        else:
            suggestion = "No threshold up to 4 s resolves these collisions. Review delays and deceleration."

    verdicts, links = [], []
    usable = not ex.assumed and all(o.checks and all(c.passed for c in o.checks) for o in outcomes)
    for r in reqs:
        clause = parse_clause(r, model)
        tests = []
        if usable and clause and r.verification == "simulation":
            for outcome in outcomes:
                if test := _requirement_checks(clause, r, outcome):
                    tests.append(test)
        links.extend(tests)
        label = {"trigger": "Brake request timing", "actuator": "Brake onset and deceleration attainment",
                 "warning": "Warning lead before request"}.get(clause.kind if clause else "", "Timing")
        if any(not t["passed"] for t in tests):
            status, detail = "failed", f"{label} failed in " + ", ".join(
                t["scenario_id"] for t in tests if not t["passed"]) + "."
        elif tests and len(tests) == len(outcomes):
            status, detail = "verified", f"{label} passed in {len(tests)} model scenarios."
        elif tests or (clause and clause.kind in ("trigger", "warning", "actuator") and r.verification == "simulation"):
            status = "incomplete"
            detail = f"{label} observable in only {len(tests)} of {len(outcomes)} scenarios."
        else:
            status, detail = "not_simulable", "No supported individual test. Review independently."
            if clause and clause.kind == "sensor":
                detail = (f"{clause.values[0]:g} m and {clause.values[1]:g} s are model inputs. "
                          "A synchronized range and latency test is required for this sensor.")
            if clause and clause.kind == "rate" and clause.values[0] > 0:
                interval = f"{1000 / clause.values[0]:g} ms"
                stale = _stale_data_failures(clause.values[0], ex.params) if usable and not failed else []
                if stale:
                    status = "failed"
                    detail = (f"Fused data can be {interval} old. With that extra delay the model fails in "
                              f"{', '.join(stale)}. Raise the update rate or the braking threshold.")
                else:
                    detail = f"Maximum update interval {interval}. No measured fusion update stream is available."
        verdicts.append(ReqVerdict(req_id=r.id, requirement_uid=r.uid, version=r.version, status=status,
                                   detail=detail, scenario_ids=[t["scenario_id"] for t in tests]))
    return VerificationReport(params=ex.params, sources=ex.sources, assumed=ex.assumed, outcomes=outcomes,
                              step_s=STEP_S, horizon_s=HORIZON_S, verdicts=verdicts, links=links,
                              all_passed=bool(outcomes) and not failed, suggestion=suggestion, suggested_ttc_s=suggested)
