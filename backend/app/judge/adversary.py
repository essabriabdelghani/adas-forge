"""Étape 6 — Agent adversaire : cherche activement où le système (pire cas) échoue.

Trois outils, tous déterministes (graine fixe) :
- risk_map       : grille vitesse ego × distance initiale → collision ? vitesse d'impact ?
- critical_gaps  : pour chaque vitesse, plus petite distance sans collision (dichotomie), comparée au minimum physique idéal
- worst_cases    : recherche aléatoire dans l'espace des scénarios, garde les pires impacts
"""
from __future__ import annotations

import random

from app.domain.models import RiskCell, RiskMap, Scenario, WorstCase
from app.judge.aeb_sim import simulate
from app.judge.dynamics import EPS, KPH

EGO_SPEEDS = list(range(20, 131, 10))
GAPS = list(range(10, 151, 10))
STEP_S = 0.01


def _sim(base: dict[str, float], ego: float, gap: float, obs: float):
    closing = (ego - obs) * KPH
    horizon = min(120.0, max(20.0, gap / closing + 10)) if closing > 0 else 20.0
    sc = Scenario(ego_speed_kph=ego, obstacle_distance_m=gap, obstacle_speed_kph=obs,
                  step_s=STEP_S, horizon_s=horizon, **base)
    return simulate(sc, record=False)


def critical_gaps(base: dict[str, float], obstacle_kph: float = 0.0) -> list[dict]:
    out = []
    decel = base.get("brake_decel_mps2", 8.0)
    for ego in EGO_SPEEDS:
        rel = max(0.0, (ego - obstacle_kph) * KPH)
        ideal = round(rel * rel / (2 * decel), 1)  # freinage instantané : limite physique
        if rel <= EPS:
            out.append({"ego_kph": ego, "min_safe_gap_m": 0.0, "ideal_gap_m": ideal})
            continue
        # Search only the immediate-request region. Beyond it the TTC policy
        # waits, so increasing the initial gap cannot buy earlier intervention.
        # Apply the strict-trigger margin in seconds, even at tiny closing speeds.
        lo, hi = 0.0, rel * (base.get("ttc_threshold_s", 1.6) - 1e-7)
        if not _sim(base, ego, hi, obstacle_kph).passed:
            out.append({"ego_kph": ego, "min_safe_gap_m": None, "ideal_gap_m": ideal})
            continue
        for _ in range(12):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if _sim(base, ego, mid, obstacle_kph).passed else (mid, hi)
        out.append({"ego_kph": ego, "min_safe_gap_m": hi, "ideal_gap_m": ideal})
    return out


def worst_cases(base: dict[str, float], limit: int = 5, samples: int = 200, seed: int = 42) -> list[WorstCase]:
    rng, found = random.Random(seed), []
    for _ in range(samples):
        ego = round(rng.uniform(30, 130))
        obs = round(rng.uniform(0, 0.6 * ego))
        gap = round(rng.uniform(8, 150))
        r = _sim(base, ego, gap, obs)
        if r.collided:
            found.append(WorstCase(scenario=r.scenario.model_copy(update={
                                       "id": f"adv-{len(found) + 1}", "name": f"Adversarial {ego}/{obs} km/h, gap {gap} m"}),
                                   impact_speed_kph=r.impact_speed_kph, metrics=r.metrics, checks=r.checks))
    found.sort(key=lambda w: w.impact_speed_kph, reverse=True)
    picked: list[WorstCase] = []
    for w in found:  # évite 5 variantes quasi identiques
        if all(abs(w.scenario.ego_speed_kph - p.scenario.ego_speed_kph) >= 8 for p in picked):
            picked.append(w)
        if len(picked) == limit:
            break
    return picked


def risk_map(base: dict[str, float], obstacle_kph: float = 0.0) -> RiskMap:
    cells = []
    for ego in EGO_SPEEDS:
        for gap in GAPS:
            r = _sim(base, ego, gap, obstacle_kph)
            cells.append(RiskCell(ego_kph=ego, gap_m=gap, outcome=r.outcome, horizon_s=r.horizon_s,
                                  scenario=r.scenario, checks=r.checks,
                                  collided=r.collided, impact_kph=r.impact_speed_kph, min_ttc_s=r.min_ttc_s))
    return RiskMap(step_s=STEP_S, obstacle_speed_kph=obstacle_kph, params=base, cells=cells,
                   critical_gaps=critical_gaps(base, obstacle_kph), worst=worst_cases(base))
