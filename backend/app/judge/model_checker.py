"""Étape 2 — Cohérence structurelle du modèle (chaîne perception → décision → action)."""
from __future__ import annotations

from collections import defaultdict, deque

from app.domain.models import BlockKind, Issue, SystemModel


def check_model(model: SystemModel) -> list[Issue]:
    issues: list[Issue] = []
    if not model.blocks:
        return [Issue(code="M001", message="The diagram contains no blocks.")]

    kinds = {k: [b for b in model.blocks if b.kind == k] for k in BlockKind}
    for kind, code in ((BlockKind.sensor, "M002"), (BlockKind.controller, "M003"), (BlockKind.actuator, "M004")):
        if not kinds[kind]:
            issues.append(Issue(code=code, message=f"No {kind.value} block: an ADAS function needs sensing, decision and action."))

    out, inc = defaultdict(set), defaultdict(set)
    for l in model.links:
        out[l.source].add(l.target)
        inc[l.target].add(l.source)

    for b in model.blocks:
        if not out[b.id] and not inc[b.id]:
            issues.append(Issue(code="M005", message=f"`{b.label}` is not connected to anything.", ref_ids=[b.id]))

    def reachable(start: str) -> set[str]:
        seen, queue = {start}, deque([start])
        while queue:
            for nxt in out[queue.popleft()]:
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return seen

    actuator_ids = {b.id for b in kinds[BlockKind.actuator]}
    for s in kinds[BlockKind.sensor]:
        if actuator_ids and not (reachable(s.id) & actuator_ids):
            issues.append(Issue(code="M006", message=f"`{s.label}` has no path to any actuator.", ref_ids=[s.id]))
    for a in kinds[BlockKind.actuator]:
        if not inc[a.id]:
            issues.append(Issue(code="M007", message=f"`{a.label}` receives no command from any block.", ref_ids=[a.id]))

    seen_labels: dict[str, str] = {}
    for b in model.blocks:
        key = b.label.lower()
        if key in seen_labels:
            issues.append(Issue(code="M008", severity="warning", message=f"Duplicate label `{b.label}`.", ref_ids=[b.id, seen_labels[key]]))
        seen_labels[key] = b.id
    for b in kinds[BlockKind.other]:
        issues.append(Issue(code="M009", severity="warning", message=f"`{b.label}` has an unknown type; add `:::sensor` (or controller/actuator/hmi/actor).", ref_ids=[b.id]))
    return issues
