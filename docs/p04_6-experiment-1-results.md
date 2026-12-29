# P0.4.6 | Experiment 1 — Earlier detection of sustained central expansion

**C. No demonstrated improvement.** All 19 requests, their observed boxes, track IDs, request times and delayed onsets matched the control. Three readings passed both the transition and rate tests. All were on 00822 and the control already marked each one high. It did not advance the zero-lead onset. Keep the P0.4.5 combined control for historical comparison.

Starting point `709f0d56c00587a36594e5dd5eb8325d57a7af81` · [Step 1 diagnosis](p04_6-root-cause-analysis.md) · [P0.4.5 decision](p04_5-acceptance.md)

## Question and plan fixed before implementation

Can a transition from stable or shrinking apparent size to sustained growth yield earlier delayed onsets on established central tracks? The four inspection candidates are 00822, 00564, 00333 and 00471. No candidate ID enters the estimator. Both Nexar partitions were already inspected. **Every comparison on these 30 clips is retrospective. Offline benchmark improvements do not establish real-world ADAS safety.**

1. Reproduce the combined control and compare all eight historical configurations to the pinned publications before evaluating a new cue. Stop on divergence.
2. Fit one shared change time for width and height with separate robust slopes on either side. Use the existing reference on observed post-change width growth and require corroborating height growth. Add this cue to the combined replay as the primary comparison. Keep three observed confirmations, confidence, geometry, vetoes, delays and latch.
3. Isolate long history, a fixed recent suffix and the segmented fit by removing only the existing central acceleration shortcuts in diagnostic arms. Fix four observations as minimum segment support from the original four-point fit. Increase the post-change minimum to five and six separately, without selecting a new primary. Keep the slope median fixed.
4. Test causal and failure boundaries. Run every arm on the whole benchmark, audit every request, repeat under a fresh output name, check all historical pins and run the full backend suite. Leave all existing tests, applications and publications unchanged.

## Inspection and baseline reproduction

- [Association and expansion](../backend/app/vision/anticipation.py) use observed boxes every third native frame, an inclusive 0.8 s history, at least four samples and a median of pairwise reciprocal-size slopes. Reacquisition clears persistence. Weak extensions cannot seed a track or confirm. [P0.4.2](p04_2-optimization-report.md) already tried a responsive half-window and added an off-window episode.
- [Temporal reasoning](../backend/app/vision/temporal.py) already extrapolates log-width acceleration from recent and full slopes. Its responsive variant added an early 00948 activation. [P0.4.5](../backend/app/vision/p045_motion.py) adds monotone two-axis growth, edge arrival and an invalid projected-offset veto. Risks include correlated detector jitter, earlier false alarms, lost latched requests, wrong actors and apparent expansion during passing.
- The [historical driver](../backend/scripts/evaluate_p045.py) obtains the 1.8 s optical reference, 100 ms sensor delay and 150 ms actuator delay from archived parameters. These are experimental settings linked to drafts. [Frozen scoring](../backend/app/vision/validation.py) credits the first delayed onset in [alert − 2 s, event], inclusive. Normal clips with any onset, individual normal episodes, positive off-window onsets and any-onset whole-clip metrics have distinct denominators.

The relevant call path is `temporal.associations` → `p045_motion.reading` → `temporal._reading` → `anticipation.observe`. In `temporal._forecast`, let $f$ and $l$ be the last-four and full-history median pairwise log-width slopes. Let $a$ be half the recent span plus both delays and $b$ half the difference between the two start times. The existing extrapolation is $f+(f-l)a/b$ when $0<l<f$ and the supporting gates pass. The proposed fit instead measures growth since a variable observed split. It does not extrapolate either extent.

After `temporal._confirmed`, `p045_motion.replay` owns the latch and clock. The driver uses `validation.score_clip` and `aggregate` for the published metrics, `evaluate_p043.trace` for the request ledger and `audit_p044.audit_event` to verify observed evidence.

Before implementation, an in-memory full rerun matched both local P0.4.5 runs and the published tables byte for byte with LF text (240 clip rows, 24 summaries, 156 requests). Combined reproduced **13/20 timely, seven misses, 12 strictly pre-event, median 230 ms, one affected normal in ten, five positive off-window episodes and whole-clip F1 0.800**. The mean of the unrounded credited leads was 479.132 ms.

