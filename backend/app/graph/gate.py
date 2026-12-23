"""Étape 7 — Gate HITL conditionnel : l'humain n'est dérangé que lorsque c'est utile."""
from __future__ import annotations

ASIL_RANK = {"QM": 0, "A": 1, "B": 2, "C": 3, "D": 4}


def gate_reasons(reqs: list[dict], issues: list[dict], verification: dict | None, min_asil: str = "C",
                 policy: str = "conditional", rejected_before: bool = False) -> list[str]:
    """Liste des raisons pour lesquelles une relecture humaine est nécessaire (vide = approbation automatique)."""
    if policy == "always":
        return ["Review mode is set to “always ask me”."]
    reasons: list[str] = []
    if rejected_before:
        reasons.append("You sent a previous draft back, so you check the new one.")
    threshold = ASIL_RANK.get(min_asil, 3)
    critical = [r["id"] for r in reqs if ASIL_RANK.get(r.get("asil", "QM"), 0) >= threshold]
    if critical:
        reasons.append(f"{len(critical)} requirement(s) rated ASIL {min_asil} or higher: {', '.join(critical)}.")
    warnings = [i for i in issues if i["severity"] == "warning"]
    if warnings:
        reasons.append(f"The judge raised {len(warnings)} warning(s).")
    if verification:
        if not verification["all_passed"]:
            bad = [o["name"] for o in verification["outcomes"] if not o["passed"]]
            reasons.append("The simulation still fails in: " + ", ".join(bad) + ".")
        if verification["assumed"]:
            reasons.append("Some simulation values were not found in the requirements (defaults used): "
                           + ", ".join(verification["assumed"]) + ".")
    return reasons
