# P0.4.1 acceptance review

**Current decision · 28 December 2026** — [Final engineering review and acceptance matrix](p04_1-final-review.md) · [All 30 clips and failure analysis](p04_1-diagnostics.md) · [Event and simulation trace](p04_1-trace.csv) · [210-test regression record and separate paired checks](p04_1-tests.csv). The final review supersedes the earlier verification counts below.

**OPEN • Human Review required.** The controlled experiment changes the disposition of one normal clip. It does not improve timely anticipation. There is no evidence for authorizing the experimental braking exception, claiming physical performance or accepting P0.4. Revision 2 remains pending. P0.5 has not started.

[Investigation and plan](p04_1-remediation.md) · [P0.4 report](p04-acceptance.md) · [P0.4.1 report](../backend/evaluations/p04_1/report.json) · [Events](../backend/evaluations/p04_1/events.csv) · [Paired comparison and link audit](../backend/evaluations/p04_1/comparison.json) · [Reproduction log](../backend/evaluations/p04_1/remediation-log.md)

## Requirement-by-requirement disposition

| # | Criterion | Status | Evidence and boundary |
|---|---|---|---|
| 1 | Root causes | PASS | [Investigation](p04_1-remediation.md) covers all missed windows, alarm tracks, candidate scenes, data gaps and gate constraints. Findings identify pipeline limitations. Object-level causes remain hypotheses. |
| 2 | Evidence-supported remediation | FAIL | The experimental path check removed one alarm-positive normal clip. It did not recover any of the 17 misses. Five normal onsets remain and no production controller change is authorized. |
| 3 | Each false alarm investigated | PASS | Six normal onsets reviewed individually with [six regression cases](../backend/tests/test_path_evidence_real.py). Five remain. Positive off-window activations are counted separately. |
| 4 | Scenario geometry | PASS | All 12 cases and four prior proposals reviewed. The report records 1,380 decisions and reasons. No physical confirmation. |
| 5 | No fabricated physical measurements | PASS | Same frame evidence and estimates. Missing quantities stay unavailable. No observed brake times, metric crossing reconstruction or synthetic labels. |
| 6 | Requirement traceability | PASS | All 221 prior and 136 current links resolve to versioned requirements and source detections. This validates joins only. |
| 7 | Human Review | PENDING HUMAN REVIEW | Revision 2, gate 6, six drafts, zero decisions. The original graph interrupt matches the published gate. Fixture checks cover approval, rejection and change requests. |
| 8 | Browser verification | PASS | Local production build in Chrome with real MP4, linked evidence and isolated decision tests. See browser record below. |
| 9 | Regression testing | PASS | Backend, CV, real-data, earlier phases, TypeScript and production build passed. Bundle-size warning remains. |
| 10 | Reproducible evaluation | PASS | Same 30 source hashes and Tiny cache. [Runner](../backend/scripts/remediate_road_video.py) requires the local archive and refuses existing output destinations. |
| 11 | Baseline comparison | PASS | Per-clip inputs, requests, onsets, windows, evidence, link audit and scores are in the comparison. Includes unfavorable changes. |
| 12 | Limitations | PASS | Missing data, open requirements and unimplemented capabilities listed below. |

## Paired Nexar result

P0.4 commit `8d8c96d33ec720d7e7c9991d65bb2d2cbde92023` on main is the frozen reference. The development branch is `feature/p04-1-acceptance-remediation`. Replayed all 5,372 samples from 32,158 source frames. The archived Tiny detections and track associations are reused after validation against the model, manifest, per-clip execution and revision. No new inference or change to the detector is claimed. Candidate filtering, controller replay, event extraction, conditional solver and link binding are recomputed.

| Measure | P0.4 | P0.4.1 experimental |
|---|---:|---:|
| Evaluated clips | 30 | 30 |
| Detections / model tracks | 21,875 / 3,452 | 21,875 / 3,452 |
| Multi-sample tracks / internal missed samples | 1,963 / 1,827 | 1,963 / 1,827 |
| Events / comparisons | 115 / 1,380 | 115 / 1,380 |
| Candidate / confirmed | 4 / 0 | 0 / 0 |
| Unresolved comparisons | 460 insufficient evidence | 464 uncertain |
| Incompatible comparisons | 916 mismatches | 916 no match |
| Requirement links | 221 | 136 |
| Conditional P0.2 simulations | 109 | 16 |
| Timely anticipation | 3/20 | 3/20 |
| Misses | 17/20 | 17/20 |
| Median lead on timely clips | 0.20 s | 0.20 s |
| Normal clips with braking onset | 4/10 | 3/10 |
| Normal onsets | 6 | 5 |
| Positive off-window onsets | 6 | 5 |
| Positives with any onset | 7/20 | 6/20 |
| Whole-clip precision / recall / F1 | 63.64% / 35% / 0.452 | 66.67% / 30% / 0.414 |

