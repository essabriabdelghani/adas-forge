"""Étape 2 — Validation déterministe des exigences produites par un agent (ou éditées par l'humain)."""
from __future__ import annotations

import re

from app.domain.models import BlockKind, Issue, Requirement, SystemModel

_VAGUE = ("fast", "quickly", "appropriate", "adequate", "as soon as possible", "sufficient", "user-friendly", "etc")
_COVERED_KINDS = (BlockKind.sensor, BlockKind.controller, BlockKind.actuator)


def validate_requirements(reqs: list[Requirement], model: SystemModel) -> list[Issue]:
    issues: list[Issue] = []
    if not reqs:
        return [Issue(code="R000", message="No requirement was produced.")]
    seen: set[str] = set()
    covered: set[str] = set()
    for r in reqs:
        if not re.fullmatch(r"REQ-\d{3}", r.id):
            issues.append(Issue(code="R001", message=f"`{r.id}`: id must look like REQ-001.", ref_ids=[r.id]))
        if r.id in seen:
            issues.append(Issue(code="R002", message=f"Duplicate id `{r.id}`.", ref_ids=[r.id]))
        seen.add(r.id)
        text = r.text.lower()
        if not re.search(r"\bshall\b", text):
            issues.append(Issue(code="R003", message=f"{r.id}: use a normative `shall`.", ref_ids=[r.id]))
        if not r.block_ids:
            issues.append(Issue(code="R005", message=f"{r.id}: link it to at least one block.", ref_ids=[r.id]))
        for bid in r.block_ids:
            if not model.block(bid):
                issues.append(Issue(code="R004", message=f"{r.id}: unknown block `{bid}`.", ref_ids=[r.id, bid]))
        covered.update(r.block_ids)
        if not re.search(r"\d", r.text):
            issues.append(Issue(code="R007", severity="warning", message=f"{r.id}: no measurable value (number + unit).", ref_ids=[r.id]))
        for w in _VAGUE:
            if re.search(rf"\b{re.escape(w)}\b", text):
                issues.append(Issue(code="R009", severity="warning", message=f"{r.id}: vague word `{w}`.", ref_ids=[r.id]))
    for b in model.blocks:
        if b.kind in _COVERED_KINDS and b.id not in covered:
            issues.append(Issue(code="R008", message=f"Block `{b.label}` has no requirement.", ref_ids=[b.id]))
    return issues


def errors(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i.severity == "error"]
