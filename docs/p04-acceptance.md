# P0.4 road video acceptance report

27 December 2026 · ADAS-Forge · **Acceptance remains open**

All 30 selected clips have verified local Tiny outputs. The replay anticipated **3 of 20** annotated collision or near-collision clips and generated alarms on **4 of 10** normal clips. The matcher proposed four low-confidence analogues. **None of the four is a confirmed reproduction of an engineering scenario.** Inspection of the source frames raised substantial geometry concerns. The software checks passed, including 172 backend tests. No one approved the engineering revision.

This report assesses the supplied resumption requirements, the [initial inventory](p04-inventory.md), the [Nexar scoring contract](detectors-and-data.md) and the [P0.2 solver contract](aeb-physics.md). The repository contained no separate P0.4 acceptance specification or numerical performance targets. Any criteria unique to an earlier brief remain unverified.

## Requirement-by-requirement decision

The numbers below index this review. The actual engineering requirement identities appear in the traceability section.

| Item | Requested work | Decision | Evidence and limits |
|---|---|---|---|
| 1 | Preserve work and resume from existing outputs | Verified | The initial inspection found nine modified tracked files, eight untracked implementation or inventory files, 30 completed clip JSONs and a report. The resumed pass reused every clip. No full-clip inference was restarted. |
| 2 | Use local Tiny on all 30 clips | Verified for the selection | The local ONNX hash, model settings, dataset manifest, video hashes, identities, sample indices, track counts, replay states and scores matched. No incomplete clips. Small offline inference fixtures also exercised the actual model. |
| 3 | Preserve the archive and historical scores | Verified | The original manifest matched before and after. Hashes of the CSVs and both historical Markdown reports also matched. Fresh scoring requires a separate new output directory. |
| 4 | Extract CV events | Implemented and tested | 115 low-confidence events across 26 clips, with track, source frames, times, evidence, uncertainty and anchor. Four clips had no qualifying event. The labels cannot establish event extraction accuracy. |
| 5 | Compare against the 12 existing scenarios | All comparisons executed, physical correspondence unresolved | 1,380 event-to-case decisions include reasons. Four candidates across three case IDs and 111 unmatched events. No accepted scenario assignment. See the frame checks below. |
| 6 | Link applicable events to actual requirements | Verified for parameter provenance | 221 links on 110 events. All resolve to the exact revision, UID and version. The five steady-gap events have no applicable link. No requirement was passed or failed by the video pipeline. |
| 7 | Integrate supported cases with P0.2 | Verified for conditional simulations | 109 custom longitudinal projections. Independent calls to the existing solver reproduced every stored result. Six events were withheld. Physical trajectory reconstruction remains unverified. |
| 8 | Preserve uncertainty and missing data | Verified in the reviewed outputs | Range and TTC are explicitly conditional. Missing values stay absent. No observed braking times, invented calibrations, object accuracy, track accuracy or measured impact speeds. |
| 9 | Preserve human review and export gates | Verified | The original and isolated stores both show revision 2 waiting for review, zero decisions and identical run, revision, review and evidence records. Tests exercise stale inputs, export refusal, interruption and approval isolation. |
| 10 | Complete CV, integration, regression, backend and frontend checks | Passed with build warning | All requested automated groups passed. Vite warned about large chunks. Static rendering covered all 30 results. Browser interaction remains unverified. |
| 11 | Keep changes local and within P0.4 | Observed | No commit, push, P0.5 work, dataset replacement or human review submission. |

## Evidence and reproducibility

The original [inventory](p04-inventory.md) lists all paths, native frame rates, durations and annotation times. The local data has 1,500 training rows and a selected sample of 20 positive and 10 normal clips. The selected positives combine collisions and near collisions. The training table supplies labels and timing. It does not identify the responsible object or scenario.

| Artifact | Identity or location |
|---|---|
| Tiny weights | `backend/data/models/yolox_tiny.onnx` · 20,219,662 bytes |
| Model SHA-256 | `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7` |
| Nexar manifest SHA-256 | `5d89da119a11865fc7a8271f65d055965330f47e97cfd6ed7404da05952a02b4` |
| Original output, read only | `backend/.pytest_cache/p04-nexar/` · original report SHA-256 `8755aadfbf5133077a334e9354429682d6db0119dfd924cab6355ee24da15a43` |
| Resumed aggregate | [report.json](../backend/evaluations/p04/report.json) · SHA-256 `417f15a5d4176137bc5ebac59d01387b842f2b8b54d2d64612ace5bd2b7fa849` |
| Event index | [events.csv](../backend/evaluations/p04/events.csv) · SHA-256 `7ecc2789b0097ab717c4b26cc5e38a5029e6d3f0c99fe6a94ef26efffacc70a9` |
| Detailed evidence | `backend/evaluations/p04/<five-digit clip ID>.json` and isolated `engineering.db` · 30 finished video records |
| Engineering context | Offline AEB fusion run `f5395e29d84e45ad9a56953c42b93aa4` · revision 2 · gate 6 · draft |

