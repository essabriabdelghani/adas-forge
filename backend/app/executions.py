"""SQLite node journal. Evidence and the corresponding successful state delta commit together."""
from __future__ import annotations

import contextvars
import hashlib
import json
import threading
import time
import uuid
from contextlib import contextmanager

from app.domain.models import ReviewDecision
from app.reliability import Failure, guard

_worker = contextvars.ContextVar("execution_owner", default=None)

SCHEMA = """
CREATE TABLE IF NOT EXISTS workers(
    run_id TEXT PRIMARY KEY REFERENCES runs(id), owner TEXT NOT NULL,
    expires REAL NOT NULL, recoveries INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS executions(
    id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), step INTEGER NOT NULL,
    node TEXT NOT NULL, agent TEXT NOT NULL, attempt INTEGER NOT NULL, revision INTEGER NOT NULL,
    started_at REAL NOT NULL, finished_at REAL, duration_ms REAL, status TEXT NOT NULL,
    input_valid INTEGER, output_valid INTEGER, validation TEXT, next_node TEXT,
    input_key TEXT, data_refs TEXT, output TEXT, error TEXT);
CREATE INDEX IF NOT EXISTS executions_by_run ON executions(run_id,id);
CREATE UNIQUE INDEX IF NOT EXISTS executed_step ON executions(run_id,step) WHERE status='succeeded';
CREATE VIEW IF NOT EXISTS run_status AS
    SELECT r.id,r.title,r.created_at,r.revision,
        CASE WHEN r.status='running' AND w.expires <= CAST(strftime('%s','now') AS INTEGER)
             THEN 'interrupted' ELSE r.status END AS status,
        COALESCE(w.recoveries,0) AS recoveries
    FROM runs r LEFT JOIN workers w ON w.run_id=r.id;
"""


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def state_key(state):
    return hashlib.sha256(encode(state).encode()).hexdigest()


