# Detectors and data

## Benchmark (COCO128, road classes only, 128 images, 330 objects, 1 CPU core)

| Model | Size | ms / image | mAP50 | Precision | Recall | Published mAP (COCO val) |
|---|---|---|---|---|---|---|
| YOLOX-Nano | 4 MB | 19 | 0.47 | 0.81 | 0.46 | 25.8 |
| YOLOX-Tiny | 20 MB | 66 | 0.52 | 0.85 | 0.55 | 32.8 |
| YOLOX-S | 36 MB | 273 | 0.59 | 0.85 | 0.64 | 40.5 |
| YOLOX-M | 101 MB | 674 | 0.67 | 0.84 | 0.65 | 46.9 |

COCO128 comes from the training split of COCO, so scores are optimistic. Compare models with it, do not quote it as road performance.
Published mAP is mAP@[.50:.95] and is not comparable with the mAP50 column.

## Commands (from `backend/`)

The video upload API accepts a `detector` name from `GET /api/detectors` and an optional `confirm_frames` value from 1 to 10. By default three consecutive, distinct observations below the TTC threshold are required. If the detector is omitted, the original `quality` setting selects Tiny or Small. The video replay and the scenario suite use different sampling intervals.

```bash
python scripts/fetch_dataset.py coco128                      # labelled images
python scripts/benchmark_detectors.py                        # rewrites app/vision/benchmark_results.json
python scripts/fetch_dataset.py commons --query "dashcam"    # free videos + licence manifest
pip install huggingface_hub && python scripts/download_nexar_sample.py --pos 20 --neg 10
python scripts/evaluate_nexar.py --detector yolox_tiny --fov 120 --out evaluations/standalone
```

The Nexar camera field of view is unknown. Record any assumed value. The standalone scorer requires a new output directory outside the input archive and uses local weights. Its default replay settings differ from the revision-bound evaluation below.

## Road video evaluation

From `backend`, use one command below. When a previous run is available, pass it as a read-only source. The output directory must be new. The input directory contains `models/yolox_tiny.onnx` and the complete `nexar` archive.

```powershell
python scripts/validate_road_video.py --data data --fps 5 --resume .pytest_cache/p04-nexar --out evaluations/review-copy
python scripts/validate_road_video.py --data data --fps 5 --out evaluations/fresh-run
```

The first command checks the model, selection, clip hashes, settings, sampled frames, stored revision, tracking counts and replay results. It performs inference only for missing clip files. Inconsistent evidence stops the run. The second command creates an isolated offline AEB draft and evaluates the selection from scratch. Neither command submits a review. Keep the original checkpoint databases with the original run. The copied engineering store in a resumed evaluation supports evidence inspection only.

Each clip JSON includes timing, detections, tracks, estimates, event frames, scenario assessments, requirement links and any eligible simulation. `report.json` aggregates the selection. `events.csv` provides a flat event index. Treat the output directory as local data. Keep it separate from the input archive. See the [acceptance report](p04-acceptance.md) for exact parameters and results.

### Reproduce the P0.4.1 comparison

The [paired experiment](p04_1-acceptance.md) requires the original P0.4 private clip JSONs and `engineering.db` alongside the frozen report and event CSV in `backend/evaluations/p04`. From `backend`, choose a new output directory.

```powershell
python scripts/remediate_road_video.py --data data --source evaluations/p04 --out evaluations/paired-copy
```

The runner checks the frozen summary files, review gate and video history. It reproduces the standard requests, states and scores before testing the experimental controller on a copy. Use `comparison.json` to inspect both sets of onsets. Standard `--resume` rejects paired reports and experimental clips. A fresh standard replay uses the current scenario checks, so its event matches can differ from the archived P0.4 matches even when the braking onsets agree. See the [reproduction log](../backend/evaluations/p04_1/remediation-log.md) for the test commands.

### Video API

| Method and route | Purpose |
|---|---|
| `GET /api/detectors` | Local availability, download policy, nominal analysis rates and the historical benchmark |
| `GET /api/video/nexar` | Indexed clip IDs, labels and annotation times |
| `POST /api/video/nexar/{clip_id}` | Start using a JSON `VideoParams` body. The server selects the path and labels. |
| `POST /api/video` | Start an upload with form parameters and repeated `classes` fields if filtering |
| `GET /api/video` | Latest 50 analyses |
| `GET /api/video/{id}` | Poll progress or retrieve the complete evidence JSON |
| `GET /api/video/{id}/file` | Replay the source after an identity check |
| `GET /api/video/{id}/processed` | Stream the [annotated H.264 replay](review-and-video.md#processed-video) for a completed new job. Append `?download=true` for an attachment. |
| `POST /api/video/{id}/interrupt` | Stop an active job. A late worker cannot replace its terminal state. |

Supply both `run_id` and `revision` and the matching controller settings to link a published AEB revision. The API also accepts unlinked analyses. Uploaded videos receive no Nexar labels. A partial clip or a replay with a nonzero speed offset gets no Nexar score. The tracker keeps one identity per detection and allows up to two missing samples. Video history stays separate from verification, reviews and approval evidence.

## Nexar context in requirements runs

For AEB diagrams, `load_dataset` reads the local archive once before memory retrieval. Set `DATASET_DIR` to the **parent** of the `nexar` directory to read from a separate location. Otherwise the workflow uses `DATA_DIR` (normally `backend/data` when launched from `backend`). The workflow leaves the archive untouched.

| `NEXAR_MODE` | Behavior |
| --- | --- |
| `auto` (default) | Continue without field observations when the directory is absent. Validate the whole selection when present. |
| `required` | Stop before drafting if the directory is absent or validation fails. |
| `off` | Skip archive access. Useful when assembling a new sample. |

The loader expects `train.csv`, `selection.csv`, selected MP4s in `collision/` and `normal/`, and at least one supported `results_yolox_*.csv` table. Each result table must cover exactly the same selected clip IDs. Selections must include both classes and match the training labels and event times. The loader checks the video header, frame metadata, initial frame and event duration. It records SHA-256 hashes of the input tables and clips and a fingerprint of that manifest. A hash identifies the input bytes. It cannot establish how the detector was configured or whether its output was accurate.

The evaluation script counts a positive clip as anticipated when a braking onset falls between two seconds before the annotated alert and the event, inclusive. Lead time measures the interval from the first qualifying onset to the event. The summary counts normal **clips** with any braking and separately counts individual out-of-window **onsets** on positive clips.

The writer receives aggregate observations and result filenames. **Agents → Execution history → Nexar data** shows clip IDs, counts, median lead time and file hashes. The review gate displays the observations separately from the acceptance checks. Reading archived results runs no detector inference and supplies no vehicle parameters or approval verdict. Rerun the evaluation script explicitly when changing the detector or its settings.

## Related work and ideas to try next

- Multi-agent validation for automotive MBSE, measured with entity traceability and signal conservation: https://arxiv.org/abs/2608.08038
  Idea: report block coverage and share of requirements verified by simulation.
- LLM agents for scenario-based testing of motion planners (PlannerForge): https://arxiv.org/pdf/2609.08965
- ChatScene, LLM agent that turns descriptions into CARLA scenarios: https://github.com/javyduck/ChatScene
  Idea: let the adversary agent propose named scenarios (cut-in, pedestrian) and keep the simulator as the judge.
- LLM evaluation and generation of safety-critical scenarios: https://github.com/TUM-AVS/From-Words-to-Collisions
