"""Assemblage des dépendances (LLM, mémoire, graphe). Surchargeable pour les tests."""
from __future__ import annotations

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


@dataclass
class Container:
    settings: Settings
    llm: LLMClient
    memory: MemoryStore
    bus: EventBus
    runs: RunService
    videos: VideoService


_container: Container | None = None


def build_container(settings: Settings | None = None, llm: LLMClient | None = None) -> Container:
    s = settings or get_settings()
    llm = llm or LLMClient(s)
    memory = MemoryStore(Path(s.data_dir) / "memory.db", make_embedder(s.embedding_provider, s.embedding_model))
    memory.seed_semantic(Path(__file__).resolve().parent.parent / "knowledge")
    bus = EventBus()
    history = EngineeringStore(Path(s.data_dir) / "engineering.db")
    graph = build_graph(llm, memory, bus, make_checkpointer(s), s, history)
    return Container(s, llm, memory, bus, RunService(graph, bus, history, memory, s), VideoService(s, history=history))


def get_container() -> Container:
    global _container
    if _container is None:
        _container = build_container()
    return _container


def set_container(c: Container | None) -> None:
    global _container
    _container = c
