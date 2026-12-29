# P0.4.1 final engineering review

**28 December 2026 · HOLD P0.4 acceptance · Revision 2 pending · P0.5 has not started**

The software checks passed for the reviewed implementation and the local 30-clip archive. **End-to-end acceptance is not justified.** The replay missed 17 of 20 annotated windows. Five experimental braking onsets occurred on three of ten normal clips. No event establishes a confirmed engineering scenario. No reviewer has approved or rejected the evaluation.

[Clip and failure register](p04_1-diagnostics.md) · [230 event records](p04_1-trace.csv) · [Test results by case](p04_1-tests.csv) · [Baseline](p04-acceptance.md) · [Paired experiment](p04_1-acceptance.md) · [Reproduction log](../backend/evaluations/p04_1/remediation-log.md)

## Acceptance matrix

PASS means the stated check has reproducible evidence within the specified scope. FAIL identifies an observed unresolved outcome. BLOCKED means necessary evidence or a decision criterion is missing. The performance rows describe the reported failure modes. No numerical acceptance threshold was supplied or inferred.

| Criterion | Status | Evidence or remaining condition |
|---|---|---|
| Inspect current work, historical results and P0.1–P0.4 implementations | PASS | Reviewed tracked and untracked changes on `feature/p04-1-acceptance-remediation` at `8d8c96d33ec720d7e7c9991d65bb2d2cbde92023`, the original graph and both archives. |
| Preserve historical inputs, baseline and decision | PASS | Unchanged archive fingerprints and pre/post database checks. No merge, commit or push. |
| Inspect real evidence in Human Review | PASS | Chrome opened 60 linked executions on a disposable copy, inspected 00208 E006 and followed 01518 to frame 648. |
| Distinguish Approve, Reject and Request Changes | PASS | Three different transitions exercised on a disposable AEB run. Direct editing remains a separate fourth action. |
| Preserve identity, decision, timestamps, comments and evidence history | PASS | SQLite records and browser history agreed. The reviewer name is self-declared. |
| Prevent silent approval and preserve untested verdicts | PASS | A matching interrupt and current gate are required. Stale, changed, failed, incomplete and interrupted cases are covered by the regression suite. |
| Human decision for the actual run | PENDING HUMAN REVIEW | Revision 2, gate 6, six drafts, zero decisions. |
| Account for every missed window, nuisance onset and prior proposal | PASS | The [failure register](p04_1-diagnostics.md) gives clock intervals, samples, selected IDs, events, causal limits and measurable follow-up. |
| Improve timely anticipation | FAIL | Unchanged at 3/20. Eight windows lack usable TTC, seven stay above threshold, one streak is short and one request is late. |
| Resolve nuisance activations | FAIL | The experiment removed one alarm-positive normal clip. Five onsets on three clips remain. The standard controller still alarms on four clips. |
| Demonstrate confirmed named scenario coverage | FAIL | Zero confirmed. Four partial analogies and 111 unmatched events. |
| Verify all case comparisons and requirement links | PASS | 115 events × 12 current case IDs. All 221 prior and 136 current parameter links resolve to revision-specific UIDs and versions. |
| Confirm a complete observed chain through a named scenario and physical outcome | BLOCKED | No independent maneuver labels, calibrated actor trajectories or brake measurements. No current event has a confirmed case. |
| Translate eligible inputs into P0.2 and reproduce predictions | PASS | Independently rebuilt all 109 historical and 16 current custom inputs. Solver outputs matched the saved records. |
| Establish detector, tracker, range, TTC or braking accuracy | BLOCKED | Independent object labels, identity truth and synchronized measurements are missing. |
| Keep replay policies and scores isolated | PASS | All 30 standard request lists and onset sequences reproduce. Paired inputs are rejected by standard resume. Experimental actions require explicit opt-in. |
| Run regression, integration, frontend and browser checks | PASS | 210 backend passes, no errors, failures or skips. Separate archive check, TypeScript, build and browser checks passed. |
| Establish deployment criteria, held-out performance and compatibility with REQ-004 | BLOCKED | Engineering must specify targets and adjudicate the deferral exception. The development selection cannot establish generalization. |
| Accept P0.4 and authorize the next phase | BLOCKED | Performance, independent validation, engineering criteria and human disposition remain open. |

