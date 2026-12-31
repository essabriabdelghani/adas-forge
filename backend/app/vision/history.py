"""Atomic video evidence in the engineering store. Never mutate review or verification evidence."""
import hashlib
import json
import re
import time
from collections import Counter

from app.vision.schemas import VideoResult

LEASE = 180
SCHEMA = """
CREATE TABLE IF NOT EXISTS video_executions (
    id TEXT PRIMARY KEY, run_id TEXT, revision INTEGER, filename TEXT NOT NULL,
    created_at REAL NOT NULL, updated_at REAL NOT NULL, status TEXT NOT NULL,
    payload TEXT NOT NULL,
    FOREIGN KEY(run_id,revision) REFERENCES revisions(run_id,revision)
);
CREATE INDEX IF NOT EXISTS video_run ON video_executions(run_id,revision,created_at);
"""
INSERT_VIDEO = """INSERT INTO video_executions
    (id,run_id,revision,filename,created_at,updated_at,status,payload) VALUES (?,?,?,?,?,?,?,?)"""
SUMMARY = """SELECT id,run_id,revision,filename,created_at,updated_at,
    CASE WHEN status IN ('queued','running') AND updated_at < ? THEN 'interrupted'
    ELSE status END AS status FROM video_executions"""


def artifacts(data, payload):
    """Digest the exact downloadable SQLite JSON bytes, independent of API serialization."""
    output = data.get("processing", {}).get("output") or {}
    base = f"/api/video/{data['id']}"
    return {
        "source": {"name": data["filename"], "url": base + "/file", "sha256": data.get("video_sha256")},
        "analysis": {"name": f"analysis-{data['id']}.json", "url": base + "/evidence",
                     "sha256": hashlib.sha256(payload.encode()).hexdigest()},
        "processed": {"name": f"adas-replay-{data['id']}.mp4", "url": base + "/processed?download=true",
                      "sha256": output.get("sha256"), "bytes": output.get("bytes")} if output else None,
    }


_CITATION = re.compile(r"Review evidence ([a-f0-9]{32})/(E[0-9]{3,8})\b")


def check_citations(snapshot, decision):
    """Only newly introduced citations require evidence for this exact input revision."""
    if decision["decision"] != "edit":
        return
    selection = decision.get("video") or {}
    previous = {q["uid"]: q for q in snapshot["requirements"]}
    proposed = decision["requirements"]
    uid = selection.get("requirement_uid")
    if uid and not any(q.get("uid") == uid and q.get("version") == selection["requirement_version"]
                       for q in proposed):
        raise ValueError("Detach the selected evidence before deleting its requirement.")
    for q in proposed:
        before = previous.get(q.get("uid"), {}).get("rationale", "")
        after = q.get("rationale", "")
        # The generated prefix is reserved. Preserve inherited notes across later edits.
        if after == before:
            continue
        citations = Counter(_CITATION.findall(after))
        if after.count("Review evidence ") != sum(citations.values()):
            raise ValueError("Malformed video citation. Restore the original reference or remove the note.")
        for video, event in citations - Counter(_CITATION.findall(before)):
            if (not uid or q.get("uid") != uid or q.get("version") != selection["requirement_version"]
                    or (video, event) != (selection["video_id"], selection["event_id"])):
                raise ValueError("A new video citation must match the attached analysis, event and requirement.")


