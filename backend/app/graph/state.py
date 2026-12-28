from __future__ import annotations

from typing import Any, Literal

from typing_extensions import TypedDict

from app.domain.models import ReviewAction


class DecisionRef(TypedDict):
    review_id: int
    revision: int
    gate_id: int
    decision: ReviewAction


class ValidationCheck(TypedDict):
    rule: str
    passed: bool
    severity: Literal["error", "warning"]
    block_id: str | None
    requirement_uid: str | None
    version: int | None


class RunState(TypedDict, total=False):
    run_id: str
    step: int
    next_node: str
    dataset: dict[str, Any]
    attempts_limit: int
    model_attempts_limit: int
    steps_limit: int
    title: str
    source: str  # diagramme Mermaid
    policy: Literal["conditional", "always"]  # always | conditional
    model: dict[str, Any]  # SystemModel
    model_issues: list[dict]
    memories: list[dict]  # souvenirs récupérés (long terme)
    requirements: list[dict]
    revision: int
    origin: Literal["generated", "edited"]
    validation_checks: list[ValidationCheck]
    evidence_ids: dict[str, int]
    blockers: list[str]
    reviewed_evidence: dict | None
    profile: Literal["aeb", "unsupported"]
    validation_issues: list[dict]
    verification: dict | None  # VerificationReport
    verify_feedback: str | None  # consigne renvoyée à l'agent quand la simulation échoue
    adversary: list[dict]  # pires scénarios trouvés
    gate_reasons: list[str]
    auto: bool  # legacy response field, always false
    rejected_once: bool
    attempts: int
    feedback: str | None
    decision: DecisionRef | None
    trace: list[dict]
    status: Literal["running", "invalid_model", "completed"]