The checkpoint includes the aggregate report and event index. The table above gives their original Windows SHA-256 hashes with CRLF line endings. Git stores these text files with LF line endings. The corresponding repository hashes are `5b56eed059424d4730ddb9b3298f4ee1671f9b30dca722b5e701a6463adae32c` for `report.json` and `87fe31b37139d76d79fd4000db3724622f79c86b6820590ea86ddc8fe3c26a1a` for `events.csv`.

The individual clip JSONs, databases, model and source videos stay local. The source JSON hash in each resumed clip identifies its original analysis. Frame and track arrays compared equal across all 30 originals and derived results. The output folder contains a copy of the engineering history for inspection. The original graph checkpoint and approval state stay with the original run.

The [resumption tool](../backend/scripts/validate_road_video.py) used the following command from `backend`. To reproduce in another location, use a fresh output directory. For the evidence tests, set `P04_EVALUATION_DIR` to that directory if it differs from the default.

```powershell
python scripts/validate_road_video.py --resume .pytest_cache/p04-nexar --out evaluations/p04 --fps 5
```

The [evidence checks](../backend/app/vision/evaluation.py) stop on inconsistent existing inputs. The command can process missing clips using the local model. The original report already included all 30. Replaying saved detections added five steady-gap events to the original 110, expanded scenario assessments and narrowed requirement links. Event numbers are local to a clip and analysis. Use the resumed JSON, track and frame range to identify an event.

### Inputs, sampling and tracking

- ONNX Runtime 1.32.0 CPU, OpenCV 5.1.0, single-image 416 × 416 float input, top-left aspect fit, BGR padding 114, confidence threshold 0.35 and class-wise NMS IoU 0.45.
- Source videos were 1280 × 720. The reader decoded 32,158 frames and sampled 5,372 using presentation timestamps and a stride of six. Requested 5 Hz produced nominal rates from 4.833 to 5.100 Hz. There were no truncated or failed clips.
- The [tracker](../backend/app/vision/tracking.py) performs same-class one-to-one association with a minimum affinity of 0.25, bounded motion prediction and up to two missed samples. Prediction assists association only. It supplies no replacement boxes.
- 21,875 detections appeared in 4,847 samples. The counts were 18,974 car, 1,490 truck, 981 person, 374 bus, 52 motorcycle and 4 bicycle. Median detector score was 0.605. These counts include repeated views.
- There were 3,452 tracks, including 1,963 with multiple samples and 1,827 internal missed samples. Observed detections divided by detections plus internal misses was 92.29%. This measures continuity within assigned tracks. It cannot measure identity correctness, missed objects or recall.
- The [analyzer](../backend/app/vision/analyzer.py) found a usable target in 3,590 samples and estimated TTC in 553. Five frame values reached the 30 s display cap. Range uses a pinhole approximation, assumed object widths and a horizontal FOV of 120°. Smoothing and a regression over at least four observations on one track estimate closure. A changing box width can also result from pose, camera motion or target switching.
- Replay assumed 50 km/h ego speed, zero speed offset, central image corridor and three consecutive distinct readings below 1.8 s. The revision supplied a 0.10 s sensor delay, 0.15 s actuator delay and 8 m/s² deceleration input. The speed, FOV and corridor are assumptions. No lane, target heading, road friction or actual brake signal is available.

## Dataset results

The [scorer](../backend/app/vision/validation.py) counts the first transition into replay braking in the inclusive interval from annotated alert minus 2 s through event time. A positive without such a transition is a miss even if the replay braked elsewhere. On normal clips every onset is an alarm. The archived evaluations used their own settings. Differences cannot be attributed to a single implementation change.

| Evaluation | Timely positives | Misses | Median lead among timely clips | Normal clips with alarm | Positive off-window onsets |
|---|---:|---:|---:|---:|---:|
| Archived `results_yolox_tiny.csv` | 15/20 | 5 | 1.89 s | 7/10 | 32 |
| Archived `results_yolox_tiny_c3.csv` | 6/20 | 14 | 0.635 s | 7/10 | 9 |
| Resumed P0.4 Tiny | 3/20 | 17 | 0.20 s | 4/10 | 6 |

