"""Run the system suite and separately evaluate supported requirement assertions."""
from __future__ import annotations

import re

from app.domain.models import Block, BlockKind, Requirement, ReqVerdict, Scenario, ScenarioOutcome, SystemModel, VerificationReport
from app.judge.aeb_sim import SUITE, simulate
from app.judge.param_extractor import extract_worst_case

STEP_S = 0.01
HORIZON_S = 20.0


def is_aeb_controller(block: Block) -> bool:
    return block.kind == BlockKind.controller and bool(
        re.search(r"\bAEB\b|\bautomatic emergency braking\b", f"{block.id} {block.label}", re.I))


class IncompleteSuiteError(RuntimeError):
    def __init__(self, outcomes: list[ScenarioOutcome]):
        super().__init__("Expected exactly one result for every AEB scenario.")
        self.evidence = {"expected_ids": [sc.id for sc in SUITE],
                         "partial_results": [o.model_dump(mode="json") for o in outcomes]}


def run_suite_with(params: dict[str, float]) -> list[ScenarioOutcome]:
    out = []
    for base in SUITE:
        sc = Scenario.model_validate({**base.model_dump(), **params})
        r = simulate(sc, dt=STEP_S, max_t=HORIZON_S, record=False)
        out.append(ScenarioOutcome(scenario=r.scenario, scenario_id=sc.id, name=sc.name, passed=r.passed,
                                   outcome=r.outcome, metrics=r.metrics, checks=r.checks,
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


def _trigger_threshold(req: Requirement, model: SystemModel) -> float | None:
    """Accept only a single fully understood predicate and its actual controller."""
    if req.verification != "simulation" or len(req.block_ids) != 1:
        return None
    block = model.block(req.block_ids[0])
    if not block or not is_aeb_controller(block):
        return None
    match = re.fullmatch(
        rf"The {re.escape(block.label)} shall request (?:emergency )?braking when the time-to-collision is below "
        r"(\d+(?:\.\d+)?) s(?: and the closing speed is positive)?\.?", req.text.strip(), re.I)
    return float(match.group(1)) if match else None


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


def verify(reqs: list[Requirement], model: SystemModel) -> VerificationReport:
    ex = extract_worst_case(reqs, model)
    outcomes = _checked_suite(ex.params)
    failed = [o for o in outcomes if not o.passed]
    suggestion, suggested = None, None
    if failed:
        base = ex.params["ttc_threshold_s"]
        t = round(base + 0.1, 1)
        while t <= 4.0 and suggested is None:
            if all(o.passed for o in _checked_suite({**ex.params, "ttc_threshold_s": t})):
                suggested = t
            t = round(t + 0.1, 1)
        suggestion = (f"Raise the braking threshold from {base:g} s to at least {suggested:g} s and check unwanted braking."
                      if suggested else "No threshold up to 4 s resolves these collisions. Review delays and deceleration.")

    verdicts, links = [], []
    for r in reqs:
        threshold = _trigger_threshold(r, model)
        tests = []
        if (threshold is not None and not ex.assumed and r.id in ex.sources["ttc_threshold_s"]
                and all(o.checks and all(c.passed for c in o.checks) for o in outcomes)):
            tests = [test for o in outcomes if (test := _check_trigger(r, threshold, o)) is not None]
        links.extend(tests)
        if any(not t["passed"] for t in tests):
            status, detail = "failed", "The simulated brake request missed the TTC timing criterion."
        elif tests and len(tests) == len(outcomes):
            status, detail = "verified", f"Brake request timing passed in {len(tests)} model scenarios (±{STEP_S:g} s)."
        elif tests:
            status = "incomplete"
            detail = f"Timing was observable in only {len(tests)} of {len(outcomes)} scenarios."
        else:
            status, detail = "not_simulable", "No complete requirement-level test. Parameter use alone provides no verdict."
        verdicts.append(ReqVerdict(req_id=r.id, requirement_uid=r.uid, version=r.version, status=status,
                                   detail=detail, scenario_ids=[t["scenario_id"] for t in tests]))
    return VerificationReport(params=ex.params, sources=ex.sources, assumed=ex.assumed, outcomes=outcomes,
                              step_s=STEP_S, horizon_s=HORIZON_S, verdicts=verdicts, links=links,
                              all_passed=bool(outcomes) and not failed, suggestion=suggestion, suggested_ttc_s=suggested)
