from app.memory.embeddings import HashEmbedder
from app.memory.long_term import MemoryStore


def test_memory_add_search_delete_and_seed(tmp_path):
    m = MemoryStore(tmp_path / "m.db", HashEmbedder())
    assert m.seed_semantic("knowledge") > 3
    assert m.seed_semantic("knowledge") == 0  # idempotent
    m.add("procedural", "Always add a false activation requirement for the AEB controller.")
    hits = m.search("AEB controller false activation requirement")
    assert hits and hits[0].kind == "procedural"
    assert m.search("zzzz qqqq", k=3) == []
    assert m.delete(hits[0].id) and not m.delete(hits[0].id)
