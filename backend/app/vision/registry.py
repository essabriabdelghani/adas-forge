"""Détecteurs disponibles (famille YOLOX, licence Apache-2.0, même format d'entrée/sortie ONNX).
map_coco = mAP@[.50:.95] publiée par les auteurs sur COCO val2017 (pas une mesure faite ici)."""
_BASE = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0"

DETECTORS = {
    "yolox_nano": {"label": "Nano", "file": "yolox_nano.onnx", "size_mb": 4, "input": 416, "map_coco": 25.8, "analysis_fps": 10},
    "yolox_tiny": {"label": "Tiny", "file": "yolox_tiny.onnx", "size_mb": 20, "input": 416, "map_coco": 32.8, "analysis_fps": 10},
    "yolox_s": {"label": "Small", "file": "yolox_s.onnx", "size_mb": 36, "input": 640, "map_coco": 40.5, "analysis_fps": 6},
    "yolox_m": {"label": "Medium", "file": "yolox_m.onnx", "size_mb": 101, "input": 640, "map_coco": 46.9, "analysis_fps": 3},
}
for _d in DETECTORS.values():
    _d["url"] = f"{_BASE}/{_d['file']}"


def resolve(detector: str | None, quality: str = "fast") -> str:
    """Le choix explicite gagne ; sinon l'ancien réglage quality (fast → tiny, accurate → s)."""
    return detector or ("yolox_s" if quality == "accurate" else "yolox_tiny")