**Timing performance remains weak.** Timely recall was 15%, the miss rate was 85% and the normal-clip alarm rate was 40%. Six onsets occurred on normal clips. A total of 15 onsets includes three timely onsets and six off-window onsets on positives. Lead times were 0.47 s on 00171, 0.20 s on 00208 and 0.02 s on 00948. The last lead is smaller than one sampling interval.

A separate whole-clip comparison asks whether **any** onset occurred, ignoring time. It gives 7 true positives, 13 false negatives, 4 false positives and 6 true negatives. Precision was 63.64%, recall 35.00% and F1 45.16%. These metrics describe the binary clip labels only. Object detection precision, tracking accuracy and field safety remain unknown.

### All 30 clips

The first 20 rows have positive labels. The last 10 are normal. Times are replay onsets in clip seconds, rounded to milliseconds. A dash indicates no onset, no timely lead or no candidate, as applicable. The event count includes unmatched events. Simulations include conditional custom cases without a named analogue.

| Clip | Label | Samples | Boxes | Tracks | Events | Sims | Onsets (s) | Timely lead (s) | Candidate IDs |
|---|---:|---:|---:|---:|---:|---:|---|---:|---|
| 00822 | 1 | 203 | 1206 | 128 | 1 | 1 | - | - | - |
| 00208 | 1 | 217 | 426 | 141 | 6 | 6 | 19.600 | 0.20 | ccrm-50-20, ccrs-50 |
| 00072 | 1 | 206 | 859 | 118 | 1 | 1 | 6.098 | - | - |
| 00128 | 1 | 202 | 929 | 163 | 3 | 3 | - | - | ccrm-50-20 |
| 00205 | 1 | 200 | 452 | 119 | 3 | 3 | - | - | - |
| 00408 | 1 | 162 | 635 | 82 | 1 | 0 | - | - | crossing |
| 00948 | 1 | 201 | 1168 | 236 | 8 | 8 | 20.268, 33.110 | 0.02 | - |
| 00457 | 1 | 201 | 585 | 78 | 4 | 4 | - | - | - |
| 00471 | 1 | 211 | 784 | 135 | 3 | 3 | - | - | - |
| 00900 | 1 | 206 | 1121 | 148 | 6 | 6 | - | - | - |
| 00841 | 1 | 196 | 567 | 57 | 2 | 2 | - | - | - |
| 00333 | 1 | 204 | 938 | 143 | 1 | 1 | - | - | - |
| 00564 | 1 | 195 | 1400 | 92 | 7 | 5 | - | - | - |
| 00245 | 1 | 202 | 1757 | 175 | 6 | 6 | 30.200 | - | - |
| 00171 | 1 | 95 | 378 | 95 | 1 | 1 | 9.600 | 0.47 | - |
| 00795 | 1 | 209 | 926 | 143 | 2 | 1 | - | - | - |
| 00372 | 1 | 204 | 442 | 60 | 1 | 1 | 20.200 | - | - |
| 00938 | 1 | 90 | 31 | 13 | 0 | 0 | - | - | - |
| 00884 | 1 | 207 | 963 | 225 | 14 | 14 | 3.148, 33.246 | - | - |
| 00641 | 1 | 95 | 167 | 15 | 3 | 1 | - | - | - |
| 01924 | 0 | 200 | 397 | 132 | 0 | 0 | - | - | - |
| 01429 | 0 | 201 | 943 | 160 | 9 | 9 | 15.400, 20.600, 24.800 | - | - |
| 01904 | 0 | 201 | 1330 | 217 | 6 | 6 | - | - | - |
| 01486 | 0 | 192 | 1032 | 175 | 2 | 2 | 28.212 | - | - |
| 01171 | 0 | 90 | 10 | 5 | 0 | 0 | - | - | - |
| 01518 | 0 | 203 | 416 | 74 | 6 | 6 | 22.000 | - | - |
| 01889 | 0 | 205 | 388 | 50 | 3 | 3 | - | - | - |
| 01286 | 0 | 95 | 121 | 30 | 0 | 0 | - | - | - |
| 01267 | 0 | 90 | 478 | 91 | 7 | 7 | 6.800 | - | - |
| 01802 | 0 | 189 | 1026 | 152 | 9 | 9 | - | - | - |

## Scenario comparison and source-frame checks