## Method and isolation

The [estimator](../backend/app/vision/p046_expansion.py) receives one local track's observations through the current frame. The [driver](../backend/scripts/evaluate_p046.py) uses the same pinned Tiny detections and association for all arms. No fitting uses clip ID, event time, event label, simulated braking state or future boxes. The driver associates labels with replay output only for scoring. No production dependency imports this experiment.

### Calculated rates and shared change time

For either normalized extent $s$ (width or height) and a segment ending at observation $e$, reuse the original expansion estimator in reciprocal seconds.

$$
g_s = \operatorname{median}_{i<j}\left[s_e\frac{1/s_i-1/s_j}{t_j-t_i}\right].
$$

The pairwise median uses the real time differences. In reciprocal size the fitted slope is $-g_s/s_e$. Fit the intercept as the median of $1/s_i + (g_s/s_e)(t_i-t_e)$. A line's errors are the absolute deviations from that median. This allows different rates for width and height. No assumed object dimensions or metric range enter the calculation.

For every possible observed split frame in the current history, fit the prefix and suffix independently. Each includes the split observation. The lines can have different intercepts. Give the split residual half weight on each side. Sum the absolute errors separately by axis and multiply each sum by that axis's **current full-history extent** to compare dimensionless losses. Select the split minimizing the sum of the two losses, breaking exact ties in favour of the earliest split. Select before checking growth. Compare with a single line on the whole history.

A transition requires all of the following.

- The fitted prefix is flat or shrinking on at least one axis (rate ≤ 0).
- Both axes have strictly lower split loss than single-line loss. Each suffix rate must be positive and exceed both its own prefix and full-history rate.
- A transition contributes a high only if the observed suffix width rate exceeds the original 1/1.8 per second. Height must corroborate growth, with no proportional-growth assumption.

The prefix needs four observations. The only new window choice is minimum suffix support $k$ including the split. Four matches the existing recent fit and yields six pairwise slopes per axis. The total minimum is $4+k-1$. Five and six test one and two extra observations within the unchanged 0.8 s history, which typically holds eight or nine observations. The fixed median has no bandwidth, clipping or tuning parameter. A positive loss reduction describes the fit. It does not establish statistical significance. Short histories, detector jitter and the extra degrees of freedom can make the chosen split unstable.

### Eligibility and timing

The added cue requires at least seven consecutive, unclipped, same-class observations at native stride three, all covering the image axis and scoring above 0.35, with median confidence ≥ 0.50. Retain net width growth, positive full-history width rate, an inward edge, centre within ±0.20 image width and within 0.25 apparent widths, and current width ≥ 64 pixels at the 416-pixel detector scale. The last four measurements must increase strictly in both axes. These are inherited [P0.4.3](p04_3-temporal-optimization.md) and [P0.4.5](p04_5-optimization-report.md) central guards. No off-axis veto is overridden.

The baseline high and added cue form a union in the primary arm. A frame contributes at most one high. A failed high clears the streak. A missing observation supplies no high and reacquisition resets persistence. An isolated spike cannot supply three readings. A reversal invalidates monotone support for the added cue. The original evidence can qualify independently. The existing same-track three-reading check, median confidence guards, 32-pixel final scale floor, trajectory check and invalid-projection veto remain active. Mixed evidence must still come from three actual consecutive observations of one local track.

The frozen replay has no callback argument. A private Python function binding uses its exact code object with only the global reading function replaced in a copied namespace. It never patches the live module. This depends on the frozen function's global lookup and is restricted to research. [Tests](../backend/tests/test_p046_expansion.py) check code identity, baseline isolation, prefix invariance and sampled timing.

The frozen clock alone generates requests and onsets. It picks the latest source available after the sensor delay, then the first sample at or after request plus actuator delay. It ranks competing tracks by the original width rate. No delay is removed or subtracted again. The shared latch can be held by any track with potential risk and width rate at least the reference divided by 1.5. It releases after strictly more than one second clear. Duration below is the calculated **delayed onset to sampled latch release**, never physical brake duration. Missing release or onset leaves duration undefined.

## Complete benchmark results

