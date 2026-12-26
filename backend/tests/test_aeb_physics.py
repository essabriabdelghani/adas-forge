"""Independent longitudinal benchmarks and boundary cases. Quantities in SI unless labelled."""
import math

import pytest
from pydantic import ValidationError

from app.domain.simulation import MODEL_VERSION, Scenario
from app.judge.aeb_sim import ENGINEERING_SUITE, run_suite, simulate
from app.judge.dynamics import contact_time, force_limits


def immediate(**changes):
    # 20 m/s, constant 8 m/s², TTC strictly below the threshold at detection.
    return Scenario(**{"ego_speed_kph": 72, "obstacle_distance_m": 48, "ttc_threshold_s": 4,
                       "sensor_latency_s": 0, "actuation_delay_s": 0, "pressure_rise_s": 0, **changes})


def test_analytical_constant_braking_and_delays():
    for dt in [0.1, 0.01, 0.007]:
        r = simulate(immediate(sensor_latency_s=0.113, reaction_time_s=0.22, actuation_delay_s=0.123), dt=dt)
        m = r.metrics
        assert r.passed and m.initial_speed_mps == 20
        assert r.brake_start_s == pytest.approx(0.333)
        assert m.brake_response_s == pytest.approx(0.123)
        assert m.braking_distance_m == pytest.approx(20**2 / (2 * 8))
        assert m.stopping_distance_m == pytest.approx(20 * 0.456 + 25)
        assert m.stopping_time_s == pytest.approx(0.456 + 20 / 8)
        assert m.min_gap_m == pytest.approx(48 - m.stopping_distance_m)
        assert m.final_speed_kph == pytest.approx(0) and m.effectiveness_pct == 100
        assert r.samples[-1].t == m.duration_s


def test_pressure_ramp_matches_integrated_linear_force():
    rise = 0.4
    expected = 20 * rise - 8 * rise**2 / 6 + (20 - 8 * rise / 2)**2 / 16
    coarse, fine = [simulate(immediate(pressure_rise_s=rise), dt=dt) for dt in (0.05, 0.005)]
    assert abs(fine.metrics.distance_m - expected) < abs(coarse.metrics.distance_m - expected)
    assert fine.metrics.distance_m == pytest.approx(expected, abs=0.0001)
    assert fine.metrics.stopping_time_s == pytest.approx(2.7)
    assert max(p.pressure for p in fine.samples) == 1
    assert any(0 < p.pressure < 1 for p in fine.samples)


def test_speed_mass_latency_friction_and_grade():
    def distance(**params):
        r = simulate(immediate(**params))
        assert r.passed
        return r.metrics.stopping_distance_m
    assert distance(ego_speed_kph=54) < distance() < distance(ego_speed_kph=90)
    assert distance(sensor_latency_s=0.35) - distance() == pytest.approx(7)
    assert distance(grade_pct=8) < distance() < distance(grade_pct=-8)
    assert distance(friction_mu=0.6) == pytest.approx(20**2 / (2 * 0.6 * 9.81))
    assert distance(mass_kg=2500) > distance(mass_kg=1500)
    assert distance(mass_kg=2500, friction_mu=0.6) == pytest.approx(distance(friction_mu=0.6))
    force, grade_acc = force_limits(immediate(grade_pct=10, friction_mu=0.5))
    assert force == pytest.approx(1500 * 9.81 * 0.5 / math.sqrt(1.01))
    assert grade_acc == pytest.approx(9.81 * 0.1 / math.sqrt(1.01))


def test_relative_impact_and_zero_grip():
    r = simulate(immediate(obstacle_speed_kph=36, obstacle_distance_m=4), dt=0.1)
    relative = math.sqrt(10**2 - 2 * 8 * 4)
    assert r.collided and not r.passed
    assert r.impact_speed_kph == pytest.approx(3.6 * relative)
    assert r.metrics.final_speed_kph == pytest.approx(36 + 3.6 * relative)
    assert r.metrics.effectiveness_pct == pytest.approx(40)
    assert r.samples[-1].gap_m == pytest.approx(0, abs=1e-8)
    assert r.metrics.stopping_time_s is None and r.metrics.stopping_distance_m is None
    skid = simulate(immediate(friction_mu=0))
    assert skid.metrics.peak_brake_force_n == 0 and skid.metrics.brake_onset_s is None
    assert skid.collided and skid.metrics.effectiveness_pct == 0