The [matcher](../backend/app/vision/events.py) evaluates each event against the [existing engineering suite](../backend/app/judge/aeb_sim.py). A central vehicle segment must span at least four samples and 0.35 s. Approach events require at least 15% apparent gap reduction, decreasing gaps on at least 55% of successive pairs and estimated positive closure above 0.5 m/s. Minimum estimated visual TTC below the revision threshold flags frontal risk. The steady-gap test requires at least two seconds, no more than 5% gap variation and estimated closure magnitude at most 0.5 m/s. A person moving toward the image centre can generate a path-entry hypothesis. Image coordinates cannot establish road occupancy.

The final event counts were 55 frontal-risk hypotheses, 54 approaches, five steady gaps and one possible person entry. Sixteen event intervals overlapped the scoring windows of 12 positive clips. This overlap includes 10 approaches and six frontal-risk hypotheses. Normal clips contributed 42 events. Event intervals and replay brake transitions answer different questions.

| P0.2 ID | Candidates | Interpretation |
|---|---:|---|
| `ccrs-30` | 0 | Assumed 50 km/h ego speed falls outside the 30 km/h band. |
| `ccrs-50` | 1 | 00208 E006. Estimated target speed falls near zero. The frames raise an opposing-traffic concern. |
| `ccrm-50-20` | 2 | 00208 E003 and 00128 E003. Inferred speed falls near 20 km/h. Common heading and lane are unconfirmed. |
| `ccrs-80` | 0 | Assumed ego speed falls outside the 80 km/h band. |
| `lead-brakes` | 0 | No qualifying stable-to-accelerating closure pattern. Ego acceleration and lead braking are confounded. |
| `crossing` | 1 | 00408 E001. Image motion only. The sampled person appears to stay on the sidewalk. |
| `wet` | 0 | Insufficient evidence for all 115 events. Friction is unavailable. |
| `loaded` | 0 | Insufficient evidence for all 115 events. Mass and force limit are unavailable. |
| `delayed` | 0 | Insufficient evidence for all 115 events. Actual response delays are unavailable. |
| `motorway` | 0 | Assumed ego speed falls outside the 120 km/h band. Staged braking is unobserved. |
| `descent` | 0 | Insufficient evidence for all 115 events. Grade is unavailable. |
| `parallel` | 0 | Five steady-gap hypotheses. Assumed 50 km/h falls outside the 60 km/h band. |

For speed analogues the tolerances were ±5 km/h on assumed ego speed and ±3 km/h on inferred target speed. These heuristic tolerances are review filters. No calibration supports them as error bounds. Neither annotation times nor historical scores selected the matches.

### Four candidates in detail

The observations below come from a local visual spot check of each track's start and anchor and a frame near each annotated event. They are qualitative observations by the assistant. No human reviewer or independent annotation established scenario truth. The original numerical candidates remain visible for audit.

| Clip and event | Track and frames | Interval and anchor | Raw analogue | Visual assessment |
|---|---|---|---|---|
| `00208 E003` | Car 42 · 174–192 | 5.80–6.40 s · frame 192 | `ccrm-50-20` | A front-facing vehicle appears across the centre markings in opposing traffic. The event is well before the 17.233–19.800 s window. No support for a slower lead in the same lane. |
| `00208 E006` | Car 81 · 546–582 | 18.20–19.40 s · frame 576 | `ccrs-50` | Within the timing window. A front-facing sedan approaches at an intersection and appears on the left at frame 594, 19.800 s. The stationary-target interpretation is doubtful. |
| `00128 E003` | Car 90 · 534–558 | 17.80–18.60 s · frame 552 | `ccrm-50-20` | Within the 16.333–19.267 s window. The target appears among vehicles along the right curb. At frame 578 a vehicle is visible at the lower right. The images do not establish a lead travelling at 20 km/h. There was no replay onset. |
| `00408 E001` | Person 66 · 726–786 | 24.281–26.288 s · frame 786 | `crossing` | The person moves left in the image while appearing to remain on the sidewalk. The 19.953 s annotation precedes the track by more than four seconds. Crossing the ego path is unconfirmed. |

**Disposition** — retain all four as low-confidence review candidates. None can be counted as demonstrated scenario coverage. In particular, a timely replay in 00208 does not establish a stationary-target match. Image-corridor filtering can capture opposing traffic, curbside cars and pedestrians on a sidewalk.

## Requirement traceability