## Human review and evidence access

Run `f5395e29d84e45ad9a56953c42b93aa4` remains `waiting_review`. The original SQLite checkpoint under `backend/.pytest_cache/p04-nexar` has a single matching `human_review` interrupt. A [test on disposable SQLite backups](../backend/tests/test_path_evidence_real.py) verified the saved state against its execution journal, the pending payload and gate. The original engineering store predates video execution records. The P0.4 store holds 30 executions. The P0.4.1 inspection copy holds both sets of 30. Only the original workflow has the authoritative checkpoint. Preserve that private directory when maintaining test caches.

**For a reviewer with the local archive**, build the frontend and run the following from the repository root.

```powershell
Set-Location frontend
npm.cmd run build
Set-Location ../backend
python scripts/check_p041_browser.py --inspect
```

Open the printed loopback URL. In **Traceability → Engineering history**, select the evaluation run. Expand Revision 2 and evidence 3–6. Open **Review → Video evidence for revision 2**, select an analysis and expand an event to inspect the support frames, scenario reasons, uncertainty and requirement versions. Use **Video replay** for playback and seeking. The inspection mode serves a disposable copy, accepts only GET and HEAD, and starts no decision fixture. Stop it with Ctrl+C. The interface includes decision controls, but this server refuses writes. Its smoke check read the 60 records and frame evidence, denied POST, PUT and DELETE probes on the health route, and returned unchanged history.

### What each decision does

The initial review found approval, direct editing and rejection with redrafting. It lacked a separate feedback-only change request. The [workflow](../backend/app/graph/builder.py) now preserves the existing rejection behavior and adds that action. The [review API](engineering-history.md) requires a named reviewer, matching revision and gate ID. The [store](../backend/app/engineering.py) records accepted requests and their published outcomes transactionally. Malformed or stale submissions are refused before a decision is claimed.

| Action | Effect checked on isolated fixtures |
|---|---|
| Request changes | Requires feedback. Preserves the draft, validation, verification and adversary evidence. Records `changes_requested` and creates a new gate with approval blocked. Stale submissions and unchanged edits fail, including after restart. |
| Reject | Records `rejected` against the reviewed revision and sends the feedback to the writer. A generated replacement returns for a fresh decision. |
| Edit | Preserves the identity of retained requirements, versions changed content and checks a new revision. The new draft still requires explicit review. |
| Approve | Rechecks the exact revision and evidence. Only a matching, successful decision publishes approved wording and enables controlled exports. Untested requirements remain untested. |

**Actual gate evidence.** Validation #3, verification #4, adversarial search #5 and gate #6 remain attached to Revision 2. All four synthetic acceptance cases passed. Only REQ-004 v2 passed its individual brake-request timing test within the model. Five requirements lack a complete individual test. The separate exploratory search retained three modeled collision examples. The gate has no software blockers and still requires a human. The 12 visual comparisons per event serve a different purpose from the four synthetic acceptance cases.

**Browser evidence.** Chrome 159.0.8154.113 exercised the production build with Playwright Core 1.56.1. The evaluation was read-only. A separate fixture requested changes on its revision 2, rejected that draft at the new gate and approved only fixture revision 4. History retained the name, comments, decision, outcome, submitted and finished times, resulting revision and evidence references. The first run checked the selector before the history request completed. The corrected check waits for visibility and still requires exactly 60 records plus the placeholder. The rerun passed without page exceptions. Windows logged connection resets during media interactions. Playback, seeking and assertions succeeded. Local screenshots are in `backend/.pytest_cache/p041-browser/20261228-043218/`. Results cover this browser and viewport only.

## Performance and root causes

