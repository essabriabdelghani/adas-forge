"""Étape 8 — Traçabilité en diagramme d'exigences Mermaid (satisfies / verifies)."""
from __future__ import annotations

import re

from app.domain.models import Requirement, SystemModel, VerificationReport

_RISK = {"QM": "low", "A": "low", "B": "medium", "C": "high", "D": "high"}
_VERIFY = {"test": "test", "simulation": "analysis", "analysis": "analysis", "inspection": "inspection"}


def _n(s: str) -> str:
    return re.sub(r"\W+", "_", s).strip("_") or "x"


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r'["{}<>%]', " ", s)).strip()


def verification_label(req: Requirement, report: VerificationReport | None) -> str:
    if report:
        for verdict in report.verdicts:
            if (verdict.req_id, verdict.requirement_uid, verdict.version) == (req.id, req.uid, req.version):
                if verdict.status == "not_simulable":
                    return "untested"
                return f"model test {verdict.status}"
    return "no matching verdict"


def to_requirement_diagram(model: SystemModel, reqs: list[Requirement], verification: VerificationReport | None = None) -> str:
    out = ["requirementDiagram", "  %% Satisfaction denotes design allocation. Only model tests have verification links."]
    for r in reqs:
        out.append(f"  %% {_n(r.id)} individual evidence - {verification_label(r, verification)}")
        if r.uid:
            out.append(f"  %% {r.uid} version {r.version}")
        out += [f"  requirement {_n(r.id)} {{", f"    id: {_n(r.id)}", f'    text: "{_text(r.text)}"',
                f"    risk: {_RISK[r.asil.value]}", f"    verifymethod: {_VERIFY[r.verification]}", "  }"]
    used = {bid for r in reqs for bid in r.block_ids}
    for b in model.blocks:
        if b.id in used:
            out += [f"  element Block_{b.id} {{", f"    type: {b.kind.value}", "  }"]
    links = []
    if verification:
        passed = {(v.req_id, v.requirement_uid, v.version) for v in verification.verdicts if v.status == "verified"}
        passed.intersection_update((r.id, r.uid, r.version) for r in reqs)
        links = [l for l in verification.links if l["passed"]
                 and (l["req_id"], l["requirement_uid"], l["version"]) in passed]
        scen = {l["scenario_id"] for l in links}
        for o in verification.outcomes:
            if o.scenario_id in scen:
                out += [f"  element Scenario_{_n(o.scenario_id)} {{", "    type: simulation", "  }"]
    for r in reqs:
        for bid in r.block_ids:
            b = model.block(bid)
            if b:
                out.append(f"  Block_{b.id} - satisfies -> {_n(r.id)}")
    for l in links:
        out.append(f"  Scenario_{_n(l['scenario_id'])} - verifies -> {_n(l['req_id'])}")
    return "\n".join(out) + "\n"