The scoring contract counts a positive when any transition into replay braking falls in the inclusive interval from annotated alert minus 2 seconds to event. Any braking onset counts on a normal clip. A warning alone is excluded by the historical definition. The underlying standard replay still has the original four alarm-positive normal clips. The experimental result requires a new path condition, evaluated on the same selected clips that informed it. It is unsuitable for estimating generalization or certifying safety.

**Timing.** 00171, 00208 and 00948 retain leads of 0.47, 0.20 and 0.02 s. The last lead is shorter than a sampling interval. Eight misses lack usable TTC, seven do not reach the threshold, 00128 has only two low readings and 00372 is late. Event labels describe complete segments retrospectively. They are never fed back as earlier alerts. No object association is established by the benchmark.

**Changed onsets.** 01518 loses its 22.000 s normal onset. A warning remains at 21.800 s. Positive clip 00072 loses its 6.098 s early onset and 00884 shifts its second late onset from 33.246 to 33.443 s. There are no other onset changes. Fewer off-window activations also reduce whole-clip recall and F1. The other three normal clips still produce five onsets.

**Event and solver evidence.** Both runs contain 54 approaches, 55 apparent frontal risks, one apparent pedestrian entry and five steady gaps. Revised nominal outcomes are 111 no match and four uncertain. Additional unobservable conditions account for 460 uncertain comparisons. Three vehicle speed analogies and one pedestrian analogy lose candidate status. The narrower geometry screen removes 93 longitudinal projections. All 16 retained custom scenarios return `speed_matched` under the constant-speed assumptions. They cannot establish avoidance in the source video. Solver inputs and outputs were checked against [P0.2](aeb-physics.md). Only three predictions share an eligible anchor and subsequent replay onset.

| Clip / event / track | Solver onset s | Replay onset s | Solver minus replay s |
|---|---:|---:|---:|
| 00171 / E001 / 6 | 11.21 | 9.60 | +1.61 |
| 00245 / E006 / 135 | 29.85 | 30.20 | −0.35 |
| 00372 / E001 / 2 | 19.65 | 20.20 | −0.55 |

These are differences between predictions. The solver uses an estimated gap and inferred speed, while replay consumes sampled, delayed TTC. Neither measures the actual brakes. In particular the earlier simulated time in 00372 cannot be credited as a timely detection.

## Requirement evidence and gate

Run `f5395e29d84e45ad9a56953c42b93aa4`, revision 2. Each side of the comparison resolves every link to its source file and SHA-256, execution, timestamps, event, track, per-frame detection index, scenario where applicable, evidence, uncertainty, versioned UID, parameter source and review disposition. The revision reference in the report contains all six actual requirement texts. The reviewed count is a provenance check.

| Requirement | Prior | Current | Scope and status |
|---|---:|---:|---|
| REQ-001 v1 | 1 | 0 | Radar range and latency for stationary target. Stationarity unsupported. |
| REQ-003 v1 | 1 | 0 | Camera range and latency for stationary target. Same unresolved proposal. |
| REQ-004 v2 | 110 | 110 | Controller threshold and visual risk review. All remain `human_review`, including the pedestrian hypothesis. |
| REQ-006 v1 | 109 | 26 | Actuator parameter provenance from conditional simulations or replay requests. All remain `not_verifiable`. |
| REQ-002 v1 and REQ-005 v1 | 0 | 0 | No applicable visual parameter source. |

The 85 fewer active links reflect 83 fewer actuator references and two withdrawn stationary-target references. All historical links remain inspectable. Original engineering history and review graph are unchanged. The copied evidence store contains both sets of 30 video executions. It is for inspection. The authority to resume a decision stays with the original graph checkpoint.

## Earlier verification record

