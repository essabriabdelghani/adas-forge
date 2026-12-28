# P0.4.5 | Optical motion and anticipation experiment

[All ablations](p04_5-ablation-study.csv) · [All video results](p04_5-per-video-results.csv) · [Independent component check](p04_5-ground-truth-results.md) · [Decision](p04_5-acceptance.md)

## Finding

The combined experiment scored **13/20** under the unchanged inclusive Nexar window. There were **12/20** strictly before the event, compared with 11/20 on the frozen control. This supplemental count describes timing margin only. Neither 15 nor 17 timely clips was reached. One normal episode remained on one of ten clips. No supported collision prediction or physical AEB intervention was established.

Both gains and both removed normal episodes occur on the already inspected historical second partition. These failures informed the hypotheses in the [P0.4.4 audit](p04_4-data-readiness.md). Consequently the improvement is retrospective, with no independent demonstration of generalization. No final event test was opened. The [US DOT diagnostic](p04_5-ground-truth-results.md) only evaluates short-term trajectory forecasts.

## Protocol

The [offline module](../backend/app/vision/p045_motion.py) receives frames and three timing parameters. Neither the clip identity nor event labels enter a motion decision. The [driver](../backend/scripts/evaluate_p045.py) verifies the prior publications, input digests and paired detection geometry, runs all eight combinations of three switches, then calls the frozen scorer. The combined configuration was designated primary before the retrospective run. No parameter sweep followed that run.

- Retain cached YOLOX Tiny detections every third frame, confidence above .35 for high readings, one-to-one association, existing weak extensions and the 0.8 s history. Reject clipped detections. Reacquisition resets persistence. A prediction or an occluded frame never supplies a confirmation.
- Retain the three consecutive same-track high readings, spatial and confidence guards, 1/1.8 per second reference rate, 0.10 s sensor delay, 0.15 s simulated actuator delay, sampled clocks and latch. Use the first delayed onset in [alert − 2 s, event] inclusive. Keep earlier and later onsets in the error ledger. Whole-clip classification counts any onset.
- The 15 original development clips ran first. All eight arms tied at 7/10 timely, one normal onset in five clips and zero off-window positive onsets. The prior second partition retains its original CSV label `validation` for comparison only. It moved from 4/10 to 6/10 timely, two normal episodes to zero and six off-window positive episodes to five.
- No fresh inference or detector comparison occurred. The same cached boxes isolate temporal effects. A model replacement would require independent measured target recall, localization, association, latency and downstream error evidence. No such comparison is available.

## What changed

**Lateral plausibility.** The former projection extrapolated an absolute offset divided by observed width. A value below zero is outside that quantity's domain. Withhold the high reading when projected convergence relies on such a value. Keep the approach and warning evidence. A nonnegative projection alone cannot establish a lane conflict.

**Observed growth transition.** On an established central track, look for strictly increasing width and height across all four recent observations, persistent axis coverage and inward movement. Reuse the existing accelerating log-width forecast and reference rate. This can identify a change in growth while the longer height trend still reflects an earlier decline. Preserve both rates in the trace.

**Signed edge arrival.** Fix the side using the current center. At each observation use signed center displacement toward that side less half the observed width. Use median pairwise slopes for the full history and the last four samples. Require monotone recent contraction, previous positive margins, positive height support and a width rate above the existing reference. Both slopes must forecast axis contact during the configured combined delay. This is image-axis geometry only. No conversion to road position or physical TTC is justified.

Both new positive cues require at least seven consecutive strong, same-class observations, median confidence at least .5 and current apparent width at least 64 detector pixels. They retain the historical final confirmation guard. The image center may differ from the ego path. Neither the roadside data nor the local clips supply the relevant moving camera's time-aligned pose. No ego compensation was applied to a Nexar image. Blind extrapolation across a long gap remained excluded.

## Ablation on all 30 historical clips

| Arm | Timely /20 | Normal clips /10 | Normal episodes | Positive off-window | Whole-clip F1 |
|---|---:|---:|---:|---:|---:|
| Frozen temporal | 11 | 2 | 3 | 6 | .743 |
| Lateral plausibility only | 11 | 1 | 1 | 6 | .765 |
| Recent growth only | 12 | 2 | 3 | 5 | .743 |
| Edge arrival only | 12 | 2 | 3 | 6 | .778 |
| Both forecasts, no plausibility veto | 13 | 2 | 3 | 5 | .778 |
| Combined without growth | 12 | 1 | 1 | 6 | .800 |
| Combined without edge arrival | 12 | 1 | 1 | 5 | .765 |
| Combined | 13 | 1 | 1 | 5 | .800 |

