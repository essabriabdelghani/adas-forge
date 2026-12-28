# P0.4.2 | Acceptance decision

28 December 2026 · [Optimization report](p04_2-optimization-report.md) · [Failure register](p04_2-failure-analysis.md) · [Clip results](p04_2-experimental-results.csv) · [Ablation study](p04_2-ablation-study.csv)

**HOLD.** The isolated software experiment is reproducible on the available observations. P0.4 acceptance remains unjustified. Revision 2 is pending. Standard replay is unchanged and P0.5 has not started.

## Decision record

| Criterion | Status | Evidence |
|---|---|---|
| Investigate all 17 historical misses before implementation | PASS | [338 samples and 1,373 boxes](p04_2-window-evidence.csv) include scores, filters, coordinates, identities, events and unknowns. |
| Preserve historical results, labels and Tiny | PASS | [30 input records](p04_2-inputs.csv), both frozen reports, unchanged source tree fingerprints and exact agreement on shared detections. |
| Test CV, class handling, recovery, persistence and motion | PASS | 25 configurations, two controls, 810 clip records and 81 aggregate rows. No downloaded model. |
| Validate detector calibration, correct actor, fragmentation and occlusion rates | BLOCKED | No independent box, identity, conflict-actor or occlusion labels. |
| Separate approach, optical risk and physical intervention | PASS | Primary replay recorded 18,801 approaches, 1,878 potential risks and 23 experimental onsets. Physical intervention remains unsupported. |
| Improve benchmark timing over 3/20 | PASS | Development-selected arm reached 8/20. Exploratory validation alone improved from 0/10 to 3/10. |
| Reach 15/20 timely | FAIL | Locked run missed 12 windows. The highest observed timing was 11/20 with at least 5/10 normal clips affected. |
| Preserve or improve normal alarm counts relative to P0.4.1 | PASS | Locked run had four onsets on two normals versus five on three. 01904 is a new false-alarm clip. No operational limit is established. |
| Reduce off-window onsets on positive clips | FAIL | Eleven versus five on P0.4.1. This is a diagnostic regression, with no approved tolerable rate. |
| Improve whole-clip F1 | PASS | .414 to .743. Five positive clips have only off-window onsets. |
| Use the original clip criteria and distinguish exploratory comparisons | PASS | Both original label tables checked. The primary choice was locked on development. The 9/20 result without weak recovery is retrospective. |
| Prove generalization and acceptable intervention reliability | BLOCKED | All clips previously inspected. Need an untouched corpus, measured braking, reliability thresholds and an agreed false-activation budget. |
| Preserve scenario and requirement provenance | PASS | Four archived low-confidence proposals retained. New [request ledger](p04_2-requests.csv) resolves boxes and timing-source UIDs. No historical assignment copied. |
| Confirm engineering scenarios from the new observations | BLOCKED | Zero confirmations and zero new partial matches. Missing measured geometry, target motion and maneuver labels. |
| Prevent unsupported solver inputs and invented telemetry | PASS | All 792 experimental requests explicitly withhold simulation. No synthetic ranges or speeds enter the new replay. |
| Validate P0.2 against real motion and intervention timing | BLOCKED | No calibrated range, ego or target velocity, lane trajectory, road condition or observed brake/impact reference. |
| Verify isolated replay and immutable history | PASS | Separate observation schema and output directory, no standard resume or database writer. Before and after digests agree. |
| Verify automated regressions and build | PASS | 234 backend passes with zero failures, errors or skips. TypeScript and production build succeeded. |
| Human Review Revision 2 | PENDING HUMAN REVIEW | Gate 6, zero decisions, no approval. Only a human may decide. |
| P0.4 engineering acceptance and phase advancement | BLOCKED | Performance target missed, late and unrelated onsets remain, no physical validation or authorized intervention policy. |

## Human control and isolation

Original run `f5395e29d84e45ad9a56953c42b93aa4` remains at revision 2, gate 6, `waiting_review`. The original engineering database and both evaluation copies have zero reviews. The existing interrupt test runs against disposable copies of the checkpoint and verifies a pending human gate. No evaluation approval, rejection or request for changes was submitted. Wording approval alone cannot establish safety or authorize these heuristics.

