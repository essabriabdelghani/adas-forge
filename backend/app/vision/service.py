"""Gestion des vidéos : stockage, analyse en tâche de fond, suivi de progression."""
from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path

from app.config import Settings
from app.vision.analyzer import analyze_video
from app.vision.registry import DETECTORS, resolve
from app.vision.detector import Detector, YoloxDetector, ensure_model
from app.vision.schemas import VideoParams, VideoResult

ALLOWED = {".mp4", ".mov", ".webm", ".avi", ".mkv"}


class VideoNotFound(KeyError):
    pass


class VideoService:
    def __init__(self, settings: Settings, detector: Detector | None = None):
        self.s, self._injected, self._lock = settings, detector, threading.Lock()
        self._detectors: dict[str, Detector] = {}
        self.root = Path(settings.data_dir) / "videos"
        self.jobs: dict[str, VideoResult] = {}

    def detector(self, name: str = "yolox_tiny") -> Detector:
        if self._injected is not None:  # tests : détecteur fourni
            return self._injected
        with self._lock:
            if name not in self._detectors:
                m = DETECTORS[name]
                model = ensure_model(Path(self.s.data_dir) / "models" / m["file"], m["url"])
                self._detectors[name] = YoloxDetector(model, conf=self.s.vision_conf)
            return self._detectors[name]

    def new_dir(self) -> tuple[str, Path]:
        vid = uuid.uuid4().hex
        d = self.root / vid
        d.mkdir(parents=True, exist_ok=False)
        return vid, d

    def _folder(self, vid: str) -> Path:
        # Preserve access to the original eight-character IDs.
        if not re.fullmatch(r"[a-f0-9]{8}(?:[a-f0-9]{24})?", vid):
            raise VideoNotFound(vid)
        return self.root / vid

    def video_path(self, vid: str) -> Path:
        files = list(self._folder(vid).glob("video.*"))
        if not files:
            raise VideoNotFound(vid)
        return files[0]

    def start(self, vid: str, filename: str, params: VideoParams) -> None:
        self.jobs[vid] = VideoResult(id=vid, status="queued", filename=filename, params=params)
        threading.Thread(target=self._run, args=(vid, filename, params), daemon=True).start()

    def _run(self, vid: str, filename: str, params: VideoParams) -> None:
        job = self.jobs[vid]
        try:
            job.status = "running"
            det = self.detector(resolve(params.detector, params.quality))
            res = analyze_video(self.video_path(vid), det, params, self.s.video_max_seconds,
                                on_progress=lambda p: setattr(job, "progress", p), video_id=vid, filename=filename)
            path = self._folder(vid) / "result.json"
            temp = path.with_suffix(".tmp")
            temp.write_text(res.model_dump_json(), encoding="utf-8")
            temp.replace(path)
            self.jobs[vid] = res
        except Exception as exc:
            job.status, job.error = "failed", f"Video analysis failed ({type(exc).__name__}). Check the clip and detector configuration."

    def get(self, vid: str) -> VideoResult:
        if vid in self.jobs:
            return self.jobs[vid]
        f = self._folder(vid) / "result.json"
        if f.exists():
            return VideoResult(**json.loads(f.read_text(encoding="utf-8")))
        raise VideoNotFound(vid)
