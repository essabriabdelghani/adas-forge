# P0.4.3 | Where the warning time went

**Three of the twelve missed windows were recovered.** Only the pickup in 00564 belongs to the seven systematic misses. The approaching vehicle in 00208 yielded a different optical cue. In 00795 the earlier signal came before a track interruption. None establishes that physical braking would have avoided contact.

[Frame ledger](p04_3-window-evidence.csv) · [Request evidence](p04_3-requests.csv) · [All clip scores](p04_3-experimental-results.csv) · [Decision](p04_3-acceptance.md)

## Evidence and limits

The systematic set is the complement of the union of timely clips across the [25 P0.4.2 arms](p04_2-experimental-results.csv), excluding the two older controls. The other five windows were missed by the locked arm. We reviewed local source video before and through each event, including adjacent native frames at the sudden entries, and inspected the pinned Tiny detections every third source frame. Development was examined first. The other partition's detailed footage and new scores were examined after locking the algorithm. All clips had prior historical exposure.

The frame ledger covers **443 in-window samples, 2,764 boxes above 0.20 and nine empty samples**. It includes 157 clipped boxes. Each row gives zero-based source frame and detection index, presentation time, score, normalized top-left x/y and width/height, and the locked identity and optical evidence where available. Blanks can mean a rejected box or insufficient history. Track numbers are local to a replay. An archived event at the same time does not establish the same actor. The request ledger resolves shared detections separately.

The visible objects below are review hypotheses. There are no actor, box, identity, occlusion or maneuver labels. “First visible” denotes the earliest defensible sighting in the reviewed images. It is distinct from first detection, and identity across a blind interval remains uncertain. The deadline below is the **last possible source sample for a completed confirmation**, obtained by rounding sensor and actuator delays forward separately on each observed clock. An earlier warning cannot substitute for a delayed onset.

| Clip | Split | Scored interval (s) | Last source frame (s) | Samples | Boxes / above .35 | Locked IDs / singletons | Approach / potential / high readings |
|---|---|---|---|---:|---:|---:|---:|
| 00072 | Dev | 18.068–20.101 | 600 (19.672) | 21 | 103 / 50 | 9 / 2 | 26 / 1 / 0 |
| 00938 | Dev | 8.226–10.426 | 303 (10.100) | 22 | 37 / 25 | 8 / 0 | 0 / 0 / 0 |
| 00564 | Dev | 15.417–20.240 | 576 (19.862) | 46 | 398 / 292 | 13 / 3 | 129 / 17 / 1 |
| 00457 | Dev | 17.367–19.600 | 579 (19.300) | 23 | 89 / 47 | 9 / 4 | 13 / 0 / 0 |
| 00841 | Retrospective | 14.167–19.000 | 561 (18.700) | 49 | 182 / 106 | 11 / 3 | 66 / 11 / 0 |
| 00641 | Retrospective | 4.733–9.832 | 285 (9.500) | 51 | 119 / 77 | 7 / 0 | 22 / 6 / 0 |
| 00245 | Retrospective | 17.067–20.133 | 594 (19.800) | 31 | 441 / 342 | 35 / 7 | 137 / 2 / 2 |

Counts include all actors. A singleton has exactly one assigned observation within the interval. These are diagnostics of the association process. A physical fragmentation or switch rate would require identity truth.

**Ego information for all seven.** All 30 MP4s expose a video track and no separate telemetry track. The selection and training tables supply labels and times. Neither they nor the cache supply synchronized speed, steering, yaw, braking, measured depth or target motion. The archived 50 km/h and 120° field of view are assumptions and were excluded. Camera intrinsics, mounting orientation, road plane, lane boundaries, object dimensions and impact references are missing. Image expansion and occlusion are observable. Metric closing speed, available stopping distance, physical TTC and intervention eligibility remain unresolved in every case.

## Seven persistent failures

### 00072 · late right-side entry at night

