"""Mandatory human review and engineering acceptance conditions."""
from __future__ import annotations

ASIL_RANK = {"QM": 0, "A": 1, "B": 2, "C": 3, "D": 4}


def gate_reasons(reqs: list[dict], issues: list[dict], verification: dict | None, min_asil: str = "C",
                 policy: str = "conditional", rejected_before: bool = False) -> list[str]:
    """Review is mandatory. Policies only affect the reasons displayed."""
    reasons = ["Review mode is set to always." if policy == "always" else "A human must approve this revision."]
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
        untested = sum(v["status"] == "not_simulable" for v in verification["verdicts"])
        if untested:
            reasons.append(f"{untested} requirement(s) have no complete individual test. Approval covers the wording only.")
        if not verification["all_passed"]:
            bad = [o["name"] for o in verification["outcomes"] if not o["passed"]]
            reasons.append("The simulation still fails in: " + ", ".join(bad) + ".")
        if verification["assumed"]:
            reasons.append("Some simulation values were not found in the requirements (defaults used): "
                           + ", ".join(verification["assumed"]) + ".")
    return reasons


def approval_blockers(issues: list[dict], report: dict | None, profile: str) -> list[str]:
    blocked = [i["message"] for i in issues if i["severity"] == "error"]
    if profile != "aeb":
        blocked.append("No applicable verification profile. AEB simulation was skipped.")
    elif not report or not report["outcomes"]:
        blocked.append("No completed AEB scenario suite.")
    else:
        if not report["all_passed"] or any(not o["passed"] for o in report["outcomes"]):
            blocked.append("Resolve the failed AEB scenarios before approval.")
        if report["assumed"]:
            blocked.append("Supply the missing simulation parameters before approval.")
        for verdict in report["verdicts"]:
            if verdict["status"] == "failed":
                blocked.append(f"{verdict['req_id']} needs correction. {verdict['detail']}")
        if any(v["status"] == "incomplete" for v in report["verdicts"]):
            blocked.append("Some timing tests lack observable results for the full suite.")
    return blocked