The [revision binding](../backend/app/vision/provenance.py) resolves the actual verifier source map. It checks the run, published revision, profile and controller parameters. An indexed analysis bound to a revision must also match its label tables and clip digest. The link path is clip → event → track and frames → parameter source → requirement UID and version → run and revision. IDs are scoped to the run above.

| Draft ID | UID and version | Engineering intent | Linked events | What the video contributes |
|---|---|---|---:|---|
| REQ-001 | `f11f402b3d3e44a091459c2ea8ea3ea7` v1 | Radar stationary detection at ≥80 m within 100 ms | 1 | 00208 E006 only. Source of latency. Radar and stationary range cannot be verified. |
| REQ-002 | `512a942cd53642b6a71833292d0c0cc1` v1 | Fusion output at ≥20 Hz | 0 | No fusion signal or timestamps. Camera sampling rate cannot verify this. |
| REQ-003 | `c98295a970904d35a44255be2dede95e` v1 | Camera stationary detection at ≥80 m within 100 ms | 1 | 00208 E006 only. Source of latency. Neither range nor end-to-end latency was measured. |
| REQ-004 | `161b797947684dc88bcd9cf14b711c14` v2 | Request emergency braking below 1.8 s TTC with positive closure | 110 | 109 vehicle events and the person-entry concern route to human review. A link identifies a relevant threshold or hazard. It does not assert that a trigger was required. |
| REQ-005 | `7c3c2faf311b46eeb5f5b1714f9bf630` v1 | Driver warning at least 0.8 s before the request | 0 | No recorded HMI signal. The replay warning is computed. |
| REQ-006 | `d64d40ca3f404b6d89f2df21019c9d32` v1 | Deceleration ≥8 m/s² within 150 ms of the request | 109 | Delay and deceleration supplied to conditional cases. Actuator performance is unverifiable. |

The two vehicle candidates with moving-target analogues link to REQ-004 and REQ-006. The stationary analogue also links to REQ-001 and REQ-003. The person-entry hypothesis links only to REQ-004. Of the 221 total links, 110 have outcome `human_review` and 111 have outcome `not_verifiable`. The verifier's prior result for REQ-004 came from its existing synthetic suite. No CV evidence promoted a verdict, changed the gate or enabled an export.

## P0.2 conditional simulations

The event adapter calls `aeb-longitudinal/v2` with a custom scenario, the estimated gap at the anchor and an inferred forward target speed equal to assumed ego speed minus 3.6 times the median positive estimated closure in m/s. It preserves revision settings and the solver's default road and vehicle parameters. It does not copy a named scenario's gap. Inputs outside the supported range are withheld. A custom run tests a one-dimensional assumption even when no named case fits.

- **109 projections** comprise 106 speed-matched outcomes and three simulated contacts. All 109 returned successful force, velocity-balance, contact-geometry, delay and resolution checks. These checks concern solver consistency only.
- **Six abstentions** comprise five steady gaps without reliable closure and one possible pedestrian entry without crossing geometry or speed. There is no invented TTC for the pedestrian event.
- **14 comparable onset pairs** use actual replay state transitions tied to a triggering source frame in the event. Solver onset minus replay onset ranged from −0.55 to +1.61 s, with median −0.35 s. A sustained braking state is excluded as a new onset. Both timings are predictions. Observed braking is absent for every clip.

| Clip and event | Estimated gap at anchor (m) | Inferred target (km/h) | Simulated outcome | Relative impact without / with AEB (km/h) | Timing interpretation |
|---|---:|---:|---|---|---|
| 00208 E003 | 13.965 | 21.69 | Speed matched | 28.31 / no contact | Modeled onset 6.65 s. No corresponding replay onset. |
| 00208 E006 | 7.226 | 1.75 | Contact | 48.25 / 42.42 | Modeled onset 19.45 s, replay 19.60 s. |
| 00128 E003 | 5.535 | 20.54 | Contact | 29.46 / 17.64 | Modeled onset 18.65 s. No corresponding replay onset. |
| 00408 E001 | Unavailable | Unavailable | Withheld | Unavailable | No metric crossing inputs. |
| `01802 E001` | 4.415 | 24.22 | Contact | 25.78 / 16.30 | Normal clip, no named match and no replay onset. At frame 30 the visible road is lined with vehicles. This illustrates how the assumed path can create a misleading projection. |

The displayed digits permit reconciliation with stored data. They convey no measurement precision. The three modeled contacts are counterfactual, including one on a normal clip. They cannot serve as estimates of actual collision severity or prevented collisions.

## Implementation and tests

