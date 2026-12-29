# P0.4.4 | Independent data and physical validation readiness

28 December 2026 · [Misses and alarms](p04_4-data-readiness.md) · [Dataset assessment](p04_4-dataset-assessment.md) · [Physical validation](p04_4-physical-validation.md) · [Ground truth design](p04_4-ground-truth-design.md)

**NO-GO for safety validation.** ADAS-Forge has sufficient evidence to repeat and investigate the offline optical experiment. It lacks an untouched, independently annotated evaluation corpus, synchronized measurements of the relevant actors and vehicle, observed brake response, and approved physical acceptance criteria. P0.4 engineering acceptance remains on hold. Revision 2 is still awaiting human review.

## What the evidence supports

| Claim | Decision | Evidence |
|---|---|---|
| Reproduce the frozen experiment | Pass | All 18 configurations, 540 clip scores, 54 summaries, 415 request rows and 2,773 historical window rows reproduced from pinned observations. |
| Investigate all nine misses | Complete within available evidence | A separate primary audit found 307 samples and 1,838 raw boxes. No missed window had a completed eligible reading between its start and the last possible source deadline. Only 00822 reached eligibility later within its window. |
| Explain both new 01486 alarms | Optical cause identified | Absolute offset divided by increasing width fell as the objects moved right. A linear projection produced negative absolute offsets that passed the rule. Both image clearances widened by onset. Real path occupancy remains unknown. |
| Establish independent performance | Blocked | No untouched video. Five external candidates assessed, none acquired, licensed for this project or integrated during this work. |
| Establish physical trigger correctness and brake response | Blocked | Missing calibration, target identity, ego and relative state, time alignment, command receipt, measured acceleration and outcome. The 150 ms delay cannot establish REQ-006. |
| Validate scenario traceability | Partial | Verified 20 primary optical requests through detections, tracking, timing, revision-bound references and explicit withholding. Zero confirmed engineering scenarios. No new physical simulation. |
| Evaluate an independent corpus | Design only | The prospective protocol specifies annotation, assignment, measurement uncertainty, metrics, coverage, controls and test fixtures. No independent scores exist. |
| Advance the phase or authorize intervention | Blocked | No approval or deployment authority. No P0.5 work. |

## Unchanged research results

The [P0.4.3 primary](p04_3-temporal-optimization.md) remains `temporal`, selected on development. Its all-clip result is descriptive of previously inspected data. No new configuration was selected, scored for optimization or promoted. The [historical acceptance record](p04_3-acceptance.md) remains authoritative.

| Metric | Frozen value |
|---|---:|
| Timely anticipation | 11/20 |
| Missed windows | 9 |
| Normal clips with false alarms | 2/10 |
| Individual normal onsets | 3 |
| Positive off-window onsets | 6 |
| Whole-clip F1 | 0.743 |
| Confirmed engineering scenarios | 0 |

Whole-clip scoring credits 13 positives with any onset, including exclusively mistimed sequences. The two 01486 episodes at 20.066 and 24.139 s occur in the historically inspected second partition. They are part of the three normal onsets. Actor-specific precision and physical collision avoidance remain unknown.

## Verification record

| Check | Result |
|---|---|
| Complete backend regression | **260 passed**, 0 failed, 0 errors, 0 skipped, 165.99 s. Count unchanged. The new standalone audit is separate from pytest. |
| Standard and research isolation | Existing tests reject partial and historical experimental evidence in standard replay and preserve ordinary resume behavior. The new audit never calls a historical exporter, writes an engineering record or invokes the live controller. |
| Reproducibility | Stored run01 and run02 CSVs match the published files. An in-memory rerun also matched the published bytes for every table. A separate run of the audit with `--all-arms` verified all pins. No detector reinference was performed. |
| Source and outcome trace | Every primary request was checked against actual source boxes, same-track assignment, delayed clocks, trace fields, requirement revisions and simulation withholding. Existing regression tests check all exported requests and recompute the historical aggregates. |
| Human Review | Run `f5395e29d84e45ad9a56953c42b93aa4`, revision 2, gate 6, `waiting_review`, six drafts. The original checkpoint interrupt test used a disposable copy. Read-only counts in the original, P0.4 and P0.4.1 engineering databases were zero reviews before and after. |
| TypeScript | Standalone `tsc --noEmit` passed. |
| Production build | Passed. Vite 5.4.21 transformed 1,610 modules in 18.75 s. Existing minified chunk warning above 500 kB for index, Mermaid core and Cynefin. |

