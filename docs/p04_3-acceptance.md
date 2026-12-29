# P0.4.3 | Acceptance record

28 December 2026 · [Failure review](p04_3-failure-analysis.md) · [Temporal model and trace](p04_3-temporal-optimization.md) · [Results](p04_3-experimental-results.csv) · [Ablations](p04_3-ablation-study.csv)

**HOLD.** Keep the development-selected `temporal` configuration for offline research. The frozen comparison recovered three windows but fell one short of 12/20 and four short of 15/20. P0.4 engineering acceptance and phase advancement remain blocked. Standard replay and Human Review Revision 2 are unchanged.

| Criterion | P0.4.2 locked | P0.4.3 primary | Decision |
|---|---:|---:|---|
| Timely anticipation | 8/20 | 11/20 | Improved, both targets missed |
| Normal clips with onsets | 2/10 | 2/10 | Unchanged count, different clips |
| Individual normal onsets | 4 | 3 | Improved in aggregate |
| Off-window onsets on positives | 11 | 6 | Improved |
| Positive clips with any onset | 13/20 | 13/20 | Unchanged |
| Whole-clip F1 | .743 | .743 | Improvement target missed |
| Median lead among timely clips | .38 s | .29 s | Lower margin |
| Confirmed nominal scenarios | 0 | 0 | Missing independent physical evidence |
| Independent final validation | Unavailable | Unavailable | No untouched local corpus |

The count of timely clips increased on both partitions but the second partition regressed from zero to two normal alarms on one clip and from .824 to .706 whole-clip F1. The projected-convergence rule recovered 00208 and caused both new 01486 alarms. Without it the result is 10/20 with one alarm on one normal. This is a safety-relevant trade-off. No operating threshold, intervention approval or deployment claim follows from the pooled figures.

Only 00564 of the seven systematic failures was recovered. The other gains are 00208 and 00795. Boundary entries, weak and masked detections, lateral ambiguity and a delayed central confirmation remain. Credited timing does not certify the correct actor, as illustrated by 00948. The primary has the fewest positive off-window activations among the 11/20 variants that stay within both normal counts. No P0.4.3 arm reached 12. The .778 whole-clip F1 of the no-coherence variant includes an extra mistimed detection and an extra normal alarm. It is a retrospective comparison only.

## Verification

| Check | Result |
|---|---|
| Preservation and isolation | All historical tree hashes below match. P0.4 and P0.4.1 report pins, the four published P0.4.2 CSV pins, manifest, private inputs and cached boxes validated. Original standard replay isolation checks passed. The new runner writes fresh CSV directories only and has no engineering or approval writer. |
| Scoring | All 540 rows agree with the original training and selection labels and timestamps. Recomputed all 54 summaries from the onsets. Locked requests, source references and onsets reproduced across 30 clips. No label, ID or archived physical estimate enters the optical decision. |
| Repeatability | Two complete runs produced identical bytes for all four CSVs. Development-only rows also matched the full runs. This verifies deterministic replay on frozen observations. Independent detector reinference remains untested. |
| Frame and event evidence | [443 samples across 12 misses](p04_3-window-evidence.csv). Checked every box reference and the two forward-rounded delays against cached frames for [415 requests](p04_3-requests.csv). The primary has 20 requests, 11 timely, six positive off-window and three normal. |
| Physical validity | Zero physical interventions, zero new video simulations and zero named case assignments. All requests record missing evidence for 12 cases, parameter UIDs and an unverified requirement verdict. |
| Human Review | Original run `f5395e29d84e45ad9a56953c42b93aa4`, revision 2, gate 6, `waiting_review`. The disposable checkpoint test verified the pending interrupt and six draft requirements. Read-only inspection found zero review rows in the original and both historical engineering databases. |
| Backend | **260 passed**, zero failures, errors or skips in 124.02 s. Includes all previous 234 tests and [17 synthetic](../backend/tests/test_temporal.py) plus [9 ledger and real-data tests](../backend/tests/test_temporal_real.py). |
| Frontend | Standalone TypeScript compilation and production build exited 0. Vite 5.4.21 built 1,610 modules in 28.53 s. It warned about minified chunks above 500 kB, including index, Mermaid core and Cynefin. |

