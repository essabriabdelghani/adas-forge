"""Stream decoded samples in display order. Reject unusable clocks and incomplete input."""
import math
from pathlib import Path

import cv2

ALLOWED = {".mp4", ".mov", ".webm", ".avi", ".mkv"}


def samples(path: Path, seconds: float, sample_fps: float, metadata: dict, progress=None):
    if path.suffix.lower() not in ALLOWED or not path.is_file() or path.stat().st_size == 0:
        raise ValueError("Missing, unsupported or empty video")
    if not 0 < seconds <= 3600 or not 0 < sample_fps <= 30:
        raise ValueError("Invalid analysis window")
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError("Unreadable video")
        fps = cap.get(cv2.CAP_PROP_FPS)
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not 0 < fps <= 240 or not 0 < w * h <= 4096 * 2160 or min(w, h) < 16 or count <= 0:
            raise ValueError("Unsupported stream metadata")
        step = max(1, round(fps / sample_fps))
        metadata.update(fps=fps, width=w, height=h, source_frames=count, stride=step, requested_fps=sample_fps,
                        nominal_sample_fps=fps / step, timestamp_source="OpenCV POS_MSEC",
                        opencv=cv2.__version__, batch_size=1, max_seconds=seconds, truncated=False)
        last = -1.0
        for i in range(count):
            if not cap.grab():
                raise ValueError("Unexpected end of stream")
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if not math.isfinite(t) or t < 0 or t <= last:
                raise ValueError("Invalid presentation timestamps")
            if t >= seconds:
                metadata["truncated"] = True
                break
            if i % step == 0:
                ok, image = cap.retrieve()
                if not ok or image is None or image.shape != (h, w, 3):
                    raise ValueError("Corrupt frame or resolution change")
                yield i, t, image
            last = t
            if progress and i % 10 == 0:
                progress(min(0.99, (i + 1) / min(count, seconds * fps)))
        if last < 0:
            raise ValueError("No frames in requested window")
        metadata.update(decoded_frames=i if metadata["truncated"] else count,
                        duration_s=min(seconds, last + 1 / fps))
    finally:
        cap.release()