def test_contact_and_no_risk_boundaries():
    assert contact_time(25, 20, -8, 3) == pytest.approx(2.5)
    assert contact_time(25.01, 20, -8, 3) is None
    assert simulate(immediate(obstacle_distance_m=25)).collided
    assert simulate(immediate(obstacle_distance_m=25.01)).passed
    assert simulate(immediate(obstacle_distance_m=0)).collided
    for speed in [72, 80]:
        r = simulate(immediate(obstacle_speed_kph=speed))
        assert r.passed and r.brake_start_s is None and r.metrics.detection_ttc_s is None
        assert r.metrics.effectiveness_pct is None and r.outcome == "non_closing"
    r = simulate(immediate(sensor_range_m=1), max_t=0.5)
    assert r.outcome == "horizon" and not r.collided and not r.passed
    assert r.metrics.detection_s is None and r.samples[-1].t == 0.5


def test_occupancy_and_unobserved_threat():
    for start, expected in [(0, "cleared"), (1.5, "collision"), (3, "cleared")]:
        r = simulate(immediate(target="pedestrian", crossing_start_s=start, crossing_width_m=2,
                               pedestrian_speed_mps=1.5, sensor_latency_s=1))
        assert r.outcome == expected and r.metrics.baseline_collision == r.collided
        assert r.brake_start_s is None
    late = simulate(immediate(obstacle_distance_m=3, sensor_latency_s=0.2))
    assert late.collided and late.brake_start_s is None and late.metrics.braking_distance_m == 0
    assert late.metrics.duration_s == pytest.approx(0.15)


def test_lane_target_brakes_before_collision():
    sc = immediate(target="braking_vehicle", obstacle_speed_kph=72, lead_brake_s=1,
                   lead_decel_mps2=5, obstacle_distance_m=10, max_brake_force_n=0)
    r = simulate(sc)
    assert r.metrics.detection_ttc_s is None
    assert r.collided and r.metrics.duration_s == pytest.approx(1 + math.sqrt(2 * 10 / 5))
    assert r.impact_speed_kph == pytest.approx(36)
    assert r.metrics.baseline_impact_kph == pytest.approx(36)


def test_stages_sensor_range_and_reproducibility():
    sc = Scenario(ego_speed_mps=20, obstacle_distance_m=100, sensor_range_m=70,
                  warning_lead_s=1.2, partial_lead_s=0.6, ttc_threshold_s=2.0)
    r = simulate(sc)
    assert r == simulate(sc)
    assert r.metrics == simulate(sc, record=False).metrics
    assert r.metrics.detection_s == 1.5 and r.metrics.detection_ttc_s == pytest.approx(3.5)
    assert r.metrics.warning_s < r.metrics.partial_request_s < r.metrics.emergency_request_s
    assert {s.phase for s in r.samples} == {"monitoring", "warning", "partial", "emergency"}
    assert all(a.t < b.t and a.ego_x_m <= b.ego_x_m for a, b in zip(r.samples, r.samples[1:]))


def test_engineering_suite_and_scenario_regressions():
    results = run_suite()
    assert len(results) == len({r.scenario.id for r in results}) == len(ENGINEERING_SUITE)
    for r in results:
        assert r.simulator == MODEL_VERSION and all(c.passed for c in r.checks)
        assert r.metrics.peak_brake_force_n <= r.metrics.available_brake_force_n
        assert all(0 <= s.pressure <= 1 and s.ego_kph >= 0 for s in r.samples)
        assert r.passed == (r.scenario.id in {"ccrs-30", "ccrs-50", "ccrm-50-20", "crossing", "motorway", "parallel"})
        assert r == simulate(Scenario.model_validate_json(r.scenario.model_dump_json()))
        fine = simulate(r.scenario, dt=0.005, record=False)
        assert fine.outcome == r.outcome
        assert abs(fine.metrics.distance_m - r.metrics.distance_m) < 0.1
        assert abs(fine.impact_speed_kph - r.impact_speed_kph) < 0.5


@pytest.mark.parametrize("patch", [
    {"mass_kg": 0}, {"grade_pct": float("nan")}, {"sensor_latency_s": -1},
    {"friction_mu": -0.1}, {"max_brake_force_n": -2}, {"step_s": 0}, {"horizon_s": math.inf},
    {"target": "braking_vehicle"}, {"target": "pedestrian", "obstacle_speed_kph": 10},
    {"ego_speed_mps": 5, "ego_speed_kph": 30}, {"partial_lead_s": 2}, {"unknown_unit": 1},
])
def test_invalid_scenarios_are_rejected(patch):
    with pytest.raises(ValidationError):
        Scenario(**patch)


def test_invalid_solver_overrides_are_rejected():
    for args in ({"dt": 0}, {"dt": float("nan")}, {"max_t": -1}, {"sample_every": 0}):
        with pytest.raises(ValueError):
            simulate(Scenario(), **args)
