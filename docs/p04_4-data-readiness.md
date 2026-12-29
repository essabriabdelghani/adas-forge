# P0.4.4 | What the available video can establish

28 December 2026 · [Decision](p04_4-acceptance.md) · [Dataset options](p04_4-dataset-assessment.md) · [Physical evidence](p04_4-physical-validation.md) · [Evaluation design](p04_4-ground-truth-design.md)

**The existing material supports diagnosis and repeatability testing only.** All 30 clips have previous exposure. None provides independent conflict-actor identities, calibrated trajectories or measured brake response. The fixed P0.4.3 comparator remains available for offline research.

## What was audited

The [read-only audit](../backend/scripts/audit_p044.py) reran the frozen `temporal` primary over the 30 pinned caches. It checked source identities, exact boxes, sampled delays and downstream abstention for every primary request. The full comparison regenerated all four [historical exports](p04_3-acceptance.md#reproduce) in memory. No parameters were fitted.

There are 30 distinct video byte hashes, 20 positives and ten normal clips. Distinct files do not establish distinct trips. The training table has 1,500 labels but the project contains only the selected 30 videos. The local MP4 inspection found video and container metadata, no separate telemetry stream. Each video had one entry in the MP4 time-to-sample table. Cached times agreed with frame index divided by reported FPS to within 1.5 × 10⁻¹⁴ s. This is internal clock consistency only. Exposure times, dropped frames before encoding and offsets to any real brake signal are unknown. The ten normal files total about 330.93 nominal seconds. That short selected sample cannot establish a fleet false-activation rate.

The [historical window ledger](p04_3-window-evidence.csv) contains the **P0.4.2 control** on the previous twelve misses. Its detection locations and assigned IDs remain useful because the primary retains that association. All decision counts below come from a fresh **P0.4.3 primary** replay. Visual context comes from the [native-frame review](p04_3-failure-analysis.md). No object mentioned below has an independently verified conflict role.

## Nine missed windows

Frames are zero-based. Times are clip presentation seconds, rounded here after evaluation. The inclusive benchmark window starts two seconds before the annotated alert and ends at the annotated event. The deadline is the latest possible **completed confirmation** that can produce an in-window onset. Starting with the last sample at or before the event, find the latest request with room for the .15 s actuator delay. Then find the latest source available to that request after the .10 s sensor delay. Apply the replay's clock comparison at each step. The delays are configured. Physical latencies remain unknown.

| Clip | Window (s) | Deadline frame at time (s) | Samples / boxes | Motion fits | High readings | Eligible by deadline / in window |
|---|---|---|---:|---:|---:|---:|
| 00072 | 18.068–20.101 | 600 at 19.672 | 21 / 103 | 47 | 0 | 0 / 0 |
| 00938 | 8.226–10.426 | 303 at 10.100 | 22 / 37 | 3 | 0 | 0 / 0 |
| 00457 | 17.367–19.600 | 579 at 19.300 | 23 / 89 | 20 | 0 | 0 / 0 |
| 00841 | 14.167–19.000 | 561 at 18.700 | 49 / 182 | 81 | 0 | 0 / 0 |
| 00641 | 4.733–9.832 | 285 at 9.500 | 51 / 119 | 65 | 0 | 0 / 0 |
| 00822 | 16.633–19.500 | 576 at 19.200 | 29 / 292 | 192 | 5 | 0 / 3 |
| 00408 | 15.551–19.953 | 585 at 19.565 | 44 / 316 | 106 | 1 | 0 / 0 |
| 00245 | 17.067–20.133 | 594 at 19.800 | 31 / 441 | 268 | 2 | 0 / 0 |
| 00884 | 18.197–21.864 | 654 at 21.443 | 37 / 259 | 114 | 5 | 0 / 0 |
| **Total** | | | **307 / 1,838** | **896** | **13** | **0 / 3** |

Boxes include weak, clipped and unrelated detections. A fit is one track reading with enough history. A high reading can contribute to the same-track streak. Eligibility additionally requires persistence and geometry. The three eligible readings on 00822 are consecutive observations of one episode. Eight windows never reach eligibility. There is no evidence of a timely eligible reading being suppressed by the latch in these windows.

### Insufficient view or continuity

| Clip | Timestamped observations | Root cause and discriminating measurement |
|---|---|---|
| **00072** | At night the close right-hand body panel becomes discernible around f609–610 (19.967–20.000). A weak edge box at f612 (20.066) precedes track 112 at f615 (20.164), after the event. Track 105's only potential cue is f609, width rate .270/s. | **Late visibility and perspective.** The close entrant appears after f600. Earlier distant traffic cannot establish that actor's path. Need a right-side view, camera pose and yaw. |
| **00938** | Left edge clear at f304. The vehicle nose appears at f305 (10.167). Empty f306 precedes track 13 at f309/312 (10.300/10.400), scores .650/.772. Fourth observation at f318 (10.600). | **Late visibility during a turn.** First visible after f303. Only .126 s remains at first detection. No history exists for recovery. Need left-side coverage and turn geometry. |
| **00457** | A white sedan leaves view around 15.1–15.2. A corner appears at f575 (19.167). The f579 (19.300) edge box is clipped. Track 66 has one usable f585 (19.500) observation before clipping at f588. | **Blind interval and clipping.** At most two sampled instants from re-entry through the deadline. Linking across four seconds out of view is unsupported. Need side views, common IDs, roundabout paths and steering. |
| **00641** | The near car and rear lamp are visible from f0. The lower mask increasingly hides it. Track 12 holds f201/204 (6.700/6.800). Track 14 holds f222–234 (7.400–7.800), width about .113 at both ends. A weak f243 (8.100) box scores .215. The smaller track 13 peaks at .123/s among potential readings at 8.900. | **Loss of usable near-field geometry and intermittent association.** A farther car or adjacent truck could be mistaken for the nearest vehicle. Need uncropped near-field imagery, pitch, range and independent actor labels. |

### Lateral geometry and ambiguous actors

| Clip | Timestamped observations | Root cause and discriminating measurement |
|---|---|---|
| **00841** | Track 11 persists for 43 samples at f426–552 (14.200–18.400). Width grows .108 → .369 as centre x moves .562 → .814. At 16.800 both optical rates exceed the reference, yet its inner edge is at .554 and moving right. Clipping at 18.500 and 18.600 precedes track 22 at 18.800. | **Lateral path uncertainty before later fragmentation.** A pass and a developing sideswipe can look similar. Earlier continuity does not resolve this. Need lane-relative motion, yaw and side clearance. |
| **00408** | Night traffic and pedestrians. Only track 37 at f492 (16.455) goes high, at 14.7 detector pixels. At f567 (18.963) car 33 and truck 41 have centres .155 and .277. Both are left of the ±.20 corridor. The historical person proposal at 26.288 is too late. | **Actor ambiguity, peripheral motion and limited target classes.** One small observation cannot confirm. The comparator only considers motor vehicles. Need an identified conflict actor and lateral occupancy before attributing the event to a pedestrian or vehicle. |
| **00245** | Sedan 2 persists across all 31 samples. At f588 (19.600) width rate .674/s, height rate .404/s, centre .695. At f594 (19.800) the centre is .704. The inner edge crosses the axis at f597 (19.900) while the centre remains outside the corridor. The only highs are unrelated IDs 61 and 65 at 18.400 and 19.000, each below 20 detector pixels. | **Lateral geometry and a binding path rule.** No detector outage on the sedan. Apparent overlap arrives too late. Steering, calibrated footprints and relative lateral velocity are needed to distinguish lane entry from passing. |
| **00884** | Track 136 is high at 18.295. Left-side 140 reaches two highs at 18.492 and 18.590. The right-side crossing candidate 151 has a gap at f594, one high at f597 (19.574), then score .203 at f600 (19.672). The other high there is ID 144. Glare obscures the crossing. Onsets at 9.344 and 15.443 predate the window. | **Fragmentation, glare and crossing motion.** No three consecutive highs on one actor. Need independently linked cross-traffic boxes, occlusion flags and lateral path truth. The extra high on 136 relative to the older control does not repair the gap. |

### Temporal recognition and decision timing

**00822.** The central SUV, track 2, is observed on all 29 samples. Height rate remains negative at f570 (19.000). The first forecast-assisted high occurs at f573 (19.100). At the deadline f576 (19.200) the streak is two. The third qualifying observation arrives at f579 (19.300). The request at 19.400 leads to onset at 19.600, **.100 s after the event**. This is a temporal recognition and sampling limit. Counting the request as the onset would change the endpoint. Independent range rate, lead brake state, ego response and time synchronization would be needed to decide whether the physical AEB logic was late.

## Both new normal alarms on 01486

The [request ledger](p04_3-requests.csv) identifies two independent replay episodes on a night street lined with vehicles. For centre x and width w in image fractions, the model uses absolute offset in apparent widths `u = |x − .5| / w` and inner-edge clearance `c = |x − .5| − w/2`. Positive c means the observed box misses the image axis. The image axis alone does not define the driven path.

| Evidence | Track 139, optical-1 | Track 159, optical-2 |
|---|---|---|
| Confirmation frames | 588, 591, 594 | 711, 714, 717 |
| Source times (s) | 19.470, 19.570, 19.669 | 23.543, 23.642, 23.742 |
| Raw scores | .797, .848, .897 | .836, .855, .831 |
| Centre x | .661 → .675 | .654 → .692 |
| Width w | .126 → .167 | .111 → .183 |
| Offset u | 1.275 → 1.046 | 1.379 → 1.050 |
| Clearance c | .098, .089, .091 | .098, .105, .100 |
| Final projected u over .8 s | −.088 | −.270 |
| Request → delayed onset (s) | 19.868 → 20.066 | 23.940 → 24.139 |
| Observed c at onset | .131 | .137 |

**Why both fired.** Width increased faster than absolute centre displacement. Dividing by width made both objects appear to converge even as their centres moved farther right. The [frozen rule](../backend/app/vision/temporal.py) linearly extrapolates a nonnegative magnitude and accepts projections ≤ 1, including negative extrapolations. A negative result is outside the physical domain of an absolute offset. It cannot show that the object crossed the axis. The outward-edge guard permits a small increase relative to width growth, and both sequences passed. At the request instants, the replay was acting on older observations because of the configured sensor delay.

**Post-event checks only.** Track 139 still has u = 1.007 and c = .168 at f618 (20.464), close to the forecast horizon. Track 159 ends at f732 (24.238), c = .162, before its full forecast horizon. No missing observation was filled. Both tracks retained their IDs through confirmation and onset. There is no demonstrated identity switch. The scene is consistent with passing curbside vehicles. Their stationarity, actual lane overlap and ego motion are unknown.

The unchanged `without_convergence` comparison removes both alarms but loses 00208. On that positive, final projected u is .550 at f582 (19.400) and observed c turns negative at f594 (19.800). These observations isolate a weakness in the **optical decision rule**. They do not justify retuning against 01486 or declaring a physical controller defect. The third normal onset is the existing 01904 event at 28.000 on track 122.

**Disposition.** Missing ego motion and calibration affect every clip. The nine misses demonstrate different limits on the available evidence. There are no measured trigger conditions or actuator records against which to label the AEB controller correct or incorrect. The most informative new data would cover blind-side entrants, masked close leads, intersections, genuine cut-ins and ordinary passing beside parked traffic, with actor truth and a synchronized physical reference.
