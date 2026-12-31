"""Compare les détecteurs sur un jeu annoté au format YOLO (par défaut COCO128, classes routières uniquement).

    python scripts/fetch_dataset.py coco128
    python scripts/benchmark_detectors.py                 # les 4 modèles
    python scripts/benchmark_detectors.py --models yolox_tiny yolox_s

Attention : COCO128 vient de train2017, sur lequel YOLOX a été entraîné. Les scores sont donc optimistes :
ils servent à COMPARER les modèles entre eux, pas à annoncer une performance réelle sur route.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402

from app.paths import inside  # noqa: E402
from app.vision.detector import COCO, REAL_WIDTH_M, YoloxDetector, ensure_model  # noqa: E402
from app.vision.metrics import evaluate  # noqa: E402
from app.vision.registry import DETECTORS  # noqa: E402


def load_yolo_labels(txt: Path) -> list[tuple[str, tuple[float, float, float, float]]]:
    out = []
    if txt.exists():
        for line in txt.read_text().splitlines():
            c, cx, cy, w, h = line.split()[:5]
            name = COCO[int(c)]
            if name in REAL_WIDTH_M:
                out.append((name, (float(cx) - float(w) / 2, float(cy) - float(h) / 2, float(w), float(h))))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/datasets/coco128")
    ap.add_argument("--models", nargs="+", default=list(DETECTORS), choices=list(DETECTORS))
    ap.add_argument("--models-dir", default="data/models")
    ap.add_argument("--out", default="app/vision/benchmark_results.json")
    a = ap.parse_args()
    images = sorted(Path(a.data, "images").rglob("*.jpg"))
    if not images:
        print(f"Aucune image dans {a.data}. Lancez : python scripts/fetch_dataset.py coco128")
        return 1
    truths = [load_yolo_labels(Path(str(p).replace(f"{os.sep}images{os.sep}", f"{os.sep}labels{os.sep}")).with_suffix(".txt")) for p in images]
    results = []
    for name in a.models:
        m = DETECTORS[name]
        det = YoloxDetector(ensure_model(inside(a.models_dir) / m["file"], m["url"]), conf=0.01)
        det.detect(cv2.imread(str(images[0])))  # échauffement
        preds, spent = [], 0.0
        for p in images:
            img = cv2.imread(str(p))
            t = time.perf_counter()
            d = det.detect(img)
            spent += time.perf_counter() - t
            preds.append([(x.label, x.score, (x.x, x.y, x.w, x.h)) for x in d])
        res = evaluate(preds, truths)
        results.append({"name": name, "ms_per_image": round(1000 * spent / len(images), 1), **res})
        print(f"{name:11s} {results[-1]['ms_per_image']:7.1f} ms  mAP50 {res['map50']:.3f}  précision {res['precision']:.3f}  rappel {res['recall']:.3f}")
    meta = {"dataset": Path(a.data).name, "images": len(images), "instances": sum(map(len, truths)), "cpu_cores": os.cpu_count(),
            "machine": platform.machine(), "note": "COCO128 (train2017): optimistic scores, use for comparing models only."}
    inside(a.out).write_text(json.dumps({"meta": meta, "results": results}, indent=1), encoding="utf-8")
    print(f"Résultats écrits dans {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
