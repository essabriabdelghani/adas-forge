"""Atomic video evidence in the engineering store. Never mutate review or verification evidence."""
import json
import time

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


class VideoHistory:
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
