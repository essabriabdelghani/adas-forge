"""Détecteur d'objets YOLOX (ONNX, CPU) : léger, sans PyTorch. Modèle téléchargé au premier usage."""
from __future__ import annotations

import urllib.request
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

from app.vision.schemas import Detection

COCO = ["person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light", "fire hydrant",
        "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe",
        "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball", "kite", "baseball bat",
        "baseball glove", "skateboard", "surfboard", "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl",
        "banana", "apple", "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
        "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone", "microwave",
        "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush"]

# Largeur réelle typique (m) utilisée pour estimer la distance à partir de la largeur de la boîte (modèle sténopé).
REAL_WIDTH_M = {"person": 0.5, "bicycle": 0.6, "car": 1.8, "motorcycle": 0.8, "bus": 2.5, "truck": 2.5}
ROAD_IDS = {COCO.index(n) for n in REAL_WIDTH_M}


class Detector(Protocol):
    def detect(self, frame_bgr: np.ndarray) -> list[Detection]: ...


def ensure_model(path: Path, url: str) -> Path:
    if path.exists() and path.stat().st_size > 1_000_000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    try:
        urllib.request.urlretrieve(url, tmp)
        tmp.replace(path)
    except Exception as exc:  # réseau coupé, proxy…
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Cannot download the detection model from {url} ({exc}). Download it manually and save it as {path}.") from exc
    return path


def _grids(size: tuple[int, int], strides=(8, 16, 32)):
    grids, exp = [], []
    for s in strides:
        hs, ws = size[0] // s, size[1] // s
        xv, yv = np.meshgrid(np.arange(ws), np.arange(hs))
        grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
        exp.append(np.full((hs * ws, 1), s))
    return np.concatenate(grids).astype(np.float32), np.concatenate(exp).astype(np.float32)


class YoloxDetector:
    def __init__(self, model_path: Path, conf: float = 0.35, nms: float = 0.45):
        import onnxruntime as ort

        self.sess = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        inp = self.sess.get_inputs()[0]
        self.input_name, self.size = inp.name, (int(inp.shape[2]), int(inp.shape[3]))
        self.grids, self.strides = _grids(self.size)
        self.conf, self.nms = conf, nms

    def detect(self, frame: np.ndarray) -> list[Detection]:
        h, w = frame.shape[:2]
        r = min(self.size[0] / h, self.size[1] / w)
        resized = cv2.resize(frame, (int(w * r), int(h * r)), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((self.size[0], self.size[1], 3), 114, np.uint8)
        canvas[: resized.shape[0], : resized.shape[1]] = resized
        out = self.sess.run(None, {self.input_name: canvas.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
        out[:, :2] = (out[:, :2] + self.grids) * self.strides
        out[:, 2:4] = np.exp(out[:, 2:4]) * self.strides
        scores = out[:, 4:5] * out[:, 5:]
        cls = scores.argmax(1)
        conf = scores[np.arange(len(cls)), cls]
        keep = (conf > self.conf) & np.isin(cls, list(ROAD_IDS))
        if not keep.any():
            return []
        o, cls, conf = out[keep], cls[keep], conf[keep]
        boxes = np.stack([(o[:, 0] - o[:, 2] / 2) / r, (o[:, 1] - o[:, 3] / 2) / r, o[:, 2] / r, o[:, 3] / r], 1)
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), conf.tolist(), self.conf, self.nms)
        dets = []
        for i in np.array(idx).flatten():
            x, y, bw, bh = boxes[i]
            x0, y0 = max(0.0, x), max(0.0, y)
            x1, y1 = min(float(w), x + bw), min(float(h), y + bh)
            if x1 - x0 < 2 or y1 - y0 < 2:
                continue
            dets.append(Detection(label=COCO[int(cls[i])], score=round(float(conf[i]), 3), x=x0 / w, y=y0 / h, w=(x1 - x0) / w, h=(y1 - y0) / h))
        return dets
