"""Étape 5 — Vérification : simule le système « pire cas » défini par les exigences sur toute la suite de scénarios."""
from __future__ import annotations

from app.domain.models import Requirement, ReqVerdict, ScenarioOutcome, SystemModel, VerificationReport
from app.judge.aeb_sim import SUITE, simulate
from app.judge.param_extractor import extract_worst_case


def run_suite_with(params: dict[str, float]) -> list[ScenarioOutcome]:
    out = []
    for sc in SUITE:
        r = simulate(sc.model_copy(update=params), record=False)
        out.append(ScenarioOutcome(scenario_id=sc.id, name=sc.name, passed=r.passed,
                                   impact_speed_kph=r.impact_speed_kph, min_ttc_s=r.min_ttc_s))
    return out


def verify(reqs: list[Requirement], model: SystemModel) -> VerificationReport:
    ex = extract_worst_case(reqs, model)
    outcomes = run_suite_with(ex.params)
    failed = [o for o in outcomes if not o.passed]
    contributing = {rid for ids in ex.sources.values() for rid in ids}

    suggestion, suggested = None, None
    if failed:
        base, t = ex.params["ttc_threshold_s"], round(ex.params["ttc_threshold_s"] + 0.1, 1)
        while t <= 4.0 and suggested is None:
            if all(o.passed for o in run_suite_with({**ex.params, "ttc_threshold_s": t})):
                suggested = t
            t = round(t + 0.1, 1)
        suggestion = (f"Raise the braking threshold from {base:g} s to at least {suggested:g} s so that every scenario passes "
                      "(then check the unwanted-braking trade-off)." if suggested else
                      "No braking threshold up to 4 s fixes it: the deceleration, delays or latency in the requirements are too weak.")

    desc = ", ".join(f"{k.replace('_', ' ')} {v:g}" for k, v in ex.params.items())
    verdicts, links = [], []
    for r in reqs:
        if r.id not in contributing:
            verdicts.append(ReqVerdict(req_id=r.id, status="not_simulable",
                                       detail="No braking, timing or deceleration value the simulator can use."))
            continue
        for o in outcomes:
            links.append({"scenario_id": o.scenario_id, "req_id": r.id, "passed": o.passed})
        if failed:
            verdicts.append(ReqVerdict(req_id=r.id, status="failed", scenario_ids=[o.scenario_id for o in failed],
                                       detail="Worst-case system (" + desc + ") collides in: "
                                       + ", ".join(f"{o.name} (impact {o.impact_speed_kph:.0f} km/h)" for o in failed)))
        else:
            verdicts.append(ReqVerdict(req_id=r.id, status="verified", detail=f"No collision in {len(outcomes)} scenarios."))
    return VerificationReport(params=ex.params, sources=ex.sources, assumed=ex.assumed, outcomes=outcomes, verdicts=verdicts,
                              links=links, all_passed=not failed, suggestion=suggestion, suggested_ttc_s=suggested)
