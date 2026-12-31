"""Durable engineering history, independent of the LangGraph execution checkpoint."""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from pathlib import Path

from app.executions import ExecutionLog, SCHEMA as EXECUTION_SCHEMA
from app.vision.history import VideoHistory, check_citations, SCHEMA as VIDEO_SCHEMA
from app.domain.revisions import changes
from app.domain.simulation import SimResult
from app.observability import event


class RunNotFound(KeyError):
    pass


class RunConflict(RuntimeError):
    pass


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


class EngineeringStore(ExecutionLog, VideoHistory):
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            # executescript commits an existing transaction. Begin inside the single
            # script and let _connection commit only after compatibility checks.
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS runs(
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL, created_at REAL NOT NULL,
                    status TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0, snapshot TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS revisions(
                    run_id TEXT REFERENCES runs(id), revision INTEGER NOT NULL, created_at REAL NOT NULL,
                    origin TEXT NOT NULL, provenance TEXT NOT NULL, requirements TEXT NOT NULL,
                    PRIMARY KEY(run_id, revision));
                CREATE TABLE IF NOT EXISTS evidence(
                    id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    created_at REAL NOT NULL, stage TEXT NOT NULL, payload TEXT NOT NULL,
                    FOREIGN KEY(run_id, revision) REFERENCES revisions(run_id, revision));
                CREATE INDEX IF NOT EXISTS evidence_by_revision ON evidence(run_id,revision);
                CREATE TABLE IF NOT EXISTS reviews(
                    id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    created_at REAL NOT NULL, reviewer TEXT NOT NULL, decision TEXT NOT NULL,
                    request TEXT NOT NULL, outcome TEXT NOT NULL DEFAULT 'pending', resulting_revision INTEGER,
                    finished_at REAL, reviewed_evidence TEXT NOT NULL, final_evidence TEXT,
                    FOREIGN KEY(run_id, revision) REFERENCES revisions(run_id, revision));
                CREATE INDEX IF NOT EXISTS reviews_by_revision ON reviews(run_id,revision);
                CREATE TABLE IF NOT EXISTS simulations(
                    id TEXT PRIMARY KEY, executed_at REAL NOT NULL, scenario_id TEXT NOT NULL,
                    simulator TEXT NOT NULL, outcome TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS simulations_by_time ON simulations(executed_at DESC);
            """ + EXECUTION_SCHEMA + VIDEO_SCHEMA)
            self.init_log()
            self.check_schema(db)

    @staticmethod
    def check_schema(db):
        """Also check existing tables, which CREATE IF NOT EXISTS leaves alone."""
        required = {
            "runs": "id title source created_at status revision snapshot",
            "revisions": "run_id revision created_at origin provenance requirements",
            "evidence": "id run_id revision created_at stage payload",
            "reviews": "id run_id revision created_at reviewer decision request outcome resulting_revision "
                       "finished_at reviewed_evidence final_evidence",
            "simulations": "id executed_at scenario_id simulator outcome payload",
            "workers": "run_id owner expires recoveries",
            "executions": "id run_id step node agent attempt revision started_at finished_at duration_ms status "
                          "input_valid output_valid validation next_node input_key data_refs output error",
            "video_executions": "id run_id revision filename created_at updated_at status payload",
            "run_status": "id title created_at revision status recoveries",
        }
        for table, columns in required.items():
            db.execute(f"SELECT {','.join(columns.split())} FROM {table} LIMIT 0")

    def save_simulations(self, results: list[SimResult]) -> list[dict]:
        """Keep execution metadata out of deterministic solver and approval comparisons."""
        saved = []
        with self._connection() as db:
            for result in results:
                sid, timestamp = uuid.uuid4().hex, time.time()
                payload = result.model_dump(mode="json")
                db.execute("INSERT INTO simulations(id,executed_at,scenario_id,simulator,outcome,payload) VALUES(?,?,?,?,?,?)",
                           (sid, timestamp, result.scenario.id, result.simulator, result.outcome, _json(payload)))
                saved.append({**payload, "simulation_id": sid, "executed_at": timestamp})
        return saved

    def recent_simulations(self) -> list[dict]:
        with self._connection() as db:
            return [dict(row) for row in db.execute(
                "SELECT id AS simulation_id,executed_at,scenario_id,simulator,outcome FROM simulations "
                "ORDER BY executed_at DESC, rowid DESC LIMIT 50")]

    def simulation(self, sid: str) -> dict:
        with self._connection() as db:
            row = db.execute("SELECT executed_at,payload FROM simulations WHERE id=?", (sid,)).fetchone()
        if row is None:
            raise RunNotFound(sid)
        return {**json.loads(row["payload"]), "simulation_id": sid, "executed_at": row["executed_at"]}

    @contextmanager
    def _connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def start(self, rid: str, title: str, source: str, snapshot: dict):
        with self._connection() as db:
            db.execute("INSERT INTO runs(id,title,source,created_at,status,snapshot) VALUES(?,?,?,?,?,?)",
                       (rid, title, source, snapshot["created_at"], "running", _json(snapshot)))
            return self.acquire(db, rid)

    def snapshot(self, rid: str, *, include_executions: bool = False) -> dict:
        with self._connection() as db:
            db.execute("BEGIN")
            row = db.execute("""SELECT s.status,r.snapshot,s.recoveries FROM runs r
                                JOIN run_status s ON r.id=s.id WHERE r.id=?""", (rid,)).fetchone()
            if not row:
                raise RunNotFound(rid)
            snap = json.loads(row["snapshot"])
            snap["status"] = row["status"]
            snap["recoveries"] = row["recoveries"]
            if row["status"] != "waiting_review":
                snap["pending_review"] = None
            if include_executions:
                snap["executions"] = self.executions(rid, db, outputs=False)
            return snap

    def list_runs(self) -> list[dict]:
        with self._connection() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM run_status ORDER BY created_at DESC LIMIT 100")]

    def revision(self, rid: str, revision: int, origin: str, provenance: dict, requirements: list[dict]):
        with self.evidence_connection() as db:
            db.execute("INSERT INTO revisions(run_id,revision,created_at,origin,provenance,requirements) VALUES(?,?,?,?,?,?)",
                       (rid, revision, time.time(), origin, _json(provenance), _json(requirements)))

    def record(self, rid: str, revision: int, stage: str, payload: dict):
        with self.evidence_connection() as db:
            row = db.execute("INSERT INTO evidence(run_id,revision,created_at,stage,payload) VALUES(?,?,?,?,?)",
                             (rid, revision, time.time(), stage, _json(payload)))
            return row.lastrowid

    def claim(self, rid: str, decision: dict, *, owner: str | None = None) -> int:
        """Exactly one reviewer can resume a given pending revision, even across workers."""
        with self._connection() as db:
            changed = db.execute("""UPDATE runs SET status='running'
                                    WHERE id=? AND status='waiting_review' AND revision=?
                                    AND NOT EXISTS (SELECT 1 FROM reviews
                                                    WHERE run_id=runs.id AND outcome='pending')""",
                                 (rid, decision["revision"]))
            if changed.rowcount != 1:
                raise RunConflict("The review is no longer current. Reload the run.")
            current = db.execute("SELECT snapshot FROM runs WHERE id=?", (rid,)).fetchone()
            snapshot = json.loads(current["snapshot"])
            reviewed = snapshot.get("evidence_ids", {})
            check_citations(snapshot, decision)
            if reviewed.get("gate") != decision["gate_id"]:
                raise RunConflict("The reviewed evidence changed. Reload the run.")
            if selection := decision.get("video"):
                try:
                    reviewed["video"] = self.review_event(db, rid, snapshot, selection)
                except ValueError as exc:
                    raise RunConflict("Video, event or requirement does not match this review.") from exc
            row = db.execute("""INSERT INTO reviews(run_id,revision,created_at,reviewer,decision,request,reviewed_evidence)
                                VALUES(?,?,?,?,?,?,?)""",
                             (rid, decision["revision"], time.time(), decision["reviewer"],
                              decision["decision"], _json(decision), _json(reviewed)))
            self.acquire(db, rid, owner)
            return row.lastrowid

    def finish(self, rid: str, snapshot: dict, review_id: int | None, *, recovered: bool = False):
        """Publish a stable snapshot and its decision outcome in a single transaction."""
        status, revision = snapshot["status"], snapshot["revision"]
        with self._connection() as db:
            self.renew(db, rid)
            if status == "completed" and review_id is None:
                raise RunConflict("Missing human approval.")
            if review_id is not None:
                row = db.execute("SELECT * FROM reviews WHERE id=? AND run_id=? AND outcome='pending'",
                                 (review_id, rid)).fetchone()
                if row is None:
                    raise RunConflict("No pending decision.")
                if status == "completed":
                    if row["decision"] != "approve" or row["revision"] != revision or snapshot["blockers"]:
                        raise RunConflict("Approval does not match the checked revision.")
                    reviewed = json.loads(row["reviewed_evidence"])
                    final = snapshot.get("evidence_ids", {})
                    for stage in ("validation", "verification", "adversary", "gate"):
                        ids = (reviewed.get(stage), final.get(stage))
                        evidence = db.execute("""SELECT payload FROM evidence
                                                 WHERE run_id=? AND revision=? AND stage=? AND id IN (?,?)""",
                                              (rid, revision, stage, *ids)).fetchall()
                        if len(evidence) != 2:
                            raise RunConflict("Missing approval evidence.")
                        a, b = (json.loads(e[0]) for e in evidence)
                        if stage == "gate":
                            if a["blockers"] or b["blockers"]:
                                raise RunConflict("Unresolved approval blockers.")
                        elif a != b:
                            raise RunConflict("Missing or changed approval evidence.")
                    stored = db.execute("SELECT requirements FROM revisions WHERE run_id=? AND revision=?",
                                        (rid, revision)).fetchone()
                    expected = [{**q, "status": "approved"} for q in json.loads(stored[0])]
                    if not expected or expected != snapshot["requirements"]:
                        raise RunConflict("Approval content differs from the recorded revision.")
                    outcome = "approved"
                elif status == "failed":
                    outcome = "failed"
                else:
                    outcome = {"edit": "edited", "reject": "rejected", "approve": "blocked",
                               "request_changes": "changes_requested"}[row["decision"]]
                # On failure the service republishes the old snapshot. Its evidence was
                # reviewed earlier and cannot be attributed to this unsuccessful attempt.
                published = status != "failed"
                db.execute("UPDATE reviews SET outcome=?,resulting_revision=?,finished_at=?,final_evidence=? WHERE id=?",
                           (outcome, revision if published else None, time.time(),
                            _json(snapshot.get("evidence_ids", {})) if published else None, review_id))
            result = db.execute("UPDATE runs SET status=?,revision=?,snapshot=? WHERE id=? AND status='running'",
                                (status, revision, _json(snapshot), rid))
            if result.rowcount != 1:
                raise RunConflict("Run state has changed.")
            if status == "failed":
                self.lifecycle(db, rid, "failed", snapshot.get("error"))
            elif recovered:
                self.lifecycle(db, rid, "recovered")
        if review_id is not None:
            event("review.published", run_id=rid, review_id=review_id, revision=row["revision"], status=outcome)

    def history(self, rid: str) -> dict:
        with self._connection() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()
            if not row:
                raise RunNotFound(rid)
            data = dict(row)
            current = db.execute("SELECT status,recoveries FROM run_status WHERE id=?", (rid,)).fetchone()
            data.update(dict(current))
            data["executions"] = self.executions(rid, db)
            data["videos"] = self.revision_videos(db, rid)
            data["video_manifest"] = self.artifact_manifest(db, rid)
            data["snapshot"] = json.loads(data["snapshot"])
            data["snapshot"]["recoveries"] = data["recoveries"]
            data["snapshot"]["status"] = data["status"]
            if data["status"] != "waiting_review":
                data["snapshot"]["pending_review"] = None
            revisions = {}
            previous = []
            for row in db.execute("SELECT * FROM revisions WHERE run_id=? ORDER BY revision", (rid,)):
                current = json.loads(row["requirements"])
                revisions[row["revision"]] = {**dict(row), "provenance": json.loads(row["provenance"]),
                                               "requirements": current, "changes": changes(previous, current),
                                               "evidence": [], "reviews": []}
                previous = current
            for row in db.execute("SELECT * FROM evidence WHERE run_id=? ORDER BY id", (rid,)):
                revisions[row["revision"]]["evidence"].append({**dict(row), "payload": json.loads(row["payload"])})
            for row in db.execute("SELECT * FROM reviews WHERE run_id=? ORDER BY id", (rid,)):
                reviewed = json.loads(row["reviewed_evidence"])
                video = reviewed.pop("video", None)
                revisions[row["revision"]]["reviews"].append({
                    **dict(row), "request": json.loads(row["request"]),
                    "reviewed_evidence": reviewed, "video_evidence": video,
                    "final_evidence": json.loads(row["final_evidence"]) if row["final_evidence"] else None})
            data["revisions"] = list(revisions.values())
            return data
