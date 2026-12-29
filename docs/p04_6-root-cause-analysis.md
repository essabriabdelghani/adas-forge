# P0.4.6 | Step 1 — Where anticipation time was lost

28 December 2026 · `feature/p04-6-temporal-anticipation` · Analysis of commit `5b548e587c6fe4c2b143914f588a16bf4eedbb7f`

**Five of the 13 timely onsets had 100 ms or less of lead.** One occurred exactly at the event. Of the seven misses, three involved an entrant that appeared too late or after a long blind interval. The other four involve uncertain paths, occlusion, fragmented observations or unresolved actor identity. None of the seven had a completed, eligible confirmation by its deadline. The evidence gives no reason to attribute these misses to the request latch.

**All 30 Nexar clips have already been inspected.** Both partitions, including the one called `validation` in the CSV, are historical. Any gain on these clips is retrospective. Independent event accuracy, useful braking time and physical safety remain unverified.

[Published video rows](p04_5-per-video-results.csv) · [Ablations](p04_5-ablation-study.csv) · [Native-frame review](p04_3-failure-analysis.md) · [Frame audit](p04_4-data-readiness.md) · [P0.4.5 decision](p04_5-acceptance.md)

## Baseline and measurement rules

This analysis uses the P0.4.5 **combined** optical replay. No labels, windows, delays, thresholds or scoring definitions changed. No proposed experiment has run.

| Existing measure | Combined result |
|---|---:|
| Timely positive clips | 13/20 |
| Missed windows | 7/20 |
| Strictly before the event within the window, timing diagnostic only | 12/20 |
| Published median lead among timely clips | 0.23 s |
| Normal clips with an onset | 1/10 |
| Normal episodes | 1 |
| Positive off-window episodes | 5 |
| Whole-clip TP / FP / FN / TN, any onset | 14 / 1 / 6 / 9 |
| Whole-clip precision / recall / F1 | 0.933 / 0.700 / 0.800 |
| Confirmed engineering scenarios | 0 |

The [frozen clip scorer](../backend/app/vision/validation.py) credits the first delayed onset in **[alert − 2 s, event]**, inclusive. Requests and warnings do not earn onset credit. Whole-clip classification counts any onset, including an exclusively mistimed one. The independent [event scorer](../backend/app/vision/p045_truth.py) did not produce these results.

The [combined replay](../backend/app/vision/p045_motion.py) uses cached YOLOX Tiny observations every third native frame, nominally 10 Hz. A high reading can contribute to confirmation. Three consecutive highs on the same track must also pass the confidence and geometry checks. A prediction or a missed frame cannot supply a confirmation. The history spans up to 0.8 s and the reference growth rate is 1/1.8 per second.

The **source deadline** is the last sampled instant at which confirmation can finish in time. Working back from the last sample at or before the event, find the last request that leaves the configured 150 ms actuator delay, then the last observation available after the 100 ms sensor delay. Each stage uses the actual sampled clock. Their combined elapsed time can exceed 250 ms. These are simulated delays. Times below are clip seconds, rounded after scoring, and frame numbers start at zero.

Track IDs belong to one clip and replay. The actor descriptions are visual hypotheses from the earlier frame reviews. No independent annotations establish the conflict actor, identity across occlusion, or box accuracy.

## Seven missed windows

| Clip | Inclusive window (s) | Source deadline (frame, s) | Recovery with available data |
|---|---|---|---|
| 00072 | 18.068–20.101 | 600, 19.672 | No credible earlier evidence |
| 00938 | 8.226–10.426 | 303, 10.100 | No credible earlier evidence |
| 00457 | 17.367–19.600 | 579, 19.300 | Very unlikely |
| 00841 | 14.167–19.000 | 561, 18.700 | Partial, path remains ambiguous |
| 00641 | 4.733–9.832 | 285, 9.500 | Limited by the masked view |
| 00408 | 15.551–19.953 | 585, 19.565 | Limited by actor ambiguity |
| 00884 | 18.197–21.864 | 654, 21.443 | Potentially, with better observed continuity |

### 00072 — Late right-side entry at night

A close body panel becomes discernible around frames 609–610 (19.967–20.000), roughly 295 ms or more after the deadline. A weak edge detection at frame 612 (20.066) precedes **track 112** at frame 615 (20.164), already past the event. **Track 105** has a potential cue at 19.967 with width growth of 0.270/s. Its distant trajectory cannot establish the entrant's path. Earlier right-side coverage and camera motion would be needed.

### 00938 — Sudden left-side entry during a turn