Whole-clip TP/FP/FN/TN changed from 13/2/7/8 to 14/1/6/9. Precision moved from .867 to .933 and recall from .650 to .700. Growth moved a late alarm into the inclusive window without adding a whole-clip TP. The median lead among scored hits fell from .29 to .23 s. All eleven prior timely clips retained their original onsets. Of the five remaining positive off-window episodes, three are on 00900 and two on 00884. There was no increase on other clips.

## Re-examination of all nine misses

Times below are seconds on the original sampled clock. See the [frame-level audit](p04_4-data-readiness.md) for support and the [new rows](p04_5-per-video-results.csv) for every arm. Actor descriptions are visual hypotheses.

| Clip | Evidence and decision under the combined experiment |
|---|---|
| 00072 | The body panel becomes discernible around 19.967, after the last usable source sample at 19.672. Weak edge evidence at 20.066 cannot support earlier inference. Miss remains. |
| 00938 | Left entrant around 10.167 after the 10.100 source deadline. First linked box at 10.300. No prior trajectory to recover. Miss remains. |
| 00457 | Re-entry around 19.167, clipping at 19.300 and one usable box at 19.500. Linking a four-second blind interval could switch identity. Miss remains. |
| 00841 | Track 11 moves right while growing from 14.200–18.400. At 16.800 the inner edge is already right of center and diverging. Later clipping cannot prove a sideswipe. Miss remains. |
| 00641 | Masked near car, fragmented IDs at 6.700–7.800, weak detection at 8.100. The other visible car cannot replace it as the conflict actor. Miss remains. |
| 00822 | Track 2, frame/index 570/0, 573/2, 576/3. At 19.000 the long height rate is −.078/s but recent height rises .3094 → .3119 → .3195 → .3293 and width rises too. New confirmation at 19.200, request at 19.300, onset **19.500 exactly at event**, formerly 19.600. Inclusive hit with **zero lead**. |
| 00408 | Only a 14.7-pixel high at 16.455. Left vehicles at 18.963 lack stable evidence of entering the path. A vehicle-only replay cannot resolve the pedestrian hypothesis. Miss remains. |
| 00245 | Track 2, frame/index 588/0, 591/0, 594/0 at 19.600–19.800. Clearance decreases .0117 → .0066 → approximately zero. Projected signed margins −.0071, −.0098 and −.0149. Request 19.900, onset 20.100, event 20.133. **33 ms lead**, roughly one native frame. New inclusive hit. |
| 00884 | Two highs on 140 at 18.492 and 18.590. Gap on 151 before the high at 19.574, then a .203 score. Combining across IDs or glare is unjustified. Miss remains. |

**Normal episodes.** On 01486 the projected absolute ratios reached −.088 and −.270 at 19.669 and 23.742. The lateral veto removed onsets at 20.066 and 24.139. On 01904, track 122, frames 825/828/831 at 27.500–27.700 meet the prior closing-edge rule. Observed clearance shrinks .0201 → .0140 → .0097. A request at 27.800 leads to the remaining 28.000 alarm. The projection remains positive at .0078. An additional blanket veto may remove genuine warnings. No further rule was chosen from these outcomes.

**Unresolved actor validity.** On 00208 the prior onset survives even though the confirming clearance increases. A positive ratio can still reflect scale growth. On 00948 the earlier audit raised wrong-actor concerns. A clip timestamp never establishes identity. The margins of the two new hits are insufficient evidence of useful braking time.

## Evidence chain and stop point

All 156 experimental requests, including 19 combined requests, were linked to source hashes, frame and detection indices, same-track history, optical rates, confirmation, sampled request and onset clocks and the bound requirement revisions. The local request ledger includes archived event links and per-scenario missing facts. Five combined requests have a central-expansion analogy. **Zero engineering scenarios are confirmed.** The archived E006 proposal for 00208 shares detection evidence with track 80, but its `ccrs-50` hypothesis lacks verified speed, stationarity and path. Neither of the two new hits has an archived scenario assignment.

Observed image timestamps and detector-estimated boxes support optical trends. The delayed responses are simulated. Calibrated intrinsics and extrinsics, synchronized ego and target motion, separation, closing speed, valid TTC, warning, command receipt, braking onset, deceleration and avoidance outcomes remain unavailable for these encounters. Draft REQ-001/003/004/006 supply parameter references only. REQ-002/005 also remain unverified. The [P0.2 solver](aeb-physics.md) receives no unsupported initialization or fabricated braking input. Approach, potential risk, supported collision and intervention eligibility are distinct output fields. The latter two remain false for every fit. No physical or review writer is connected.
