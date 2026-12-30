"""Mémoire court terme = état du graphe LangGraph, sauvegardé à chaque étape (checkpoints) par thread/run.
Permet de reprendre un run après une pause humaine… ou après un redémarrage du serveur (backend sqlite)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver

from app.config import Settings


def make_checkpointer(settings: Settings):
    if settings.checkpoint_backend == "sqlite":
        from langgraph.checkpoint.sqlite import SqliteSaver

        Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(Path(settings.data_dir) / "checkpoints.db"), check_same_thread=False)
        try:
            return SqliteSaver(conn)
        except Exception:
            conn.close()
            raise
    return MemorySaver()