# P0.2 longitudinal AEB simulation

The `aeb-longitudinal/v2` solver runs engineering experiments on one ego vehicle and one target. Its validation checks test the implementation against the declared model. The parameters are illustrative and have no vehicle-specific calibration. This software cannot certify a vehicle, satisfy a regulatory protocol on its own or control road hardware.

## Run and inspect

In **Verification → Simulator**, select a scenario or adjust the inputs. Select **Compare all presets** to run the twelve configurations. A row opens its saved samples. Select a phase or a point on a plot to seek all three curves and the road replay together. The road display is schematic. Read positions, gap, pressure and force from the numerical displays. Use **Evidence JSON** to download the recorded inputs and outputs.

From `backend`, a minimal deterministic run is

```python
from app.domain.simulation import Scenario
from app.judge.aeb_sim import simulate

scenario = Scenario(ego_speed_mps=20, obstacle_distance_m=48, ttc_threshold_s=4,
                    sensor_latency_s=0, actuation_delay_s=0, pressure_rise_s=0)
result = simulate(scenario)
print(result.metrics.stopping_distance_m, result.metrics.stopping_time_s)
```

On the level road this case requests 8 m/s² immediately, giving 25 m and 2.5 s. The default scenario uses a pressure ramp, so the instantaneous analytical result applies only to the explicitly configured case.

## Coordinates and equations

Use metres, seconds, newtons and kilograms internally. Input speeds in km/h are divided by 3.6. The API also accepts `ego_speed_mps` and rejects inconsistent dual-unit inputs. The ego front starts at zero. A lead rear bumper or the pedestrian crossing plane starts at the specified gap. Gap is target position minus ego position. Positive relative speed means closing.

For grade in percent, positive uphill, the solver uses the following equations.

```text
θ = atan(grade_pct / 100)
g = 9.81 m/s²
N = m g cos(θ)
F_available = min(F_hardware, μ N)
F_full = min(m a_requested, F_available)
F_brake(t) = p(t) F_full
a(t) = −F_brake(t) / m − g sin(θ)
```

Cruise maintains the initial speed and compensates grade before brake actuation. After actuation propulsion is removed. The actuator uses normalized pressure p between zero and one. The rise time is the time from zero to full pressure at a constant slew rate. Partial braking limits pressure to a fraction of the full effort. Emergency braking continues from any existing pressure. Zero rise time means a step. Tire grip and the hardware force limit remain independent of the commanded deceleration. Mass lengthens stops under a fixed hardware force cap. It cancels out of the grip-limited deceleration.

The solver samples perception every `step_s` and splits motion at actuator transitions, ramp saturation, lead braking, lead stop, lane entry and exit. Within each interval it uses midpoint force and constant-acceleration kinematics.

```text
x₁ = x₀ + v₀ h + a h² / 2
v₁ = v₀ + a h
gap(h) = gap₀ − closing₀ h − (a_ego − a_target) h² / 2
```

The first in-interval root gives contact time and the relative impact speed. Zero gap counts as contact, including tangency. The stop interval is shortened to avoid reverse motion. The solver tracks interior closest approach and stops at speed matching for a constant-speed moving target. A braking lead instead follows its prescribed deceleration through standstill. Midpoint integration approximates pressure ramps. For constant pressure the segment solution is analytical. Replays store event samples and periodic samples, nominally every 50 ms. Reducing the replay sampling frequency does not change dynamics.