The [frame reader](../backend/app/vision/frames.py), [local detector](../backend/app/vision/detector.py), [tracker](../backend/app/vision/tracking.py), [controller](../backend/app/vision/controller.py), [event adapter](../backend/app/vision/events.py) and [scorer](../backend/app/vision/validation.py) separate observations, predictions and annotation scoring. The [video service](../backend/app/vision/service.py) and [SQLite history](../backend/app/vision/history.py) persist jobs, support interruption and detect stale workers. The [API](../backend/app/api/routes.py) exposes uploads, local selection, saved results, playback and interruption. [Video replay](../frontend/src/pages/VideoPage.tsx) and the [event panel](../frontend/src/components/VideoEvidence.tsx) expose source hashes, frame seeking, track identity, case reasons, forecasts, requirement links and evidence download.

All automated groups passed. The groups overlap and must not be added together. The FastAPI test client required Windows loopback outside the offline sandbox. An initial sandboxed upload probe stalled and was stopped. The same test then passed with loopback available. No live LLM or model download was needed.

| Check | Result | Evidence |
|---|---|---|
| Complete CV group | 53 passed in 13.48 s | Vision 15, detector 7, [road video](../backend/tests/test_road_video.py) 30 and one upload flow |
| Real-data group | 15 passed in 40.43 s | Project data 13, local Tiny API and complete selection audit 2 |
| P0.1, P0.2 and P0.3 regressions | 104 passed in 165.75 s | Engineering and review 11, physics and verification 33, reliability 35, graph 8, judge 6, export 4, memory 1, API 6 |
| Follow-up checks | 2 passed in 1.83 s | Missing annotations rejected, real revision binding and atomic publication checked |
| Full backend | **172 passed in 209.19 s** | Zero failures, errors or skips. Includes all three [real video checks](../backend/tests/test_road_video_real.py) and all 13 project-data tests. |
| TypeScript | Passed | TypeScript 5.9.3, standalone `tsc --noEmit` |
| Production build | Passed with warning | Node 22.19.0, Vite 5.4.21, 1,610 modules, 37.38 s. Minified entry 515.00 kB, Mermaid core 665.86 kB and Cynefin 690.59 kB exceeded 500 kB. |
| Static React evidence render | Passed | Rendered 30 saved analyses, checked event IDs, anchor frames, all 12 comparisons, 221 links, run IDs and source hashes. |

Local JUnit files are under `backend/.pytest_cache/p04-{cv,real,regression,checks,backend}.xml`. The build log is `backend/.pytest_cache/p04-build.log`. The following commands reproduce the groups from the current tree. The real-data group now includes the additional publication test.

```powershell
# From backend
python -m pytest -q -ra tests/test_vision.py tests/test_detectors.py tests/test_road_video.py tests/test_api.py::test_video_upload_flow_with_scripted_detector
python -m pytest -q -ra tests/test_project_data.py tests/test_road_video_real.py
python -m pytest -q -ra tests/test_engineering.py tests/test_review_history.py tests/test_export.py tests/test_graph.py tests/test_judge.py tests/test_memory.py tests/test_aeb_physics.py tests/test_verification.py tests/test_reliability.py tests/test_api.py
python -m pytest -q -ra --tb=short --durations=5 --junitxml=.pytest_cache/p04-backend.xml
# From frontend
node .\node_modules\typescript\bin\tsc --noEmit
npm run build
```

## Remaining blockers and limits

1. **Performance and event identity.** The replay missed 17 annotated windows and alarmed on four normal clips. A single selected sample cannot support a deployment claim. The four candidate geometries need independent review. No scenario ground truth or minimum acceptance thresholds were supplied.
2. **Physical observability.** Validating range, TTC, lane occupancy, target heading, crossing speed, braking and road conditions requires independent calibration, annotations or synchronized telemetry. The existing labels cannot resolve these quantities. Detector mAP, tracking ID accuracy and range or TTC error remain unavailable.
3. **Human gate.** All six requirements remain drafts. No human review of these clips or approval of revision 2 was recorded. Test-fixture decisions are isolated. The original workflow remains the authority for any actual approval.
4. **Scope and interface.** The supplied requirements are accounted for above. Any additional original P0.4 criteria remain unassessed. Browser playback, seeking and interactive controls were not exercised end to end. Local API behavior, rendering, type checking and production bundling passed.

**Final decision — P0.4 stays open.** The engineering implementation and reproducible evaluation are available for review. Physical scenario validity, field performance and human sign-off remain unresolved.
