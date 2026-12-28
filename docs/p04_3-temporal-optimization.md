# P0.4.3 | Temporal optimization

## Development lock

Before P0.4.3 scoring on the second partition, select **temporal**. Use the unchanged P0.4.2 hash split and timing scorer. The first 15 clips contain ten positives and five normals. The guarded temporal trial reached 7/10 with one onset on one normal and no positive off-window onsets. The guarded combined trial tied the timely and normal counts but added an early request on 00471. The responsive trials added an early activation on 00948. Prefer timing improvements within both normal budgets, then fewer normal and positive off-window activations. Do not select again from the other partition.

| Frozen file | SHA-256 |
|---|---|
| [Optical evidence](../backend/app/vision/temporal.py) | `fdddc7496388ad7261237d3fa3642befe4059eeab7485007bea3103e6482ddfd` |
| [Configuration and evaluator](../backend/scripts/evaluate_p043.py) | `d8916a8f4fb3846c90f91e274b488b77bb9b47285cd6290fae7b7afb5ebee71c` |

All 30 clips were used in earlier studies. The other 15 remain reserved for a frozen retrospective comparison within this iteration. The project has no fresh labeled video for independent final validation. Additional training CSV rows have no corresponding local footage. No claim of an untouched external evaluation follows from this split.

## Results after locking

**11/20 timely, 2/10 normal clips, 3 normal onsets, whole-clip F1 .743.** Three new timely clips, no lost timing credits and five fewer off-window positive onsets. The 12/20 and 15/20 targets and higher F1 remain unmet. The primary is an offline comparator. It does not replace standard replay.

[All 540 results](p04_3-experimental-results.csv) · [54 split summaries](p04_3-ablation-study.csv) · [415 request records](p04_3-requests.csv) · [Failure review](p04_3-failure-analysis.md) · [Acceptance](p04_3-acceptance.md)

| Arm | Timely /20 | Normal clips /10 | Normal onsets | Positive off-window | Any positive /20 | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P0.4.2 locked | 8 | 2 | 4 | 11 | 13 | .867 | .650 | .743 |
| Strong associations only | 9 | 2 | 4 | 11 | 13 | .867 | .650 | .743 |
| Predictive tracking | 9 | 2 | 4 | 11 | 13 | .867 | .650 | .743 |
| **Temporal** | **11** | **2** | **3** | **6** | **13** | **.867** | **.650** | **.743** |
| Combined | 11 | 2 | 4 | 7 | 13 | .867 | .650 | .743 |
| Without forecast | 9 | 2 | 3 | 7 | 12 | .857 | .600 | .706 |
| Without convergence | 10 | 1 | 1 | 6 | 12 | .923 | .600 | .727 |
| Without coherence | 11 | 2 | 4 | 7 | 14 | .875 | .700 | .778 |
| Without guard | 11 | 4 | 6 | 9 | 14 | .778 | .700 | .737 |
| Axis only | 8 | 1 | 1 | 5 | 10 | .909 | .500 | .645 |

| Split | Replay | Timely | Normal clips | Normal onsets | Positive off-window | Whole-clip F1 |
|---|---|---:|---:|---:|---:|---:|
| Development | Locked | 5/10 | 2/5 | 4 | 1 | .667 |
| Development | Temporal | 7/10 | 1/5 | 1 | 0 | .778 |
| Retrospective | Locked | 3/10 | 0/5 | 0 | 10 | .824 |
| Retrospective | Temporal | 4/10 | 1/5 | 2 | 6 | .706 |

The primary's median lead across timely clips fell from .38 to .29 s, using the historical scorer's rounded lead times. Onsets on 00564, 00208 and 00948 lead by just .07, .10 and .02 s. No claim of useful braking margin follows. Whole-clip F1 stayed level because 00564 already scored a late positive, the two newly detected positives 00208 and 00795 were offset by losing unrelated late activations on 00641 and 00245, and normal clip count stayed at two. The .778 F1 without coherence adds a 30.1 s onset on 00245, almost ten seconds after the event, plus a normal alarm. It adds no timely clips. It was not selected.

## Inputs and scoring

The unchanged P0.4.2 cache has 10,729 untracked frames and 68,089 raw Tiny boxes. Processing uses actual timestamps at stride three (nominal 10 Hz). The runner verifies the original reports, old label manifest, source hashes, archive pairs, observation hashes, shared detections and configuration. The original locked code runs again on every included clip. The P0.4.3 control must agree on references, request times, track IDs and onsets. No new detector inference or physical measurement was performed.