The full backend run used the same Windows local-socket permission needed by the FastAPI test client during P0.4.3. No test or requirement thresholds changed. No existing implementation or historical result was edited. No commit, push or merge was performed.

## Historical fingerprints

Before and after comparisons used the prior Windows path ordering. For each sorted file, feed the UTF-8 forward-slash path relative to `backend` and the binary SHA-256 of the file into a cumulative SHA-256. Exclude SQLite WAL and SHM sidecars. The source inventory covers all pre-existing Python files in `app`, `scripts` and `tests`, excluding the new audit. Historical documentation uses only the indicated pre-existing prefixes.

| Root or selection | Files | Matching SHA-256 before and after |
|---|---:|---|
| evaluations/p04 | 33 | `c47d4f7c69caa7cc4e202b01f3806a41d118f2e11c09f1ac536f43390fd3288f` |
| evaluations/p04_1 | 35 | `2fa93d51a2edcc168c421b429f68b0200f3f27745219052ac0aa5715de89cb7e` |
| evaluations/p04_2 | 42 | `05c5fe7adfb0359337f42fb45d38d8fced632d151292ce3ab080c307c15a3260` |
| evaluations/p04_3 | 12 | `1176fd60f54e2026d3c8fc2a79dd24fef25023d0d7f91017d7138af65f0aa2fc` |
| .pytest_cache/p04-nexar | 34 | `38eeb1b1bfd9c81664089a43e4a4be158e5fc96ef77d9329d4cc26c8b95e9372` |
| data/nexar | 36 | `40318e3319ca7babbbcb65035885c774b928c6a0c6b9c64088e1ff73aeeb1a12` |
| data/models | 1 | `ea7542338a57a43375e9c4f4e5637a30f2a77f6e63aaade645326e431a434001` |
| ../docs/p04* through P0.4.2 | 17 | `bca07e2938a36c6faf351cee64332c242171f65c69cf814e66616dc4523780ca` |
| ../docs/p04_3* | 7 | `0b3dbd1beac45fddac986a808b8b46c3dbfcd5af2f67721404b5cdf7c6cb15b0` |
| Existing Python sources | 101 | `7e0de99170bae05c394449447df61ad884a09daf7f9743735bb9119bca99357c` |

## Repeat the checks

From the repository root with the same private assets and installed runtimes, use PowerShell. The [audit script](../backend/scripts/audit_p044.py) prints JSON to standard output and sends replay progress to standard error. Its default checks the pinned publications and reruns the primary. The optional full comparison below also reruns all configurations in memory. It performs no external acquisition. Its pin checks normalize CRLF to LF.

```powershell
Set-Location backend
python scripts/audit_p044.py --all-arms
python -m pytest -q -ra --junitxml=.pytest_cache/p044-regression.xml --tb=short
Set-Location ../frontend
$env:Path = 'C:\Program Files\nodejs;' + $env:Path
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
```

## Evidence required to reconsider the decision

1. **Engineering and independent verification** must define the applicable operating domain, requirements, response endpoints, reference clocks, uncertainty budget, minimum useful lead, tolerated false-activation exposure, reliability goals and decision rules. Freeze them before releasing final labels.
2. **Data stewardship** must establish usage rights, source independence and sufficient positive and reviewed negative coverage. Obtain blinded, adjudicated actor and event annotations. Reserve untouched source groups and exclude the historical 30.
3. **Measurement and test engineering** must establish synchronized calibrated vehicle and target references, independently observed warning, request, receipt and actuator response, outcome and quantified uncertainty, including lateral and masked conditions.
4. **Independent evaluation** must apply the frozen plan, disclose unresolved cases, evaluate engineering scenario coverage, compare only admissible trials with the solver and submit the evidence for human review. A review decision alone cannot supply missing measurements.

Until those conditions are established, continue only with offline research and preparation of an evidence collection plan. No safety validation claim is supported.