class VideoHistory:
    @staticmethod
    def review_event(db, rid, snapshot, selection):
        """Resolve a selection under the same write lock as the review claim."""
        revision = snapshot["revision"]
        row = db.execute("""SELECT payload FROM video_executions
                            WHERE id=? AND run_id=? AND revision=? AND status='done'""",
                         (selection["video_id"], rid, revision)).fetchone()
        if row is None:
            raise ValueError("Unknown completed analysis")
        video = VideoResult.model_validate_json(row["payload"])
        ref = video.revision_ref or {}
        if (video.id != selection["video_id"] or video.status != "done" or not video.video_sha256
                or video.params.run_id != rid or video.params.revision != revision
                or ref.get("run_id") != rid or ref.get("revision") != revision
                or video.processing.get("experimental_path_check")):
            raise ValueError("Mismatched analysis")
        event, = (e for e in video.events if e.id == selection["event_id"])
        link = None
        if event.requirements or selection.get("requirement_uid"):
            link, = (q for q in event.requirements if q.uid == selection.get("requirement_uid")
                     and q.version == selection.get("requirement_version"))
            if not any((q["uid"], q["version"], q["id"]) == (link.uid, link.version, link.req_id)
                       for q in snapshot["requirements"]):
                raise ValueError("Stale requirement")
        track, = (t for t in video.tracks if t.id == event.track_id)
        supporting = set(event.frames)
        observations = [f.model_dump(mode="json") for f in video.frames if f.frame in supporting]
        if (event.anchor_frame not in supporting or len(observations) != len(supporting)
                or not any(f["frame"] == event.anchor_frame and f["t"] == event.anchor_s for f in observations)
                or any(not any(d["track_id"] == event.track_id for d in f["detections"]) for f in observations)):
            raise ValueError("Incomplete event observations")
        return {
            "schema": "review-video/v1", "video_id": video.id, "run_id": rid, "revision": revision,
            "created_at": video.created_at, "finished_at": video.finished_at,
            "artifacts": artifacts({"id": video.id, "filename": video.filename,
                                    "video_sha256": video.video_sha256, "processing": video.processing}, row["payload"]),
            "model": video.model_info, "parameters": video.params.model_dump(mode="json"),
            "processing": video.processing, "dataset": video.dataset, "validation": video.validation,
            "event": event.model_dump(mode="json"), "track": track.model_dump(mode="json"),
            "observations": observations, "requirement": link.model_dump(mode="json") if link else None,
        }

    def evidence_json(self, key):
        with self._connection() as db:
            row = db.execute("SELECT payload FROM video_executions WHERE id=? AND status='done'", (key,)).fetchone()
        return row[0] if row else None

    @staticmethod
    def artifact_manifest(db, rid):
        entries = []
        for row in db.execute("""SELECT id, revision, payload FROM video_executions
                                 WHERE run_id=? AND status='done' ORDER BY created_at, id""", (rid,)):
            data = json.loads(row["payload"])
            entries.append({"video_id": row["id"], "revision": row["revision"],
                            "model": data.get("model_info"), "parameters": data.get("params"),
                            "event_ids": [e["id"] for e in data.get("events", [])],
                            "artifacts": artifacts(data, row["payload"])})
        return {"schema": "video-artifacts/v1", "run_id": rid, "algorithm": "SHA-256", "entries": entries}

    def store_evaluation(self, results: list[VideoResult]):
        """Import finished evidence atomically into an isolated evaluation store."""
        if any(r.status != "done" for r in results):
            raise ValueError("Only completed analyses can be imported.")
        with self._connection() as db:
            db.executemany(INSERT_VIDEO,
                           [(r.id, r.params.run_id, r.params.revision, r.filename, r.created_at,
                             time.time(), r.status, r.model_dump_json()) for r in results])

    def queue_video(self, job: VideoResult):
        with self._connection() as db:
            db.execute(INSERT_VIDEO,
                       (job.id, job.params.run_id, job.params.revision, job.filename, job.created_at,
                        time.time(), "queued", job.model_dump_json()))

    def publish_video(self, job: VideoResult) -> bool:
        now = time.time()
        with self._connection() as db:
            return db.execute("""UPDATE video_executions SET status=?, updated_at=?, payload=?
                                 WHERE id=? AND status IN ('queued','running') AND updated_at>=?""",
                              (job.status, now, job.model_dump_json(), job.id, now - LEASE)).rowcount == 1

    def read_video(self, key: str):
        with self._connection() as db:
            row = db.execute("SELECT payload, updated_at FROM video_executions WHERE id=?", (key,)).fetchone()
        if not row:
            return None
        result = VideoResult.model_validate(json.loads(row["payload"]))
        if result.status in ("queued", "running") and row["updated_at"] < time.time() - LEASE:
            result.status = "interrupted"
            result.error = "Worker heartbeat expired. Start a new analysis to retry."
        return result

    def recent_videos(self):
        with self._connection() as db:
            return [dict(r) for r in db.execute(SUMMARY + " ORDER BY created_at DESC LIMIT 50", (time.time() - LEASE,))]

    @staticmethod
    def revision_videos(db, rid):
        return [dict(r) for r in db.execute(SUMMARY + " WHERE run_id=? ORDER BY created_at DESC",
                                             (time.time() - LEASE, rid))]