Development uses the first half of SHA-256-sorted five-digit IDs within each class. The 15 others were already inspected in historical work, including published miss diagnoses. Only development informed the P0.4.3 rule choices. The new second-partition comparison was executed after freezing the primary. The CLI defaults to development. Both full replays used identical settings. Split selection and clip labels live outside the optical model.

The original [scorer](../backend/app/vision/validation.py) counts a positive once when an actual delayed replay onset lies in the inclusive interval [alert − 2 s, event]. Count every normal onset and every affected normal clip separately. The CSV's `false_alarms` on positive clips denotes off-window onsets. Whole-clip precision, recall and F1 use any onset, even when mistimed. All timing gates and scoring definitions are unchanged.

## Five evidence levels

1. **Detection.** Keep measured normalized coordinates and scores. Motor vehicles only. Reject clipping. The locked association requires scores above .35 to start or confirm. Suppress overlapping car, truck and bus detections at IoU ≥ .70. One same-class observation above .20 and at most .35 may extend the previous strong observation at IoU ≥ .50. It cannot seed, chain or confirm. Store raw and median scores separately. Neither is a calibrated probability.
2. **Motion.** For at least four observations in .8 s, use the P0.4.2 median pairwise inverse-size expansion on each axis, expressed per second. Positive width trend plus net growth denotes apparent approach. Camera motion, pose changes and box jitter remain confounders. No scale, depth or ground velocity is inferred.
3. **Trajectory.** Within the image-centre corridor of ±.20, require height growth and axis overlap or supporting edge movement. Off-axis exceptions for rapid convergence are described below. Image-centre alignment is a proxy. The new model logs the trajectory rule and evidence, leaving physical collision status unresolved.
4. **Persistence.** Require three consecutive strong high readings on the same track. Gaps and weak readings reset the counter. It saturates at three while the geometry and confidence checks can continue to defer a request. The 32 input-pixel minimum applies at decision time. Sample the .10 s sensor delay and .15 s actuator delay separately, rounding forward. The shared latch clears after more than one second without relevant width growth of at least the entry rate divided by 1.5. Another actor can prolong that hold.
5. **AEB eligibility.** `optical_eligible` only authorizes the offline timing comparison. `intervention_eligible` is always false. Missing path, velocities, gap, road conditions, independent timing and authorization block physical intervention. No speeds, range, TTC, calibration or brake effectiveness are estimated. No requests enter the standard controller or simulator.

The primary produced 18,801 apparent approaches, 1,936 potential readings, 445 high readings, 111 readings meeting optical confirmation and 20 delayed onsets. Counts concern different stages and may include repeated readings of one actor. There were zero physically eligible requests.

### Earlier central evidence

For an already expanding, inward, axis-covering track, require at least seven uninterrupted strong observations, axis coverage throughout, median score ≥ .50, strictly increasing width and positive height slope in the last four. Compute median pairwise slopes of log width over the full history and last four samples. Let these be S and F. Require F > S > 0. If the two window midpoints are separated by D and the recent midpoint is A seconds behind the latest observation, the forecast is

`F + (F − S) × (A + sensor delay + actuator delay) / D`.

This estimates fractional image growth at the nominal delayed instant under locally linear acceleration. It extrapolates noisy overlapping fits. It is neither a physical collision model nor a guarantee of sustained acceleration. Only a width ≥ 64 input pixels and centre within .25 apparent widths can use the forecast in place of the slower rate. The optical threshold remains 1/1.8 per second. Three readings still need to qualify using actual boxes. The 00564 and 00795 gains disappear in the forecast ablation. On 00822 one sample of improvement is insufficient.

### Lateral evidence and false alarms

Let u be absolute displacement of the box centre from the image axis divided by its width. Let c be that absolute displacement minus half the width, in normalized image units. For the new off-axis route, require at least .4 s of observations, shrinking u by ≥ .5 widths, negative median pairwise slope of u, projection of u over .8 s to ≤ 1, both rates above twice the optical threshold, net growth and median score ≥ .50. This projection is a proximity hypothesis, with no lane or physical intersection claim.

The primary checks the median of the three current scores and the median of the three history medians against .50. Off-axis separation cannot exceed 1.5 widths at confirmation. For a projected arrival, positive width gain must dominate any outward change in c by at least four to one during confirmation. The ordinary off-axis route requires median clearance improvement of at least two detector pixels. A grazing axis overlap beyond .4 widths needs decreasing u throughout confirmation. These are experimental development choices. The first unguarded pilot alarmed on 01267 while c kept growing. Both pilots and guarded arms remain in the CSV.

