"""Deterministic writing and allocation checks. Record only rules that actually ran."""
from __future__ import annotations

import re
from collections import Counter

from app.judge.param_extractor import is_aeb_controller, parse_clause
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
    if reqs:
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
        if any(is_aeb_controller(b) for b in model.blocks):
            _check_aeb(reqs, model, check)
    return issues


def _check_aeb(reqs, model, check):
    """Fail closed on ambiguous physical inputs, including masked errors on a second sensor."""
    bindings = {}
    for r in reqs:
        clause = parse_clause(r, model)
        if not clause:
            if any(b and b.kind in (*_COVERED_KINDS, BlockKind.hmi)
                   for b in (model.block(bid) for bid in r.block_ids)):
                check("R010", False, f"{r.id}: unsupported AEB clause. Check block label, polarity, units and "
                      "bounds. Give both brake onset and deceleration deadlines from the request.", r)
            else:
                check("R011", False, f"{r.id}: no supported physical assertion. Review manually.", r,
                      severity="warning")
            continue
        block = r.block_ids[0]
        kind, values = clause.kind, clause.values
        previous = bindings.setdefault((block, kind), (values, r.id))
        check("R012", values == previous[0], f"{r.id}: conflicting {kind} values with {previous[1]}.", r, block)
        if kind == "actuator":
            check("R013", values[2] >= values[0], f"{r.id}: target deadline precedes brake onset.", r)
        elif kind in ("rate", "processing", "warning"):
            check("R014", values[0] > 0, f"{r.id}: the {kind} limit must be positive.", r)
        elif kind == "sensor":
            check("R015", 0 < values[0] <= 500 and 0 < values[1] <= 1,
                  f"{r.id}: sensor range must be in (0, 500] m and latency in (0, 1] s.", r)
        if kind == "warning":
            check("R022", values[0] >= 0.1, f"{r.id}: a {values[0]:g} s warning lead gives the driver no time to react. "
                  "Check the unit.", r, severity="warning")
        if kind in ("trigger", "warning", "actuator"):
            check("R016", r.verification == "simulation",
                  f"{r.id}: select simulation to check the {kind} timing contract.", r)
    for b in model.blocks:
        if b.kind == BlockKind.sensor:
            check("R017", (b.id, "sensor") in bindings, f"{b.label} needs its own range and latency.", block=b.id)
        elif b.kind == BlockKind.actuator:
            check("R018", (b.id, "actuator") in bindings,
                  f"{b.label} needs separate brake onset and deceleration deadlines.", block=b.id)
        elif is_aeb_controller(b):
            check("R019", (b.id, "trigger") in bindings, f"{b.label} needs a positive braking request predicate.",
                  block=b.id)
        elif b.kind == BlockKind.hmi:
            check("R020", (b.id, "warning") in bindings,
                  f"{b.label} needs a warning lead time before the emergency request.", block=b.id)
        elif b.kind == BlockKind.controller:
            check("R021", (b.id, "rate") in bindings or (b.id, "processing") in bindings,
                  f"{b.label} needs an update rate or a processing deadline.", block=b.id)


def errors(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i.severity == "error"]