The intersection and distant cars are visible well before the alert. A light body panel appears at the lower right around f609–610 (19.967–20.000 s) and the close white car becomes clear immediately afterwards. Reflections make a finer first-pixel claim unreliable. Tiny has a weak right-edge box at f612 (score about .32). Track 112 begins f615 (20.164 s), after the event. Track 105, already present at f543, has 20 of 21 window samples, with centre x .667 → .685 and width .075 → .080. Its lone potential reading at f609 has width rate .270/s. It cannot stand in for the close entrant. No overlapping archived event.

**Cause and observability.** The close entry appears after the source deadline, even before allowing time to build history. Timely actor-specific confirmation is unsupported. Turning perspective, glare and the missing right-side view preclude a defensible extrapolation from the distant cars. A side camera and synchronized steering could distinguish these paths.

### 00938 · late left-side entry during a turn

The industrial yard and truck hood dominate. The left margin is clear at f304. A dark vehicle nose enters at f305 (10.167 s), about .259 s before the event. Samples f303 and f306 are empty. Track 13 has only f309 and f312 inside the window, score .65 → .77, width .063 → .107 and height .199 → .273. Four observations first exist at f318, after the event. The earlier short IDs 6–12 concern small vehicles sweeping right. Only three motion fits exist in the window and none indicates approach. No overlapping archived event.

**Cause and observability.** A crossing object becomes visible after f303. Even immediate recognition at the first Tiny detection leaves .126 s, less than the two nominal delays. There is no pre-entry track to recover. Need left-side coverage, turn geometry and calibrated lateral motion.

### 00564 · lag after a change in growth

The red pickup is visible and tracked from f0. Track 2 has 46/46 observations, scores .58–.86, including a truck-to-car change at f576. Width falls from .228 at f450 to .186 at f543, then rises to .211/.217/.226 at f570/573/576. Over those three samples the longer width rates are .123/.188/.264 per second. Height is noisier. E003 is an archived approach starting at 19.655 s. The only locked high reading in the window belongs to small track 4 at f585, after the source deadline. The pickup's locked onset is 21.310 s.

**Cause and observability.** A continuous central image signal survives the change of scale. A short accelerating fit gives .567/.638/.564 per second and completes exactly at f576. Request 19.966 s, delayed onset **20.172 s**, about .068 s before the event. This is a narrow timing recovery. The first and last forecasts barely clear the optical threshold. A moving pickup, ego acceleration or changes in detector extent can produce similar evidence. Brake state and true gap remain unknown.

### 00457 · left blind interval at a roundabout

A white sedan is visible to the left from f0. A similar sedan leaves the view around f453–456. A front corner reappears at f575 (19.167 s), after being absent at f574. Identity across that interval cannot be established. A clipped left-edge car at f579 is rejected. Track 66 has just f585 (score .403, width .182) before another clipped box at f588. Earlier cars move left across the image. Track 37 runs f522–549 in the window, x .407 → .313 and height .064 → .055. Nearby tracks 61 and 62 do not establish continuity with the entrant. Track 60 has positive width rate but negative height trend at f552. Archived E004 covers 17.0–17.8 s on a different trajectory.

**Cause and observability.** There is a brief visual cue before f579, but insufficient samples for a fresh fit and three confirmations. Bridging roughly four seconds outside the frame would invent continuity. Side sensing, yaw and roundabout path geometry are needed to infer conflict earlier.

### 00841 · lateral overlap unresolved on a highway

A dark sedan appears ahead from f0, then lies to the right as the lane markings move across the image. The candidate track 11 starts f264, covers all 43 samples f426–552, scores .39–.90, centre .562 → .814 and width .108 → .369. At f504 both rates exceed the reference (.569/.661 per second) while the inner edge lies at x .554 and continues outward. E001 is an archived approach at 15.0–16.8 s. Late boxes at f555/558 are clipped, then a gap precedes track 22 at f564/570 with another clipped sample in between. The highest locked width rate among potential readings is only .204/s.

**Cause and observability.** The apparent pass and later lateral proximity are visible. The stable early track lacks reliable evidence of entry into the camera vehicle's path. The late return is after the deadline. Lane-relative trajectories, camera extrinsics and yaw or side range would distinguish passing from a sideswipe. No timely onset.

### 00641 · closest vehicle lost at the masked lower boundary

