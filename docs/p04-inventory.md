# P0.4 initial inventory

Inspected on 27 December 2026 before implementation. Paths below are relative to `backend/data/`. There was no second top-level data directory.

## Assets and labels

- `nexar/train.csv` has 1,500 distinct five-digit IDs, 750 in each target class. It records target, event time and alert time. `nexar/selection.csv` has 30 IDs, binary labels, matching times and relative video paths. Positive means collision or near collision. Normal clips have blank times. There are no independent per-frame boxes, object classes, track IDs, lane boundaries, braking commands, speed, calibration, range or road friction measurements.
- `nexar/results_yolox_tiny.csv` and `nexar/results_yolox_tiny_c3.csv` record target visibility, anticipated flag, false alarm count and lead time. `summary_yolox_tiny.md` and `summary_yolox_tiny_c3.md` describe 15 and 6 anticipated events respectively, with alarms on 7 of 10 normal clips in each evaluation. These are historical predictions. P0.3 reads these as context for AEB drafting and review.
- `models/yolox_tiny.onnx` is the only local detector. Its 20,219,662 bytes have SHA-256 `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7`. The registry references YOLOX release 0.1.1rc0 for Nano, Tiny, Small and Medium. The artifact identifies a PyTorch torch-jit-export graph with no useful release metadata. The hash identifies the exact version run. ONNX Runtime 1.32.0 CPU reports float images [1,3,416,416] to output [1,3549,85]. Batch dimension is fixed at one. Preprocessing uses BGR with top-left resize and padding 114. The existing COCO filter keeps person, bicycle, car, motorcycle, bus and truck. Person does not establish pedestrian intent. Existing COCO128 benchmark results in `app/vision/benchmark_results.json` have no corresponding local image corpus.
- `memory.db` and an empty `checkpoints.db` are application resources. There was no local engineering database of approved requirements.

## Clip inventory

All clips opened as H.264 MP4, 1280 × 720. Paths are `nexar/collision/<id>.mp4` for positives and `nexar/normal/<id>.mp4` otherwise. Durations below are nominal frame count divided by reported FPS. The probe read the first two presentation times and ran the original Tiny detector on frame zero of 00822 and 01924, returning five and three boxes respectively.

| ID | FPS | Frames | Seconds | Alert (s) | Event (s) |
|---|---:|---:|---:|---:|---:|
| 00822 | 30.0 | 1214 | 40.467 | 18.633 | 19.500 |
| 00208 | 30.0 | 1297 | 43.233 | 19.233 | 19.800 |
| 00072 | 30.5 | 1232 | 40.393 | 20.068 | 20.101 |
| 00128 | 30.0 | 1208 | 40.267 | 18.333 | 19.267 |
| 00205 | 30.5 | 1200 | 39.344 | 18.196 | 21.146 |
| 00408 | 29.9 | 967 | 32.341 | 17.551 | 19.953 |
| 00948 | 29.9 | 1206 | 40.334 | 19.219 | 20.287 |
| 00457 | 30.0 | 1204 | 40.133 | 19.367 | 19.600 |
| 00471 | 30.0 | 1262 | 42.067 | 18.267 | 19.833 |
| 00900 | 30.5 | 1231 | 40.361 | 17.942 | 21.177 |
| 00841 | 30.0 | 1176 | 39.2 | 16.167 | 19.000 |
| 00333 | 30.0 | 1220 | 40.667 | 17.000 | 19.667 |
| 00564 | 29.0 | 1170 | 40.345 | 17.417 | 20.240 |
| 00245 | 30.0 | 1207 | 40.233 | 19.067 | 20.133 |
| 00171 | 30.0 | 570 | 19.0 | 6.833 | 10.067 |
| 00795 | 30.6 | 1249 | 40.817 | 16.493 | 20.706 |
| 00372 | 30.0 | 1220 | 40.667 | 17.867 | 19.967 |
| 00938 | 30.0 | 540 | 18.0 | 10.226 | 10.426 |
| 00884 | 30.5 | 1237 | 40.557 | 20.197 | 21.864 |
| 00641 | 30.0 | 570 | 19.0 | 6.733 | 9.832 |
| 01924 | 30.0 | 1200 | 40.0 | - | - |
| 01429 | 30.0 | 1204 | 40.133 | - | - |
| 01904 | 30.0 | 1204 | 40.133 | - | - |
| 01486 | 30.2 | 1147 | 37.98 | - | - |
| 01171 | 30.0 | 540 | 18.0 | - | - |
| 01518 | 30.0 | 1217 | 40.567 | - | - |
| 01889 | 30.6 | 1225 | 40.033 | - | - |
| 01286 | 30.0 | 570 | 19.0 | - | - |
| 01267 | 30.0 | 540 | 18.0 | - | - |
| 01802 | 30.5 | 1131 | 37.082 | - | - |

## Architecture and existing identifiers

FastAPI wires the LangGraph run service, SQLite engineering history and a separate video service. The latter sampled with an FPS-derived stride, kept one IoU-gated lead, mixed targets in one what-if, cached active jobs in memory and wrote successful JSON beside uploads. The React Video replay page passed simulator settings without binding a revision. Graph checkpoints, evidence, approval and trace export follow separate rules. The standalone Nexar scorer currently writes back to the archive.

The physics model is `aeb-longitudinal/v2`. The acceptance suite covers `ccrs-30`, `ccrs-50`, `ccrm-50-20` and `ccrs-80`. The engineering suite adds `lead-brakes`, `crossing`, `wet`, `loaded`, `delayed`, `motorway`, `descent` and `parallel`. See [the source definitions](../backend/app/judge/aeb_sim.py).

An isolated offline run of the existing aeb-fusion example loaded the local archive and stopped at revision 2 awaiting review. Its draft identifiers were REQ-001 radar, REQ-002 fusion output rate, REQ-003 camera, REQ-004 TTC request, REQ-005 warning, REQ-006 braking. The verifier attributed latency to 001 and 003, threshold to 004, delay and deceleration to 006. IDs are scoped to a run and revision. No decision was submitted.
