# P0.4.1 remediation plan and review

Branch `feature/p04-1-acceptance-remediation` starts at [P0.4](p04-acceptance.md), commit `8d8c96d33ec720d7e7c9991d65bb2d2cbde92023`. The starting tree was clean. [Inventory](p04-inventory.md), [frozen report](../backend/evaluations/p04/report.json) and [events](../backend/evaluations/p04/events.csv) remain the controls. Acceptance is open.

## Phase A • findings and plan before implementation

| Problem | Evidence and causal limit | Proposed intervention | Validation and risk |
|---|---|---|---|
| 17 missed windows | Eight windows have no TTC, seven never pass the threshold, one reaches two readings and one reaches three too late. Width-based range requires a stable lead. Selection can switch between nearby objects. Events are retrospective and do not drive the replay. | Record per-window lead coverage, continuity, estimates, streaks, onset provenance and sampled delays. Preserve the existing estimator, three-reading guard and timing. Prevent missing samples from supplying continuous geometry. | Replay each frozen track and compare all onsets to the unchanged alert minus two seconds through event window. Check solver timing only where predictions share a track and anchor. No independent conflict IDs or measured timing. |
| Six onsets across four normal clips | Visual checks of all six show growing off-axis cars, including passing adjacent traffic. Same IDs persist at confirmation. The horizontal corridor accepts these without a path check. | Test a causal, warning-preserving deferral only where outward motion, increasing clearance and non-contracting lateral displacement in box widths agree over the confirmation span. Reconsider with every fresh reading. | Check individual retained and deferred cases, positive clips, mirror symmetry, jitter, gaps and cut-ins. Image centre is only a proxy. A turn or changing object pose can mislead it. No production braking recommendation. |
| Four speed or pattern analogies | Three vehicle tracks stay wholly off axis. One pedestrian stays right of centre and shrinks. A nominal speed or corridor entry alone cannot identify the suite geometry. | Check normalized boxes and temporal continuity against the target relationship, expose four explicit states and preserve prefilter evidence. Restrict longitudinal projections to supported geometry. | Check all 12 definitions, ambiguous and contradictory examples and original proposals. No assignment of measured heading, lane, braking or crossing. |
| 221 parameter links | An ID can refer to a parameter without showing a requirement was met. Evidence spans multiple records. | Resolve each old and new link to revision, source digest, frames, detections, track, event, scenario if any, uncertainty and disposition. Preserve old executions in a separate store. | Check versioned UIDs and source mapping against the published revision. Reject broken joins. The audit cannot validate a draft requirement. |
| Missing physical truth | The [inventory](p04-inventory.md) lists clip labels and assumed width, FOV and speed. | Inspect local metadata and companion files. Separate diagnostics from unobservable measures. | Check all files against the pinned manifest. Metadata alone cannot support calibrated safety conclusions. |
| Review and browser evidence | The graph is interrupted on revision 2. Earlier API checks leave browser interactions unverified. | Inspect real evidence read-only in an isolated browser environment. Use disposable independent fixtures for decisions. | Record actual actions and history or document a reproducible blocker. No decision on the evaluation run. |
| Missing authorization and performance criteria | The checkpoint is pending. Clip counts are descriptive. | Preserve the gate, revision, scores and thresholds. Report paired results and limits. | Run focused, real, regression, backend and frontend checks. Engineering must decide performance targets and operational use. |

## Phase B • clip investigation before changes

I sampled the source frames around the start, alert and event of each missed window, plus lead-up, trigger and follow-up for alarms. These visual descriptions are hypotheses. A label describes a clip and gives no box identity. Counts below are frame diagnostics from the archived replay. A finite TTC needs positive estimated closure in addition to sufficient range history.

| Miss | Lead samples / window | Distinct leads | Finite TTC | Observation and limiting evidence |
|---|---:|---:|---:|---|
| 00822 | 11/14 | 2 | 0 | Crowded intersection, nearby lateral traffic, no usable closing TTC |
| 00072 | 3/11 | 1 | 0 | Dark intersection, sparse selected observations, alarm long before window |
| 00408 | 17/22 | 7 | 0 | Truck and other traffic at night, fragmented lead, later pedestrian unrelated by time |
| 00900 | 7/26 | 5 | 0 | Vehicle entering laterally at junction, intermittent selection |
| 00564 | 23/23 | 4 | 0 | Red pickup visible, changing selected identities, no usable positive closure |
| 00245 | 12/15 | 6 | 0 | Urban passing traffic, later nearby door and person, unstable selection |
| 00795 | 27/32 | 8 | 0 | Van and bus amid glare, insufficient usable same-lead closure |
| 00938 | 0/11 | 0 | 0 | Cross traffic near edge and prominent hood, no eligible lead |
| 00205 | 21/25 | 4 | 3 | Night traffic and brake lights, estimates stay above trigger |
| 00457 | 7/12 | 4 | 2 | Cross traffic in daylight, short lead histories |
| 00471 | 14/18 | 1 | 6 | Night queue and glare, gaps even with one selected ID |
| 00841 | 13/25 | 2 | 7 | Adjacent motorway vehicle, uncertain path and intermittent lead |
| 00333 | 16/24 | 4 | 1 | Vehicle ahead and side activity, almost no usable TTC |
| 00884 | 19/19 | 5 | 6 | Intersecting traffic and glare, off-window alarms on other passages |
| 00641 | 19/26 | 4 | 4 | Queue next to truck, interrupted visibility and selection |
| 00128 | 12/15 | 3 | 2 | Glare and entry from right. Only two consecutive low readings on track 90 |
| 00372 | 20/20 | 4 | 3 | Third low at 19.8 s, sampled request at 20 s and braking at 20.2 s, after the 19.967 s event. Even adding nominal delays to 19.8 s exceeds the window |

