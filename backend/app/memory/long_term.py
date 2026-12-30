"""Mémoire long terme (SQLite + vecteurs). Trois types :
- semantic   : connaissances (normes, bonnes pratiques) — pré-chargées depuis knowledge/*.md
- episodic   : décisions passées de l'humain (approbations, éditions, rejets + contexte)
- procedural : règles distillées que l'humain a choisi de mémoriser ("toujours faire X")
Interface volontairement simple : remplaçable par pgvector / Qdrant sans toucher aux agents.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from pydantic import BaseModel

from app.domain.models import MemoryKind
from app.memory.embeddings import Embedder

KINDS: tuple[str, ...] = ("semantic", "episodic", "procedural")


class MemoryItem(BaseModel):
    id: str
    kind: MemoryKind
    text: str
    meta: dict = {}
    created_at: float


class MemoryHit(MemoryItem):
    score: float


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) if len(a) == len(b) else 0.0


class MemoryStore:
    def __init__(self, db_path: str | Path, embedder: Embedder):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.embedder, self._lock = embedder, threading.Lock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        try:
            self._db.execute("""CREATE TABLE IF NOT EXISTS memories(
                id TEXT PRIMARY KEY, kind TEXT, text TEXT, meta TEXT, embedder TEXT, embedding TEXT, created_at REAL)""")
            self._db.execute("SELECT id,kind,text,meta,embedder,embedding,created_at FROM memories LIMIT 0")
            self._db.commit()
        except sqlite3.Error:
            self._db.close()
            raise

    def close(self):
        with self._lock:
            self._db.close()

    def add(self, kind: str, text: str, meta: dict | None = None) -> MemoryItem:
        assert kind in KINDS, f"unknown memory kind {kind}"
        item_id, now = uuid.uuid4().hex[:10], time.time()
        vec = self.embedder.embed([text])[0]
        with self._lock, self._db:
            self._insert(item_id, kind, text, meta or {}, vec, now)
        return MemoryItem(id=item_id, kind=kind, text=text, meta=meta or {}, created_at=now)

    def _insert(self, item_id, kind, text, meta, vec, now):
        self._db.execute("""INSERT INTO memories(id,kind,text,meta,embedder,embedding,created_at)
                            VALUES (?,?,?,?,?,?,?)""",
                         (item_id, kind, text, json.dumps(meta, allow_nan=False), self.embedder.name,
                          json.dumps(vec, allow_nan=False), now))

    def search(self, query: str, kinds: list[str] | None = None, k: int = 5, min_score: float = 0.08) -> list[MemoryHit]:
        qv = self.embedder.embed([query])[0]
        sql, args = "SELECT id,kind,text,meta,embedder,embedding,created_at FROM memories", []
        if kinds:
            sql += f" WHERE kind IN ({','.join('?' * len(kinds))})"
            args = list(kinds)
        with self._lock:
            rows = self._db.execute(sql, args).fetchall()
        hits = []
        for rid, kind, text, meta, emb_name, emb, created in rows:
            vec = json.loads(emb)
            if emb_name != self.embedder.name:  # changement de fournisseur d'embeddings → ré-indexation paresseuse
                vec = self.embedder.embed([text])[0]
                with self._lock, self._db:
                    self._db.execute("UPDATE memories SET embedder=?, embedding=? WHERE id=?",
                                     (self.embedder.name, json.dumps(vec, allow_nan=False), rid))
            score = _cos(qv, vec)
            if score >= min_score and kind == "procedural":
                score += 0.15  # les règles explicites de l'humain priment (seulement si pertinentes)
            if score >= min_score:
                hits.append(MemoryHit(id=rid, kind=kind, text=text, meta=json.loads(meta), created_at=created, score=round(score, 3)))
        return sorted(hits, key=lambda h: h.score, reverse=True)[:k]

    def list(self, kind: str | None = None, limit: int = 200) -> list[MemoryItem]:
        sql, args = "SELECT id,kind,text,meta,created_at FROM memories", []
        if kind:
            sql, args = sql + " WHERE kind=?", [kind]
        sql += " ORDER BY created_at DESC LIMIT ?"
        with self._lock:
            rows = self._db.execute(sql, [*args, limit]).fetchall()
        return [MemoryItem(id=r[0], kind=r[1], text=r[2], meta=json.loads(r[3]), created_at=r[4]) for r in rows]

    def delete(self, item_id: str) -> bool:
        with self._lock, self._db:
            cur = self._db.execute("DELETE FROM memories WHERE id=?", (item_id,))
        return cur.rowcount > 0

    def seed_semantic(self, knowledge_dir: str | Path) -> int:
        """Charge les paragraphes de knowledge/*.md (idempotent grâce à un hash de contenu)."""
        def seed_hashes():
            rows = self._db.execute("SELECT meta FROM memories WHERE kind='semantic'")
            return {json.loads(meta).get("hash") for (meta,) in rows}

        with self._lock:
            known = seed_hashes()
        candidates = {}
        for path in sorted(Path(knowledge_dir).glob("*.md")):
            for para in [p.strip() for p in path.read_text(encoding="utf-8").split("\n\n")]:
                if len(para) < 40 or para.startswith("#"):
                    continue
                h = hashlib.sha1(para.encode()).hexdigest()[:12]
                if h not in known:
                    candidates.setdefault(h, (path.name, para))
        if not candidates:
            return 0

        # Keep embedding calls outside the write lock. A concurrent startup may
        # finish seeding meanwhile, so recheck inside the write transaction.
        prepared = [(h, name, para, self.embedder.embed([para])[0])
                    for h, (name, para) in candidates.items()]
        added = 0
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            existing = seed_hashes()
            for h, name, para, vec in prepared:
                if h not in existing:
                    self._insert(uuid.uuid4().hex[:10], "semantic", para, {"source": name, "hash": h},
                                 vec, time.time())
                    added += 1
        return added