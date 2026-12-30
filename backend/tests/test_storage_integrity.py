"""Regression checks against SQLite files in temporary directories only."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from app.engineering import EngineeringStore, RunConflict
from app.memory.embeddings import HashEmbedder
from app.memory.long_term import MemoryStore


def test_incompatible_schema_rejects_and_rolls_back_bootstrap(tmp_path):
    path = tmp_path / "engineering.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE runs(id TEXT PRIMARY KEY, legacy TEXT)")
        db.execute("INSERT INTO runs VALUES('existing', 'preserve')")
    with pytest.raises(sqlite3.OperationalError):
        EngineeringStore(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT * FROM runs").fetchall() == [("existing", "preserve")]
        assert db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == [("runs",)]


def test_additive_columns_and_pending_review_survive_restart(tmp_path):
    path = tmp_path / "engineering.db"
    store = EngineeringStore(path)
    with store._connection() as db:
        db.execute("ALTER TABLE revisions ADD COLUMN extension TEXT DEFAULT 'legacy'")
    store = EngineeringStore(path)
    store.start("run", "t", "flowchart LR", {"created_at": 1})
    store.revision("run", 1, "generated", {}, [])
    gate = store.record("run", 1, "gate", {"blockers": []})
    store.finish("run", {"status": "waiting_review", "revision": 1, "evidence_ids": {"gate": gate}}, None)
    request = {"reviewer": "fixture", "decision": "reject", "revision": 1, "gate_id": gate}

    def claim(_):
        try:
            return store.claim("run", request)
        except RunConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(key is not None for key in pool.map(claim, [1, 2])) == 1
    with store._connection() as db:
        assert db.execute("SELECT extension FROM revisions").fetchone()[0] == "legacy"
        # A stale published state must not allow a second claim over a pending one.
        db.execute("UPDATE runs SET status='waiting_review'")
    with pytest.raises(RunConflict):
        EngineeringStore(path).claim("run", request)
    with store._connection() as db:
        assert db.execute("SELECT count(*) FROM reviews").fetchone()[0] == 1
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_failed_seed_rolls_back_whole_batch_and_can_retry(tmp_path):
    path = tmp_path / "memory.db"
    first = "A complete first knowledge paragraph for this seed."
    second = "Another knowledge paragraph for the same test file."
    (tmp_path / "seed.md").write_text("\n\n".join([first, first, second]), encoding="utf8")
    with closing(MemoryStore(path, HashEmbedder())) as store:
        store._db.executescript("""
            CREATE TRIGGER simulate_failure AFTER INSERT ON memories
            WHEN NEW.text LIKE 'Another%' BEGIN SELECT RAISE(FAIL, 'failed write'); END;
        """)
        with pytest.raises(sqlite3.IntegrityError, match="failed write"):
            store.seed_semantic(tmp_path)
        assert not store._db.in_transaction
        assert store.list() == []
        store._db.execute("DROP TRIGGER simulate_failure")
        assert store.seed_semantic(tmp_path) == 2
    with closing(MemoryStore(path, HashEmbedder())) as reopened:
        assert reopened.seed_semantic(tmp_path) == 0
        assert sorted(m.text for m in reopened.list()) == [first, second]


def test_memory_write_failure_cannot_leak_into_next_commit(tmp_path):
    path = tmp_path / "memory.db"
    with closing(MemoryStore(path, HashEmbedder())) as store:
        store._db.executescript("""
            CREATE TRIGGER simulate_failure AFTER INSERT ON memories
            WHEN NEW.text='invalid' BEGIN SELECT RAISE(FAIL, 'storage failure'); END;
        """)
        with pytest.raises(sqlite3.IntegrityError):
            store.add("procedural", "invalid")
        assert not store._db.in_transaction
        saved = store.add("episodic", "saved")
    with closing(MemoryStore(path, HashEmbedder())) as reopened:
        assert reopened.list() == [saved]