| Normal clip | P0.4.2 onsets (s) | Primary onsets (s) | Review |
|---|---|---|---|
| 01429 | 19.3, 26.3 | None | Marginal inner-edge change on 98, then grazing axis overlap on 71. |
| 01904 | 21.7, 28.0 | 28.0 | Track 83 too far off axis. Track 122 at f825–831 retains an apparent closing edge, c .020 → .010 among several vehicles. |
| 01486 | None | 20.066, 24.139 | New retrospective regression. Night street with curbside vehicles. Tracks 139 and 159 on the right grow rapidly. Final u ≈ 1.05 in both cases, with positive clearance .091 and .100. Passing apparent parked traffic can mimic projected convergence. |

The other seven normals are quiet in both. Removing convergence avoids both new 01486 alarms and loses 00208. The pooled improvement therefore hides a meaningful generalization problem. The six remaining positive off-window activations are 00822 at 19.600, 00900 at 5.016, 15.344 and 35.607, and 00884 at 9.344 and 15.443 s.

### Association and ablations

The primary keeps the original association and its 3,822 births, 1,502 reacquisitions and 2,413 weak extensions. The predictive tracker uses strong boxes only. It estimates the median pairwise centre slope over up to four measured boxes, capped to two observed intervals and one box in either direction. Matching ranks measured and predicted IoUs together, with the original direct gates or ≥ .50 predicted overlap for a same-class match. At most two missed samples and .65 s are tolerated. No extrapolated detection is inserted. Motion can rank a recovery but cannot preserve a confirmation streak across a gap.

The predictive arm recorded 3,945 births, 2,208 reacquisitions and 41 matches supported only by predicted overlap. It ties the strong-only comparator on timing, including a 20.392 s onset on 00795. Association accuracy remains unknown. The combined variant adds a 9.338 s alarm on 01486 and a 16.1 s off-window activation on 00471 relative to primary. No measured evidence supports replacing the original tracker.

The 18 configurations include the control, strong-only, tracking, temporal, combined, strong temporal without prediction, two responsive variants using the prior adaptive half-window, four component removals, an axis-only decision gate and five additional pilot comparisons. Boolean columns in the [ablation table](p04_3-ablation-study.csv) specify all switches. No arm exceeds 11 timely clips.

## Traceability and scenario abstention

Every [request](p04_3-requests.csv) binds the clip and SHA-256 to the actual frame/index pairs, timestamps, class, score, normalized geometry, track, consecutive readings, decision basis, delayed request and onset. The driving event field names the final optical cue. The full reading sequence shows mixed cues on 00795 and 00822. Each row contains revision-bound timing sources, shared archive evidence where present, missing evidence by registry case, an unverified requirement verdict and withheld simulation.

- **Zero scenarios were confirmed.** No optical event establishes a named physical test case.
- **Four partial analogies remain in the archive.** P0.4.1 preserves these uncertain proposals among 115 events. The two moving-lead proposals on 00208 E003 and 00128 E003 lack measured heading and speeds. Stationarity is unknown for 00208 E006. The 00408 E001 person lacks measured crossing geometry. The new replay assigns no named partial cases. Six primary requests show a weaker visual analogy of central expansion, requiring all three readings to cover the axis within .25 widths with positive height rate. These are separate from the named-case counts.
- **Specific case hypotheses remain unsupported.** All 20 primary requests retain an empty scenario ID. The 12-case checks explicitly identify missing evidence. Apparent approach cannot distinguish stationary, moving or braking targets. Vehicle tracks do not establish pedestrian entry. Gap, mass, grade, friction and measured delay profiles are unavailable.

Nine primary requests share source detections with archived events. Only one intersects an archived proposal. In **00208**, track 80 ends its confirmation at f582 index 0 and shares detections with E006 on archived track 81. Historical `ccrs-50` remains uncertain. The vehicle visibly changes bearing and no measured stationary target or ego speed is available. Timing comes from draft REQ-004 v2 (reference horizon), REQ-001 v1 and REQ-003 v1 (sensor delay), and REQ-006 v1 (actuator delay). UIDs in the ledger resolve these references to run `f5395e29d84e45ad9a56953c42b93aa4`, revision 2. They establish parameter provenance only. Positive physical closing speed and true TTC are missing. All 415 comparisons across arms withhold simulation, including all 20 primary requests.
