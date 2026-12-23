"""Gestion des vidéos : stockage, analyse en tâche de fond, suivi de progression."""
from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path

from app.config import Settings
from app.vision.analyzer import analyze_video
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

    def detector(self, quality: str = "fast") -> Detector:
        if self._injected is not None:  # tests : détecteur fourni
            return self._injected
        with self._lock:
            if quality not in self._detectors:
                file, url = ((self.s.vision_model_accurate_file, self.s.vision_model_accurate_url) if quality == "accurate"
                             else (self.s.vision_model_file, self.s.vision_model_url))
                model = ensure_model(Path(self.s.data_dir) / "models" / file, url)
                self._detectors[quality] = YoloxDetector(model, conf=self.s.vision_conf)
            return self._detectors[quality]

    def new_dir(self) -> tuple[str, Path]:
        vid = uuid.uuid4().hex[:8]
        d = self.root / vid
        d.mkdir(parents=True, exist_ok=True)
        return vid, d

    def video_path(self, vid: str) -> Path:
        files = list((self.root / vid).glob("video.*")) if (self.root / vid).is_dir() else []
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
            det = self.detector(params.quality)
            res = analyze_video(self.video_path(vid), det, params, self.s.video_max_seconds,
                                on_progress=lambda p: setattr(job, "progress", p), video_id=vid, filename=filename)
            self.jobs[vid] = res
            (self.root / vid / "result.json").write_text(res.model_dump_json(), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001 — l'erreur est renvoyée à l'UI
            job.status, job.error = "failed", f"{type(exc).__name__}: {exc}"

    def get(self, vid: str) -> VideoResult:
        if vid in self.jobs:
            return self.jobs[vid]
        f = self.root / vid / "result.json"
        if f.exists():
            return VideoResult(**json.loads(f.read_text(encoding="utf-8")))
        raise VideoNotFound(vid)
