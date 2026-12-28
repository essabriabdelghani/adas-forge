# P0.4.4 | Physical measurement and scenario evidence

28 December 2026 · [Evidence audit](p04_4-data-readiness.md) · [Ground truth design](p04_4-ground-truth-design.md) · [Decision](p04_4-acceptance.md)

**No local clip supports a physically verified AEB intervention.** The verified software can trace how an experimental request arose. The first missing independent link is the identity and motion of the actual conflict actor. No clip has synchronized physical trigger and brake-response measurements.

## Evidence classes

Classify each value separately, with unit, time, coordinate frame, reference point, provenance, uncertainty, quality flag and a reason for any absence. Never fill a missing field from an illustrative scenario.

| Class | Evidence here | Permitted interpretation |
|---|---|---|
| Recorded or annotated | Encoded images, frame indices, presentation clock, binary clip labels and annotated alert/event times | Image observations and benchmark anchors. Annotation times are dataset labels. No physical intervention channel is recorded. |
| Estimated | Tiny scores and boxes, track association, apparent expansion, image offset and forecasts | Algorithm outputs. A score is uncalibrated. A normalized width or optical rate gives no direct SI measurement of closing speed. |
| Configured or assumed | Draft reference horizon 1.8 s, sensor delay .10 s and actuator delay .15 s. Historical assumed ego speed 50 km/h and horizontal field of view 120° | Configuration provenance only. The P0.4.3 comparator excludes the historical speed and field of view. |
| Simulated | Delayed optical replay onset and separately archived longitudinal sensitivity results | Consequences of configured logic or a model. No P0.4.4 video simulation was run. |
| Unavailable | Vehicle-specific calibration, actual road-plane gap, synchronized ego and target states, confirmed path occupancy, warning and brake signals, friction and impact reference | Retain null plus a missing-evidence reason. No measured physical TTC, deceleration, collision avoidance or compliance verdict. |

A future calibrated range sensor provides a measurement with error. Pose from localization, projected boxes, differentiated velocities and TTC computed from those inputs remain derived estimates. A reference can be independent without being exact.

## Required acquisition and quality checks

| Channel | Required evidence | Reject or withhold when |
|---|---|---|
| Time | Original hardware time, exposure start and duration, readout direction, sensor publication, controller receipt, command, actuator receipt and response. Map clocks to a common epoch with offset, drift, jitter and residuals. | Only a video clock is present, ordering is ambiguous, synchronization has drifted or a dropped interval spans the decision. |
| Camera intrinsics | Per-camera serial, lens model, focal lengths, principal point, distortion, image dimensions and calibrated focus state. Record crop, resize, padding and any stabilization transforms. | Projection cannot be inverted to the calibrated pixel plane or the lens model changes. |
| Extrinsics and road | Rigid transforms from camera, GNSS, IMU, radar and lidar to a documented vehicle frame. Include mounting uncertainty, front-bumper lever arm, loaded pitch/roll, grade, lane geometry and vehicle envelope. | Calibration is from a different installation or road-plane assumptions fail. |
| Ego motion | Independent synchronized speed, position, heading, yaw rate and longitudinal/lateral acceleration. Cross-check calibrated GNSS/INS, wheel speeds and vehicle-network signals where available. Retain steering, wheel slip and quality flags. | Sensor validity, sign, frame, clock or reference point is unknown. Rotation can mimic object motion. |
| Target and distance | Independent actor ID, class, timestamped 3D position, extent, heading, velocity, acceleration, occlusion, lane relation and uncertainty. Prefer instrumented target or surveyed reference with independently associated range/range-rate sensing. | Depth comes only from nominal box size, reference identity switches, or a slant range is treated as a bumper gap. |
| Brake system and outcome | FCW/HMI observation, AEB command and receipt, driver pedals, pressure or torque, measured acceleration, ABS/ESC and intervention source. Record impact/contact or validated clearance, speeds and stop state. | The origin of braking is mixed or unknown, only lamp illumination is visible, or filtering hides the response. |
| Dynamics | Vehicle mass and load state, brake force or torque calibration, actuator rise, tire and road conditions, measured friction evidence and grade. | Any material parameter required for vehicle-specific simulation is assumed. Sensitivity analyses must remain separate. |

