# P0.4.1 clip and failure register

28 December 2026 · [Engineering decision](p04_1-final-review.md) · [Event trace CSV](p04_1-trace.csv) · [Paired records](../backend/evaluations/p04_1/comparison.json) · [Prior frame review](p04_1-remediation.md)

## All 30 clips

Read clip IDs as five-digit strings. Samples, boxes, assigned tracks and extracted event counts agree between the frozen and experimental evaluations. Partial denotes an uncertain nominal proposal. Links and simulations are experimental counts. All times use the clip clock in seconds. A dash means absent or inapplicable. Onsets are replay transitions. The annotations contain no actual braking signal.

| Clip | Label | Samples | Boxes | Tracks | Events | Partial | Links | Sims | P0.4 onsets | Experimental onsets | Timely lead s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| 00822 | positive | 203 | 1206 | 128 | 1 | 0 | 2 | 1 | — | — | miss |
| 00208 | positive | 217 | 426 | 141 | 6 | 2 | 7 | 0 | 19.600 | 19.600 | 0.2 |
| 00072 | positive | 206 | 859 | 118 | 1 | 0 | 1 | 0 | 6.098 | — | miss |
| 00128 | positive | 202 | 929 | 163 | 3 | 1 | 4 | 1 | — | — | miss |
| 00205 | positive | 200 | 452 | 119 | 3 | 0 | 5 | 2 | — | — | miss |
| 00408 | positive | 162 | 635 | 82 | 1 | 1 | 1 | 0 | — | — | miss |
| 00948 | positive | 201 | 1168 | 236 | 8 | 0 | 10 | 0 | 20.268, 33.110 | 20.268, 33.110 | 0.02 |
| 00457 | positive | 201 | 585 | 78 | 4 | 0 | 4 | 0 | — | — | miss |
| 00471 | positive | 211 | 784 | 135 | 3 | 0 | 5 | 2 | — | — | miss |
| 00900 | positive | 206 | 1121 | 148 | 6 | 0 | 7 | 1 | — | — | miss |
| 00841 | positive | 196 | 567 | 57 | 2 | 0 | 2 | 0 | — | — | miss |
| 00333 | positive | 204 | 938 | 143 | 1 | 0 | 2 | 1 | — | — | miss |
| 00564 | positive | 195 | 1400 | 92 | 7 | 0 | 6 | 1 | — | — | miss |
| 00245 | positive | 202 | 1757 | 175 | 6 | 0 | 7 | 1 | 30.200 | 30.200 | miss |
| 00171 | positive | 95 | 378 | 95 | 1 | 0 | 2 | 1 | 9.600 | 9.600 | 0.47 |
| 00795 | positive | 209 | 926 | 143 | 2 | 0 | 1 | 0 | — | — | miss |
| 00372 | positive | 204 | 442 | 60 | 1 | 0 | 2 | 1 | 20.200 | 20.200 | miss |
| 00938 | positive | 90 | 31 | 13 | 0 | 0 | 0 | 0 | — | — | miss |
| 00884 | positive | 207 | 963 | 225 | 14 | 0 | 16 | 0 | 3.148, 33.246 | 3.148, 33.443 | miss |
| 00641 | positive | 95 | 167 | 15 | 3 | 0 | 2 | 1 | — | — | miss |
| 01924 | normal | 200 | 397 | 132 | 0 | 0 | 0 | 0 | — | — | — |
| 01429 | normal | 201 | 943 | 160 | 9 | 0 | 13 | 1 | 15.400, 20.600, 24.800 | 15.400, 20.600, 24.800 | — |
| 01904 | normal | 201 | 1330 | 217 | 6 | 0 | 7 | 1 | — | — | — |
| 01486 | normal | 192 | 1032 | 175 | 2 | 0 | 3 | 0 | 28.212 | 28.212 | — |
| 01171 | normal | 90 | 10 | 5 | 0 | 0 | 0 | 0 | — | — | — |
| 01518 | normal | 203 | 416 | 74 | 6 | 0 | 6 | 0 | 22.000 | — | — |
| 01889 | normal | 205 | 388 | 50 | 3 | 0 | 4 | 1 | — | — | — |
| 01286 | normal | 95 | 121 | 30 | 0 | 0 | 0 | 0 | — | — | — |
| 01267 | normal | 90 | 478 | 91 | 7 | 0 | 8 | 0 | 6.800 | 6.800 | — |
| 01802 | normal | 189 | 1026 | 152 | 9 | 0 | 9 | 0 | — | — | — |

