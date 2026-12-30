"""Assemblage des dépendances (LLM, mémoire, graphe). Surchargeable pour les tests."""
from __future__ import annotations

import threading
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings, get_settings
from app.engineering import EngineeringStore
from app.graph.builder import build_graph
from app.graph.bus import EventBus
from app.llm.client import LLMClient
from app.memory.embeddings import make_embedder
from app.memory.long_term import MemoryStore
from app.memory.short_term import make_checkpointer
from app.services import RunService
from app.vision.service import VideoService
from app.workers import Workers


@dataclass
class Container:
    settings: Settings
    llm: LLMClient
    memory: MemoryStore
    bus: EventBus
    runs: RunService
    videos: VideoService

    def close(self) -> bool:
        return self.runs.workers.shutdown(self.settings.shutdown_grace_s)


_container: Container | None = None
_lock = threading.Lock()


def build_container(settings: Settings | None = None, llm: LLMClient | None = None) -> Container:
    s = settings or get_settings()
    llm = llm or LLMClient(s)
    with ExitStack() as resources:
        memory = MemoryStore(Path(s.data_dir) / "memory.db", make_embedder(s.embedding_provider, s.embedding_model))
        resources.callback(memory.close)
        memory.seed_semantic(Path(__file__).resolve().parent.parent / "knowledge")
        bus = EventBus()
        history = EngineeringStore(Path(s.data_dir) / "engineering.db")
        saver = make_checkpointer(s)
        if s.checkpoint_backend == "sqlite":
            resources.callback(saver.conn.close)
        graph = build_graph(llm, memory, bus, saver, s, history)
        lifetime = ExitStack()
        workers = Workers(lifetime.close)
        runs = RunService(graph, bus, history, memory, s, workers)
        videos = VideoService(s, history=history, workers=workers)
        lifetime.enter_context(resources.pop_all())
        return Container(s, llm, memory, bus, runs, videos)


def get_container() -> Container:
    global _container
    with _lock:
        if _container is None:
            _container = build_container()
        return _container


def set_container(c: Container | None) -> None:
    global _container
    with _lock:
        _container = c
