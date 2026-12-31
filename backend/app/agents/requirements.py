"""Agent Exigences : produit des exigences à partir du modèle + mémoire long terme + retours (juge / humain)."""
from __future__ import annotations

from app.agents.contracts import Drafts, validate_response
from app.datasets import DatasetContext
from app.reliability import guard
from app.domain.models import Requirement, SystemModel
from app.llm.client import LLMClient

SYSTEM = """You are a senior automotive requirements engineer (ISO 26262 / SOTIF mindset).
Write system requirements for the given block diagram.
Return one JSON object with a single key "requirements" containing a nonempty array.
Each item has exactly the following six fields.
- "id" is a unique string in the form REQ-001, with exactly three digits.
- "text" is a measurable requirement with one normative "shall", a number and a unit.
- "block_ids" is a nonempty array of distinct input block ID strings that satisfy the requirement.
- "asil" is one of the strings QM, A, B, C or D.
- "verification" is one of the strings test, simulation, analysis or inspection.
- "rationale" is a nonempty string explaining the proposed requirement.
Cover EVERY sensor, controller and actuator block across the array.
For AEB, use these supported clauses with exact block labels and project-specific values.
The <sensor> shall detect a stationary vehicle at a range of at least 80 m with an end-to-end latency of at most 100 ms.
The <fusion> shall output a fused object list at a rate of at least 20 Hz.
The <AEB controller> shall request emergency braking when the time-to-collision is below 1.6 s and the closing speed is positive.
The <actuator> shall begin braking within 150 ms and achieve a deceleration of at least 8 m/s² within 350 ms after receiving a braking request.
The <HMI> shall warn the driver at least 0.8 s before the emergency braking request.
Use simulation for request, actuator and warning. Sensor and fusion need separate physical tests.
Apply the PROCEDURAL RULES and learn from the PAST REVIEWS provided. Fix every JUDGE ERROR listed.
If a VERIFICATION FAILED message is given, apply the simulator's suggested correction to the draft."""


def draft(llm: LLMClient, model: SystemModel, memories: list[dict], feedback: str | None,
          provenance: dict | None = None, dataset: DatasetContext | None = None) -> list[Requirement]:
    mem_txt = "\n".join(f"- [{m['kind']}] {m['text']}" for m in memories) or "(none)"
    prompt = (f"BLOCKS: {[b.model_dump(mode='json') for b in model.blocks]}\n"
              f"LINKS: {[l.model_dump() for l in model.links]}\nMEMORY:\n{mem_txt}\n"
              f"FEEDBACK TO ADDRESS: {feedback or '(none)'}")
    ctx = {"blocks": [{**b.model_dump(mode='json')} for b in model.blocks], "memories": memories, "feedback": feedback}
    if dataset and dataset.status == "available":
        ctx["observations"] = dataset.observations()
        prompt += (f"\nHistorical detector observations: {ctx['observations']}. "
                   "Consider missed events and unwanted activation for review. "
                   "These observations provide neither vehicle parameters nor acceptance evidence.")
    guard(prompt)
    out = llm.complete_json("draft_requirements", SYSTEM, prompt, ctx)
    if provenance is not None:
        provenance.update(ctx.get("generation", {}))
        provenance.update({"system_prompt": SYSTEM, "prompt": prompt, "memory_ids": [m["id"] for m in memories]})
        guard(provenance)
    proposals = validate_response(out, Drafts, {b.id for b in model.blocks})
    return [Requirement.model_validate(row.model_dump()) for row in proposals]