The experimental controller changed three clips. It removed a 6.098 s early onset on 00072 and the 22.000 s normal onset on 01518. It delayed the second late onset on 00884 by one sample. The [paired records](../backend/evaluations/p04_1/comparison.json) retain the observations that deferred each request. No affected onset was timely. Four clips had no extracted event, including positive 00938.

## Seventeen missed windows

The interval is inclusive from alert minus 2 s through event. Frame numbers identify sampled source frames, spaced six apart. A reference such as `558:1 #90` means frame 558, zero-based detection index 1, model track 90. Boxes count all detections in the interval. Lead counts samples with a usable selected target. The last column gives the minimum finite estimated TTC in seconds or the limiting closure evidence. An overlapping event may start earlier or end later. Overlap alone cannot identify the conflict actor.

| Clip | Window s | Frames | Boxes | Lead | Selected track IDs | Overlapping events | TTC or limiting evidence |
|---|---|---|---:|---:|---|---|---|
| 00822 | 16.633–19.500 | 504–582 | 110 | 11/14 | 2, 45 | — | Max closure 0.1736 m/s |
| 00072 | 18.068–20.101 | 552–612 | 24 | 3/11 | 75 | — | No closure estimate |
| 00128 | 16.333–19.267 | 492–576 | 62 | 12/15 | 84, 86, 90 | E003 #90 | 0.4603 at 558:1 #90 |
| 00205 | 16.196–21.146 | 498–642 | 65 | 21/25 | 25, 30, 41, 43 | E002 #30, E003 #30 | 2.7805 at 606:1 #30 |
| 00408 | 15.551–19.953 | 468–594 | 90 | 17/22 | 40, 44, 46, 52, 54, 56, 58 | — | Max closure 0.0627 m/s |
| 00457 | 17.367–19.600 | 522–588 | 23 | 7/12 | 28, 47, 48, 50 | E004 #28 | 4.4219 at 534:0 #28 |
| 00471 | 16.267–19.833 | 492–594 | 46 | 14/18 | 1 | E002 #1, E003 #1 | 1.9480 at 582:0 #1 |
| 00900 | 15.942–21.177 | 492–642 | 161 | 7/26 | 64, 65, 70, 73, 76 | — | No closure estimate |
| 00841 | 14.167–19.000 | 426–570 | 56 | 13/25 | 18, 20 | E001 #20 | 1.8691 at 504:0 #20 |
| 00333 | 15.000–19.667 | 450–588 | 85 | 16/24 | 81, 91, 97, 98 | E001 #97 | 2.3804 at 564:0 #97 |
| 00564 | 15.417–20.240 | 450–582 | 144 | 23/23 | 2, 19, 21, 22 | E003 #2 | Max closure 0.0158 m/s |
| 00245 | 17.067–20.133 | 516–600 | 165 | 12/15 | 2, 39, 51, 52, 58, 59 | — | Max closure 0.1514 m/s |
| 00795 | 14.493–20.706 | 444–630 | 87 | 27/32 | 81, 83, 85, 88, 89, 96, 99, 102 | — | No closure estimate |
| 00372 | 15.867–19.967 | 480–594 | 121 | 20/20 | 2, 13, 35, 39 | E001 #2 | 0.9055 at 594:2 #2 |
| 00938 | 8.226–10.426 | 252–312 | 13 | 0/11 | — | — | No closure estimate |
| 00884 | 18.197–21.864 | 558–666 | 82 | 19/19 | 122, 123, 127, 130, 146 | E008 #123 | 4.7387 at 642:0 #123 |
| 00641 | 4.733–9.832 | 144–294 | 39 | 19/26 | 1, 7, 8, 9 | — | 6.0229 at 270:0 #8 |

### Why the windows failed and what to measure

The replay uses sampled TTC directly. The event extractor and scenario matcher run afterward. Changing their labels cannot recover a missed onset. The camera observes changing boxes. The lead selector chooses the widest eligible box in the central corridor. A lead change or loss resets the range history. At least four observations on one lead and estimated closure above 0.3 m/s are required for TTC. Three consecutive readings on the same lead below 1.8 s are required for a request. The following diagnoses locate the first observable limitation. They do not assign detector errors or ID switches without independent labels.