| Measure | P0.4.5 combined | Primary, combined plus segmented fit |
|---|---:|---:|
| Timely anticipation | 13/20 | 13/20 |
| Missed windows | 7/20 | 7/20 |
| Strictly before event in window | 12/20 | 12/20 |
| Official median lead | 230 ms | 230 ms |
| Mean lead from original timestamps | 479.132 ms | 479.132 ms |
| Normal clips with alarms | 1/10 | 1/10 |
| Normal episodes | 1 | 1 |
| Positive off-window episodes | 5 | 5 |
| Whole-clip precision | 0.933333 | 0.933333 |
| Whole-clip recall | 0.700000 | 0.700000 |
| Whole-clip F1 | 0.800000 | 0.800000 |
| Lost timely detections relative to control | 0 | 0 |
| Earlier / later retained onsets | 0 / 0 | 0 / 0 |
| Changed credited local track | 0 | 0 |
| Possible wrong-actor credits flagged in Step 1 | 2 | 2 unchanged |
| Confirmed wrong-actor count | Unknown | Unknown |

**Observed.** The 15 historical development clips yielded 7/10 timely, one affected normal and zero positive off-window episodes in each arm of this primary comparison. The other 15 yielded 6/10, zero affected normals and five positive off-window episodes. Neither partition is an independent test.

**Calculated.** Whole-clip TP/FP/FN/TN remained 14/1/6/9. The median uses the scorer's two-decimal seconds per hit. The supplementary mean and paired changes use unrounded event and onset times. At the displayed precision, five credited onsets still have at most 100 ms of lead. This count defines no acceptance threshold. No onset time, confirmation frame/index, track, detector box or episode duration changed between the control and primary.

**Unverified.** The two specific concerns are the right-side track 82 against a visible left entrant on 00948 and increasing edge clearance during track 80's confirmation on 00208. These two review flags cannot establish an error count or exclude other attribution problems. No independent actor labels establish correctness on any of the 13 credits. Local ID continuity does not establish physical identity.

### All positive clips

Times are seconds. Leads are milliseconds, displayed to three decimals. Δ is primary lead minus control lead before rounding. A dash means no qualifying onset, so a lead or change is undefined. The listed track is the same in both arms. Off-window counts are also identical. Neither a request nor an earlier off-window episode substitutes for the first qualifying onset.

| Clip | Track | Control onset | Primary onset | Control lead | Primary lead | Δ ms | Strictly before, both | Off-window, each |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| 00072 | — | — | — | — | — | — | Miss | 0 |
| 00128 | 77 | 17.500000 | 17.500000 | 1767.000 | 1767.000 | 0 | Yes | 0 |
| 00171 | 5 | 9.000000 | 9.000000 | 1067.000 | 1067.000 | 0 | Yes | 0 |
| 00205 | 38 | 20.852459 | 20.852459 | 293.541 | 293.541 | 0 | Yes | 0 |
| 00208 | 80 | 19.700000 | 19.700000 | 100.000 | 100.000 | 0 | Yes | 0 |
| 00245 | 2 | 20.100000 | 20.100000 | 33.000 | 33.000 | 0 | Yes | 0 |
| 00333 | 100 | 19.500000 | 19.500000 | 167.000 | 167.000 | 0 | Yes | 0 |
| 00372 | 56 | 19.500000 | 19.500000 | 467.000 | 467.000 | 0 | Yes | 0 |
| 00408 | — | — | — | — | — | — | Miss | 0 |
| 00457 | — | — | — | — | — | — | Miss | 0 |
| 00471 | 1 | 19.600000 | 19.600000 | 233.000 | 233.000 | 0 | Yes | 0 |
| 00564 | 2 | 20.172414 | 20.172414 | 67.586 | 67.586 | 0 | Yes | 0 |
| 00641 | — | — | — | — | — | — | Miss | 0 |
| 00795 | 64 | 20.000000 | 20.000000 | 706.000 | 706.000 | 0 | Yes | 0 |
| 00822 | 2 | 19.500000 | 19.500000 | 0.000 | 0.000 | 0 | No, at event | 0 |
| 00841 | — | — | — | — | — | — | Miss | 0 |
| 00884 | — | — | — | — | — | — | Miss | 2 |
| 00900 | 73 | 19.868852 | 19.868852 | 1308.148 | 1308.148 | 0 | Yes | 3 |
| 00938 | — | — | — | — | — | — | Miss | 0 |
| 00948 | 82 | 20.267559 | 20.267559 | 19.441 | 19.441 | 0 | Yes | 0 |

