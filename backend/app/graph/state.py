from __future__ import annotations

from typing import Any, TypedDict


class RunState(TypedDict, total=False):
    run_id: str
    title: str
    source: str  # diagramme Mermaid
    policy: str  # always | conditional
    model: dict[str, Any]  # SystemModel
    model_issues: list[dict]
    memories: list[dict]  # souvenirs récupérés (long terme)
    requirements: list[dict]
    validation_issues: list[dict]
    verification: dict | None  # VerificationReport
    verify_feedback: str | None  # consigne renvoyée à l'agent quand la simulation échoue
    adversary: list[dict]  # pires scénarios trouvés
    gate_reasons: list[str]
    auto: bool  # approuvé automatiquement par la politique
    rejected_once: bool
    attempts: int
    feedback: str | None
    decision: dict | None
    trace: list[dict]
    status: str