| Clip | Observed limitation and likely stage | Measurable follow-up |
|---|---|---|
| 00822 | A truck and car alternate at a crowded intersection. Seven closure estimates, all below the usable floor. | Compare the lead with a labeled conflict actor and measure signed range-rate residuals on the seven estimates. |
| 00072 | Only three selected car samples in the night window. No range regression. The removed early alarm was unrelated by time. | Annotate visibility frame by frame. Report actor detection recall and eligible-lead fraction separately in low light. |
| 00128 | Track 90 reached estimated TTC 0.6765 and 0.4603 s on frames 552 and 558. Frame 564 had no selected lead. Reacquisition at 570 restarted history. | Check frames 558–570 against persistent actor IDs. Count selection gaps, same-ID recoveries and completed three-reading streaks. |
| 00205 | The queue produced three finite TTC readings on changing leads. The minimum was 2.7805 s. | Compare track 30 range and closing rate with synchronized references. Count false lead changes versus true target changes. |
| 00408 | Seven selected IDs, one closure estimate below the floor. The person event begins after the window. | Label vehicle and pedestrian movements separately. Report conflict-actor coverage and event timing error for each class. |
| 00457 | Seven selected samples and four IDs in crossing traffic. Two finite estimates stayed above 4 s. | Measure heading and path overlap on the annotated actor. Report longitudinal versus crossing-event recall. |
| 00471 | The selected ID stayed 1 despite four empty samples. Six finite estimates never fell below 1.8 s. | Measure missing-lead runs and TTC error near the threshold against independent range-rate data. |
| 00900 | Seven usable selections across five IDs at a junction. No closure estimate. | Label the lateral entry interval and actor. Count detection losses, association breaks and corridor exclusions independently. |
| 00841 | Two leads and 12 empty samples. The lowest estimate was 1.8691 s on track 20. Path alignment is uncertain. | Measure adjacent-lane selection and TTC error separately. Keep the trigger fixed during evaluation. |
| 00333 | Four selected IDs, eight empty samples and one finite estimate on track 97. | Measure actor recall and the share of visible time with four consecutive selected observations. |
| 00564 | Continuous lead coverage masks four identities. Nine window closure estimates stayed below the floor. E003 uses an anchor at 20.276 s, after the event. | Check identity and pose against labels, then compare causal coverage with retrospective event overlap. |
| 00245 | Six IDs and one weak closure estimate. E006 on track 135 produced a later onset at 30.200 s. | Annotate the target near the event and later passage independently. Score actor-specific onset timing and wrong-actor alarms. |
| 00795 | Eight selected IDs among cars, buses and trucks. Even 27 selected samples supplied no stable closure estimate. | Label occlusions and persistent identities. Measure switches, fragmentation and the longest usable range history per actor. |
| 00372 | Track 2 reached the third low at 19.800 s. Sampled request at 20.000 s and onset at 20.200 s missed 19.967 s. Nominal delays alone exceed the remaining 0.167 s. | On independent higher-rate records measure threshold crossing, confirmation, request and onset delays separately. Keep late detections in the miss count. |
| 00938 | Thirteen car detections on tracks 2–9. None passed all lead filters. Central boxes were too high, later boxes peripheral or clipped. No extracted event. | Label the conflict actor and count exclusions by image height, lateral position, clipping and width. Measure cross-traffic coverage independently. |
| 00884 | Five IDs. Six finite estimates stayed above the trigger. Two alarms occurred outside the window. | Compare actor IDs for the annotated interval with tracks 10 and 184. Measure wrong-actor activations per driving hour on longer labeled sequences. |
| 00641 | Four leads near a queue. Minimum estimate 6.0229 s and no overlapping extracted segment. | Compare range rate on track 8 with a reference and log which segment-duration or distance-trend checks exclude the conflict. |

## All 13 experimental onsets

These rows join the three delayed observations, the last source timestamp, command and onset. Every listed triple belongs to a single selected track. A changing detection index within the frame is compatible with a stable ID.