### Why the four candidates did not move

All four retained the observed supporting boxes and inclusive credit. None became newly pre-event. Frame/index pairs refer to the pinned detector observations. Rates below are per second.

- **00822, track 2.** At 18.900 the most recent four heights included a decline before the recovery. The joint fit first passed at 19.000 on 570/0. Its pre-change rates were −0.0216 and −0.1694, post-change rates 0.5630 and 0.2334, and full rates 0.2296 and −0.0777 (width, height). The control already qualified this frame through simultaneous growth. The other two highs, 573/2 and 576/3, also coincided. Confirmation at 19.200 led to request at 19.300 and onset at 19.500, exactly at the event. This remains zero pre-event margin.
- **00564, track 2.** At 570/1 and 573/2 the fitted suffix width rates were 0.2809 and 0.2900. Neither cleared 0.556. The corresponding full-history height rates were 0.1957 and 0.2539, compared with 0.4304 and 0.3355 on the suffix. A class change at 576/2 disqualified that frame from the new fit. The original acceleration forecasts of 0.5674, 0.6376 and 0.5640 preserved the three highs. Confirmation at 19.862, request at 19.966 and onset at 20.172 left about 68 ms.
- **00333, track 100.** At 570/0, 573/0 and 576/0 the centre offset in observed widths was 0.351, 0.375 and 0.377, beyond the 0.25 limit for an additional central cue. The ordinary axis rule qualified with width rates 0.647, 0.631 and 0.590. No eligible split fit occurred anywhere on this clip. The request at 19.300 produced onset at 19.500.
- **00471, track 1.** Two earlier highs at 18.700 and 18.800 broke at 18.900. At frame 570 (19.000) both prefix rates were positive and the suffix width rate was only 0.440. At 573/0, 576/0 and 579/0 the ordinary width rates reached 0.628, 0.674 and 0.686. The suffix width rate exceeded the reference at frames 576, 579 and 591, but both prefix rates were already positive. No qualifying transition occurred. The request at 19.400 produced onset at 19.600.

The other nine retained credits had zero paired change. In particular, 00245 retains about one native frame of lead (33 ms) through the signed edge-arrival rule, and 00948 retains just 19.441 ms. An inclusive hit alone cannot show useful physical stopping time.

### Seven unchanged misses

