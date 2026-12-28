# P0.4.1 replay and verification log

2026-12-27 • [Plan and investigation](../../../docs/p04_1-remediation.md) • [Acceptance review](../../../docs/p04_1-acceptance.md)

Baseline `8d8c96d33ec720d7e7c9991d65bb2d2cbde92023`. New work on `feature/p04-1-acceptance-remediation`. No acceptance decision.

## Inputs and controls

* Local Nexar selection, 30 clips, manifest `5d89da119a11865fc7a8271f65d055965330f47e97cfd6ed7404da05952a02b4`. The P0.4 per-clip JSONs, report, event CSV and SQLite evidence store are required. They must remain in the same folder. Private clip evidence and SQLite are ignored by Git.
* Local YOLOX Tiny SHA-256 `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7`. Original CPU ONNX Runtime 1.32.0, 416 × 416, confidence 0.35, NMS IoU 0.45. Original OpenCV sampled presentation timestamps retained, 5 requested samples/s and stride 6. Cached inference is reused without downloading a model.
* Assumed 50 km/h ego and 120° horizontal FOV. Unchanged width priors, tracking, same-lead estimates, 1.8 s TTC trigger, three confirmations, zero closing offset, 0.1 s sensor latency, 0.15 s actuation delay and 8 m/s² modeled brake deceleration. Timing window is inclusive from alert minus 2 s through event. Every normal braking onset is counted.
* The source is opened read-only and copied to a new store. The runner checks the manifest, model, parameters, gate, saved clip totals, original database payloads and event CSV. The new executions use distinct IDs bound to the original IDs. Only replay state may differ within the frame arrays. Source result hashes, video hashes and versioned requirement joins are available in [comparison.json](comparison.json).

## Execution

1. Reviewed the baseline, sampled missed windows and every alarm, then documented the plan before implementation. Found eight positive windows without usable TTC, seven with no low reading, one short streak and one late activation.
2. Implemented a warning-preserving path experiment, separated the nominal filter from geometry, prevented bridging missed pedestrian samples, and constrained constant-speed projections. Kept the default controller policy unchanged. Added a cross-revision evidence audit and linked video evidence inside the review page.
3. Ran a dry replay in a fresh test cache, then generated [report.json](report.json), [events.csv](events.csv) and [comparison.json](comparison.json) in this directory. A separate fresh repeat reproduced all three files byte for byte. Per-execution runtime timestamps in the private records can differ.
4. All 30 clips evaluated. Timely 3/20 unchanged, experimental normal alarm clips 3/10 from 4/10, any-onset positives 6/20 from 7/20. All 115 events compared to the 12 cases. Four proposed analogies now uncertain. Zero confirmed. 136 current links, 221 original links checked, 16 conditional simulations.
5. Compared the original and derived engineering tables. Runs, revisions, reviews and evidence remained identical. Revision 2, gate 6, waiting for review, zero decisions. The original workflow remains authoritative.
6. Verified real browser playback and the pending evidence view. The initial browser selector found a hidden duplicate requirement. Restricted the selector to visible rows. Used a disposable AEB fixture with a supported verification profile for decisions. Rechecked the video after correcting label overlap. The approval was on that fixture's revision 4. See the [browser record](../../../docs/p04_1-acceptance.md#browser-and-human-review).
7. Backend suite 193 passed. Focused CV 66, real integration 24, earlier regressions 104, independent replay solver test 1. TypeScript and production build passed with a chunk-size warning. Windows logged connection resets during browser media operations.

## Replay isolation follow-up on 2026-12-28

The standard resume path originally read the experiment flag from cached metadata. On 01518 it accepted the experimental result with no braking onset, while the original had an onset at 22.00 s. The paired runner could also accept its own previous output as the baseline.