| Clip | Timing | Event and track | Frame and detection | Estimated TTC sequence s | Source s | Request s | Onset s |
|---|---|---|---|---|---:|---:|---:|
| 00208 | timely | E006 #81 | 564:0, 570:0, 576:0 | 0.9608, 0.7120, 0.5396 | 19.200 | 19.400 | 19.600 |
| 00948 | timely | E003 #69 | 582:2, 588:1, 594:0 | 1.3698, 1.2524, 0.9591 | 19.866 | 20.067 | 20.268 |
| 00948 | late | E006 #176 | 966:1, 972:2, 978:0 | 1.1123, 0.8690, 0.5822 | 32.709 | 32.910 | 33.110 |
| 00245 | late | E006 #135 | 882:6, 888:7, 894:4 | 1.4982, 1.3029, 1.2601 | 29.800 | 30.000 | 30.200 |
| 00171 | timely | E001 #6 | 264:1, 270:1, 276:1 | 1.5356, 1.2500, 0.9676 | 9.200 | 9.400 | 9.600 |
| 00372 | late | E001 #2 | 582:0, 588:0, 594:2 | 1.3912, 1.2324, 0.9055 | 19.800 | 20.000 | 20.200 |
| 00884 | early | E001 #10 | 72:1, 78:1, 84:1 | 1.3510, 1.2037, 1.0992 | 2.754 | 2.951 | 3.148 |
| 00884 | late | E013 #184 | 996:0, 1002:1, 1008:1 | 1.3663, 1.1374, 0.9595 | 33.049 | 33.246 | 33.443 |
| 01429 | normal | E004 #55 | 438:0, 444:0, 450:0 | 1.4707, 1.1799, 0.9677 | 15.000 | 15.200 | 15.400 |
| 01429 | normal | E006 #78 | 594:0, 600:0, 606:0 | 1.5881, 1.1239, 0.9256 | 20.200 | 20.400 | 20.600 |
| 01429 | normal | E008 #96 | 720:1, 726:0, 732:2 | 1.2744, 1.1627, 1.0607 | 24.400 | 24.600 | 24.800 |
| 01486 | normal | E002 #135 | 828:3, 834:1, 840:0 | 1.7197, 1.4954, 1.6300 | 27.815 | 28.013 | 28.212 |
| 01267 | normal | E002 #25 | 180:1, 186:1, 192:0 | 1.2910, 1.0538, 0.8563 | 6.400 | 6.600 | 6.800 |

### Five normal onsets on three clips

All five involve expanding car boxes. The corridor admits off-axis traffic and apparent width growth translates into estimated longitudinal closing speed. The path test retained the requests because the available geometry did not consistently support separation. The clip labels establish benchmark false alarms. They cannot establish which real maneuver would have been appropriate.

| Clip and onset s | Confirmation evidence and reason retained | Next measurement |
|---|---|---|
| 01429 · 15.400 | Track 55, right curb. Width grew from 0.072 to 0.107 of the image. Lateral offset in box widths contracted. | Measure lateral clearance and camera yaw versus the normalized offset on wet curbside passages. |
| 01429 · 20.600 | Track 78, left queue. Width grew from 0.131 to 0.174. Inner-edge motion reversed. | Compare the edge reversal to annotated boxes, then report the decision's sensitivity to localization error. |
| 01429 · 24.800 | Track 96, left sedan. Width grew from 0.134 to 0.173. Final normalized displacement failed to exceed its previous maximum. | Measure heading and path occupancy around the signal and report the false activation rate on turning approaches. |
| 01486 · 28.212 | Track 135, right-side vehicle at night. Width grew from 0.190 to 0.203. Width-normalized offset was nearly constant. | Measure localization jitter and path assignment error by illumination on a separate night set. |
| 01267 · 6.800 | Track 25, right row. Width grew from 0.085 to 0.133. Normalized displacement contracted. | Collect forward and lateral range ground truth. Compare decisions on adjacent pass-bys and genuine cut-ins. |

**Removed normal onset.** On 01518 track 39, frames 636, 642 and 648 end at 21.600 s. Increasing edge clearance and the final normalized offset met the experimental condition. A warning remained at 21.800 s. The last width decreased relative to the middle sample. Test the stability of this decision under measured box noise and count missed genuine cut-ins before considering operational use.

**Five positive off-window onsets.** The 00948 and 00245 late alarms involve later tracks, 00372 is a delayed confirmation, and 00884 has separate early and late passages. Keep these separate from the normal-clip rate. To determine actor correctness, annotate each source track and compare identity and entry times against the actual conflict. The very short 0.02 s timely lead on 00948 is smaller than a sampling period.

## Four partial analogies, zero confirmed

A partial analogy is a stored `proposed_id` with an `uncertain` assessment. None has a populated experimental `scenario_id`. The horizontal interval is normalized image x at the anchor. The central proxy is 0.5. The other 111 events are unmatched for nominal patterns under the stated assumptions. See [all 1,380 decisions and reasons](../backend/evaluations/p04_1/report.json) and the [12 case definitions](../backend/app/judge/aeb_sim.py).