No primary fit passed on these clips. The unchanged windows and timestamps are documented in the [frame-level diagnosis](p04_6-root-cause-analysis.md#seven-missed-windows). No missed detection was forced into the scored set.

| Clip | Last possible confirmation (s) | Evidence limiting recovery |
|---|---:|---|
| 00072 | 19.672 | Right entrant visible around 19.967. Track 112 starts after the event. |
| 00938 | 10.100 | First visible nose at 10.167. Track 13 starts at 10.300. |
| 00457 | 19.300 | Clipped re-entry and a single usable track 66 observation at 19.500 after a long blind interval. |
| 00841 | 18.700 | Track 11 expands while its inner edge moves right. Image evidence cannot distinguish passing from lateral conflict. |
| 00641 | 9.500 | The near vehicle disappears into the mask. Tracks 12 and 14 fragment and track 13 may be a farther vehicle. |
| 00408 | 19.565 | Track 37's only high had a box just 14.7 pixels wide. Peripheral vehicles and pedestrians lack verified conflict roles. |
| 00884 | 21.443 | No three consecutive same-track highs. Track 151 at frame 597 remains vetoed as documented in the [erratum](p04_6-root-cause-analysis.md#erratum-for-track-151). |

### All normal clips

| Clip | Control onsets (s) | Primary onsets (s) |
|---|---|---|
| 01171 | None | None |
| 01267 | None | None |
| 01286 | None | None |
| 01429 | None | None |
| 01486 | None | None |
| 01518 | None | None |
| 01802 | None | None |
| 01889 | None | None |
| 01904 | 28.000 | 28.000 |
| 01924 | None | None |

On 01904, track 122 at 825/5, 828/4 and 831/2 satisfied the existing closing-edge rule at 27.500–27.700. Clearance contracted from 0.0201 to 0.0097 of image width as apparent width grew. The 27.800 request yielded onset at 28.000. The shared latch released at 38.400, a 10.400 s replay interval that other tracks can prolong. This is neither measured braking nor proof that the same actor persisted. On 01486 the two previously removed alarms stayed absent. No new primary fit occurred on a normal clip, so unchanged normal counts say little about false-alarm risk on unseen data.

### Five positive off-window episodes

Each row has identical track, confirmation, request, onset, release and duration in the control and primary. There were **zero additions, removals, timing shifts or reassignments**. The same five persist in every diagnostic arm. The extra late episodes from disabling forecasts are itemized separately below.

| Clip | Track | Confirmation frames | Request (s) | Onset (s) | Release (s) | Duration (s) | Timing |
|---|---:|---|---:|---:|---:|---:|---|
| 00900 | 28 | 135, 138, 141 | 4.820 | 5.016 | 9.836 | 4.820 | Early |
| 00900 | 67 | 450, 453, 456 | 15.148 | 15.344 | 17.311 | 1.967 | Early |
| 00900 | 114 | 1068, 1071, 1074 | 35.410 | 35.607 | 38.754 | 3.148 | Late |
| 00884 | 50 | 267, 270, 273 | 9.148 | 9.344 | 13.967 | 4.623 | Early |
| 00884 | 95 | 453, 456, 459 | 15.246 | 15.443 | 17.902 | 2.459 | Early |

The 00900 window is 15.942–21.177 s. Tracks 28 and 114 expanded over the image axis and 67 had a narrowing gap. Only track 73 at 19.869 earned timing credit. On 00884 both closing-edge episodes predated 18.197–21.864 s. They account for a whole-clip positive despite the missed window. See the [six original episode descriptions](p04_6-root-cause-analysis.md#five-positive-off-window-episodes-and-one-normal-alarm). These timing errors do not identify the true actors or establish whether those passages warranted a response.

The driver derives release from delayed readings after scoring. A separate read-only trace of the actual latch transitions on 00900, 00884 and 01904 matched every calculated release in both arms. Durations use unrounded timestamps.

## Ablation and sensitivity

The detector, tracks, history cutoff, confidence and position guards, clocks and scorer are fixed. The first three diagnostic arms retain the ordinary long-history decision and the original lateral paths. They remove both historical central acceleration shortcuts as one block. Relative to that common control, `recent` adds only the observed last-four rate test (width above reference and positive height), while `segmented` adds only the shared change-point test. This isolates the growth evidence without replacing the detector. The primary comparison adds the same segmented test to the intact P0.4.5 combined control.

| Configuration | Timely /20 | Misses | Strict /20 | Median ms | Mean ms | Normal clips /10 | Off-window | Whole-clip P / R / F1 | Lost vs combined |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| Long history | 10 | 10 | 10 | 260 | 545.513 | 1 | 7 | .929 / .650 / .765 | 3 |
| Long + fixed recent | 11 | 9 | 10 | 230 | 495.921 | 1 | 6 | .929 / .650 / .765 | 2 |
| Long + segmented | 11 | 9 | 10 | 230 | 495.921 | 1 | 6 | .929 / .650 / .765 | 2 |
| P0.4.5 combined | 13 | 7 | 12 | 230 | 479.132 | 1 | 5 | .933 / .700 / .800 | 0 |
| Primary, k = 4 | 13 | 7 | 12 | 230 | 479.132 | 1 | 5 | .933 / .700 / .800 | 0 |
| Primary with k = 5 | 13 | 7 | 12 | 230 | 479.132 | 1 | 5 | .933 / .700 / .800 | 0 |
| Primary with k = 6 | 13 | 7 | 12 | 230 | 479.132 | 1 | 5 | .933 / .700 / .800 | 0 |

**Regression analysis.** Each arm retained one normal episode. No arm advanced or delayed any *retained* credit or changed its track. The larger mean on the long arm reflects which cases survived scoring. Losing short-lead hits can increase the mean. Two late activations explain all additional positive off-window episodes in the diagnostic arms.

| Clip and diagnostic arm | Observed confirmation (frame/index) | Why the response changed |
|---|---|---|
| 00564, long, recent and segmented | Track 2, 603/1, 606/2, 609/1 at 20.793, 20.897, 21.000 | The forecast-supported highs were lost. Later ordinary axis readings had width rates 0.873, 0.813, 0.646/s, positive height rates 0.129, 0.160, 0.227/s and scores 0.678, 0.652, 0.766. Request 21.103, onset 21.310, duration 1.034 s. This is 1.070 s after the event. |
| 00822, long only | Track 2, 576/3, 579/1, 582/1 at 19.200, 19.300, 19.400 | Ordinary width rates 0.598, 0.672, 0.691/s, positive height rates 0.302, 0.351, 0.412/s and scores 0.693, 0.876, 0.876 first completed the streak at 19.400. Request 19.500, onset 19.700, duration 1.200 s. This is 200 ms late. |

Both fixed recent and segmented evidence restored the **same** two earlier highs on 00822 at frames 570 and 573. Frame 576 was already high. Relative to long history these moved onset from 19.700 to 19.500, but supplied no pre-event lead and no advance over P0.4.5. The other loss in all three diagnostic arms was 00795, track 64. Its first two confirmations at 594/1 and 597/1 depended on forecasts (width rates 0.432 and 0.538/s). Only 600/1 cleared the ordinary reference in that streak. No replacement onset occurred. No newly introduced primary alarm required attribution.

### How stable was the estimated transition?

The primary evaluated 27 eligible histories across four clips (10 on 00822, 8 on 00245, 5 on 00471 and 4 on 00564). Nine satisfied the transition tests before the rate hurdle. Six suffix width rates exceeded the reference, but just three also passed the transition tests, all on track 2 of 00822. The fixed-recent comparison had six qualifying readings, four already covered by the ordinary axis path.

| Minimum suffix k | Fits | Transitions | High fits | Same split on adjacent eligible samples | 00822 split frames at 570, 573, 576 | Post width rate at 570 (/s) |
|---|---:|---:|---:|---:|---|---:|
| 4 | 27 | 9 | 3 | 9/16 | 561, 561, 564 | 0.5630 |
| 5 | 27 | 9 | 2 | 5/16 | 558, 561, 564 | 0.5027 |
| 6 | 23 | 7 | 2 | 0/14 | 555, 558, 561 | 0.4436 |

Adjacency requires the same clip and local track, exactly three native frames apart. For k = 4 the selected split advanced by one sampled step on four pairs, two steps on two and three steps on one. At k = 6, nine observations are required. The nine-sample histories leave only one admissible split, so its movement is mechanical. The inferred change time depends on support length. Even at k = 4 the first high on 00822 was only about 0.0074/s above the reference. The baseline already provided that high. No sensitivity arm replaced the primary.

### Jitter, gaps and interpretation

Synthetic tests isolate behaviour under known inputs. A flat track followed by growth of the form $s(t)=s_0/(1-r(t-0.5))$ for $t>0.5$ s, with width and height coefficients $r$ of 0.65 and 0.30 per second respectively, held the same split at frame 15 over three readings. A separate slowing-width and recovering-height fixture supplied a third high from the new fit at 0.8 s and moved a synthetic delayed onset from 1.4 to 1.1 s. This demonstrates that the added path can affect timing. It is excluded from the benchmark.

Stable, shrinking, single-axis growth, isolated width or height spikes, joint spikes and alternating jitter fixtures produced no request. A gap, a 0.35 score, clipping, a height reversal or a switch to an incompatible class interrupted the tested streak. Missing samples were never filled. Irregular but ordered timestamps use elapsed seconds. Invalid extents and broken clocks fail closed. These finite fixtures cannot exclude sustained correlated box noise, a tracker assigning one ID to different vehicles, or real passing traffic with two-axis expansion.

## Reproduction

Start at the repository root with the same private Nexar files, cached Tiny observations, P0.4/P0.4.1 archives and pinned historical publications. The source checkout alone is insufficient. The verified environment used Python 3.11.9, Pydantic 2.14.4, NumPy 2.4.3 and pytest 9.2.0 on Windows. No network, new detector inference, history writer or frontend is required by the offline driver. The full backend tests require local socket access for FastAPI.

```powershell
Set-Location backend
python -B scripts/evaluate_p046.py --out evaluations/p04_6/repeat-a
python -B scripts/evaluate_p046.py --out evaluations/p04_6/repeat-b
Get-FileHash -Algorithm SHA256 evaluations/p04_6/repeat-*/*.json
python -m pytest -q -ra tests/test_p046_expansion.py --tb=short
python -m pytest -q -ra --tb=short
```

Use fresh child names on each invocation. The driver first replays all 30 controls and checks the published P0.4.5 video digest, individual labels, windows, scores, onset lists and all 19 combined traces. The trace pin is the SHA-256 of the ordered combined CSV rows from the [pinned local request ledger](p04_5-acceptance.md#verification), serialized as compact JSON with sorted field names and string values. The driver stops on a discrepancy. It then evaluates six alternatives on the same historical observations. Frame/index references and observed box coordinates remain in ignored local output alongside the timing and fit evidence.

Two separate runs in `evaluations/p04_6/run01` and `run02` matched byte for byte.

| Local JSON | Records | SHA-256 |
|---|---:|---|
| summary.json | 7 | `a6e77a8cebaf4a0a510a7b0826fefc0017cb63d9b8622c2fc1fa00bba5225532` |
| clips.json | 210 | `35fff4bd61ce0b0441f79b28ad4c7664c8608f67fdb336c1a6d8584f8b100c90` |
| requests.json | 130 | `9eabb4338c10ddf87cb24ff1d1ff3551551d2342c84d69a38398e586e4e0a065` |
| fits.json | 131 | `649990a90a0054da8b1bcdfcf57e815833e595ef7b290e60de0bebf1ee9f8cea` |

## Verification

- All 49 new tests passed. Full backend discovery passed **373 tests in 316.02 s**, with zero failures, skips or errors. The 324 existing tests were unchanged. No frontend file changed, so the conditional frontend checks did not apply.
- All 11 historical fingerprint groups and five P0.4.5 SHA-256 entries matched after the runs. The working tree contains four additions for the estimator, driver, tests and this report. No existing report, annotation, scoring function, parameter archive or review record changed.
- Both runs used the same inputs. Byte equality tests repeatability of the offline calculation only. The reported sample times include the configured delays. No runtime latency was measured on a vehicle or target processor.

## Limitations and engineering recommendation

**Engineering interpretation.** A recovering height trend can lag the observed expansion in width. A shared split can isolate that recovery, as on 00822, but the first eligible joint evidence there already satisfied the existing forecast. This is a plausible explanation for the overlap on that track. Four clips with eligible fits and no eligible normal tracks provide little evidence about how often this will happen elsewhere. Twenty selected positives and ten selected normals cannot establish an independent event score or a fleet false-activation rate.

The split is an image measurement. Box noise, occlusion, changes in class or apparent pose, ego motion and ordinary passing can produce similar patterns. Neither camera-to-road calibration nor synchronized ego and target motion is available. The [earlier lateral diagnostic](p04_6-root-cause-analysis.md#why-relative-lateral-error-increased-on-us-101) gives no basis for assuming valid ego compensation. The clips lack independent actor checks, measured range and closing speed, verified physical triggers, command receipt, brake response and outcomes. They cannot establish physical TTC, useful stopping margin or collision avoidance. Displayed timestamp precision adds no accuracy to the annotations.

Simulation was withheld for all 130 request records across arms, including the 19 primary requests. There are zero confirmed engineering scenarios and no requirement verdict. All six requirements remain drafts and revision 2 awaits human review. No physical intervention or safety acceptance follows from this experiment.

**C. No demonstrated improvement.** Retain P0.4.5 combined as the historical reference. Leave the segmented cue disabled outside this offline study. It gained no lead on any clip, and replacing the existing forecasts lost two timely detections even with the new cue. Do not tune the safeguards to these clips. A credible benefit claim would require blinded, actor-labelled encounters and representative negative exposure, followed by calibrated and instrumented validation for any physical claim. Experiments 2 and 3 were outside this study.
