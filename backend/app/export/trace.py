"""Étape 8 — Traçabilité en diagramme d'exigences Mermaid (satisfies / verifies)."""
from __future__ import annotations

import re

from app.domain.models import Requirement, SystemModel, VerificationReport

_RISK = {"QM": "low", "A": "low", "B": "medium", "C": "high", "D": "high"}
_VERIFY = {"test": "test", "simulation": "analysis", "analysis": "analysis", "inspection": "inspection"}


def _n(s: str) -> str:
    return re.sub(r"\W+", "_", s).strip("_") or "x"


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^0-9A-Za-z ]+", " ", s)).strip()[:70]


def to_requirement_diagram(model: SystemModel, reqs: list[Requirement], verification: VerificationReport | None = None) -> str:
    out = ["requirementDiagram"]
    for r in reqs:
        out += [f"  requirement {_n(r.id)} {{", f"    id: {_n(r.id)}", f"    text: {_text(r.text)}",
                f"    risk: {_RISK[r.asil.value]}", f"    verifymethod: {_VERIFY[r.verification]}", "  }"]
    used = {bid for r in reqs for bid in r.block_ids}
    for b in model.blocks:
        if b.id in used:
            out += [f"  element {_n(b.label)} {{", f"    type: {b.kind.value}", "  }"]
    scen = {}
    if verification:
        scen = {l["scenario_id"] for l in verification.links}
        for o in verification.outcomes:
            if o.scenario_id in scen:
                out += [f"  element Scenario_{_n(o.scenario_id)} {{", "    type: simulation", "  }"]
    for r in reqs:
        for bid in r.block_ids:
            b = model.block(bid)
            if b:
                out.append(f"  {_n(b.label)} - satisfies -> {_n(r.id)}")
    if verification:
        for l in verification.links:
            out.append(f"  Scenario_{_n(l['scenario_id'])} - verifies -> {_n(l['req_id'])}")
    return "\n".join(out) + "\n"