### Each normal-clip onset

The three delayed low-TTC observations for each onset have one continuous selected car identity. None gives affirmative evidence of a class error or ID switch at confirmation. The common failure is treating apparent longitudinal closure in a wide corridor as enough for activation. There is no evidence to warrant a general increase in the trigger or confirmation thresholds.

| Clip | Onset s | Source frame / track | Visual context and uncertainty |
|---|---:|---|---|
| 01429 | 15.4 | 450 / 55 | Right curb in wet traffic. Lateral displacement in box widths contracts despite outward image motion. |
| 01429 | 20.6 | 606 / 78 | Left queue while camera moves right. Inner edge dips then recedes. Net change in width-normalized offset is marginal. |
| 01429 | 24.8 | 732 / 96 | White sedan on left near signal. Width-normalized displacement changes direction. |
| 01486 | 28.212 | 840 / 135 | Silver SUV to right at night. Normalized offset almost constant, image noise is plausible. |
| 01518 | 22 | 648 / 39 | Right adjacent highway car with sun glare. Net expansion and outward displacement, last width fluctuates. |
| 01267 | 6.8 | 192 / 25 | Dark car in right row. Apparent lateral distance contracts in widths despite outward motion. |

Other P0.4 off-window onsets include 00072 passing right-side traffic, 00948 after the event by a right-side vehicle, 00245 after the event near an occluded person and vehicle, 00372 late and 00884 passing left-side traffic twice. The three timely onsets (00208, 00948 and 00171) are temporal coincidences under the benchmark definition. They do not establish correct object association.

## Phase B • replay decision

[Passing evidence](../backend/app/vision/geometry.py) examines only the last confirmation samples supplied to the [delayed controller](../backend/app/vision/controller.py). The experiment requires one unclipped motor-vehicle identity on consecutive sampled frames, net width growth, all boxes strictly on the same side, increasing centre displacement and inner-edge clearance at every step, and final absolute centre offset in apparent widths greater than all earlier values in the span. The last comparison guards against treating all outward optical motion as separation. It assumes a roughly constant object width and pose. It cannot establish physical clearance, especially during a turn.

There is no additional TTC or speed threshold. A deferred request leaves a warning and is reconsidered at the next observation. This is an experimental replay only. Ordinary analyses retain the existing controller. The experiment labels neither the track nor the road safe. REQ-004 does not specify this exception. Deployment would require engineering review, independent validation and explicit authorization. [Paired results](../backend/evaluations/p04_1/comparison.json) preserve the original requests and all changed decisions including the unfavorable whole-clip result.

* Only 01518 lost a normal onset. Frames 636, 642 and 648 show increasing inner-edge clearance of 0.1232, 0.1282 and 0.1463 image widths. Normalized lateral offsets are 1.964, 1.827 and 2.030 object widths. The final width is smaller than the middle width. Detector jitter could explain part of the apparent change. This remains a hypothesis.
* All five other normal onsets remain. Three show contraction or near-constant normalized displacement. Track 78 also has an inner-edge reversal and track 96 fails the final displacement condition. Their ambiguity does not justify further intervention.
* On positive clips 00072 loses an early onset and 00884 has its second, already late onset delayed by one sample. All three timely onsets remain. No past or future annotation is read by the decision code.
* The person extractor now restarts after a missing sampled observation, even if the tracker reacquires the same ID. Recovered identity does not supply missing crossing motion. Late closure and fragmented lead selection remain unresolved. Filling gaps or offsetting inferred speed would introduce unsupported physical assumptions.

## Phase C • geometry and evidence review

The detector returns normalized top-left x and y plus width and height, with x increasing rightward and y downward. The camera-centre proxy is x = 0.5. The original eligibility corridor places the **centre** of the widest eligible box within ±0.2 of that axis in ego mode. The new longitudinal screen additionally requires the anchor box to span the axis and rejects tracks observed wholly on opposite sides at different samples. A smaller, off-axis pedestrian at the end of a corridor-entry sequence has unresolved path overlap. These checks distinguish incompatible visual patterns from missing information. They do not transform pixels into calibrated road coordinates.

[Suite](../backend/app/judge/aeb_sim.py) inputs are nominal test setups. P0.2 uses a longitudinal gap in metres, forward speeds in km/h, and model-specific dynamics. Nominal speed tolerances are inherited from P0.4. They do not establish that measured vehicle speeds, initial conditions or lane alignment match a case.

