"""Agent Parser : le parseur déterministe construit le modèle ; le LLM n'enrichit que les types de blocs."""
from __future__ import annotations

from app.agents.contracts import Classifications, validate_response
from app.domain.models import Block, BlockKind, SystemModel
from app.llm.client import LLMClient

SYSTEM = """Classify the blocks in an automotive ADAS diagram.
Return one JSON object with a single key "blocks". Its value is an array with exactly one object per input block.
Each object has exactly three string fields named "id", "kind" and "description".
Copy each id exactly once. Preserve every explicit kind. For an unknown kind choose sensor, controller,
actuator, hmi, actor or other. Write a one-sentence description of at most 400 characters."""


def enrich_blocks(llm: LLMClient, model: SystemModel) -> SystemModel:
    if not any(b.kind == BlockKind.other for b in model.blocks):
        return model
    payload = [{"id": b.id, "label": b.label, "kind": b.kind.value} for b in model.blocks]
    out = llm.complete_json("classify_blocks", SYSTEM, f"Blocks: {payload}\nLinks: {[l.model_dump() for l in model.links]}",
                            {"blocks": payload})
    by_id = {b.id: b for b in validate_response(out, Classifications, {b.id for b in model.blocks})}
    blocks = []
    for b in model.blocks:
        r = by_id[b.id]
        # Règle : le LLM ne peut pas écraser un type explicitement donné dans le diagramme (:::sensor).
        new_kind = r.kind if b.kind == BlockKind.other else b.kind
        blocks.append(Block(id=b.id, label=b.label, kind=new_kind, description=r.description))
    return SystemModel(title=model.title, blocks=blocks, links=model.links)
