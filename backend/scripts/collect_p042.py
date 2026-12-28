"""Collect untracked, unscored Tiny observations in an isolated research directory."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.datasets import load_nexar
from app.vision.detector import YoloxDetector
from app.vision.frames import samples
from app.vision.provenance import nexar_index
from app.vision.schemas import VideoFrame
from scripts.remediate_road_video import frozen_input

DATA = ROOT / "data"
BASELINE = ROOT / "evaluations/p04"
PAIRED = ROOT / "evaluations/p04_1"
LAB = ROOT / "evaluations/p04_2"
CACHE = LAB / "tiny"
FLOOR = .20
RATE = 10
SCHEMA = "p042/tiny-observations-v1"


def split(entries):
    groups = {}
    for label in (0, 1):
        keys = sorted((k for k in entries if entries[k]["label"] == label),
                      key=lambda k: hashlib.sha256(k.encode("ascii")).digest())
        for i, key in enumerate(keys):
            groups[key] = "development" if i < len(keys) // 2 else "validation"
    return groups


def inputs():
    base = json.loads(frozen_input(BASELINE, "report.json"))
    frozen_input(BASELINE, "events.csv")
    dataset = load_nexar(DATA, "required")
    if dataset.fingerprint != base["manifest"]:
        raise ValueError("Unexpected video or label manifest")
    entries = nexar_index(DATA)
    for entry in entries.values():
        entry.update(sha256=dataset.files[entry["file"]], manifest=dataset.fingerprint)
    return base, entries


def collect():
    base, entries = inputs()
    model = YoloxDetector(DATA / "models/yolox_tiny.onnx", conf=FLOOR)
    if model.info != dict(base["model"], confidence=FLOOR):
        raise ValueError("Expected the archived Tiny model, runtime and preprocessing")
    if LAB.is_symlink() or CACHE.is_symlink() or CACHE.resolve() != ROOT / "evaluations/p04_2/tiny":
        raise ValueError("Expected isolated local Tiny directory")
    CACHE.mkdir(exist_ok=True, parents=True)
    groups = split(entries)
    for key in sorted(entries, key=groups.get):
        path = CACHE / f"{key}.tiny"
        if path.exists():
            print(key, "already collected, checked at replay")
            continue
        entry = entries[key]
        meta = {}
        rows = []
        for i, t, image in samples(DATA / "nexar" / entry["file"], 60, RATE, meta):
            frame = VideoFrame(frame=i, t=t, detections=model.detect(image))
            rows.append(frame.model_dump(include={"frame", "t", "detections"}, exclude_none=True))
        if meta["truncated"] or meta["decoded_frames"] != meta["source_frames"] or meta["stride"] != 3:
            raise ValueError("Expected complete double-rate decode")
        payload = dict(schema=SCHEMA, video=entry["sha256"], model=model.info, meta=meta, rows=rows)
        with path.open("x", encoding="utf8") as stream:
            json.dump(payload, stream, allow_nan=False, separators=(",", ":"))
        print(key, len(rows), "samples", sum(len(f["detections"]) for f in rows), "boxes", flush=True)


if __name__ == "__main__":
    collect()
