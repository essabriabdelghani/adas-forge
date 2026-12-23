"""Agent Parser : le parseur déterministe construit le modèle ; le LLM n'enrichit que les types de blocs."""
from __future__ import annotations

from app.domain.models import Block, BlockKind, SystemModel
from app.llm.client import LLMClient

SYSTEM = ("You are a systems engineer (MBSE, automotive ADAS). Classify each block of a block diagram as one of: "
          "sensor, controller, actuator, hmi, actor, other. Add a one-sentence description. "
          'Return {"blocks":[{"id","kind","description"}]}.')


def enrich_blocks(llm: LLMClient, model: SystemModel) -> SystemModel:
    payload = [{"id": b.id, "label": b.label, "kind": b.kind.value} for b in model.blocks]
    out = llm.complete_json("classify_blocks", SYSTEM, f"Blocks: {payload}\nLinks: {[l.model_dump() for l in model.links]}",
                            {"blocks": payload})
    by_id = {b["id"]: b for b in out.get("blocks", []) if "id" in b}
    blocks = []
    for b in model.blocks:
        r = by_id.get(b.id, {})
        kind = r.get("kind")
        # Règle : le LLM ne peut pas écraser un type explicitement donné dans le diagramme (:::sensor).
        new_kind = BlockKind(kind) if kind in BlockKind._value2member_map_ and b.kind == BlockKind.other else b.kind
        blocks.append(Block(id=b.id, label=b.label, kind=new_kind, description=str(r.get("description", ""))[:200]))
    return SystemModel(title=model.title, blocks=blocks, links=model.links)
