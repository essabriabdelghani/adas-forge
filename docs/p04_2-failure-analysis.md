# P0.4.2 | Failure analysis before implementation

28 December 2026. This register uses the unchanged [P0.4.1 replay](../backend/evaluations/p04_1/comparison.json), [visual inspection notes](p04_1-remediation.md), [original onsets and estimates](p04_1-diagnostics.md) and the local selection and training tables. [Frame evidence](p04_2-window-evidence.csv) retains all 1,373 detections and 10 empty samples across the 338 in-window samples. Frame and detection indices are zero-based. Times are presentation seconds. The CSV lists normalized top-left coordinates, width, height, Tiny score, clipped flag, identity, first exclusion, legacy estimates for the selected box, delayed state and joined event IDs. Blanks denote missing evidence.

## What failed

The historical replay takes the widest eligible lead and rejects its inferred range below 2 m. It does not fall back to another target. A selection change clears the smoothed range history. Four observations within the regression horizon and estimated closing above 0.3 m/s are needed before finite TTC. Three successive observations below 1.8 s on one lead precede sampled sensor and actuator delays of 0.10 and 0.15 s. Only a transition to braking in [alert − 2 s, event] counts. Eight windows lack finite TTC, seven have only estimates above the trigger, one has two lows and one has three too late. All historical physical estimates depend on assumed widths and 120° horizontal field of view. The assumed 50 km/h ego speed used for scenarios is unmeasured. Every window lacks ego motion, independent target identity, range, camera pose, lane, actual brake timing and maneuver ground truth.

The first exclusion counts are 59 clipped, 7 too wide, 557 lateral, 127 high in the image, 360 displaced by the widest box and 22 at the range floor. The replay selected 241 boxes. Track persistence often survives selection loss. Of 1,203 car, 90 truck, 36 bus and 44 person boxes, respectively 408, 39, 15 and 13 score below 0.50. Width below 5% of the image occurs for 374 cars and 39 people. This descriptive bin is not an eligibility threshold. The 52 pairs with overlap IoU above the detector's 0.45 NMS setting all cross vehicle classes. Some could be distinct objects. There are no independent labels for calibration, occlusion, missed detections or switches.

## Per-window evidence

Lead counts are selected samples over all samples. The example track is a diagnostic focus, with source frame span, observed count n, internal missing samples, score range, then first / last (centre x, bottom y, width, height) in thousandths of the image. It is not a labeled actor. Events overlap in clip time. Only 00128 E003 has a partial scenario proposal in these windows. Other listed events have no nominal match. No event has a confirmed case. Event extraction and all 12 case comparisons occur after control and cannot cause a lost request.

