"""Server-owned identity. REQ-nnn is a label local to one revision of a run."""
from __future__ import annotations

import re
import uuid
from collections import Counter

from app.domain.models import Requirement

FIELDS = ("id", "text", "block_ids", "asil", "verification", "rationale")


def _signature(q: Requirement) -> tuple:
    # Preserve unambiguous regenerations, including the graph's TTC correction.
    # Never infer identity from array position or the writer's display id.
    text = re.sub(r"(time-to-collision is below )\d+(?:\.\d+)?(?= s\b)", r"\1#", q.text)
    return tuple(sorted(q.block_ids)), text


def assign_identities(previous: list[Requirement], proposed: list[Requirement], *, human: bool) -> list[Requirement]:
    old = {q.uid: q for q in previous}
    matches = {_signature(q): q for q in previous}
    before = Counter(_signature(q) for q in previous)
    after = Counter(_signature(q) for q in proposed)
    used = set()
    result = []
    for q in proposed:
        parent = None
        if human:
            if q.uid is not None:
                parent = old.get(q.uid)
                if parent is None or q.uid in used or q.version != parent.version:
                    raise ValueError("Unknown, duplicate or stale requirement identity.")
            elif any(p.id == q.id for p in previous):
                raise ValueError("Preserve the uid and version of the existing requirement.")
        else:
            key = _signature(q)
            if before[key] == after[key] == 1:
                parent = matches[key]
        changed = parent is None or any(getattr(parent, k) != getattr(q, k) for k in FIELDS)
        uid = parent.uid if parent else uuid.uuid4().hex
        used.add(uid)
        result.append(q.model_copy(update={
            "uid": uid,
            "version": parent.version + int(changed) if parent else 1,
            "status": ("edited" if changed else parent.status) if human else "draft",
        }))
    return result


def changes(before: list[dict], after: list[dict]) -> list[dict]:
    """Diff by immutable identity, including additions, removals and label changes."""
    old, new = ({q["uid"]: q for q in rows} for rows in (before, after))
    diff = []
    for uid in dict.fromkeys([*old, *new]):
        a, b = old.get(uid), new.get(uid)
        fields = {k: {"before": (a or {}).get(k), "after": (b or {}).get(k)}
                  for k in FIELDS if not a or not b or a[k] != b[k]}
        if fields:
            diff.append({"uid": uid, "id": (b or a)["id"], "version": (b or a)["version"],
                         "action": "added" if not a else "removed" if not b else "modified", "fields": fields})
    return diff
