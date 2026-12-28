# P0.4.2 | AEB anticipation experiment

28 December 2026 · [Acceptance decision](p04_2-acceptance.md) · [Pre-implementation failure analysis](p04_2-failure-analysis.md) · [All clip scores](p04_2-experimental-results.csv) · [Ablations and splits](p04_2-ablation-study.csv) · [Request evidence](p04_2-requests.csv)

**Hold P0.4 acceptance.** The development-selected optical replay improved timely anticipation from 3/20 to **8/20**. Six new hits offset the loss of 00208. The 15/20 objective was missed by seven. Normal alarms fell from five on three clips to four on two clips. Positive off-window onsets rose from five to eleven. This is an experimental timing result. Actual intervention, collision avoidance and compliance remain unverified.

## What the numbers mean

All 30 local Nexar videos and their alert and event labels are unchanged. An onset counts once toward timely clip recall if it is in the inclusive interval from alert minus two seconds through event. Only the delayed transition into the replay braking state counts. A warning, an early reading or an earlier command cannot replace it. A normal clip with any onset counts once in the alarm rate. Every individual normal onset is also reported. Whole-clip precision, recall and F1 classify any onset on a positive clip as a true positive, even if it is early or late.

| Replay | Timely | Misses | Normal clips | Normal onsets | Positive off-window | Any positive | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Frozen P0.4 | 3/20 | 17 | 4/10 | 6 | 6 | 7 | .636 | .350 | .452 |
| P0.4.1 | 3/20 | 17 | 3/10 | 5 | 5 | 6 | .667 | .300 | .414 |
| **edge_recovery**, locked | **8/20** | **12** | **2/10** | **4** | **11** | **13** | **.867** | **.650** | **.743** |
| closing_edge, no weak recovery | 9/20 | 11 | 2/10 | 4 | 11 | 13 | .867 | .650 | .743 |
| aligned, axis required | 7/20 | 13 | 2/10 | 2 | 9 | 11 | .846 | .550 | .667 |
| scale, highest timely count with fewest normal alarms among ties | 11/20 | 9 | 5/10 | 15 | 16 | 15 | .750 | .750 | .750 |
| dense_recovery, highest whole-clip F1 | 10/20 | 10 | 5/10 | 13 | 19 | 16 | .762 | .800 | .780 |

**The distinction affects the decision.** On the locked run, 13 positives have an onset, only eight are timely and five have exclusively off-window onsets. Eight of 23 onsets are timely. Median lead among timely clips rises from 0.20 to 0.38 s, using the unchanged scorer's rounded leads. One lead is only 0.02 s. The combined number of normal and off-window onsets rises from 10 to 15.