| Case | Nominal ego / target km/h, gap m | Necessary evidence and remaining ambiguity |
|---|---|---|
| ccrs-30 | 30 / 0, 40 | Stationary, aligned vehicle and measured ego speed. Assumed 50 differs. |
| ccrs-50 | 50 / 0, 60 | Stationary aligned vehicle. A small inferred forward speed cannot prove stationarity. |
| ccrs-80 | 80 / 0, 70 | Stationary target at high ego speed. Speed and initial gap unsupported. |
| ccrm-50-20 | 50 / 20, 45 | Same-direction slower target, aligned over time. Heading unresolved. |
| lead-brakes | 72 / 72, 24 | Initially matched lead brakes at 1 s. No isolated ego or target acceleration. |
| crossing | 40 / 0 longitudinal, 30 | Pedestrian lateral velocity, entry, overlap and timing required. Corridor entry alone is ambiguous. |
| wet | 80 / 0, 70 | Tyre-road friction unavailable. Surface appearance is insufficient. |
| loaded | 80 / 0, 70 | Vehicle load and force limit unavailable. |
| delayed | 50 / 0, 60 | No measured sensor, response or actuation timing. |
| motorway | 120 / 0, 120 | High-speed stationary target and staged braking unsupported. |
| descent | 80 / 0, 70 | No calibrated grade or pitch to verify downhill geometry. |
| parallel | 60 / 60, 40 | A steady apparent gap cannot establish equal speeds and aligned paths. |

`no_match` means incompatible with the nominal target, motion or speed filter under the stated assumptions. `uncertain` means the relationship or required inputs cannot be established. `candidate` requires a compatible visual pattern and geometry. `confirmed` is reserved for independently supported evidence and has no automatic promotion path. The event summary describes nominal cases. Wet, loaded, delayed and descent remain uncertain comparisons for every event. Legacy P0.4 snapshots keep their original statuses.

| Prior proposal | Source | Review and revised disposition |
|---|---|---|
| ccrm-50-20 | 00208 E003, track 42, frames 174–192 | Vehicle appears to face the camera across markings, before the alert. Off-axis anchor at 6.4 s. Uncertain. |
| ccrs-50 | 00208 E006, track 81, frames 546–582 | Rapidly expanding, apparently oncoming or turning sedan left of centre at intersection. Anchor 19.2 s. Timing does not establish stationarity. Uncertain. |
| ccrm-50-20 | 00128 E003, track 90, frames 534–558 | Glare and vehicles at right curb. Anchor 18.4 s. Same-direction lead unsupported. Uncertain. |
| crossing | 00408 E001, track 66, frames 726–786 | Sidewalk motion and shrinking height entirely right of axis, anchor 26.288 s after the 19.953 s annotation. Uncertain. |

The [link audit](../backend/app/vision/audit.py) checks event timestamps and anchors, track class, unique same-frame detection, model identity, selected motor-vehicle lead, source hash, parameter source and revision-specific UID and version. In each side of [comparison.json](../backend/evaluations/p04_1/comparison.json), each audit entry supplies shared event evidence for all its links. Pair indices are source frame number and zero-based detection index. The enclosing clip supplies file, digest and execution ID. The report supplies the corresponding requirement text and source parameters. A parameter source describes how a revision was configured. The link reason identifies the actual use. An actuator request can justify review of delay even when deceleration was never simulated.

## Phase D • available truth

The local Nexar folder contains 20 positive and 10 normal MP4s, selection and training CSVs, two historical result CSVs and two summary files. The parent also contains local model and application state. Inspection of the MP4 container boxes found one video track per clip, 30 AVC1 sample descriptions, 30 video handlers and metadata with encoder tags. No separate audio or telemetry track or calibration sidecar was found. Presentation timing and image dimensions do not synchronize the camera to a vehicle bus. This inventory cannot rule out information held outside the supplied archive.

| Evaluation level | Available | Missing and minimum additional evidence |
|---|---|---|
| Detection | Sampled model classes, confidences and boxes | Independent exhaustive boxes, classes, visibility and ignore policy on the same frames for precision, recall and AP |
| Tracking | Model IDs, hits and internal gaps | Independent persistent IDs with occlusion handling and timestamps for ID switches, IDF1 and HOTA |
| Events | Clip label, alert and event times, replay requests, onset timing | Annotated conflict actor, lane or path geometry, motion phase and event intervals for object-specific anticipation or scenario accuracy |
| Physical safety | Assumed ego speed, camera FOV and class widths, visual estimates and conditional solver outputs | Synchronized intrinsics, distortion and extrinsics, ego speed, yaw and acceleration, reference range and range rate, actor dimensions and trajectories, road grade and friction, brake request and response traces, load and actuator parameters for calibrated TTC, range error or braking performance |

No independent detection, tracking or physical metric is imputed. Frame review here is diagnostic. Evaluation on the same 30 clips used to design the change does not establish generalization. Use separate held-out evidence and engineering-approved criteria before interpreting the experimental policy as an improvement.