| Measure | Frozen P0.4 | Experimental P0.4.1 |
|---|---:|---:|
| Clips, positive / normal | 20 / 10 | 20 / 10 |
| Timely onsets by positive clip | 3/20 | 3/20 |
| Missed windows | 17 | 17 |
| Median lead on timely clips | 0.20 s | 0.20 s |
| Normal clips with braking | 4/10 | 3/10 |
| Individual normal onsets | 6 | 5 |
| Positive off-window onsets | 6 | 5 |
| Whole-clip precision / recall / F1 | 63.64% / 35% / 0.452 | 66.67% / 30% / 0.414 |
| Named candidates / confirmed | 4 / 0 | 0 / 0 |
| Parameter links / conditional simulations | 221 / 109 | 136 / 16 |

All 30 clips share the same 32,158 decoded frames, 5,372 samples, 21,875 detections and 3,452 assigned tracks. The [local analysis](../backend/app/vision/analyzer.py) uses class width, a 120° assumed horizontal FOV and the widest eligible central box. Apparent expansion can result from pose, lateral traffic or camera motion. ID changes reset the range regression. The recorded boxes cannot determine whether a missing lead reflects a missed detection, occlusion, association error or a different actor.

A positive requires a transition into braking between annotated alert minus two seconds and the event, inclusive. Normal clips count any braking onset. The experimental rule changed three clips, retaining the three timely onsets. The loss of an early activation on 00072 contributed to the lower whole-clip recall and F1. The [per-clip register](p04_1-diagnostics.md) includes every changed onset, all sampled miss windows and the exact detection triples for every retained request.

### Isolation boundaries

The standard and experimental evaluations deliberately share verified detector evidence. The comparison store contains both sets under different execution IDs. The original files, policy, requests, scores and approval state stay separate. Standard resume recomputes current event classifications, so rerunning it is not a substitute for the frozen P0.4 event table.

The earlier cache check fixed automatic opt-in via metadata. This review also found a local development copy predating the explicit flag. Standard replay now refuses a paired baseline marker even with no deferrals. Tests reject mixed reports, partial markers, altered requests, substituted case IDs, broken detection links, wrong simulation units and simulated values passed off as observations. The [paired runner](../backend/scripts/remediate_road_video.py) verifies the frozen input digests and original history before simulation. The review used the archived detector results without fresh inference or tuning.

The following SHA-256 fingerprints matched before and after this review. For each directory, the hash input was the concatenation of each sorted file's backend-relative POSIX path in UTF-8 and its raw SHA-256 digest. These values identify this local checkout with its existing line endings. Transient SQLite shared memory and write-ahead files were excluded. Opening the graph checkpoint read-only created a shared memory file and an empty write-ahead log. The checkpoint database itself retained its digest and all 14 saved checkpoints.

| Directory under `backend` | Before and after |
|---|---|
| `evaluations/p04` | `c47d4f7c69caa7cc4e202b01f3806a41d118f2e11c09f1ac536f43390fd3288f` |
| `evaluations/p04_1` | `2fa93d51a2edcc168c421b429f68b0200f3f27745219052ac0aa5715de89cb7e` |
| `.pytest_cache/p04-nexar` | `38eeb1b1bfd9c81664089a43e4a4be158e5fc96ef77d9329d4cc26c8b95e9372` |
| `data/nexar` | `40318e3319ca7babbbcb65035885c774b928c6a0c6b9c64088e1ff73aeeb1a12` |
| `data/models` | `ea7542338a57a43375e9c4f4e5637a30f2a77f6e63aaade645326e431a434001` |

## Scenario and requirement evidence

The [trace export](p04_1-trace.csv) contains 115 rows per side, each keyed by source file, SHA-256 and execution ID. The 943 frame-to-detection references per side include the five steady-gap events without requirement links. Each pair in `frame_detection_index` is a source frame and zero-based detection index. Track numbers and event IDs are local to an execution. Four clips with no extracted events are retained in the clip register. Empty cells mean unavailable or inapplicable.

**Follow an actual chain.** In 00208, frame 576 detection 0 at 19.200 s identifies car 81 in E006. P0.4 proposed `ccrs-50`. The anchor spans x = 0.328–0.420 of image width and the traffic direction is unresolved. P0.4.1 records the proposal as uncertain, with no assigned scenario. REQ-004 v2 and REQ-006 v1 remain linked to controller and delay use. No experimental simulation is justified. In 00372 E001, track 2 does support a conditional custom projection. Its predicted 19.650 s onset and replay onset of 20.200 s differ by −0.550 s. There is no confirmed named scenario in that chain either.