The nearest car, its illuminated rear lamp and a large truck on the right are visible from f0. The car's roof drops into the blurred lower strip. Candidate detections near x .46 begin the window weak at f144/147 (.23/.29). Track 12 holds f201/204, then track 14 holds f222–234 with width .113 → .113 and falling height. A weak f243 box (.215) is followed by loss of useful extent. Five samples have no detections. Track 13, centre .498 and width .043 → .042 over 28 observations f204–294, appears to capture a farther car. The large off-axis truck is intermittent on 15 and 16. No overlapping archived event. The old 18.8 s onset is far outside the interval.

**Cause and observability.** Queueing, lamp illumination and disappearance below the camera are visible. Reliable two-axis expansion of the closest car is absent. The video cannot resolve the responsible actor, gap or timing of physical contact. Lower-field coverage, camera pitch, relative range and braking telemetry would address the ambiguity. No timely onset.

### 00245 · close sedan moves right, then back toward the axis

The white sedan is visible from f0. Track 2 persists throughout all 31 samples, scores .86–.93. Centre moves from .664 to .735 while width increases .243 → .493. The inner edge moves right to x .617 at f540 then returns toward .5. At f588 width rate reaches .674/s but height rate is .404/s. The edge remains just outside at f594 and crosses at f597, beyond the source deadline. The centre remains beyond the .20 corridor. Track 37 shrinks centrally. The two locked high readings at f552/570 are different tracks 61/65 at 19.8/15.2 detector pixels. No archived event overlaps. The 31.7 s onset cannot repair the miss.

**Cause and observability.** The sedan's change of position and apparent closure are visible before the deadline. Later overlap is plausible but a lane change by the camera vehicle, lateral target motion and passing remain confounded. No reliable early collision-path evidence. Need longitudinal separation, lane trajectory and lateral clearance. No timely onset.

## Remaining five locked misses

| Clip | Evidence before the event | Outcome under the frozen primary |
|---|---|---|
| 00208 | A light vehicle approaches through the intersection. Track 80 runs f543–594 without gaps. Width .026 → .518. The centre moves left while offset in widths falls 1.371 → 1.143 at f576–582. E006 shares source boxes. | Projected convergence completes at 19.4 s, request 19.5, onset **19.7**, lead .10 s. Absolute edge clearance still grows .080 → .090. Physical overlap is unproven. |
| 00822 | Central SUV from f0, 29/29 observations on track 2. Visible lamp change and late expansion. Locked high readings start f576, confirmation f582, two samples too late. | Forecast advances confirmation to f579 (19.3 s). Request 19.4, onset **19.6**, still .10 s late. |
| 00408 | Night, car approaches from the left, red trucks and pedestrians. Track 33 changes x .240 → .155, truck 41 .329 → .155. Just one high reading on 37 at f492, 14.7 input pixels. | No request. A vehicle-only replay cannot resolve pedestrian intent. The historical crossing proposal is at 26.288 s, well past the event. |
| 00795 | A central white van is visible from f0 amid glare and an adjacent bus. Labels change across 54, 64 and 67. A weak f603 interrupts 64 after its single locked high reading at f600. | Forecast readings at f594/597 followed by observed growth at f600 give a 19.804 s request and **20.000 s** onset, .706 s early. No-weak tracking alone reaches 20.392 s. The van identity is plausible, unverified. |
| 00884 | Dark car visibly crossing from the right around f585–620, windshield glare. Track 151 fades by f600. Earlier track 140 reaches only two high readings at f564/567. Small track 130 persists for 37 samples and cannot substitute for the crossing car. | No timely onset. The remaining 9.344 and 15.443 s onsets predate the window. Need lateral motion and glare-resistant observations. |

Nine windows remain missed by every P0.4.3 arm. This is an empirical limitation of these observations and rules. The late boundary entries are distinct from the visible but ambiguous lateral cases and the late central confirmation on 00822.

**Timing credit and actor uncertainty.** On 00948 the locked and new replays credit track 82 at 20.268 s, just .02 s early. That box is on the right (centre .645 at f597) while a prominent vehicle enters from the left. This is a possible wrong-actor credit. No actor relabeling or subtraction was made. The same limitation applies to apparently successful predictions elsewhere.