| Clip | Window s | All boxes | Lead | Track and image motion | Events |
|---|---|---|---:|---|---|
| 00822 | 16.633–19.500 | car 103 truck 7 | 11/14 | car #2 504-582 n 14 gap 0 0.67-0.90 483,868,221,324 / 483,879,328,395 | — |
| 00072 | 18.068–20.101 | car 24 | 3/11 | car #75 552-612 n 9 gap 2 0.39-0.68 667,608,75,50 / 685,619,80,73 | — |
| 00128 | 16.333–19.267 | car 59 person 3 | 12/15 | car #90 504-576 n 11 gap 2 0.40-0.75 553,399,43,49 / 600,446,107,109 | E003 #90 |
| 00205 | 16.196–21.146 | car 65 | 21/25 | car #30 504-636 n 20 gap 3 0.36-0.58 565,586,107,119 / 625,842,301,418 | E002 #30, E003 #30 |
| 00408 | 15.551–19.953 | bus 5 car 54 person 25 truck 6 | 17/22 | car #40 468-528 n 10 gap 1 0.37-0.56 360,680,46,48 / 322,711,64,59 | — |
| 00457 | 17.367–19.600 | car 20 truck 3 | 7/12 | car #28 522-588 n 11 gap 1 0.41-0.83 407,514,47,64 / 78,487,47,61 | E004 #28 |
| 00471 | 16.267–19.833 | car 46 | 14/18 | car #1 492-594 n 18 gap 0 0.36-0.82 509,716,149,155 / 528,792,327,272 | E002 #1, E003 #1 |
| 00900 | 15.942–21.177 | car 159 truck 2 | 7/26 | car #65 492-642 n 26 gap 0 0.40-0.91 538,327,35,52 / 719,518,504,379 | — |
| 00841 | 14.167–19.000 | car 50 truck 6 | 13/25 | car #20 426-570 n 25 gap 0 0.37-0.89 562,397,108,111 / 803,635,381,407 | E001 #20 |
| 00333 | 15.000–19.667 | bus 1 car 73 person 10 truck 1 | 16/24 | car #97 534-588 n 10 gap 0 0.40-0.86 446,810,174,292 / 360,856,369,351 | E001 #97 |
| 00564 | 15.417–20.240 | bus 3 car 118 truck 23 | 23/23 | truck #2 450-582 n 23 gap 0 0.65-0.86 502,707,228,383 / 509,706,244,356 | E003 #2 |
| 00245 | 17.067–20.133 | car 159 truck 6 | 12/15 | car #2 516-600 n 15 gap 0 0.87-0.93 681,826,253,318 / 725,889,464,393 | — |
| 00795 | 14.493–20.706 | bus 27 car 27 person 6 truck 27 | 27/32 | truck #88 474-600 n 15 gap 7 0.37-0.64 563,687,92,180 / 493,831,195,388 | — |
| 00372 | 15.867–19.967 | car 117 truck 4 | 20/20 | car #2 480-594 n 19 gap 1 0.48-0.85 438,709,64,87 / 623,865,257,271 | E001 #2 |
| 00938 | 8.226–10.426 | car 13 | 0/11 | car #3 252-264 n 2 gap 1 0.46-0.59 674,390,54,46 / 692,397,58,38 | — |
| 00884 | 18.197–21.864 | car 81 truck 1 | 19/19 | car #123 558-666 n 19 gap 0 0.41-0.79 471,582,29,37 / 429,626,63,73 | E008 #123 |
| 00641 | 4.733–9.832 | car 35 truck 4 | 19/26 | car #8 204-294 n 14 gap 2 0.37-0.78 498,811,43,51 / 498,827,42,70 | — |

## Classification and controlled follow-up

Codes follow the mission. 1 means possible missed detection, 2 possible association error, 3 fragmented observations or selected history, 4 delayed recognition, 5 unreliable motion estimate, 6 missing ego data, 7 trigger or eligibility limit, 8 scenario matching and 9 insufficient evidence. Codes 6 and 9 apply across the board. Codes 1, 2 and 5 are hypotheses without actor and motion truth. Code 7 records a binding rule, not proof it is wrong. No failure is assigned to 8 as a cause. The four [partial analogies](p04_1-diagnostics.md) remain hypotheses.

