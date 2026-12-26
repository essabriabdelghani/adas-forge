"""Agent Exigences : produit des exigences à partir du modèle + mémoire long terme + retours (juge / humain)."""
from __future__ import annotations

from app.domain.models import Requirement, SystemModel
from app.llm.client import LLMClient

SYSTEM = """You are a senior automotive requirements engineer (ISO 26262 / SOTIF mindset).
Write system requirements for the given block diagram.
Rules: one normative "shall" per requirement; every requirement is measurable (number + unit);
link it to the block ids that satisfy it; ids are REQ-001, REQ-002...; cover EVERY sensor, controller and actuator block;
asil is one of QM,A,B,C,D; verification is one of test,simulation,analysis,inspection.
Apply the PROCEDURAL RULES and learn from the PAST REVIEWS provided. Fix every JUDGE ERROR listed.
If a VERIFICATION FAILED message is given, a physics simulation showed the requirements are unsafe: apply its suggestion (for example a higher braking TTC threshold).
Return {"requirements":[{"id","text","block_ids","asil","verification","rationale"}]}."""


def draft(llm: LLMClient, model: SystemModel, memories: list[dict], feedback: str | None,
          provenance: dict | None = None) -> list[Requirement]:
    mem_txt = "\n".join(f"- [{m['kind']}] {m['text']}" for m in memories) or "(none)"
    prompt = (f"BLOCKS: {[b.model_dump(mode='json') for b in model.blocks]}\n"
              f"LINKS: {[l.model_dump() for l in model.links]}\nMEMORY:\n{mem_txt}\n"
              f"FEEDBACK TO ADDRESS: {feedback or '(none)'}")
    ctx = {"blocks": [{**b.model_dump(mode='json')} for b in model.blocks], "memories": memories, "feedback": feedback}
    out = llm.complete_json("draft_requirements", SYSTEM, prompt, ctx)
    if provenance is not None:
        provenance.update(ctx.get("generation", {}))
        provenance.update({"system_prompt": SYSTEM, "prompt": prompt, "memory_ids": [m["id"] for m in memories]})
    return [Requirement.model_validate({**r, "status": "draft", "uid": None, "version": 1})
            for r in out.get("requirements", [])]