**Split and selection.** The [pre-implementation plan](p04_2-failure-analysis.md#experiment-plan-fixed-before-implementation) fixed a stratified 15/15 split by hash. The split is at clip level. All clips have prior review history, so neither split is independent field validation. Development guided the feature choices, including a small-box guard after inspecting false alarms. Among arms that improved timing without worsening the development normal clip count, we prioritized timely clips, fewer individual alarms and then fewer positive off-window onsets. We locked `edge_recovery` before scoring validation. It tied `closing_edge` on development timing and normal alarms and reduced off-window onsets from two to one.

| Split | Replay | Timely | Normal clips | Normal onsets | Off-window positive | Whole-clip F1 |
|---|---|---:|---:|---:|---:|---:|
| Development | P0.4.1 | 3/10 | 2/5 | 4 | 1 | .400 |
| Development | Locked | 5/10 | 2/5 | 4 | 1 | .667 |
| Validation | P0.4.1 | 0/10 | 1/5 | 1 | 4 | .429 |
| Validation | Locked | 3/10 | 0/5 | 0 | 10 | .824 |
| Validation | No weak recovery | 4/10 | 0/5 | 0 | 9 | .824 |

**Best observed trade-off.** Without weak recovery, 9/20 is the highest timing count with at most the P0.4.1 normal alarm rate. This is a retrospective comparison across 25 arms. Keep the locked result separate. Three variants reached 11/20. Two alarmed on six normals and one on five. None reached 15/20. The small validation split, prior inspection and multiple comparisons preclude an unbiased performance claim.

**Why the target remains out of reach in this study.** Seven positives were missed by every one of the 25 configurations. On 00938 no arm found usable growth, and on 00457 none found the required two-axis motion and trajectory evidence. On 00072, 00841 and 00641 the available rate or confidence usually fell short. On 00564 and 00245 isolated readings rarely sustained a plausible trajectory. These shared misses alone exceed the five allowed by the target. This is a limitation of the tested observations and rules. It does not establish a theoretical ceiling for other sensors or algorithms.

## Evidence and implementation

The [collector](../backend/scripts/collect_p042.py) decoded 32,158 source frames with the local YOLOX Tiny weights. Double-rate sampling uses every third frame at nominal 10 Hz with actual presentation timestamps. There are 10,729 samples and 68,089 boxes above 0.20, of which 43,666 exceed 0.35. Sampling every other record reproduces all 5,372 original times and 21,875 original detections above 0.35 exactly, including class, score, coordinates, order and clipping. No weights changed. Video and model hashes are checked before replay.

The [optical module](../backend/app/vision/anticipation.py) consumes only boxes and clocks. The [experiment runner](../backend/scripts/evaluate_p042.py) supplies the timing settings, verifies both archives and joins labels only for scoring and diagnostics. Static split membership schedules the experiments. Nothing in the optical decision receives a clip ID, annotation, scenario, archived TTC, existing lead or future observation.

1. **Association.** Each unclipped motor vehicle has a separate history. Strong observations above 0.35 compete by descending IoU with one-to-one assignment. Same-class matches retain the original 0.25 floor. Because the failure register contains 52 cross-class overlapping pairs, the family experiment suppresses near-duplicates at IoU ≥0.70 among car, truck and bus, and requires ≥0.60 for a class transition. These conservative overlaps require substantial common area while keeping raw labels. Motorcycles remain separate. The tracker expires after two missed samples or 0.65 s since observation, approximately three original intervals plus clock tolerance. It never fills a gap.
2. **Weak evidence.** Only car, truck and bus observations in (0.20, 0.35] may extend a strong same-class detection in the immediately preceding sample with at least 0.50 IoU. The exploratory lower band tests continuity without opening track creation or confirmation to weak detections. Adjacent weak observations cannot chain. A missing or weak reading resets confirmation. The locked run records 3,822 track births, 4,711 suppressed overlaps including weak boxes, 570 class changes, 1,502 reacquisitions and 2,413 weak extensions. These are process counts. No detector calibration curve, class precision, ID accuracy or occlusion recall is identifiable from the available labels.
3. **Image expansion.** With at least four observations within the past 0.8 s, compute the median over observed pairs of `s_last × (1/s_i − 1/s_j) / (t_j − t_i)` separately for normalized width and height. Units are reciprocal seconds. Four observations preserve minimum history. The 0.8 s limit spans four original intervals and shortens the prior one-second lag. A median reduces sensitivity to one endpoint jump. The adaptive arm also tests half that duration on aligned targets when both dimensions accelerate and grow. No range, speed or physical TTC is computed.
4. **Approach and potential risk.** Positive width trend plus net growth is apparent approach. Risk also needs height growth and a relevant trajectory. The locked rule retains the ±0.20 image corridor and checks image-axis overlap or a contracting inner edge. Off-axis evidence must span at least half the horizon and pass the vertical expansion threshold too. The final inner edge must move toward the axis relative to the start of the history, including when the box already covers the axis. Four finest-stride cells across the box at 416-pixel input width (32 px) are required at decision time to limit sensitivity to small localization shifts. Smaller detections can still support history and warnings. Camera turns, perspective and changing pose remain confounders.
5. **Experimental decision.** The reciprocal of the existing 1.8 s reference gives an optical rate threshold of about 0.556 per second. This preserves a time scale under idealized expansion, without asserting physical equivalence to TTC. Require three consecutive strong, qualifying readings on one identity. A five-reading ablation roughly preserves the original 0.4 s confirmation span at double rate. Sensor and actuator delays of 0.10 and 0.15 s round forward to available samples. Release follows more than one second without any relevant track above the lower hold threshold (entry rate divided by 1.5). The 0.5 s release ablation tests faster rearming. A shared latch can mask a second actor. The locked run has 18,801 approaching readings, 1,878 potential-risk readings, 377 qualifying high-rate readings and 23 delayed replay onsets.
6. **Physical intervention.** Unsupported for every new event. No actuator is connected. The experimental threshold and path filters have no human authorization to replace the controller or to suppress a request under draft REQ-004.

### What changed the result

The [ablation CSV](p04_2-ablation-study.csv) includes all 25 configurations and both controls for all clips, development and validation. Unchanged comparisons below hold other configuration fields fixed.

| Comparison | Timely | Normal clips | Interpretation |
|---|---:|---:|---|
| endpoints → median | 4 → 5 | 3 → 3 | Robust expansion added 00795 at original stride. |
| median → family | 5 → 5 | 3 → 3 | Track births fell from 3,310 to 3,044. Fewer tracks alone did not improve timing. |
| family → dense | 5 → 10 | 3 → 5 | More real observations and shorter elapsed three-reading confirmation gained five hits. Normal onsets doubled from 6 to 12. This combines sampling and confirmation duration. |
| family → wide | 5 → 7 | 3 → 7 | Corridor alone accepts too much lateral traffic. |
| converging → adaptive | 10 → 10 | 6 → 6 | The faster fit added one positive off-window onset. |
| converging → persistence | 10 → 8 | 6 → 5 | Five readings reduced alarms at the expense of timing. |
| converging → short_release | 10 → 10 | 6 → 6 | Faster rearming added one normal and two off-window onsets. |
| supported → scale → resolved | 11 → 11 → 10 | 6 → 5 → 4 | Size and trajectory checks cut normal onsets from 18 to 15 to 12. |
| resolved_inward → closing_edge | 10 → 9 | 4 → 2 | Requiring sustained, two-axis growth for off-axis approaches halved affected normals. |
| closing_edge → dual_rate | 9 → 7 | 2 → 2 | Applying the vertical threshold even on axis lost two hits. |
| closing_edge → edge_recovery | 9 → 8 | 2 → 2 | A weak update hurt association on 00795. No net normal benefit. |

In the configurations, `axis` requires image-centre overlap. `inward` also admits shrinking inner-edge clearance. `converging` instead allows normalized lateral offset to contract by at least half an apparent object width with strong vertical growth. `supported` allows either off-axis cue with the duration and height checks. `edge_check` requires an inward edge on axis and, for diverging edges off axis, strictly decreasing normalized offset throughout confirmation. `closing_edge` excludes that diverging-edge exception. These are image heuristics. The candidates do not establish physical road alignment.

## Locked replay evidence

Times below are seconds. A source reference is frame and zero-based detection index in the double-rate Tiny cache. IDs are local to each arm. The [request ledger](p04_2-requests.csv) includes all 792 requests across the 25 new arms. Each box entry is [frame, index, time, class, score, x, y, width, height]. Each reading gives its causal input references, fit start, rates, trajectory flags and track. The source boxes, timing and persistence were independently checked across 7,127 references, including 223 in the locked run.

| Timely clip | Track | Last source | Source → request → onset s | Lead s | Change from P0.4.1 |
|---|---:|---|---|---:|---|
| 00205 | 38 | 624:0 | 20.459 → 20.656 → 20.852 | .29 | Recovered ongoing growth after interrupted lead history |
| 00948 | 82 | 597:0 | 19.967 → 20.067 → 20.268 | .02 | Retained, timing margin below one sample |
| 00171 | 5 | 261:1 | 8.700 → 8.800 → 9.000 | 1.07 | 0.6 s earlier |
| 00333 | 100 | 576:0 | 19.200 → 19.300 → 19.500 | .17 | Continued image growth beyond the prior range floor |
| 00471 | 1 | 579:0 | 19.300 → 19.400 → 19.600 | .23 | Earlier recognition on the central car |
| 00900 | 73 | 594:1 | 19.475 → 19.672 → 19.869 | 1.31 | Off-axis growth, three other off-window onsets |
| 00128 | 77 | 516:0 | 17.200 → 17.300 → 17.500 | 1.77 | Earlier off-axis track, no shared archived event. Actor unknown |
| 00372 | 56 | 576:0 | 19.200 → 19.300 → 19.500 | .47 | 0.7 s earlier than the late 20.2 s replay |

### All four normal alarms

| Clip | Track | Last source | Request → onset s | Width and evidence |
|---|---:|---|---|---|
| 01904 | 83 | 642:2 | 21.500 → 21.700 | .037 → .081, contracting left edge clearance passes the size check |
| 01904 | 122 | 831:2 | 27.800 → 28.000 | .049 → .120, growth on the right with a narrowing apparent gap to the axis |
| 01429 | 98 | 570:1 | 19.100 → 19.300 | .038 → .077, off-axis, just over the 32 px guard. Shares boxes with E006 |
| 01429 | 71 | 780:0 | 26.100 → 26.300 | .109 → .166, axis coverage, rates .56/.58/.58 near the gate. Shares boxes with E009 |

01904 is a new false-alarm clip. 01429 changes from three alarms to two. The earlier normal alarms on 01267 and 01486 disappear. The other eight normals are quiet in this arm. The clip labels cannot identify whether these were turns, adjacent traffic, pose changes or true conflicts. Measure path occupancy and camera yaw before proposing suppression.

### All 12 misses

| Clip | Limiting evidence inside the window |
|---|---|
| 00072 | Only one potential-risk reading. Width rate 0.270/s on track 105 at f609. |
| 00938 | Only three evaluable motion readings, none growing. |
| 00564 | One qualifying reading on track 4 at f585, only 27.9 input pixels wide. Truck 2 activates later. |
| 00208 | Historical hit lost. 56 apparent approaches, none meeting the combined path and growth conditions. The alternative scale arm admits expansion with contracting normalized offset. |
| 00457 | 13 apparent approaches without path and height support. Track 60 has negative height trend at f552. |
| 00841 | 11 potential-risk readings. Maximum width rate among them 0.204/s. |
| 00641 | Six potential-risk readings. Maximum width rate 0.123/s. |
| 00822 | Confirmation at 19.4 s. Command 19.5 s, onset 19.7 s after the 19.5 s event. |
| 00408 | One qualifying reading at f492, width 14.7 input pixels. |
| 00245 | Isolated readings at f552 and f570 belong to different tracks. Both widths below 20 input pixels. |
| 00795 | Track 64 qualifies at f600. Weak f603 score about .31 changes association. Without recovery, track 67 reacquires at f606, qualifies through f612 and yields a 20.392 s onset. |
| 00884 | Longest qualifying streak is two on track 140. Other single readings cannot complete it. |

**All eleven positive off-window onsets** are 00564 at 21.310, 00641 at 18.800, 00822 at 19.700, 00245 at 31.700, 00900 at 5.016, 15.344 and 35.607, and 00884 at 5.213, 9.344, 15.443 and 25.967. Their inclusion in whole-clip scoring explains part of the F1 increase.

## Scenario, requirements and physics

The [original trace](p04_1-trace.csv) and paired controls retain 115 events each, four low-confidence partial analogies, 111 unmatched events and zero confirmed scenarios. The original candidate IDs count as partial for this comparison. Their stored statuses remain unchanged. The current registry has 12 cases. The four proposals are preserved with their uncertainty.

| Archive clip and event | Track, frames and anchor s | Proposed case | Evidence and missing attributes | Draft links |
|---|---|---|---|---|
| 00208 E003 | 42, 174–192, 6.400 | ccrm-50-20 | Earlier off-axis car. Approximate nominal speed under assumptions, missing lane and measured velocities | REQ-004 v2 |
| 00208 E006 | 81, 546–582, 19.200 | ccrs-50 | Left of axis. Apparent low forward speed cannot establish stationarity or heading | REQ-004 v2, REQ-006 v1 |
| 00128 E003 | 90, 534–558, 18.400 | ccrm-50-20 | Right of axis, glare and subsequent loss. No verified longitudinal overlap or target speed | REQ-004 v2 |
| 00408 E001 | 66, 726–786, 26.288 | crossing | Shrinking off-axis person after the window. No crossing trajectory or lateral speed | REQ-004 v2 |

Each new replay emits optical request events, a different event population. All 23 primary events are unassigned, with zero new partial and zero confirmed scenarios. This is explicit abstention. It does not erase the four archival proposals or measure an improvement in scenario precision. Eleven primary events share at least one exact source detection with an archived event. The ledger links those references for review without copying a historical actor, match or simulation. The other 12 stop at the optical event and parameter provenance.

The source register for revision 2 resolves the reference horizon to REQ-004 v2, sensor delay to REQ-001 v1 and REQ-003 v1, and actuator delay to REQ-006 v1. The ledger records UIDs and versions. These are parameter references only. The draft trigger requires TTC and positive closing speed, neither independently measured here. No inferred distance, speed, calibration or physical TTC is supplied by P0.4.2. P0.2 runs **zero new video simulations**. The [earlier 109 and 16 conditional projections](p04_1-final-review.md) remain historical sensitivity cases. There is no measured braking signal or impact speed for comparison.

## Reproduction and next measurements

From `backend`, with the original private video files, archives, local Tiny model and pinned runtime available, use a fresh output name for each evaluation.

```powershell
python scripts/collect_p042.py
python scripts/evaluate_p042.py --development --out evaluations/p04_2/dev-review
python scripts/evaluate_p042.py --out evaluations/p04_2/review-a
python scripts/evaluate_p042.py --out evaluations/p04_2/review-b
```

The collector skips existing local observations. The runner validates input pins, complete clocks, model, manifest, archived evidence and shared detections. [Input digests](p04_2-inputs.csv) bind each clip, both archived JSONs and its double-rate cache. Two complete replays from one fresh inference pass reproduced all four exported CSVs byte for byte. Independent checks recomputed onsets against both label tables and all aggregate scores. Independent reinference of every intermediate frame and external replication remain open.

1. Freeze the no-weak-recovery variant as a candidate for a new, untouched dataset. Measure timely recall, off-window onsets and normal alarms per driving hour. Predeclare thresholds and split by drive or source before development.
2. Label conflict actors, boxes, track IDs, lane overlap and occlusion. Measure actor-correct timing, per-class reliability, track switches, and merge errors on 00795 and the new 01904 alarms. Audit 00128 for early wrong-actor credit.
3. Obtain synchronized ego motion, camera calibration, target range and relative velocity, braking and impact telemetry. Compare physical estimates in SI units against references before linking measured cases to the solver. Collect crossing and low-light evidence where this vehicle-only replay abstains.
4. Keep the engineering gate pending until an authorized reviewer acts. Acceptance also needs agreed alarm and reliability limits and independent evidence. No production deployment or phase transition is justified.