Frame 303 is empty. The first visible nose appears at frame 305 (10.167), followed by another empty sample at frame 306. **Track 13** starts at 10.300 and 10.400 with scores 0.650 and 0.772. Its fourth observation arrives at 10.600. Only 126 ms remain at first detection, less than the nominal delays alone. No earlier track exists to recover. Left-side coverage and turn geometry would help.

### 00457 — Blind interval at a roundabout

A white sedan disappears around 15.1–15.2. A similar corner reappears at frame 575 (19.167). The box at the deadline is clipped. **Track 66** has one usable observation at frame 585 (19.500), score 0.403, before clipping again at frame 588. Earlier **tracks 37, 60, 61 and 62** do not establish continuity. Bridging about four seconds outside the view would risk switching actors. A side view and corroborated identity would be needed.

### 00841 — Expansion without clear lateral entry

**Track 11** persists for 43 observations from 14.200 to 18.400. Width grows from 0.108 to 0.369 of image width as the centre moves right from 0.562 to 0.814. At 16.800 both width and height growth exceed the reference (0.569/s and 0.661/s), yet the inner edge is at 0.554 and moving right. Clipping at 18.500 and 18.600 precedes **track 22** at 18.800, after the deadline. The early history supports a lateral-motion study. Lane geometry, yaw and side clearance are missing, so the footage cannot reliably distinguish passing from a sideswipe.

### 00641 — Near vehicle disappears into the lower mask

**Track 12** spans 6.700–6.800 and **track 14** spans 7.400–7.800. Width stays close to 0.113 on track 14 while height falls. A weak detection at 8.100 scores 0.215. **Track 13** appears to follow a farther car and peaks at 0.123/s width growth among potential readings at 8.900. **Tracks 15 and 16** concern an intermittent off-axis truck. Better association might improve continuity, but it cannot recover the missing near-field extent. Uncropped imagery, pitch and range would help identify the closest vehicle's motion.

### 00408 — Small peripheral cue and unresolved actor

**Track 37** produces the only high at frame 492 (16.455). Its 14.7-pixel detector width is below the 32-pixel final scale check, and it never establishes persistence. At 18.963, **car 33** and **truck 41** have centres of 0.155 and 0.277, both left of the central ±0.20 corridor. Pedestrians are visible in the earlier review, while the decision logic considers motor vehicles. The footage permits further perception analysis. No identified actor or stable path evidence supports attributing the obligation to a pedestrian or vehicle.

### 00884 — Glare, interrupted tracks and crossing motion

**Track 136** reaches a streak of two at 18.295, with its first high just before the window. **Track 140** goes high at 18.492 and 18.590, then breaks at 18.689. The right-side crossing candidate **151** has a gap at frame 594 (19.475), a rejected observation at 19.574 and a weak 0.203 score at 19.672. The high at 19.672 belongs to **144**. No single track supplies three consecutive highs. The two earlier episodes are examined below.

This is the strongest candidate among the misses for investigating better continuity in the original images. Glare and uncertain identities limit recovery. Combining highs across IDs or counting an inferred box as observed would manufacture support.

#### Erratum for track 151