The sandboxed API test stalled while Windows asyncio created a local socket pair. The suite ran outside that sandbox. The first completed run exposed an erroneous new test assumption that a qualifying sequence must begin at persistence one. Spatial checks may defer emission while the count is already capped. The corrected test checks three consecutive strong observations, correct counter progression, a final count of three and eligibility. The focused run passed 26/26, then the full suite passed. The locked implementation, scores and thresholds were unchanged.

## Reproduce

Use the existing private video, archive, observation cache and runtime. From the project root in PowerShell, choose fresh child names on each execution.

```powershell
Set-Location backend
python scripts/evaluate_p043.py --out evaluations/p04_3/dev-check
python scripts/evaluate_p043.py --retrospective --out evaluations/p04_3/check-a
python scripts/evaluate_p043.py --retrospective --out evaluations/p04_3/check-b
python -m pytest -q -ra --junitxml=.pytest_cache/p043-regression.xml --tb=short
Set-Location ../frontend
$env:Path = 'C:\Program Files\nodejs;' + $env:Path
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
```

The first run scores development only. The opt-in comparison includes the previously inspected partition. The recorded directories are `dev01`, `run01` and `run02` under `backend/evaluations/p04_3`. Exported CSVs have UTF-8 encoding and LF line endings.

| Published output | Rows excluding header | SHA-256 |
|---|---:|---|
| [Clip scores](p04_3-experimental-results.csv) | 540 | `e8b220ca2564a0c541319bab66d9f0a2b0cef29813054cfafb0a048168c0d523` |
| [Ablations](p04_3-ablation-study.csv) | 54 | `19ca310a56b4a3513ef02ea77e98a45a7df5bd1f790f91b29bb947b205336c97` |
| [Requests](p04_3-requests.csv) | 415 | `fce5aae52eef7ef27ae57f7a2d37cf3f95edbd21f14bef67bddaee7229dab218` |
| [Window observations](p04_3-window-evidence.csv) | 2,773 | `88992c1562c874a378202019afc286a4d1b84e4f01187f089c13a1c50b88a8a2` |

## Historical integrity

For each root, sort files by Python Windows path order. Feed each forward-slash path relative to `backend`, encoded as UTF-8, then the binary SHA-256 of its bytes, into a cumulative SHA-256. Exclude SQLite WAL and SHM sidecars. The documentation row includes only the pre-existing `../docs/p04*` files.

| Root | Files | SHA-256 before and after |
|---|---:|---|
| evaluations/p04 | 33 | `c47d4f7c69caa7cc4e202b01f3806a41d118f2e11c09f1ac536f43390fd3288f` |
| evaluations/p04_1 | 35 | `2fa93d51a2edcc168c421b429f68b0200f3f27745219052ac0aa5715de89cb7e` |
| evaluations/p04_2 | 42 | `05c5fe7adfb0359337f42fb45d38d8fced632d151292ce3ab080c307c15a3260` |
| .pytest_cache/p04-nexar | 34 | `38eeb1b1bfd9c81664089a43e4a4be158e5fc96ef77d9329d4cc26c8b95e9372` |
| data/nexar | 36 | `40318e3319ca7babbbcb65035885c774b928c6a0c6b9c64088e1ff73aeeb1a12` |
| data/models | 1 | `ea7542338a57a43375e9c4f4e5637a30f2a77f6e63aaade645326e431a434001` |
| Prior P0.4 documents | 17 | `bca07e2938a36c6faf351cee64332c242171f65c69cf814e66616dc4523780ca` |

## Remaining acceptance evidence

Independent validation requires new drives withheld from all development and grouped by source. Annotate conflict actors, first visibility, identity continuity, lane overlap, maneuvers and occlusion. Include night streets with parked vehicles, side entries and masked near-field targets. Measure synchronized ego and target motion, camera geometry, range, brake timing and relevant road conditions before evaluating solver inputs. Agree on alarm exposure and minimum useful lead criteria separately with human reviewers. Revision 2 stays pending. No P0.5 work was started.
