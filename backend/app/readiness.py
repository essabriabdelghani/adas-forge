"""Probe local stores without creating missing databases or publishing evidence."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryFile

from app.deps import Container
from app.workers import ServiceStopping


def check_ready(container: Container) -> None:
    if container.runs.workers.stopping:
        raise ServiceStopping()
    root = Path(container.settings.data_dir)
    with TemporaryFile(dir=root) as probe:
        probe.write(b"1")
        probe.flush()
        os.fsync(probe.fileno())

    databases = {"engineering.db": "SELECT id FROM runs LIMIT 0",
                 "memory.db": "SELECT id FROM memories LIMIT 0"}
    if container.settings.checkpoint_backend == "sqlite":
        databases["checkpoints.db"] = "PRAGMA schema_version"
    for name, query in databases.items():
        uri = (root / name).resolve().as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True, timeout=.25)) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(query).fetchone()
            db.rollback()