The [P0.4.5 report, row 00884](p04_5-optimization-report.md#re-examination-of-all-nine-misses) describes a high at 19.574 s. Of the two configurations compared below, only the **temporal control** counted this high on the same pinned observations. At frame 597 the detector score was 0.3803. The projected absolute centre offset in apparent widths was −1.0532, outside the domain of an absolute offset.

| Configuration | Frame 597 disposition | High | Streak |
|---|---|---|---:|
| Frozen temporal control | `projected_convergence` | Yes | 1 |
| P0.4.5 combined | `invalid_absolute_projection` | No | 0 |

The combined lateral veto rejected this reading. Both configurations failed to confirm by the deadline. The miss, episode counts and published metrics stand. The historical report is preserved unchanged.

## All 13 timely onsets

Lead is event time minus the first in-window onset. The table displays milliseconds rounded from the original timestamps. The published scorer rounds each lead to two decimal places in seconds before taking the median. Display precision implies no additional accuracy in the annotation or camera clock.

| Clip | Track | Request (s) | Delayed onset (s) | Event (s) | Lead (ms) |
|---|---:|---:|---:|---:|---:|
| 00822 | 2 | 19.300 | 19.500 | 19.500 | 0 |
| 00948 | 82 | 20.067 | 20.268 | 20.287 | 19 |
| 00245 | 2 | 19.900 | 20.100 | 20.133 | 33 |
| 00564 | 2 | 19.966 | 20.172 | 20.240 | 68 |
| 00208 | 80 | 19.500 | 19.700 | 19.800 | 100 |
| 00333 | 100 | 19.300 | 19.500 | 19.667 | 167 |
| 00471 | 1 | 19.400 | 19.600 | 19.833 | 233 |
| 00205 | 38 | 20.656 | 20.852 | 21.146 | 294 |
| 00372 | 56 | 19.300 | 19.500 | 19.967 | 467 |
| 00795 | 64 | 19.804 | 20.000 | 20.706 | 706 |
| 00171 | 5 | 8.800 | 9.000 | 10.067 | 1,067 |
| 00900 | 73 | 19.672 | 19.869 | 21.177 | 1,308 |
| 00128 | 77 | 17.300 | 17.500 | 19.267 | 1,767 |

The count at or below 100 ms is descriptive. No minimum acceptable lead has been established. The two additional hits over the temporal control both came from the previously inspected second partition. All eleven earlier hits kept their onset times. Adding the two short leads moved the published median from 0.29 to 0.23 s.

**00822, track 2 — 0 ms.** Width growth was only 0.100/s at 18.900. At 19.000 the longer height trend was still negative (−0.078/s), but four recent heights increased from 0.3094 through 0.3119 and 0.3195 to 0.3293 while width also grew. The two-axis acceleration cue supplied the first high at frame 570. Accelerating central growth supplied the second at 19.100 and ordinary axis growth the third at 19.200. The request followed at 19.300. The 150 ms actuator delay occupied 200 ms on the sampled clock. Onset advanced from the control's 19.600 to exactly 19.500, the event itself. Inclusive credit gives **zero pre-event margin**.

**00245, track 2 — 33 ms.** The sedan was observed on all 31 window samples. At 19.500 the width rate of 0.536/s was below the reference. At 19.600, 19.700 and 19.800 it reached 0.674, 0.745 and 0.787/s. Measured edge clearance fell from 0.01169 to 0.00658 to approximately zero. Projected margins of −0.0071, −0.0098 and −0.0149 supported three edge-arrival highs. The request at 19.900 yielded onset at 20.100 against an event at 20.133. The remaining margin is approximately one native frame. Image-axis contact does not establish lane occupancy.

**Attribution remains open.** In 00948, track 82 lies on the right while the native-frame review shows a prominent vehicle entering from the left. In 00208, track 80 receives projected-convergence credit as observed clearance increases from 0.0800 to 0.0905. Apparent growth alone can shrink the offset expressed in vehicle widths. Neither timing credit was removed. No clip timestamp independently verifies the actor.

## Five positive off-window episodes and one normal alarm

All 19 combined requests reconcile to 13 in-window onsets, five positive off-window onsets and one normal onset. The five timing errors comprise **four early and one late**. They belong to two positive clips. Only 01904 contributes to the normal alarm count. None of these labels establishes whether a real intervention was warranted.

| Clip | Track | Confirmation frames | Final source (s) | Request (s) | Onset (s) | Relative to nearest window boundary |
|---|---:|---|---:|---:|---:|---|
| 00900 | 28 | 135, 138, 141 | 4.623 | 4.820 | 5.016 | 10.926 s before start |
| 00900 | 67 | 450, 453, 456 | 14.951 | 15.148 | 15.344 | 0.598 s before start |
| 00900 | 114 | 1068, 1071, 1074 | 35.213 | 35.410 | 35.607 | 14.430 s after end |
| 00884 | 50 | 267, 270, 273 | 8.951 | 9.148 | 9.344 | 8.853 s before start |
| 00884 | 95 | 453, 456, 459 | 15.049 | 15.246 | 15.443 | 2.754 s before start |
| 01904 | 122 | 825, 828, 831 | 27.700 | 27.800 | 28.000 | Normal clip, no event window |

All six recur on the same tracks at the same onset times in all eight P0.4.5 configurations. Two use the existing axis rule and four use the existing closing-edge rule. Changing the three P0.4.5 switches did not separate these episodes from other traffic.

For the observations below, clearance is the absolute distance from the box centre to the image axis minus half its width, in fractions of image width. A negative value means that the box spans the axis. A positive value means that the nearest edge falls short. The axis can differ from the vehicle's path. **Observations after confirmation are retrospective checks only.** They did not enter the earlier decision.

### 00900 — Window 15.942–21.177 s

- **Track 28, early.** During confirmation the box widened from 0.1055 to 0.1149 while its centre moved right from 0.5115 to 0.5343. It still covered the axis on all three readings. Overlap diminished as clearance moved from −0.0412 to −0.0232. At onset it was −0.0061 and at 5.115 it was +0.0062. Expansion with diminishing overlap explains why the axis rule can fire as an object moves away from centre.
- **Track 67, early.** Width grew from 0.0755 to 0.0959 while the centre moved farther right. The inner edge still closed slightly, from 0.0742 to 0.0719 clearance, and the longer history supported the closing-edge rule. Clearance remained positive at onset (0.0618). This is the closest timing error to a boundary. There is no evidence that it belongs to the same encounter as the credited track 73.
- **Track 114, late.** Three central readings showed increasing width (0.0911 to 0.1072) and height (0.1036 to 0.1272). The box still spanned the axis at onset, then cleared it by 35.902. This is a separate later request on another track, over 14 s after the event. The simulated delay cannot account for that separation.

Only **track 73 at 19.869** earns timing credit, with 1,308 ms lead. The other three episodes remain in the error ledger. Counting the first onset in the entire clip would give a misleading lead.

### 00884 — Window 18.197–21.864 s

- **Track 50, early.** The centre moved left from 0.6900 to 0.6602 while the box grew. Clearance contracted from 0.1376 to 0.0919 during confirmation, then reached −0.0192 at onset. The box crossed the image axis well before the annotated interval. Even observed axis overlap cannot identify the later conflict actor.
- **Track 95, early.** The centre moved right from 0.3119 to 0.3436 and clearance fell from 0.1194 to 0.0804. The gap was still positive at onset (0.0348) and widened again to 0.0610 by 15.738. The approach qualified without establishing sustained entry.

Both episodes precede the window and involve different IDs from the interrupted in-window candidates. This clip contributes an any-onset true positive **and** a missed timing window. It accounts for the difference between 14 whole-clip positives and 13 timely clips.

### 01904 — Remaining normal alarm

Track 122 passed the closing-edge rule at 27.500, 27.600 and 27.700. Confidence rose from 0.724 to 0.848. The centre moved right from 0.5591 to 0.5699, but width grew from 0.0780 to 0.1203. The expanding left edge narrowed clearance from 0.0201 through 0.0140 to 0.0097. The lateral veto applies to invalid projected convergence. This episode qualified through the existing closing-edge rule.

The final projected edge margin was +0.0078. Observed box clearance narrowed to +0.00125 at the 28.000 onset and widened to +0.01565 by 28.300. The observations support a near-axis passage in image space. They do not establish the physical cause, lane occupancy or driver response.

A blanket rejection of positive projected edge margins would also reject the **credited confirmation** on 00900 track 73, whose projected margin was +0.0091. A later observation at 20.066 shows that box spanning the axis. This comparison illustrates a risk of losing timely evidence. No suppression rule was tested or selected. One affected clip in ten selected normals cannot establish a fleet false-activation rate.

## Why relative lateral error increased on US-101

The [NGSIM diagnostic](../backend/scripts/ngsim_p045.py) compares holding the latest front centre with extending the median pairwise slope from nine consecutive observations by two ticks (200 ms). For the relative comparison it chooses the nearest qualifying forward point at prediction time. Both methods use the same pairs. Missing future observations are censored. The moving origin tests translation only. It is not an identified camera vehicle, and its chosen target can be in a different lane.

| Site and role | Coordinates | Scored | Censored | Hold lateral MAE (mm) | Trend lateral MAE (mm) |
|---|---|---:|---:|---:|---:|
| I-80 development | Road | 1,347 | 1 | 24.49 | 18.36 |
| I-80 development | Relative | 1,335 | 1 | 36.30 | 29.83 |
| US-101 validation | Road | 1,612 | 5 | 28.79 | 24.40 |
| US-101 validation | Relative | 1,600 | 5 | 35.56 | 36.19 |

**The relative regression was 0.63 mm.** For each pair, signed relative lateral error equals target error minus origin error. Same-direction errors can partially cancel. Define cancellation per pair as `|target error| + |origin error| − |target error − origin error|`. Averaging those terms over the same 1,600 US-101 pairs explains the change.

| Mean magnitude on paired forecasts (mm) | Hold | Trend |
|---|---:|---:|
| Target absolute error | 27.346 | 23.750 |
| Origin absolute error | 28.887 | 24.448 |
| Sum before cancellation | 56.233 | 48.199 |
| Cancelled by subtraction | 20.671 | 12.006 |
| Relative absolute error | 35.562 | 36.193 |

The two individual magnitudes improved by 8.03 mm in total, while cancellation fell by 8.66 mm. The loss of cancellation exceeded the improvement. Values are rounded independently. The road rows above cover a different population from these paired components.

| US-101 recording interval, chronological | Pairs | Hold MAE (mm) | Trend MAE (mm) |
|---|---:|---:|---:|
| First | 484 | 42.01 | 45.63 |
| Second | 507 | 36.57 | 39.83 |
| Third | 609 | 29.60 | 25.67 |

Of 1,600 forecasts, 844 improved, 735 worsened and 21 were effectively unchanged within floating-point precision. Median absolute error fell from 17.83 to 16.28 mm. The larger losses outweighed the more numerous improvements. The first two intervals worsened and the third improved.

This decomposition explains the arithmetic. It cannot distinguish physical motion from transcription error, smoothing or camera effects. Each site contributes only three five-second intervals. Repeated observations of actors and pairs within an interval make the rows dependent. The observations do not support a generalization claim. Millimetres express the arithmetic in convenient units, without implying sensor resolution. The diagnostic does not validate image perspective, ego rotation, target association, or AEB intervention. It gives no basis for applying unverified ego compensation to Nexar.

The source is U.S. Department of Transportation, Federal Highway Administration (2016), [Next Generation Simulation vehicle trajectories](https://doi.org/10.21949/1504477), accessed 28 December 2026 via ITS DataHub. The paired decomposition and interval summaries derive from the [pinned extracts and transformations](p04_5-dataset-integration.md). Adapted NGSIM data in this report is available under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). No endorsement implied. See the [original component results](p04_5-ground-truth-results.md).

## Experiments proposed for approval

Rank reflects expected opportunity for earlier useful evidence and risk of new false alarms. These are qualitative hypotheses. No lead gain, actor attribution or braking benefit has been demonstrated.

| Rank | Proposed experiment | Expected lead opportunity | New alarm risk |
|---|---|---|---|
| 1 | Detect sustained central expansion earlier | High | Low to moderate |
| 2 | Observe intermediate frames on established tracks | Moderate to high | Moderate |
| 3 | Forecast lateral edge motion and expansion jointly | Moderate, less certain | Moderate to high |

1. **Central expansion.** Test whether a causal change-point estimate detects a transition from stable or shrinking size to sustained growth earlier on 00822, 00564, 00333 and 00471. Compare recent and longer width and height trends. Keep the reference rate, established-track checks, confidence safeguards and three observed confirmations. Inspect early or late central alarms such as tracks 28 and 114 on 00900.
2. **Denser confirmation.** Examine genuine detector observations on intermediate native frames for 00822, 00245, 00564 and 00884. Three readings currently span about 200 ms at nominal 10 Hz. More observations might shorten elapsed confirmation time, but correlated detector jitter could also satisfy persistence faster. Preserve causality, same-track consistency and both configured delays. Account for processing latency. [Earlier sampling trials](p04_2-optimization-report.md) increased normal activations in some configurations.
3. **Joint lateral forecast.** Examine signed edge motion, centre displacement, expansion and forecast uncertainty together on 00245, 00841 and 00884. Keep the invalid absolute-projection veto and demand consistent observed lateral motion. Inspect the remaining 01904 alarm and the two previously removed 01486 alarms. Passing vehicles can resemble genuine entry.

**Start with experiment 1 only after approval.** Keep the existing labels, windows and metrics. Report per-clip lead changes, lost hits, possible wrong actors, timely clips, misses, median lead, affected normal clips, normal episodes, positive off-window episodes and whole-clip precision, recall and F1. All Nexar comparisons remain retrospective.

## Evidence and limits

The analysis checked the pinned [per-video CSV](p04_5-per-video-results.csv) against the 19 combined requests in the local `backend/evaluations/p04_5/run01/p04_5-requests.csv` ledger. The [acceptance record](p04_5-acceptance.md#verification) supplies the hashes. The [offline driver](../backend/scripts/evaluate_p045.py) and private cached observations supplied the missed-window replay, track 151 comparison and post-confirmation checks. A code checkout alone cannot reproduce the private evidence. The historical publications remain unchanged.

The clips lack synchronized ego and target motion, calibrated road geometry, measured separation and closing speed, verified trigger times, command receipt, brake response and outcomes. No physical TTC, appropriate stopping margin, confirmed scenario or requirement verdict follows from these optical observations. Simulation remains withheld for all 19 combined requests. The six draft requirements and pending human review are unchanged. This analysis supplies no safety acceptance or authorization to implement.
