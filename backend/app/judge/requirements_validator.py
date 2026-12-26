"""Deterministic writing and allocation checks. Record only rules that actually ran."""
from __future__ import annotations

import re
from collections import Counter

from app.domain.models import BlockKind, Issue, Requirement, SystemModel

_VAGUE = ("fast", "quickly", "appropriate", "adequate", "as soon as possible", "sufficient", "user-friendly", "etc")
_COVERED_KINDS = (BlockKind.sensor, BlockKind.controller, BlockKind.actuator)


def validate_requirements(reqs: list[Requirement], model: SystemModel, *, checks: list[dict] | None = None) -> list[Issue]:
    issues: list[Issue] = []

    def check(code: str, ok: bool, message: str, req: Requirement | None = None,
              block: str | None = None, severity: str = "error"):
        if checks is not None:
            checks.append({"rule": code, "passed": ok, "severity": severity, "block_id": block,
                           "requirement_uid": req.uid if req else None, "version": req.version if req else None})
        if not ok:
            issues.append(Issue(code=code, severity=severity, message=message,
                                ref_ids=([req.id] if req else []) + ([block] if block else [])))

    check("R000", bool(reqs), "No requirement was produced.")
    if not reqs:
        return issues
    counts = Counter(r.id for r in reqs)
    covered: set[str] = set()
    for r in reqs:
        check("R001", bool(re.fullmatch(r"REQ-\d{3}", r.id)), f"{r.id}: id must look like REQ-001.", r)
        check("R002", counts[r.id] == 1, f"Duplicate id {r.id}.", r)
        text = r.text.lower()
        check("R003", len(re.findall(r"\bshall\b", text)) == 1, f"{r.id}: use exactly one normative shall.", r)
        check("R005", bool(r.block_ids), f"{r.id}: link it to at least one block.", r)
        for bid in r.block_ids:
            check("R004", model.block(bid) is not None, f"{r.id}: unknown block {bid}.", r, bid)
        covered.update(r.block_ids)
        check("R007", bool(re.search(r"\d", text)), f"{r.id}: no numeric value.", r, severity="warning")
        vague = [w for w in _VAGUE if re.search(rf"\b{re.escape(w)}\b", text)]
        check("R009", not vague, f"{r.id}: vague wording {', '.join(vague)}.", r, severity="warning")
    for b in model.blocks:
        if b.kind in _COVERED_KINDS:
            check("R008", b.id in covered, f"Block {b.label} has no requirement.", block=b.id)
    return issues


def errors(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i.severity == "error"]
