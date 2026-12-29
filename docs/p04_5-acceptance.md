# P0.4.5 | Engineering decision and verification

28 December 2026 · Branch `feature/p04-5-independent-data-aeb`

**Continue offline research only. Safety validation remains blocked.** The experiment improves a previously inspected clip benchmark. It supplies no evidence of adequate physical stopping time. P0.4 acceptance remains open, Revision 2 awaits a human decision and P0.5 has not started.

[Data selection](p04_5-independent-data.md) · [Integration](p04_5-dataset-integration.md) · [Independent results](p04_5-ground-truth-results.md) · [Optimization](p04_5-optimization-report.md) · [Ablations](p04_5-ablation-study.csv) · [Video ledger](p04_5-per-video-results.csv)

## Decision record

| Historical Nexar metric | Frozen P0.4.3 | P0.4.5 combined |
|---|---:|---:|
| Inclusive timely clips | 11/20 | 13/20 |
| Missed windows | 9 | 7 |
| Before event within window, diagnostic only | 11 | 12 |
| Median lead among inclusive hits | .29 s | .23 s |
| Normal clips with an onset | 2/10 | 1/10 |
| Normal episodes | 3 | 1 |
| Positive off-window episodes | 6 | 5 |
| Any-onset precision / recall / F1 | .867 / .650 / .743 | .933 / .700 / .800 |
| Confirmed engineering scenarios | 0 | 0 |

Neither 15/20 nor 17/20 was reached. Development remained 7/10. All gains came from the previously inspected second partition. Clip 00822 gained zero lead and 00245 gained 33 ms before the event. There is no independent proof of correct actor attribution or useful AEB timing. The combined configuration stays isolated from the standard controller and historical replay.

**Independent data.** Two pinned site extracts from one additional source, [FHWA NGSIM](p04_5-independent-data.md#additional-public-source), contributed 37,670 observations for a 200 ms coordinate forecast comparison. US-101 road-coordinate lateral MAE improved from .02879 to .02440 m, but relative lateral MAE worsened from .03556 to .03619 m. No independent event precision, recall, F1, false-activation rate or physical safety verdict is available. No external data was redistributed. The five requested candidates remain unacquired for the documented access and licensing reasons.

**Physical evidence.** All 19 combined optical requests and all 156 request records across arms withheld simulation. No camera-to-road calibration, synchronized ego and target states, physical trigger, measured command receipt, braking response or outcome was available for a matching encounter. The next evidence needed is a licensed blinded event and negative-exposure corpus with actor identities, an untouched group-separated release, approved timing and uncertainty policies, and instrumented trials with validated solver inputs. No engineering case may be inferred from an analogy.

**Human review.** Run `f5395e29d84e45ad9a56953c42b93aa4`, revision 2, gate 6, remains `waiting_review`. All six requirements remain drafts. The original checkpoint was tested through a disposable copy. The original, P0.4 and P0.4.1 engineering databases still contain zero reviews. No approval, rejection, history edit or approval inference occurred.

## Verification

| Check | Observed result |
|---|---|
| Checkpoint | 260 passed in 186.74 s. Read-only P0.4.4 audit including all arms passed. Standalone TypeScript and Vite production build passed. |
| Complete backend after P0.4.5 | **309 passed** in 154.69 s, zero failed, skipped or errored. The same 260 plus 32 event-ledger tests and 17 motion, data and replay checks. |
| Scope | Full pytest discovery included P0.1–P0.4 regressions, graph, review, history, project data, AEB physics, verification, CV, detection, tracking, road video, scenario evidence, temporal reasoning and independent integration. Both external-slice tests ran locally. |
| Frontend | Standalone TypeScript passed. Production build passed with Vite 5.4.21, 1,610 modules in 22.63 s. Existing minified chunk warning above 500 kB persists. |
| Historical controls | Both full audits reproduced the published P0.4.3 results. On every clip the new control also matched the prior request times, tracks and scored onsets. No changes to the standard path. |
| Isolation | New evaluation outputs require a fresh child of `backend/evaluations/p04_5`. Private cache, external records, SQLite files, builds and generated request ledgers stay outside Git. All historical fingerprints matched. |
| Repeatability | Two full runs matched byte for byte across 240 video rows, 24 summaries and 156 requests. Development ran separately first. Published tables match the private runs. External diagnostics also repeated identically. |

The [P0.4.4 historical fingerprint inventory](p04_4-acceptance.md#historical-fingerprints) matched again using the same sorted path and binary file digest method, excluding new P0.4.5 additions. The additional aggregate for the six P0.4.4 files before and after was `094f4078c04401bbc3e19494ac5c4150dba4202f2d002ec8e3bacf3393dc1a36`. The historical inputs include private assets. A fresh code checkout alone cannot reproduce Nexar replay.

| P0.4.5 file | SHA-256, LF text |
|---|---|
| app/vision/p045_motion.py | `9f1fe04ba1eb76998630e7ef7bb21fed9234759dec403af716355b9d64fc637b` |
| scripts/evaluate_p045.py | `98860c9e3f64df81b6b081735335a5927c7eae14ee9cc96f6709b45b109a0818` |
| p04_5-ablation-study.csv | `c3ddf879a1516fce987b4a764193c144447ff9ad962dd005fb1f4abd28adcb23` |
| p04_5-per-video-results.csv | `a822276e745148dab73bff36be63f4b1ca497af444a0c9e8a17fa56bca7b58e9` |
| p04_5-requests.csv, generated locally | `f54cb0e3489ce0c6270af7cbdf07812267377e516b6eefe28ab44e7403306050` |

## Reproduce in PowerShell

Use the same private assets, Python environment and installed frontend dependencies. Choose unused run names. See [dataset integration](p04_5-dataset-integration.md) for separately opt-in sample retrieval.

```powershell
Set-Location backend
python scripts/audit_p044.py --all-arms
python scripts/evaluate_p045.py --out evaluations/p04_5/repeat-dev
python scripts/evaluate_p045.py --retrospective --out evaluations/p04_5/repeat-a
python scripts/evaluate_p045.py --retrospective --out evaluations/p04_5/repeat-b
Get-FileHash evaluations/p04_5/repeat-*/p04_5-*.csv
python scripts/ngsim_p045.py --split development
python scripts/ngsim_p045.py --split validation
python -m pytest -q -ra --junitxml=.pytest_cache/p045-final.xml --tb=short
Set-Location ../frontend
$env:Path = 'C:\Program Files\nodejs;' + $env:Path
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
```

## Version control

The starting branch contained the P0.4 commit `8d8c96d` plus uncommitted prerequisites. Commit `65478f83c611f35147d73f8b9385d4420c4b3be1` preserves the verified P0.4.1–P0.4.3 work. Commit `64c096b269a37d4e6e23d71064fba3076cd7ad10` contains only the six P0.4.4 checkpoint files. The P0.4.5 implementation is separate. Use the delivered feature branch log to identify its tip and remote status. No merge is authorized.