Experimental observations stay under `backend/evaluations/p04_2/tiny` with extension `.tiny`. The runner writes only fresh CSV directories under the research root. New outputs have no standard result files, no resumable engineering run and no automatic route into the controller. The [experiment tests](../backend/tests/test_anticipation.py) check schema rejection, overwrite refusal, clock integrity, identity breaks, delayed scoring, causality and missing physical values. Prior isolation and review tests remain intact.

## Verification

The [test inventory](p04_2-tests.csv) maps each collected case to its groups and duration. Counts overlap. The full run took 196.76 s. A separate focused run of the 24 new cases also passed with no failures or skips. The full suite includes these cases.

| Backend coverage | Passed | Failed | Errors | Skipped |
|---|---:|---:|---:|---:|
| CV | 97 | 0 | 0 | 0 |
| Tracking | 11 | 0 | 0 | 0 |
| Temporal reasoning | 18 | 0 | 0 | 0 |
| AEB decision | 33 | 0 | 0 | 0 |
| Scenario matching | 21 | 0 | 0 | 0 |
| Physics integration | 10 | 0 | 0 | 0 |
| Human review | 18 | 0 | 0 | 0 |
| P0.1 | 29 | 0 | 0 | 0 |
| P0.2 | 33 | 0 | 0 | 0 |
| P0.3 | 43 | 0 | 0 | 0 |
| P0.4 integration | 33 | 0 | 0 | 0 |
| P0.4.2 | 24 | 0 | 0 | 0 |
| **Complete backend** | **234** | **0** | **0** | **0** |

From the project root in PowerShell, with the local archives and double-rate cache available, the verification commands are

```powershell
Set-Location backend
python -m pytest -q -ra tests/test_anticipation.py tests/test_anticipation_real.py --tb=short
python -m pytest -q -ra --junitxml=.pytest_cache/p042-regression.xml
Set-Location ../frontend
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
```

Standalone compilation and production build both exited 0. Vite 5.4.21 built the frontend in 31.81 s with a size warning for index (518.81 kB), Mermaid core (665.86 kB) and Cynefin (690.59 kB). These are build checks, with no test case denominator.

## Integrity and repeatability

Before and after SHA-256 tree digests match. The digest streams the relative path from `backend` with forward slashes followed by the binary SHA-256 of each file in sorted path order. SQLite temporary WAL and SHM sidecars are excluded. The runner also pins the original P0.4 report and event CSV at commit `8d8c96d33ec720d7e7c9991d65bb2d2cbde92023` and the three P0.4.1 aggregate files with normalized line endings.

| Root | SHA-256 before and after |
|---|---|
| evaluations/p04 | `c47d4f7c69caa7cc4e202b01f3806a41d118f2e11c09f1ac536f43390fd3288f` |
| evaluations/p04_1 | `2fa93d51a2edcc168c421b429f68b0200f3f27745219052ac0aa5715de89cb7e` |
| .pytest_cache/p04-nexar | `38eeb1b1bfd9c81664089a43e4a4be158e5fc96ef77d9329d4cc26c8b95e9372` |
| data/nexar | `40318e3319ca7babbbcb65035885c774b928c6a0c6b9c64088e1ff73aeeb1a12` |
| data/models | `ea7542338a57a43375e9c4f4e5637a30f2a77f6e63aaade645326e431a434001` |

The two complete evaluation directories `run01` and `run02` reproduced identical bytes on the local observation cache. The second run additionally verified the [published input pins](p04_2-inputs.csv). Checksums below apply to the generated UTF-8 CSVs with LF line endings.

| Output | SHA-256 |
|---|---|
| Inputs | `af1220a43c6ae8c6d52431350bb52eaabe0ebcef840d0a7d07dea7d592124edb` |
| Per-clip results | `ff0d21282728c086faf4329f59b269a5f7b4dc99ced00743c10b0ecfbcdf4b9d` |
| Ablation study | `4237cd92e3b46b77495b116cdbfd5091bcbda709caa2684a423278f545fd358b` |
| Requests | `54a12543aa9b4a71c968f4d62170a2bc82105975b60c703f652aa12ce20b2907` |

**Next engineering decision.** Evaluate the no-weak-recovery and axis-only alternatives on independently annotated drives. Retain the locked result as the reference for this study. Resolve the additional off-window activations and collect synchronized physical measurements before any deployment or P0.4 sign-off.