Check camera calibration on held-out targets across image position and range. Report reprojection residuals, bias in vehicle coordinates, calibration repeatability and drift after mounting changes. A ray through a pixel needs depth or a validated surface intersection. Transform a projected contact point only if the ground plane and contact point are observable. Check the [OpenCV camera model](https://docs.opencv.org/4.13.0/d9/d0c/group__calib3d.html) for the distinction between projection, lens distortion and extrinsic transforms.

### Relative motion and TTC

Use a documented right-handed frame, for example x forward, y left and z up at the ego front reference. Store source conventions explicitly. Synchronize in world coordinates before changing frames. Transform an independently tracked target point using the world-to-ego rotation R. If the positions and velocities are at the same respective reference points, then

```text
p_rel = R (p_target − p_ego)
v_rel = R (v_target − v_ego) − omega_ego × p_rel
```

Include rotational velocity of offset sensor and body reference points. For turning or curved-road motion use lane/path coordinates with their changing basis, or propagate synchronized oriented footprints in world coordinates. Estimate signed lateral clearance and overlap across time, with uncertainties for pose, target dimensions, path and synchronization. A camera-centre crossing alone cannot identify lane occupancy.

For an in-path, approximately straight, constant-velocity encounter, let g be the positive along-path gap from ego front to target rear and c = −dg/dt the positive closing rate. Under those assumptions TTC = g/c in seconds. A non-closing target has no finite future intercept under that model. An existing overlap is a contact or geometry check. If the confidence interval for c includes zero, report unbounded or indeterminate TTC. Do not convert missing values or a display cap to a valid estimate. A constant-velocity projection does not resolve a braking lead, turning vehicle or lateral crossing. For those cases report the assumed motion model, horizon and earliest simultaneous footprint intersection, or abstain if the result is ambiguous. A near-miss need not have an impact time.

For positive, well-conditioned c a first-order diagnostic is

```text
Var(TTC) ≈ Var(g)/c² + g² Var(c)/c⁴ − 2g Cov(g,c)/c³
```

Include time alignment and calibration uncertainty in the joint state. Use bounded sensitivity or sampled joint uncertainty for strong nonlinearity and threshold straddling. Preserve unknown covariance and avoid false precision. This follows the [NIST uncertainty propagation guidance](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-law-propagation-uncertainty). No clip-level physical values were calculated here.

### Brake response and external protocol examples

Choose and freeze the applicable vehicle class, protocol edition and test condition with the responsible engineers. The following references illustrate different measurement methods. No acceptance criteria have been adopted from them.

- [Euro NCAP Frontal Collisions v1.2, §1.5](https://cdn.euroncap.com/cars/assets/Euro_NCAP_Protocol_Crash_Avoidance_Frontal_Collisions_v1_2_220d87e28a.pdf#page=24) specifies at least 100 Hz for dynamic data, DGPS time alignment and accuracy requirements including 0.03 m for longitudinal/lateral position, 0.1 km/h for speed and 0.1 m/s² for longitudinal acceleration. These are protocol examples. A roughly 10 Hz video replay cannot establish equivalent instrumentation.
- [Euro NCAP CA 004 v1.8, §§2.3 and 3.1.8](https://cdn.euroncap.com/cars/assets/CA_004_Data_Acquisition_and_Assessment_Criteria_Calculation_v1_8_6d7c7c39f4.pdf#page=20) identifies intervention using filtered acceleration below −3 m/s² and traces back to the initial −1 m/s² crossing. Preserve the raw channels and the exact filter implementation. Offline zero-phase filtering uses future samples and cannot feed a causal detector.
- The [US NCAP decision, p. 177](https://www.nhtsa.gov/sites/nhtsa.gov/files/2024-11/NCAP-Final-Decision-Notice-Advanced-Driver-Assistance-Systems-Roadmap-11182024-web.pdf#page=177) discusses a 0.15 g deceleration marker for automatic braking in its warning-timing assessment. Definitions differ. Choosing a marker after viewing results would change the endpoint.

Measure instrument baseline, align axes and gravity/grade according to the selected method, preserve the filter's temporal effect and distinguish driver input from automation. Report command-to-receipt, receipt-to-physical-onset and receipt-to-required-deceleration separately. Also report peak and achieved deceleration, duration, minimum gap, stop state, relative impact speed where applicable and their uncertainties. A missing threshold crossing is unresolved if the record ends early. With adequate observation and a valid applicable requirement it can be a failure. A counterfactual no-braking outcome remains simulated.

## What the current engineering revision requires

The [revision-bound evidence](../backend/evaluations/p04_1/report.json) references run `f5395e29d84e45ad9a56953c42b93aa4`, revision 2, gate 6. All six requirements are drafts. Their identifiers and versions must be carried with their UIDs. Numerical comparisons below describe the drafts without approving them.

| Draft | Evidence needed to adjudicate it | Current gap |
|---|---|---|
| REQ-001 v1, radar | Stationary target at the required ≥80 m range, radar detection and end-to-end latency ≤100 ms | No radar reference or latency signal |
| REQ-002 v1, fusion | Timestamped fused lists at ≥20 Hz with defined counting interval and dropout policy | No fused stream. Sampled video cadence cannot verify fusion. |
| REQ-003 v1, camera | Independently stationary target at ≥80 m with known visibility, camera detection and end-to-end latency ≤100 ms | Unknown physical distance, stationarity and acquisition-to-output time |
| REQ-004 v2, request | In-scope true target, defensible TTC below 1.8 s, positive closing speed and actual emergency request time | Optical rate is a proxy. The draft does not specify a complete matching tolerance or response deadline. |
| REQ-005 v1, warning | Observed driver warning at least .8 s before the emergency request on the same encounter | No observed HMI channel |
| REQ-006 v1, actuator | Measured deceleration magnitude ≥8 m/s² within 150 ms of **receipt** of the braking request | A .15 s configured actuation delay gives neither receipt time nor achieved deceleration. |

The [request ledger](p04_3-requests.csv) resolves REQ-001, 003, 004 and 006 as parameter sources. Neither REQ-002 nor 005 is tested by the optical requests. **All six verdicts remain unverified.** The alert label is not an observed HMI warning. The 2 s lead-in used for clip scoring has no authority to set a control deadline.

## Trace from video to the simulator

| Link | Verified evidence and stopping point |
|---|---|
| Video → detection | Video and Tiny-cache hashes agree with the pinned manifest. Detection references resolve to the recorded coordinates, class, score and clock. Detector correctness against independent boxes remains unknown. |
| Detection → track | Source references for every one of the 20 primary requests resolve to their replay tracks. This proves internal association consistency. A real-world ID match still requires independent actor truth. |
| Track → event | Three observed strong readings, eligibility, request and delayed onset are reproducible. There are 11 timely onsets, six positive off-window and three normal. These are optical decisions. |
| Event → scenario | Nine primary requests share detections with archived events. Six show a central-expansion pattern. These sets may overlap. Zero named partial matches and zero confirmed matches are assigned by the primary. |
| Scenario → requirement | Twelve registry cases per primary request have documented reasons for abstention, 240 entries in total. Parameter-source UIDs resolve. No observed case establishes a requirement pass or failure. |
| Requirement → simulator | The [longitudinal solver](aeb-physics.md) supports bounded model experiments. Inputs are absent for vehicle-specific validation. Simulation is withheld for all 20 primary requests and all 415 records across arms. |

**Why zero is expected.** The frozen [scenario evidence function](../backend/scripts/evaluate_p043.py) deliberately emits unsupported status for this schema. Zero is a property of its evidence boundary. It is not an estimate of scenario prevalence or matching recall. No nominal case can be promoted by changing a score.

- **Confirmed** requires independent actor, time, target type, geometry, kinematics and all case-defining conditions within predeclared uncertainty bounds, followed by evidence review. A scenario match alone says nothing about requirement compliance.
- **Partial analogy** preserves only supported similarities. The [P0.4.1 trace](p04_1-trace.csv) retains two moving-lead analogies (00128 E003 and 00208 E003), a stationary-lead proposal (00208 E006) and a crossing proposal (00408 E001). These four remain uncertain. Central expansion in six current requests is a weaker visual description.
- **Unsupported** covers unresolved or absent attributes. Stationary, moving and motorway cases lack longitudinal state and alignment. Lead braking needs target deceleration separated from ego motion. Parallel motion needs a verified steady gap. Pedestrian crossing needs the correct class and lateral occupancy. Wet, loaded, delayed and descent variants require friction, load, timing or grade evidence respectively. An explicitly measured contradiction would be recorded separately as incompatible.

**Worked trace.** Clip 00208, optical-1, track 80 uses f576/579/582, index 0 at each confirmation. The final reading at 19.400 s yields request 19.500 and onset 19.700. It shares boxes with archived E006 on track 81, the only shared nominal proposal in the primary. The archive's `ccrs-50` hypothesis lacks proof of stationarity, speed and path. REQ-004 v2 supplies only the optical reference time scale. No physical trigger can be checked and no solver case is created.

For a future admissible trial, bind the calibrated initial state, trajectory, units, time origin, input uncertainty, solver version, complete parameter provenance and scenario definition. Validate against an independent measured trajectory and brake response with predeclared residual limits. Keep the solver's first modeled nonzero force separate from measured onset and achieved deceleration. The current model cannot validate arbitrary sideswipes, curved-road conflicts or driver overrides. An out-of-scope case stays outside the solver.