The following results precede the separate Request Changes action and final trace audit. The [final verification record](p04_1-final-review.md#verification-record) includes those changes.

On 2026-12-28 the [replay isolation check](../backend/evaluations/p04_1/remediation-log.md#replay-isolation-follow-up-on-2026-12-28) reproduced a cache mix-up on 01518. Standard resume now rejects experimental inputs and preserves the original onset at 22.00 s. All 30 standard request lists and onsets matched the frozen reference. Two fresh experimental runs reproduced the published report, event CSV and comparison JSON byte for byte.

| Check | Observed result |
|---|---|
| Focused vision, detector, video API and geometry | 72 passed |
| Real-data and integration tests, including six original normal onsets | 26 passed |
| P0.1–P0.3 regressions | 104 passed |
| Complete backend | 201 passed, zero skipped |
| Independent existing label, history, CSV and solver test pointed at P0.4.1 | 1 passed |
| TypeScript | `tsc --noEmit` passed |
| Production frontend | Vite 5.4.21 passed, 1,610 modules, chunk warning above 500 kB. Main bundle 517.85 kB, Mermaid core 665.86 kB and Cynefin 690.59 kB |

Test groups overlap. The video upload API test belongs to both the focused and regression selections. The separate solver check runs an existing case with the revised archive. Group totals should not be added.

### Browser and Human Review

Executed the [Chrome test](../frontend/scripts/p041-browser.cjs) against the production frontend and live [isolated loopback service](../backend/scripts/check_p041_browser.py) on 2026-12-27. Chrome 159.0.8154.113, Playwright Core 1.56.1, desktop viewport 1500 × 1040. The server used a copy of the evaluation store, local archive and a new mock AEB run. The harness permits review submissions only for that disposable run and rejects approvals of revision 2. The application graph and gate checks were unchanged.

1. The local selector listed all 30 clips. Selected 00208, opened its saved P0.4.1 analysis, played H.264 and paused at 0.3873 s. Clicking the TTC chart sought to 20.403445 s. Seeking from E006 reached frame 576 at 19.20 s. Visual inspection showed multiple boxes, car #81, its warning badge and estimates. An initial screenshot showed overlapping labels. After repositioning the labels the selected estimate was readable. Expanded the 12 comparisons, uncertain ccrs-50 rationale and REQ-004 v2.
2. Opened 01518 and followed the 21.80 s deferral to the 21.60 s source sample at frame 648.
3. Opened the pending evaluation from Engineering history and viewed revision 2 with 60 linked original and revised analyses. Opened E006 and checked the anchor, requirement UID, version and status. Both decision controls were disabled with an empty reviewer. No evaluation decision was submitted.
4. Opened the separate disposable AEB fixture. Verified that a reviewer was required and rejection stayed disabled without feedback. Submitted a rejection with a comment, waited for the redraft, and explicitly approved only **fixture revision 4** with a new comment. Reopened Engineering history and verified both outcomes, reviewer comments and evidence history. The evaluation snapshot stayed identical with zero decisions.
5. The final browser script exited successfully with no page exceptions. Windows asyncio logged `WinError 10054` connection resets during media interactions. Playback, seeking and review assertions succeeded. The transport messages remain unresolved. The test does not cover other browsers, devices or an actual human decision.

Local screenshots stay outside the published artifacts in `backend/.pytest_cache/p041-browser/` as `00208-frame576.png`, `review-evidence.png` and `fixture-history.png`. Test evidence is separate from the authoritative engineering run.

## Remaining disposition

**Partially completed.** Five normal onsets and 17 missed windows remain. The wider system still depends on approximate lead selection and monocular scale. Confirmation of object identity, lane alignment and maneuver is unresolved for all four former candidates. Only three prediction pairs remain after filtering, down from 14.

**Blocked.** No independent object labels, camera calibration, synchronized telemetry, road-relative trajectories or measured brake response are supplied. Detection AP, tracking accuracy, physical TTC error and safety effectiveness are unverified. Engineering must specify acceptable anticipation, nuisance activation, geometry and validation criteria, including whether the experimental rule is compatible with REQ-004. The supplied brief establishes no additional performance cutoff. Any missing original P0.4 criteria remain unassessed. Human Review and acceptance remain open.

**Not implemented.** No operational brake suppression, inferred calibration, automatic scenario confirmation, automatic requirement validation, decision on the evaluation revision, acceptance closure or P0.5 work. The isolated runner is a research comparison and requires the private P0.4 cache. The published summaries alone cannot reconstruct the videos, per-frame evidence or graph checkpoint.
