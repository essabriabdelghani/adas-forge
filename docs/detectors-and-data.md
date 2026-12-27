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
python scripts/evaluate_nexar.py --detector yolox_s --fov 120
```

The Nexar camera field of view is not known here: run several values and report which one you used.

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