The distinction between reaction distance and braking distance follows the [FHWA discussion of stopping distance](https://www.fhwa.dot.gov/publications/research/safety/humanfac/04145/04145.pdf#page=44). The [FHWA traffic flow theory reference](https://www.fhwa.dot.gov/publications/research/operations/tft/chap3.pdf#page=23) discusses friction and grade. The preset values and control policy are project assumptions.

## Sensing and commands

1. The noise-free sensor samples range and relative speed when the obstacle is in the path and within the configured range. There is no observation history before time zero. Detection time refers to acquisition.
2. For positive closing speed, instantaneous TTC equals gap divided by closing speed. Otherwise TTC is undefined. Legacy numeric sample fields use a 99 s display cap. Control uses uncapped values. Detection TTC is null without a finite estimate.
3. Warning and partial thresholds equal emergency TTC plus the respective lead times. Zero lead disables that stage. A threshold is crossed on the first sample strictly below it. Warning is delivered after sensor latency. Brake requests also incur `reaction_time_s`, an additional system or operator delay. Actuation starts after `actuation_delay_s`.
4. The simplified controller latches requests for this encounter. It does not implement brake release, steering or driver override. Brake onset is the start of the first interval with nonzero modeled force. The reported response time runs from the first braking request to that onset.
5. A pedestrian moves perpendicular to the lane. Occupancy spans the half-open interval from `crossing_start_s` through entry plus `crossing_width_m / pedestrian_speed_mps`. The sensor sees the pedestrian only while in the corridor. The controller suppresses intervention when the constant-speed projection would arrive after clearance. The model treats the ego front as a point. Gap in this case is longitudinal distance to the crossing plane, with no body-envelope or side-impact calculation.

## Results and evidence

A resolved outcome is collision, standstill, matched speed, non-closing motion or a cleared crossing. A horizon expiry is inconclusive and cannot pass. Peak deceleration includes grade. Travelled distance spans the entire simulated encounter. Braking distance starts at force onset and ends at termination, including truncated braking on impact. Time and distance to standstill are null unless the car actually stops. Relative impact speed and final ego speed differ for a moving lead. Minimum gap is measured over the trajectory and can differ from final clearance.

The unbraked baseline solves contact against the same target trajectory over the same horizon at constant ego speed. When the baseline has a positive relative impact speed and the AEB encounter is resolved, effectiveness is 100 times the reduction in relative impact speed divided by that baseline speed. It is undefined without a baseline impact or with an unresolved AEB encounter. This metric says nothing about injury probability.

Five recorded checks cover force bounds, integrated velocity balance, contact geometry, request-to-force delay and resolution. A physically consistent collision can pass consistency checks while failing the scenario. The brake request timing oracle remains independent of collision outcome and applies only to the four constant-motion acceptance cases without partial braking. This prevents claims about unsupported requirements.

| API | Purpose |
| --- | --- |
| `GET /api/simulate/scenarios` | Fully specified comparison presets, without executing them |
| `POST /api/simulate` | Run and store one scenario, including custom inputs |
| `POST /api/simulate/preview` | Compute an overview replay without writing history |
| `GET /api/simulate/suite` | Preview the presets without writing history |
| `POST /api/simulate/suite` | Execute the twelve presets and store their results together |
| `GET /api/simulations` | Latest 50 interactive execution summaries |
| `GET /api/simulations/{id}` | Exact stored samples, metrics, configuration, checks and execution metadata |
| `GET /api/runs/{id}/history` | Revision-bound validation and acceptance results with evidence timestamps |

`engineering.db` adds the `simulations` table with UUID, Unix execution timestamp, scenario ID, model version, outcome and JSON payload. The solver returns deterministic values. IDs and wall-clock timestamps are assigned at the persistence boundary so identical engineering evidence can be compared during approval. Re-execution creates a new record. Archived results preserve their original version. Replaying an old scenario with newer code may produce different numbers. Interactive runs never change an approved revision. There is no automatic pruning or access control on these records.

The risk map uses the same integrator. Each cell includes the effective scenario and checks. The horizon extends for distant targets up to 120 s. Critical-gap bisection estimates the boundary for immediate intervention, with the dashed curve showing the ideal constant-deceleration distance. The seeded adversarial search records retained counterexamples. Video estimates use the same solver for a separate illustrative counterfactual. The video tracking controller still operates at video frame times.

## Recorded comparison

Default inputs, 10 ms physics step, 20 s horizon. Values rounded for display. A dash in the last column denotes no impact.

| Preset | Outcome | Minimum gap (m) | Relative impact (km/h) |
| --- | --- | ---: | ---: |
| ccrs-30 | Stopped | 6.01 | — |
| ccrs-50 | Stopped | 5.18 | — |
| ccrm-50-20 | Speed matched | 6.01 | — |
| ccrs-80 | Collision | 0 | 26.14 |
| lead-brakes | Collision | 0 | 42.21 |
| crossing | Stopped | 6.19 | — |
| wet | Collision | 0 | 59.97 |
| loaded | Collision | 0 | 50.89 |
| delayed | Collision | 0 | 32.95 |
| motorway | Stopped | 9.27 | — |
| descent | Collision | 0 | 35.89 |
| parallel | Non-closing | 40.00 | — |

Only the first four case definitions form the approval suite and use the parameters extracted from the revision. The comparison presets have their own parameters. Some stress cases intentionally expose limitations. They do not represent a real-world success rate.

## Verification and limitations

Run `python -m pytest -q` from `backend`. The analytical tests cover v²/(2a), v/a, linear pressure buildup, grade, force saturation, delayed travel, relative impact velocity, target braking and crossing occupancy. The regression suite checks every preset again at a 5 ms step. In the recorded run, outcomes stayed the same, with maximum absolute differences of 0.070 m travelled and 0.445 km/h relative impact speed after rounding upward. The thresholds in the test are specific to these presets. A marginal case can change outcome as the sensing interval changes.

No wheel dynamics, tire slip curve, ABS cycle, load transfer, aerodynamic drag, rolling resistance, localization errors, sensor noise, occlusion model or lateral steering is simulated. The lead deceleration is prescribed independently of ego friction. The pedestrian model uses known crossing speed and occupancy. The controller does not predict a lead's future braking. Measurements and acceptance criteria require independent calibration and validation before any use beyond simulation.

## P0.2 file inventory

| Directory | New files | Updated files |
| --- | --- | --- |
| `backend/app/domain` | `simulation.py` | `models.py` |
| `backend/app/judge` | `aeb_control.py`, `dynamics.py` | `aeb_sim.py`, `adversary.py`, `verification.py` |
| `backend/app` | — | `api/routes.py`, `engineering.py`, `graph/builder.py`, `vision/analyzer.py` |
| `backend/tests` | `test_aeb_physics.py` | `test_api.py`, `test_review_history.py`, `test_verification.py` |
| `frontend/src` | — | `App.tsx`, `api.ts`, `types.ts`, `pages/OverviewPage.tsx`, `pages/VideoPage.tsx` |
| `frontend/src/components` | — | `RiskMapPanel.tsx`, `RoadScene.tsx`, `SimExplainer.tsx`, `SimulationPanel.tsx`, `VerificationPanel.tsx` |
| `docs` | `aeb-physics.md` | `architecture.md`, `diagrams/05_data_model.mmd`, `engineering-history.md`, `ui-ux-design.md` |
| Repository root | — | `README.md` |