| Clip | Codes | Observed mechanism | Testable correction or next measurement |
|---|---|---|---|
| 00822 | 2,5,7 | Truck 45 overlaps car 2. Car width stays near 0.22 until f564. The last three wider samples hit the range floor. Maximum selected closure is 0.1736 m/s. | Count duplicate suppression and lead time available from a shorter image growth history. |
| 00072 | 1,3,9 | Night. Car 75 has nine observations but only two then one selected. Car 77 moves farther right. No four-point history. | Count recovered low-score observations and obtain night actor recall. Do not count the historical 6.098 s alarm. |
| 00128 | 1,3,4 | Car 90 yields 0.6765 and 0.4603 s at f552/558. Width jumps to 0.201, vanishes at f564 then returns at 0.085. E003 is a tentative ccrm-50-20 only. | Test intermediate real frames and width vs height consistency. Never fill f564 to confirm. |
| 00205 | 3,4,7 | Car 30 grows after f582, reaches 2.7805 s at f606, disappears at f612 and later exceeds the usable width for inferred range. E002/E003 cannot repair the reset. | Measure same-track history retained across a short loss and onset delay. |
| 00408 | 2,3,9 | Seven leads. Truck 52 lasts three selected samples. Bus 55 expands to the left outside the corridor. Person 43 moves right. The crossing proposal at 26.288 s is too late. | Separate off-axis growth from path evidence. Obtain actor and lateral crossing labels. |
| 00457 | 3,5,9 | Car 28 moves far left with similar endpoint widths. Two finite estimates bottom at 4.4219 s. Short replacements 47/48/50 provide little evidence. | Compare two-axis expansion and bearing against labeled cross traffic. |
| 00471 | 4,7 | Car 1 remains visible. Other boxes displace it, then at f588/594 width exceeds 0.30. Last usable estimate is 1.948 s at f582. | Test per-track processing independent of the widest lead. Record confirmation time and latency. |
| 00900 | 4,7 | Car 65 persists across 26 frames. Bottom stays below 0.4 numerically until f588. Only f588/594 qualify before the range floor. | Compare growth before the height cut with trajectory support. Measure adjacent-traffic alarms. |
| 00841 | 2,5,7 | Car 20 overlaps truck 18, then moves right. Minimum 1.8691 s at f504. Subsequent growth cannot establish lane overlap. | Measure false deferrals on real cut-ins and false activations on adjacent traffic. |
| 00333 | 2,3,7 | Truck 98 displaces car 97 at f540. Only f564 supplies a finite 2.3804 s before the floor. Car 97 continues growing through f588. | Test overlap suppression and persistent image histories without extrapolated boxes. |
| 00564 | 2,5,9 | Truck 2 persists but bus 19/21 and car 22 compete. Very little net growth, maximum inferred closing 0.0158 m/s. E003 anchor f588 comes after the event. | Measure cross-class churn and late onset separately. Check if earlier evidence is adequate at all. |
| 00245 | 3,5,9 | Six leads. Car 2 grows on the right, 39 shrinks centrally. Only weak closure. Later onset on 135 at 30.2 s is unrelated by time. | Count unstable choices and require trajectory support. Label possible door or pedestrian conflict separately. |
| 00795 | 2,3 | Eight leads with bus, truck and car overlaps. At f582–600 boxes 88 and 99 nearly coincide. No stable selected history. | Test one-to-one class-family association. Count recoveries and check merges with actor labels. |
| 00372 | 3,4 | Car 2 drops at f558. Lows at f582/588/594 finish at 19.8 s, request 20.0 s and onset 20.2 s. Even nominal delays exceed the 0.167 s left. | Measure earlier sustained recognition at double sampling rate with both delays intact. |
| 00938 | 1,3,7,9 | Eight short IDs. No lead. Early car bottoms below 0.4, later detections peripheral. Empty f258/300/306. | Measure low-score recovery and actor coverage. Require real supporting samples even if no decision follows. |
| 00884 | 5,7,9 | Small car 123 persists but six estimates stay at or above 4.7387 s. Both onsets belong to other tracks outside the window. | Measure temporal consistency of small boxes and report every off-window onset. |
| 00641 | 3,5,9 | Car 8 alternates with 7/9, then width stays near 0.04. Minimum estimate 6.0229 s. No overlapping event. | Compare robust trends with single-width fluctuations and check low-light actor visibility. |

## Experiment plan fixed before implementation

Only 30 labeled local clips exist. Within each label, sort the five-digit IDs by SHA-256 of the ASCII ID. Use the first half for development and the rest for validation. Development positives are 00205, 00948, 00171, 00072, 00938, 00333, 00564, 00208, 00457 and 00471. Development normals are 01904, 01802, 01267, 01429 and 01518. Lock the replay settings before scoring validation. All 30 were previously inspected, so even split validation is exploratory. The three historical successes are all in development.

Compare both archived runs with causal individual-track expansion at the original stride, temporal smoothing, cross-class suppression and recovery, intermediate real Tiny observations at half stride, and path and persistence checks. Keep delay and onset scoring fixed. Report every arm, including regressions. Prefer timely gains without raising normal alarm clips, then fewer individual and off-window alarms. Reject reliance on privileged label timing, a single growing box or uncalibrated physical inputs. No new automatic scenario assignment or real braking authority follows from a replay.
