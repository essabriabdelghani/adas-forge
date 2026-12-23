"""Étape 1 — Contrats de données partagés par tous les agents, le juge et l'API."""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class BlockKind(str, Enum):
    sensor = "sensor"
    controller = "controller"
    actuator = "actuator"
    hmi = "hmi"
    actor = "actor"
    other = "other"


class Asil(str, Enum):
    QM = "QM"
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class Block(BaseModel):
    id: str
    label: str
    kind: BlockKind = BlockKind.other
    description: str = ""


class Link(BaseModel):
    source: str
    target: str
    label: str = ""


class SystemModel(BaseModel):
    """Vue simplifiée d'un diagramme de blocs (équivalent minimal d'un IBD SysML)."""

    title: str = "Untitled"
    blocks: list[Block] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)

    def block(self, block_id: str) -> Block | None:
        return next((b for b in self.blocks if b.id == block_id), None)


class Issue(BaseModel):
    code: str
    severity: Literal["error", "warning", "info"] = "error"
    message: str
    ref_ids: list[str] = Field(default_factory=list)
    line: int | None = None


class Requirement(BaseModel):
    id: str  # REQ-001
    text: str
    block_ids: list[str] = Field(default_factory=list)  # blocs qui satisfont l'exigence
    asil: Asil = Asil.QM
    verification: Literal["test", "simulation", "analysis", "inspection"] = "test"
    rationale: str = ""
    status: Literal["draft", "approved", "edited"] = "draft"


class TraceLink(BaseModel):
    source_id: str
    target_id: str
    relation: Literal["satisfies", "verifies", "derives"]


class Scenario(BaseModel):
    """Scénario AEB paramétrique (inspiré des cas car-to-car de type Euro NCAP)."""

    id: str = "custom"
    name: str = "Custom"
    ego_speed_kph: float = Field(50, ge=5, le=160)
    obstacle_distance_m: float = Field(40, ge=2, le=300)
    obstacle_speed_kph: float = Field(0, ge=0, le=160)
    sensor_latency_s: float = Field(0.1, ge=0, le=1)
    actuation_delay_s: float = Field(0.15, ge=0, le=1)
    brake_decel_mps2: float = Field(8.0, ge=1, le=12)
    ttc_threshold_s: float = Field(1.6, ge=0.3, le=4)


class SimSample(BaseModel):
    t: float
    gap_m: float
    ego_kph: float
    obstacle_kph: float
    ttc_s: float
    braking: bool


class SimResult(BaseModel):
    scenario: Scenario
    collided: bool
    impact_speed_kph: float
    min_ttc_s: float
    brake_start_s: float | None
    passed: bool
    samples: list[SimSample]


class ReviewDecision(BaseModel):
    """Réponse de l'humain au point d'approbation (human-in-the-loop)."""

    decision: Literal["approve", "edit", "reject"]
    requirements: list[Requirement] | None = None  # pour approve/edit
    feedback: str | None = None  # pour reject (ou commentaire)
    save_as_rule: bool = False  # → mémoire procédurale


class RunEvent(BaseModel):
    seq: int
    ts: float
    type: str
    agent: str | None = None
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


MemoryKind = Literal["semantic", "episodic", "procedural"]


# ---------- Étape 5 : vérification par simulation ----------
class ReqVerdict(BaseModel):
    req_id: str
    status: Literal["verified", "failed", "not_simulable"]
    detail: str = ""
    scenario_ids: list[str] = Field(default_factory=list)  # scénarios en échec


class ScenarioOutcome(BaseModel):
    scenario_id: str
    name: str
    passed: bool
    impact_speed_kph: float
    min_ttc_s: float


class VerificationReport(BaseModel):
    params: dict[str, float]  # système « pire cas » autorisé par les exigences
    sources: dict[str, list[str]]  # paramètre -> exigences d'où il vient
    assumed: list[str]  # paramètres absents des exigences (valeur par défaut)
    outcomes: list[ScenarioOutcome]
    verdicts: list[ReqVerdict]
    links: list[dict]  # {scenario_id, req_id, passed} : liens « verifies »
    all_passed: bool
    suggestion: str | None = None
    suggested_ttc_s: float | None = None


# ---------- Étape 6 : agent adversaire ----------
class RiskCell(BaseModel):
    ego_kph: float
    gap_m: float
    collided: bool
    impact_kph: float
    min_ttc_s: float


class WorstCase(BaseModel):
    scenario: Scenario
    impact_speed_kph: float


class RiskMap(BaseModel):
    obstacle_speed_kph: float
    params: dict[str, float]
    cells: list[RiskCell]
    critical_gaps: list[dict]  # {ego_kph, min_safe_gap_m | None, ideal_gap_m}
    worst: list[WorstCase]
