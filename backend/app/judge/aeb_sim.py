"""Étape 2 — Simulateur AEB cinématique 1D (le « juge » physique, sans LLM).

Modèle : le véhicule ego roule vers un obstacle (arrêté ou plus lent). Le capteur mesure la distance
et la vitesse relative avec un retard (`sensor_latency_s`). Si TTC < seuil, un freinage est demandé ;
la décélération s'applique après `actuation_delay_s`.
"""
from __future__ import annotations

import math
from collections import deque

from app.domain.models import Scenario, SimResult, SimSample

KPH = 1 / 3.6
TTC_CAP = 99.0


def _ttc(gap: float, closing: float) -> float:
    return min(TTC_CAP, gap / closing) if closing > 0.01 else TTC_CAP


def simulate(sc: Scenario, dt: float = 0.01, max_t: float = 20.0, sample_every: float = 0.05, record: bool = True) -> SimResult:
    v_ego, v_obs = sc.ego_speed_kph * KPH, sc.obstacle_speed_kph * KPH
    gap, t = sc.obstacle_distance_m, 0.0
    lag = max(1, round(sc.sensor_latency_s / dt))
    history: deque[tuple[float, float]] = deque([(gap, v_ego - v_obs)] * lag, maxlen=lag)
    brake_cmd_t: float | None = None
    min_ttc, collided, impact = TTC_CAP, False, 0.0
    samples: list[SimSample] = []
    next_sample = 0.0

    while t <= max_t:
        history.append((gap, v_ego - v_obs))
        seen_gap, seen_closing = history[0]  # mesure retardée
        if brake_cmd_t is None and _ttc(seen_gap, seen_closing) < sc.ttc_threshold_s and seen_closing > 0:
            brake_cmd_t = t
        braking = brake_cmd_t is not None and t >= brake_cmd_t + sc.actuation_delay_s
        true_ttc = _ttc(gap, v_ego - v_obs)
        min_ttc = min(min_ttc, true_ttc)
        if record and t >= next_sample:
            samples.append(SimSample(t=round(t, 3), gap_m=round(max(gap, 0), 3), ego_kph=round(v_ego / KPH, 2),
                                     obstacle_kph=round(v_obs / KPH, 2), ttc_s=round(true_ttc, 3), braking=braking))
            next_sample += sample_every
        if gap <= 0:
            collided, impact = True, max(0.0, (v_ego - v_obs) / KPH)
            break
        if v_ego <= v_obs + 1e-6 and braking:
            break  # vitesses égalisées, plus de risque de collision
        if braking:
            v_ego = max(0.0, v_ego - sc.brake_decel_mps2 * dt)
        gap += (v_obs - v_ego) * dt
        t += dt

    return SimResult(scenario=sc, collided=collided, impact_speed_kph=round(impact, 2),
                     min_ttc_s=round(min_ttc, 3) if not math.isinf(min_ttc) else TTC_CAP,
                     brake_start_s=round(brake_cmd_t, 3) if brake_cmd_t is not None else None,
                     passed=not collided, samples=samples)


# Suite de scénarios inspirée des familles Euro NCAP car-to-car (valeurs indicatives de démonstration).
SUITE = [
    Scenario(id="ccrs-30", name="Stationary target, 30 km/h", ego_speed_kph=30, obstacle_distance_m=40),
    Scenario(id="ccrs-50", name="Stationary target, 50 km/h", ego_speed_kph=50, obstacle_distance_m=60),
    Scenario(id="ccrm-50-20", name="Slower target 20 km/h, ego 50 km/h", ego_speed_kph=50, obstacle_speed_kph=20, obstacle_distance_m=45),
    Scenario(id="ccrs-80", name="Stationary target, 80 km/h", ego_speed_kph=80, obstacle_distance_m=70),
]


def run_suite(suite: list[Scenario] | None = None) -> list[SimResult]:
    return [simulate(s) for s in (suite or SUITE)]
