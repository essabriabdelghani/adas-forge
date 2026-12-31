"""Bounded video workers. SQLite is authoritative even across process restarts."""
from __future__ import annotations

import copy
import csv
import logging
import sqlite3
import re
import threading
import time
import uuid
from pathlib import Path

from app.config import Settings
from app.observability import event
from app.workers import Workers, admitted, spawn
from app.datasets import DatasetError
from app.engineering import EngineeringStore, RunConflict
from app.vision.aeb_video import AebVideos
from app.vision.analyzer import analyze_video, video_digest
from app.vision.detector import Detector, YoloxDetector, ensure_model
from app.vision.frames import ALLOWED
from app.vision.provenance import attach_revision, nexar_index, revision_context
from app.vision.registry import DETECTORS, resolve
from app.vision.render import render
from app.vision.schemas import VideoNotFound, VideoParams, VideoResult


BUNDLED_MODELS = Path(__file__).resolve().parents[2] / "models"


class VideoService:
    def __init__(self, settings: Settings, detector: Detector | None = None, history=None,
                 workers: Workers | None = None):
        self.workers = workers or Workers()
        self.s, self._injected, self._lock = settings, detector, threading.Lock()
        self._detectors: dict[str, Detector] = {}
        self.root = Path(settings.data_dir) / "videos"
        self.data = Path(settings.dataset_dir or settings.data_dir)
        self.history = history or EngineeringStore(Path(settings.data_dir) / "engineering.db")
        self._slots = threading.BoundedSemaphore(2)
        self.aeb = AebVideos(self)

    def model_path(self, name: str) -> Path:
        filename = DETECTORS[name]["file"]
        writable = Path(self.s.data_dir) / "models" / filename
        # Container images carry the default model beside the application.
        for path in (self.data / "models" / filename, writable, BUNDLED_MODELS / filename):
            if path.is_file():
                return path
        return writable

    def detector(self, name: str = "yolox_tiny", confidence=None) -> Detector:
        if self._injected is not None:
            return self._injected
        with self._lock:
            if name not in self._detectors:
                m = DETECTORS[name]
                model = self.model_path(name)
                if not model.is_file() and self.s.vision_allow_download:
                    ensure_model(model, m["url"])
                self._detectors[name] = YoloxDetector(model, conf=self.s.vision_conf)
            det = copy.copy(self._detectors[name])  # share only the immutable session and grids
            det.conf = self.s.vision_conf if confidence is None else confidence
            det.info = {**det.info, "confidence": det.conf}
            return det

    def new_dir(self) -> tuple[str, Path]:
        vid = uuid.uuid4().hex
        d = self.root / vid
        d.mkdir(parents=True, exist_ok=False)
        return vid, d

    def _folder(self, vid: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{8}(?:[a-f0-9]{24})?", vid):
            raise VideoNotFound(vid)
        return self.root / vid

    def archive(self):
        if self.s.nexar_mode == "off" or (self.s.nexar_mode == "auto" and not (self.data / "nexar").exists()):
            return {}
        try:
            return nexar_index(self.data)
        except (OSError, UnicodeError, csv.Error) as exc:
            raise DatasetError("Unreadable Nexar index.") from exc

    def start_nexar(self, key: str, params: VideoParams) -> str:
        entry = self.archive().get(key)
        if not entry:
            raise VideoNotFound(key)
        vid = uuid.uuid4().hex
        self.start(vid, f"Nexar {key}.mp4", params, entry)
        return vid

    def _source(self, vid, dataset):
        if dataset:
            key = dataset["clip_id"]
            ref = self.archive().get(key)
            if not ref or any(dataset[k] != v for k, v in ref.items()):
                raise RunConflict("Nexar selection or annotations changed.")
            return self.data / "nexar" / ref["file"]
        files = [p for p in self._folder(vid).glob("video.*") if p.is_file()
                 and p.suffix in ALLOWED and not p.is_symlink()]
        if len(files) != 1:
            raise VideoNotFound(vid)
        return files[0]

    def video_path(self, vid: str) -> Path:
        self._folder(vid)
        result = self.history.read_video(vid)
        path = self._source(vid, result.dataset if result else None)
        if result and result.video_sha256 and video_digest(path) != result.video_sha256:
            raise RunConflict("Video no longer matches saved evidence.")
        return path

    def processed_path(self, vid: str) -> Path:
        result = self.get(vid)
        output = result.processing.get("output")
        if result.status != "done" or not output:
            raise VideoNotFound(vid)
        path = self._folder(vid) / "processed.mp4"
        if not path.is_file() or path.is_symlink():
            raise VideoNotFound(vid)
        if video_digest(path) != output["sha256"]:
            raise RunConflict("Processed video no longer matches saved evidence.")
        return path

    @admitted
    def start(self, vid: str, filename: str, params: VideoParams, dataset=None):
        context = revision_context(self.history, params, dataset)
        name = resolve(params.detector, params.quality)
        info = {"name": name, "confidence": params.confidence or self.s.vision_conf}
        job = VideoResult(id=vid, status="queued", created_at=time.time(), filename=filename, params=params,
                          dataset=dataset, schema_version="road-video/v1", revision_ref=context, model_info=info,
                          processing={"max_seconds": self.s.video_max_seconds})
        if not self._slots.acquire(blocking=False):
            raise RunConflict("Both video workers are busy. Retry when a job finishes.")
        try:
            self.history.queue_video(job)
            event("video.queued", video_id=vid)
            try:
                spawn(self._run, job)
            except RuntimeError:
                job.status, job.finished_at = "failed", time.time()
                job.error = "Video worker could not start."
                event("video.failed", logging.ERROR, video_id=vid, phase="startup")
                self.history.publish_video(job)
                raise
        except Exception:
            self._slots.release()
            raise

    def interrupt(self, vid):
        job = self.get(vid)
        if job.status not in ("queued", "running"):
            raise RunConflict("Only active analyses can be interrupted.")
        job.status, job.finished_at, job.error = "interrupted", time.time(), "Analysis stopped by user."
        if not self.history.publish_video(job):
            raise RunConflict("Analysis already finished.")
        event("video.interrupted", video_id=vid)

    def _run(self, job):
        last_write = 0.0
        folder = self._folder(job.id)
        partial, output = folder / "rendering.mp4", folder / "processed.mp4"
        rendering = published = renamed = False

        def progress(value):
            nonlocal last_write
            job.processing["phase"] = phase
            job.progress = value
            if time.monotonic() - last_write >= 0.75:
                if not self.history.publish_video(job):
                    raise InterruptedError()
                last_write = time.monotonic()

        phase = "video"
        try:
            job.status, job.started_at = "running", time.time()
            progress(0.0)
            event("video.started", video_id=job.id)
            path = self._source(job.id, job.dataset)
            job.video_sha256 = video_digest(path)
            if job.dataset:
                if job.dataset.get("sha256", job.video_sha256) != job.video_sha256:
                    raise RunConflict("Nexar video differs from the selected revision.")
                job.dataset["sha256"] = job.video_sha256
            phase = "model"
            det = self.detector(job.model_info["name"], job.params.confidence)
            job.model_info = getattr(det, "info", job.model_info)
            phase = "analysis"
            result = analyze_video(path, det, job.params, self.s.video_max_seconds, lambda v: progress(.75 * v), job.id,
                                   job.filename, dataset=job.dataset, digest=job.video_sha256)
            phase = "render"
            event("video.rendering", video_id=job.id, frames=len(result.frames))
            last_write = 0
            progress(.75)
            folder.mkdir(parents=True, exist_ok=True)
            if output.exists() or partial.exists():
                raise RunConflict("Output already exists.")
            rendering = True
            rendered = render(path, partial, result, lambda v: progress(.75 + .24 * v))
            if video_digest(path) != job.video_sha256:
                raise ValueError("Video changed during processing")
            if job.dataset and job.dataset["event_s"] is not None and not result.processing["truncated"]:
                if job.dataset["event_s"] > result.duration_s + 1 / result.fps:
                    raise DatasetError("Event outside footage.")
            attach_revision(result, job.revision_ref)
            result.created_at, result.started_at, result.finished_at = job.created_at, job.started_at, time.time()
            rendered["sha256"] = video_digest(partial)
            result.processing["output"] = rendered
            partial.rename(output)
            renamed = True
            published = self.history.publish_video(result)
            event("video.published" if published else "video.superseded", video_id=job.id,
                  frames=len(result.frames))
        except InterruptedError:
            event("video.superseded", video_id=job.id, phase=phase)
            return
        except Exception as exc:
            job.status, job.finished_at = "failed", time.time()
            job.error = {"video": "Source missing or dataset changed.",
                         "model": "Cannot load detector. Check local ONNX weights.",
                         "analysis": "Check video decoding, timestamps and detection output.",
                         "render": "Could not encode or verify the processed MP4. Check storage and PyAV H.264 support."}[phase]
            if phase in ("analysis", "render") and type(exc) is ValueError:
                job.error = f"{phase.capitalize()} failed. {exc}"
            job.processing["failure"] = {"phase": phase, "type": type(exc).__name__}
            event("video.failed", logging.ERROR, video_id=job.id, phase=phase, category=type(exc).__name__,
                  sqlite_code=getattr(exc, "sqlite_errorcode", None))
            try:
                self.history.publish_video(job)
            except sqlite3.Error as error:
                # A lost heartbeat will expose the interruption when the store recovers.
                event("storage.error", logging.ERROR, video_id=job.id, phase="publication",
                      sqlite_code=getattr(error, "sqlite_errorcode", None))
        finally:
            self._slots.release()
            if rendering and not published:
                (output if renamed else partial).unlink(missing_ok=True)

    def get(self, vid: str) -> VideoResult:
        folder = self._folder(vid)
        if job := self.history.read_video(vid):
            return job
        f = folder / "result.json"
        if f.exists():
            return VideoResult.model_validate_json(f.read_bytes())
        raise VideoNotFound(vid)