* Deferral now requires an explicit argument at the replay call. Standard resume rejects a paired report, a flagged experimental clip or a clip with deferred requests. Both command-line runners rejected `evaluations/p04_1` as a baseline during the follow-up.
* The paired runner verifies SHA-256 against the P0.4 Git versions of the report and event CSV, allowing LF and CRLF checkouts. The generated report still identifies the actual bytes read. Each clip digest is computed from the same bytes used to parse the evidence.
* The copied checkpoint must have the original pending gate, revision, requirements, verification and 30 completed videos with zero review decisions. Replay checks the original request records, frame states and scores before applying the experiment.
* A separate standard resume from `.pytest_cache/p04-nexar` reproduced every archived request and onset across all 30 clips. Two fresh paired runs reproduced the three published artifacts byte for byte. The original and copied runs, revisions, reviews and evidence tables matched. The independent solver check and both path evidence test files passed against the second copy.
* The full backend suite passed all 201 tests with zero skips, including eight new replay and checkpoint regression cases. TypeScript and the production build passed with the existing Vite chunk-size warning.

## Repeat locally

From the repository root with the existing Python environment, frontend dependencies, local Chrome and private archive installed. Use a fresh destination every time. The runner rejects an existing destination and never resumes into P0.4.

```powershell
Set-Location backend
python scripts/remediate_road_video.py --out .pytest_cache/p041-reproduction
$env:P041_EVALUATION_DIR = '.pytest_cache/p041-reproduction'
python -m pytest -q tests/test_vision.py tests/test_detectors.py tests/test_road_video.py tests/test_api.py::test_video_upload_flow_with_scripted_detector tests/test_path_evidence.py
python -m pytest -q tests/test_project_data.py tests/test_road_video_real.py tests/test_path_evidence_real.py
python -m pytest -q tests/test_engineering.py tests/test_review_history.py tests/test_export.py tests/test_graph.py tests/test_judge.py tests/test_memory.py tests/test_aeb_physics.py tests/test_verification.py tests/test_reliability.py tests/test_api.py
python -m pytest -q -ra
$env:P04_EVALUATION_DIR = $env:P041_EVALUATION_DIR
python -m pytest -q tests/test_road_video_real.py::test_complete_selection_against_independent_labels_history_and_solver
Remove-Item Env:P04_EVALUATION_DIR
Set-Location ../frontend
node ./node_modules/typescript/bin/tsc --noEmit
npm.cmd run build
Set-Location ../backend
npm.cmd install --prefix .pytest_cache/p041-playwright --no-save --no-package-lock --ignore-scripts --no-audit --no-fund playwright-core@1.56.1
python scripts/check_p041_browser.py
Remove-Item Env:P041_EVALUATION_DIR
```

The browser harness binds only to loopback, serves the built frontend, copies the evaluation store into a temporary test directory and limits review requests to an independent mock run. No external video or review service is used.

## Integrity

Local Windows output SHA-256 values, including the working-copy line endings.

| File | SHA-256 |
|---|---|
| P0.4 report | `417f15a5d4176137bc5ebac59d01387b842f2b8b54d2d64612ace5bd2b7fa849` |
| P0.4 events | `7ecc2789b0097ab717c4b26cc5e38a5029e6d3f0c99fe6a94ef26efffacc70a9` |
| P0.4.1 report | `e3b41da3201b4861e7908d56c4bae087166e6cd885d649be6a6f68c3a18fd1bc` |
| P0.4.1 events | `911d809b90a81b74ae4855f39d6065f1e628d14dc1e6bc4554c701aed0c95323` |
| P0.4.1 comparison | `d6a1e2b627ef2807a2cce75370d4c61824dfc1682c4ba5fc0472e9ddfcc006c3` |

The before and after fingerprints also matched for all 36 files under `data/nexar`, 33 P0.4 files, 34 original cache files and the local Tiny weights. The directory check hashed sorted backend-relative POSIX paths followed by the raw SHA-256 digest of each file, excluding transient SQLite WAL and shared memory files. No video, model, database or cache file is included in the Git changes.