The [case registry](../backend/app/judge/aeb_sim.py) contains 12 IDs. The experimental [assessment table](../backend/evaluations/p04_1/report.json) has 916 incompatible and 464 uncertain event-to-case comparisons. The 460 comparisons against `wet`, `loaded`, `delayed` and `descent` lack measured parameters. The four remaining uncertain comparisons are the former analogies to `ccrm-50-20`, `ccrs-50` and `crossing`. Their exact intervals, geometry, track IDs and corrective measurements are in the [proposal review](p04_1-diagnostics.md#four-partial-analogies-zero-confirmed). An unmatched nominal pattern can still have unknown road conditions.

| Draft | Baseline links | Experimental links | Evidentiary limit |
|---|---:|---:|---|
| REQ-001 v1 | 1 | 0 | Radar latency source. Stationarity and measured radar coverage are unavailable. |
| REQ-002 v1 | 0 | 0 | No fused object-list clock. |
| REQ-003 v1 | 1 | 0 | Camera latency source. No confirmed stationary target or measured sensor delay. |
| REQ-004 v2 | 110 | 110 | Threshold or path concern for human review. The pedestrian concern has no calibrated TTC. |
| REQ-005 v1 | 0 | 0 | No measured HMI warning lead. |
| REQ-006 v1 | 109 | 26 | 16 conditional cases plus ten request-only references. Actuator delay and achieved deceleration remain unverifiable. |

The [comparison](../backend/evaluations/p04_1/comparison.json) supplies the event evidence, uncertainty, versioned UIDs, source parameters and link rationale. The revision reference in the [report](../backend/evaluations/p04_1/report.json) supplies all six texts. A source map can list both actuator parameters even where only delay applies. Read each link's reason. The simulator still uses the revision's latency setting when the stationary-target requirements lack a direct event link. No link changes a verdict.

## Physics integration

The [trace auditor](../backend/scripts/audit_p041_trace.py) rebuilt the input to [P0.2](aeb-physics.md) from the anchor gap, the median of qualifying positive closure estimates on the event segment and the revision parameters. It reran the same solver and compared the saved outputs, times and paired requests. This verifies the translation and model reproducibility. Independent vehicle measurements remain unavailable.

| Input or output | Source and units |
|---|---|
| Initial longitudinal gap | Smoothed width-based estimate at the source anchor in metres. No nominal suite gap is substituted. |
| Forward target speed | Assumed ego 50 km/h minus 3.6 times estimated closure in m/s. The adapter withholds physically unsupported or out-of-domain projections. |
| Controller and actuator settings | Revision 2 supplies 1.8 s TTC, 0.10 s sensing latency, 0.15 s actuation delay and 8 m/s² modeled braking. |
| Dynamics assumptions | Constant-speed vehicle, 1,500 kg ego mass, friction coefficient 0.9, zero grade, 16,000 N maximum brake force, 200 m range, zero additional reaction time and 0.20 s pressure rise. These are scenario defaults. |
| Time base | Solver steps of 0.01 s over a maximum 20 s. Add relative predicted onset to anchor time. Replay uses actual sample timestamps, three low readings, delayed requests and sampled actuation. |
| Comparison | Require a subsequent replay transition tied to a request on the same event and track. Leave absent comparisons and actual brake times empty. |

All 109 prior projections reproduced, including three modeled contacts. In the experimental archive, 90 off-axis anchors, three tracks traversing the image axis, five steady gaps and one uncalibrated pedestrian entry account for all 99 withheld cases. Each of the remaining 16 used `custom`, the existing simulator input type, with no nominal assignment. The result `speed_matched` in all 16 describes the model only. Filtering removed the three old modeled contacts along with other unsupported geometries. It provides no evidence of improved collision avoidance.

[All 16 projections](p04_1-diagnostics.md#all-16-retained-p02-projections) include three timing differences, +1.61 s for 00171, −0.35 s for 00245 and −0.55 s for 00372. There were 14 comparable pairs in the baseline. Retrospective segment estimates may incorporate observations beyond the anchor. No prediction is credited as an earlier detection.

## Verification record

The [case-level record](p04_1-tests.csv) lists test file, parameterized case, membership, outcome and duration from JUnit. All requested backend groups ran in one complete invocation. Focused groups overlap. The separate paired run used the existing independent solver, label, history and CSV test against P0.4.1 alongside the real path evidence tests.

| Check | Passed | Failed | Errors | Skipped |
|---|---:|---:|---:|---:|
| CV-focused tests | 73 | 0 | 0 | 0 |
| Object tracking and continuity | 6 | 0 | 0 | 0 |
| Scenario matching, geometry and simulation joins | 20 | 0 | 0 | 0 |
| Human Review workflow and gate | 18 | 0 | 0 | 0 |
| P0.1 engineering, review, judge, export, memory and API | 29 | 0 | 0 | 0 |
| P0.2 physics and verification | 33 | 0 | 0 | 0 |
| P0.3 graph and reliability | 43 | 0 | 0 | 0 |
| P0.4 project data and real video integration | 33 | 0 | 0 | 0 |
| **Complete backend** | **210** | **0** | **0** | **0** |
| Separate paired archive invocation | 18 | 0 | 0 | 0 |
| Standalone TypeScript compilation | 1 | 0 | 0 | 0 |
| Frontend production build | 1 | 0 | 0 | 0 |

The last two rows count commands. The full backend took 219.18 s. The separate check took 13.55 s. Vite 5.4.21 transformed 1,610 modules. The entry bundle was 518.81 kB, Mermaid core 665.86 kB and Cynefin 690.59 kB. Vite warned about chunks over 500 kB. The Chrome and inspection checks described above are separate from these totals.

### Reproduce the verification

Use the existing private archive, original workflow databases, local Tiny weights and installed dependencies. The [reproduction log](../backend/evaluations/p04_1/remediation-log.md) covers initial setup and the Chrome dependency. Choose new output filenames for additional runs. The trace command refuses an existing destination. The local JUnit files for this review are `backend/.pytest_cache/p041-final-readiness.xml` and `backend/.pytest_cache/p041-paired-integration.xml`.

```powershell
Set-Location backend
python -m pytest -q -ra --junitxml=.pytest_cache/readiness-repeat.xml
$env:P04_EVALUATION_DIR = 'evaluations/p04_1'
python -m pytest -q -ra tests/test_road_video_real.py::test_complete_selection_against_independent_labels_history_and_solver tests/test_path_evidence_real.py --junitxml=.pytest_cache/paired-repeat.xml
Remove-Item Env:P04_EVALUATION_DIR
python scripts/audit_p041_trace.py --out .pytest_cache/trace-repeat.csv
Set-Location ../frontend
node ./node_modules/typescript/bin/tsc --noEmit
npm.cmd run build
Set-Location ../backend
python scripts/check_p041_browser.py
```

The last command exercises a disposable fixture. For human inspection without fixture submissions, use the separate `--inspect` command above. A checkout containing only public summaries cannot reproduce private-data checks.

## Decision and next actions

1. **Keep the standard controller unchanged.** Have engineering define minimum anticipation, acceptable nuisance frequency, required confidence and held-out test size before measuring another policy. Resolve whether an outward-motion deferral is compatible with REQ-004.
2. **Obtain independent evidence.** Label conflict actors, detections, persistent IDs, occlusions, maneuver intervals, paths and headings. Synchronize camera calibration, ego motion, reference ranges and rates, road parameters, target trajectories and brake commands and response.
3. **Evaluate the proposed changes on separate clips.** Use the [failure register](p04_1-diagnostics.md) to measure detection recall, track continuity, correct lead selection, activation delay, scenario precision and abstention, and reference errors for TTC and braking. Preserve the scoring window and separately report harmful regressions.
4. **Return the evidence to the authorized reviewer.** Review the five untested requirements and exploratory counterexamples. A decision about the wording of Revision 2 is separate from accepting the replay or validating vehicle performance.

**Final disposition.** The reviewed software paths passed their checks. Human Review Revision 2 remains pending. P0.4 acceptance and advancement to P0.5 remain blocked.
