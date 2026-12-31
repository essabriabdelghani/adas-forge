"""Jobs for the optional "AEB applied" video. Results live beside the analysis, which stays frozen."""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path

from app.datasets import DatasetError
from app.engineering import RunConflict
from app.observability import event
from app.vision.analyzer import video_digest
from app.vision.counterfactual import SCHEMA, Plan, impact_candidates, jolts, render
from app.vision.schemas import VideoNotFound, VideoResult
from app.workers import admitted, spawn


class AebVideos:
    """Active jobs are kept in memory. Only a finished and hashed video is recorded on disk."""

    def __init__(self, videos):
        self.videos, self.workers = videos, videos.workers
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}

    def _saved(self, vid: str) -> dict | None:
        try:
            with self._lock:  # Windows cannot replace a file while it is open
                saved = json.loads((self.videos._folder(vid) / "aeb.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except ValueError:
            raise RunConflict("The saved AEB video record is unreadable. Build it again.") from None
        if saved.get("schema") != SCHEMA:
            raise RunConflict("The saved AEB video uses an unsupported format. Build it again.")
        return saved

    def get(self, vid: str) -> dict:
        self.videos.get(vid)
        with self._lock:
            job = dict(self._jobs.get(vid, {}))
        try:
            saved = self._saved(vid)
        except RunConflict as exc:
            saved = None
            job = job or {"status": "failed", "error": str(exc)}
        return {"status": job.get("status", "done" if saved else "none"), "progress": job.get("progress", 0.0),
                "error": job.get("error"), "candidates": job.get("candidates", []), "result": saved}

    def path(self, vid: str) -> Path:
        self.videos.get(vid)
        saved = self._saved(vid)
        if not saved:
            raise VideoNotFound(vid)
        path = self.videos._folder(vid) / saved["output"]["file"]
        if path.parent != self.videos._folder(vid) or path.is_symlink() or not path.is_file():
            raise VideoNotFound(vid)
        if video_digest(path) != saved["output"]["sha256"]:
            raise RunConflict("The AEB video no longer matches its record. Build it again.")
        return path

    @admitted
    def start(self, vid: str, contact_s: float | None = None):
        result = self.videos.get(vid)
        if result.status != "done":
            raise RunConflict("Finish the video analysis first.")
        source = "reviewer"
        if contact_s is None and result.dataset and result.dataset.get("event_s") is not None:
            contact_s, source = float(result.dataset["event_s"]), "dataset"
        if contact_s is not None:
            Plan(result, contact_s, source)  # reject an impossible time before accepting a job
        with self._lock:
            if self._jobs.get(vid, {}).get("status") == "running":
                raise RunConflict("The AEB video is already being built.")
            if not self.videos._slots.acquire(blocking=False):
                raise RunConflict("Both video workers are busy. Retry when a job finishes.")
            previous = self._jobs.get(vid)
            self._jobs[vid] = {"status": "running", "progress": 0.0}
        try:
            spawn(self._run, result, contact_s, source)
        except BaseException:
            with self._lock:
                self._jobs.pop(vid) if previous is None else self._jobs.update({vid: previous})
            self.videos._slots.release()
            raise

    def _update(self, vid: str, **values):
        if self.workers.stopping:
            raise InterruptedError("Service is shutting down.")
        with self._lock:
            self._jobs[vid].update(values)

    def _run(self, result: VideoResult, contact_s: float | None, source: str):
        vid, folder = result.id, self.videos._folder(result.id)
        name = f"aeb-{uuid.uuid4().hex}.mp4"
        partial, record = folder / f"{name}.part", folder / f"{name}.json"
        seconds = result.processing.get("max_seconds") or self.videos.s.video_max_seconds
        done: dict = {}
        published = False
        try:
            path = self.videos.video_path(vid)
            digest = result.video_sha256 or video_digest(path)
            offset = 0.0
            if contact_s is None:
                offset = 0.4
                span = max(result.duration_s, 1e-6)
                found, clear = impact_candidates(*jolts(
                    path, seconds, lambda t: self._update(vid, progress=offset * min(1, t / span))))
                if not clear:
                    done = {"candidates": found}
                    raise ValueError("No single impact stands out in this video. Set the impact time yourself.")
                contact_s, source = found[0], "camera_jolt"
            plan = Plan(result, contact_s, source)
            folder.mkdir(parents=True, exist_ok=True)  # indexed clips have no upload folder of their own
            output = render(path, partial, result.fps, seconds, plan,
                            lambda v: self._update(vid, progress=offset + (0.98 - offset) * v))
            if video_digest(path) != digest:
                raise ValueError("The source video changed during processing.")
            saved = {**plan.summary(result), "created_at": time.time(), "video_id": vid, "source_sha256": digest,
                     "output": {**output, "file": name, "sha256": video_digest(partial)}}
            record.write_text(json.dumps(saved), encoding="utf-8")
            partial.rename(folder / name)
            with self._lock:
                os.replace(record, folder / "aeb.json")  # the record switches to the new file in one step
            published = True
            event("aeb_video.published", video_id=vid, frames=output["frames"])
        except Exception as exc:
            message = str(exc) if type(exc) is ValueError or isinstance(exc, (RunConflict, DatasetError, InterruptedError)) \
                else "Could not build the AEB video. Check storage and PyAV H.264 support."
            done = {"status": "failed", "error": message, **done}
            event("aeb_video.failed", logging.ERROR, video_id=vid, category=type(exc).__name__)
        finally:
            self._clean(folder, name, published)
            with self._lock:
                if published:
                    self._jobs.pop(vid)  # the record on disk is now the only source
                else:
                    self._jobs[vid] = done
            self.videos._slots.release()

    @staticmethod
    def _clean(folder: Path, name: str, published: bool):
        """Drop this attempt after a failure, or the older attempts after a success."""
        for file in folder.glob("aeb-*.mp4*"):
            if file.name != name if published else file.name.startswith(name):
                try:
                    file.unlink()
                except OSError:
                    pass  # Windows keeps a file that is still being played. The next build removes it.