| Clip | Event and track | Interval s | Anchor detection and time s | Horizontal interval | Prior proposal | Current requirement links |
|---|---|---|---|---|---|---|
| 00208 | E003 #42 | 5.800–6.400 | 192:0 at 6.400 | 0.293–0.335 | ccrm-50-20 | REQ-004 |
| 00208 | E006 #81 | 18.200–19.400 | 576:0 at 19.200 | 0.328–0.420 | ccrs-50 | REQ-004, REQ-006 |
| 00128 | E003 #90 | 17.800–18.600 | 552:1 at 18.400 | 0.557–0.669 | ccrm-50-20 | REQ-004 |
| 00408 | E001 #66 | 24.281–26.288 | 786:0 at 26.288 | 0.653–0.681 | crossing | REQ-004 |

* **00208 E003** precedes the timing window. The anchor lies entirely left of centre. Apparent opposing traffic makes a same-direction slower lead uncertain. Compare measured heading, lane and velocity to the moving-target definition.
* **00208 E006** overlaps the timely replay but the off-axis car could be approaching or turning. Near-zero inferred forward speed cannot establish stationarity. Measure target displacement and overlap in road coordinates.
* **00128 E003** stays to the right at the anchor, with glare and a subsequent lost selection. Verify same-lane occupancy, track continuity and independent forward speed before comparing with the nominal 20 km/h lead.
* **00408 E001** is later than the annotation. The person remains to the right and shrinks. Measure lateral velocity, path intersection time and longitudinal gap relative to the ego trajectory.

For each case, record which required attributes were independently measured. Score per-case precision, recall and abstentions against independent maneuver labels on a held-out split. Cases with no supported attributes remain unresolved. The existing matcher has no automatic confirmation path.

## All 16 retained P0.2 projections

Gap and median positive closure are visual estimates. Target speed uses the assumed 50 km/h ego speed. Times are predictions on the same clip clock. Only three pairs have a subsequent onset supported by a request on the same event track. A dash means no eligible pair. The last column is solver minus replay. Every modeled outcome was `speed_matched`. No actual brake onset or impact speed was available for comparison.

| Clip | Event and track | Anchor frame at s | Gap m | Closure m/s | Target km/h | Solver s | Replay s | Difference s |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 00822 | E001 #2 | 114 at 3.800 | 2.509 | 0.55965 | 47.99 | 6.740 | — | — |
| 00128 | E001 #6 | 114 at 3.800 | 4.434 | 0.6074 | 47.81 | 9.550 | — | — |
| 00205 | E002 #30 | 558 at 18.295 | 4.919 | 0.7089 | 47.45 | 23.685 | — | — |
| 00205 | E003 #30 | 600 at 19.672 | 3.543 | 1.05455 | 46.2 | 21.482 | — | — |
| 00471 | E002 #1 | 498 at 16.600 | 3.911 | 1.421 | 44.88 | 17.810 | — | — |
| 00471 | E003 #1 | 576 at 19.200 | 2.757 | 1.14845 | 45.87 | 20.060 | — | — |
| 00900 | E002 #23 | 234 at 7.672 | 3.241 | 2.4237 | 41.27 | 7.922 | — | — |
| 00333 | E001 #97 | 564 at 18.800 | 2.195 | 0.9219 | 46.68 | 19.640 | — | — |
| 00564 | E003 #2 | 588 at 20.276 | 2.865 | 0.8948 | 46.78 | 21.936 | — | — |
| 00245 | E006 #135 | 888 at 29.600 | 4.813 | 3.6937 | 36.7 | 29.850 | 30.200 | -0.35 |
| 00171 | E001 #6 | 234 at 7.800 | 7.429 | 1.4978 | 44.61 | 11.210 | 9.600 | +1.61 |
| 00372 | E001 #2 | 582 at 19.400 | 3.741 | 2.6887 | 40.32 | 19.650 | 20.200 | -0.55 |
| 00641 | E003 #15 | 558 at 18.600 | 5.732 | 2.5423 | 40.85 | 19.310 | — | — |
| 01429 | E009 #57 | 792 at 26.400 | 2.781 | 1.5391 | 44.46 | 26.660 | — | — |
| 01904 | E002 #4 | 270 at 9.000 | 5.217 | 1.2575 | 45.47 | 11.600 | — | — |
| 01889 | E001 #1 | 330 at 10.784 | 9.576 | 0.76115 | 47.26 | 21.824 | — | — |

The predictions use a constant-speed target initialized at the anchor. The closing-rate statistic can include samples later than the anchor. This prevents interpreting solver onset as live anticipation, even for 00372. In 00564 the anchor itself is later than the annotated event. In 01429 only E009 qualifies for simulation, while the three normal alarms belong to E004, E006 and E008. No forecast has been substituted for an observed outcome.
