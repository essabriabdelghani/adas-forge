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

## Related work and ideas to try next

- Multi-agent validation for automotive MBSE, measured with entity traceability and signal conservation: https://arxiv.org/abs/2608.08038
  Idea: report block coverage and share of requirements verified by simulation.
- LLM agents for scenario-based testing of motion planners (PlannerForge): https://arxiv.org/pdf/2609.08965
- ChatScene, LLM agent that turns descriptions into CARLA scenarios: https://github.com/javyduck/ChatScene
  Idea: let the adversary agent propose named scenarios (cut-in, pedestrian) and keep the simulator as the judge.
- LLM evaluation and generation of safety-critical scenarios: https://github.com/TUM-AVS/From-Words-to-Collisions