class ExecutionLog:
    """Mixed into EngineeringStore so every operation uses the same database and connection policy."""

    def init_log(self, db):
        self._local = threading.local()
        db.executescript(SCHEMA)

    def acquire(self, db, rid, owner=None):
        owner = owner or uuid.uuid4().hex
        db.execute("""INSERT INTO workers(run_id,owner,expires) VALUES(?,?,?)
                      ON CONFLICT(run_id) DO UPDATE SET owner=excluded.owner,expires=excluded.expires""",
                   (rid, owner, time.time() + 60))
        return owner

    def bind(self, owner, ttl):
        _worker.set((owner, ttl))

    def renew(self, db, rid):
        lease = _worker.get()
        if lease is None:
            return
        owner, ttl = lease
        updated = db.execute("UPDATE workers SET expires=? WHERE run_id=? AND owner=?",
                             (time.time() + ttl, rid, owner))
        if not updated.rowcount:
            raise Failure("checkpoint")

    def reclaim(self, rid, limit):
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM run_status WHERE id=?", (rid,)).fetchone()
            if not row or row["status"] != "interrupted" or row["recoveries"] >= limit:
                return None
            owner = self.acquire(db, rid)
            db.execute("UPDATE workers SET recoveries=recoveries+1 WHERE run_id=?", (rid,))
            db.execute("UPDATE runs SET status='running' WHERE id=?", (rid,))
            db.execute("""UPDATE executions SET status='interrupted',finished_at=?,
                          duration_ms=MAX(0,(? - started_at)*1000) WHERE run_id=? AND status='running'""",
                       (time.time(), time.time(), rid))
            self.lifecycle(db, rid, "recovering")
            reviews = db.execute("SELECT * FROM reviews WHERE run_id=? AND outcome='pending'", (rid,)).fetchall()
            if not reviews:
                return owner, (None, None)
            if len(reviews) != 1:
                raise Failure("checkpoint")
            review = reviews[0]
            # Validate before committing the lease or spending a recovery attempt.
            try:
                decision = ReviewDecision.model_validate_json(review["request"])
                guard(decision.model_dump(mode="json"))
                gate = json.loads(review["reviewed_evidence"])["gate"]
            except (ValueError, TypeError, KeyError):
                raise Failure("checkpoint") from None
            if (decision.gate_id != gate or decision.revision != review["revision"]
                    or decision.reviewer != review["reviewer"] or decision.decision != review["decision"]):
                raise Failure("checkpoint")
            return owner, (review["id"], decision)

    def pending_decision(self, rid, key):
        with self._connection() as db:
            row = db.execute("SELECT request FROM reviews WHERE id=? AND run_id=? AND outcome='pending'",
                             (key, rid)).fetchone()
            if row is None:
                raise Failure("state")
            return json.loads(row[0])

    def suspend(self, rid, error):
        with self._connection() as db:
            self.renew(db, rid)
            changed = db.execute("UPDATE runs SET status='interrupted' WHERE id=? AND status='running'", (rid,))
            if not changed.rowcount:
                raise Failure("checkpoint")
            self.lifecycle(db, rid, "interrupted", error)

    def start_step(self, rid, step, node, agent, attempt, revision):
        with self._connection() as db:
            self.renew(db, rid)
            return db.execute("""INSERT INTO executions(run_id,step,node,agent,attempt,revision,started_at,status)
                                 VALUES(?,?,?,?,?,?,?,'running')""",
                              (rid, step, node, agent, attempt, revision, time.time())).lastrowid

    @contextmanager
    def node_transaction(self):
        with self._connection() as db:
            self._local.node_db = db
            try:
                yield
            finally:
                self._local.node_db = None

    @contextmanager
    def evidence_connection(self):
        db = getattr(self._local, "node_db", None)
        if db is not None:
            yield db
        else:
            with self._connection() as separate:
                yield separate

    def end_step(self, rid, key, status, *, valid=None, checked=None, validation=None,
                 next_node=None, input_key=None, refs=None, output=None, error=None, revision=None):
        with self.evidence_connection() as db:
            self.renew(db, rid)
            now = time.time()
            updated = db.execute("""UPDATE executions SET finished_at=?, duration_ms=MAX(0,(?-started_at)*1000),
                status=?,input_valid=?,output_valid=?,validation=?,next_node=?,input_key=?,data_refs=?,output=?,
                error=?,revision=COALESCE(?,revision) WHERE id=? AND run_id=? AND status='running'""",
                (now, now, status, valid, checked, validation, next_node, input_key, encode(refs or {}),
                 encode(output) if output is not None else None, encode(error) if error else None,
                 revision, key, rid))
            if not updated.rowcount:
                raise Failure("checkpoint")

    def model_attempt(self, rid, step, node, limit):
        """An interrupted provider call consumes its slot, even after a process restart."""
        with self._connection() as db:
            row = db.execute("""SELECT attempt,status,error FROM executions
                                WHERE run_id=? AND step=? AND node=? AND status <> 'reused'
                                ORDER BY (status='succeeded') DESC,id DESC LIMIT 1""",
                             (rid, step, node)).fetchone()
        if row is None:
            return 1
        if row["status"] == "succeeded":
            return row["attempt"]  # reuse only, never invoke the model again
        if row["status"] == "failed":
            raise Failure("checkpoint", detail="The recorded provider attempt already failed permanently.")
        if row["attempt"] >= limit:
            raise Failure("limit", detail="The model call attempt limit was reached before recovery.")
        return row["attempt"] + 1

    def verify_checkpoint(self, rid, state):
        """Compare the checkpoint to the independently committed node record."""
        with self._connection() as db:
            row = db.execute("""SELECT r.source,r.title,e.data_refs,e.next_node
                                FROM runs r LEFT JOIN executions e ON r.id=e.run_id
                                AND e.step=? AND e.status='succeeded' WHERE r.id=?""",
                             (state["step"], rid)).fetchone()
        if row is None or row["source"] != state["source"] or row["title"] != state["title"]:
            raise Failure("checkpoint")
        if state["step"]:
            if row["next_node"] != state["next_node"]:
                raise Failure("checkpoint")
            # Older execution journals predate the post-step digest.
            saved = json.loads(row["data_refs"]).get("state_sha256")
            if (saved or "model_attempts_limit" in state) and saved != state_key(state):
                raise Failure("checkpoint")

    def cached_step(self, rid, step, node, state):
        with self._connection() as db:
            row = db.execute("""SELECT node,input_key,output,data_refs FROM executions
                                WHERE run_id=? AND step=? AND status='succeeded'""", (rid, step)).fetchone()
        if row is None:
            return None
        if row["node"] != node or row["input_key"] != state_key(state):
            raise Failure("checkpoint")
        output = json.loads(row["output"])
        saved = json.loads(row["data_refs"]).get("state_sha256")
        if (saved or "model_attempts_limit" in state) and saved != state_key({**state, **output}):
            raise Failure("checkpoint")
        return output

    def lifecycle(self, db, rid, status, error=None):
        """Publish lifecycle events in the same transaction as the run status."""
        now = time.time()
        db.execute("""INSERT INTO executions(run_id,step,node,agent,attempt,revision,started_at,
                      finished_at,duration_ms,status,error)
                      SELECT id,0,'workflow','system',1,revision,?,?,0,?,? FROM runs WHERE id=?""",
                   (now, now, status, encode(error) if error else None, rid))

    def executions(self, rid, db=None, *, outputs=True):
        if db is None:
            with self._connection() as conn:
                return self.executions(rid, conn, outputs=outputs)
        columns = """id,run_id,step,node,agent,attempt,revision,started_at,finished_at,duration_ms,status,
                     input_valid,output_valid,validation,next_node,data_refs,error"""
        if outputs:
            columns += ",output"
        rows = db.execute(f"SELECT {columns} FROM executions WHERE run_id=? ORDER BY id", (rid,))
        items = []
        for row in rows:
            item = dict(row)
            for field in ("data_refs", "output", "error"):
                if item.get(field):
                    item[field] = json.loads(item[field])
            for field in ("input_valid", "output_valid"):
                if item[field] is not None:
                    item[field] = bool(item[field])
            items.append(item)
        return items
