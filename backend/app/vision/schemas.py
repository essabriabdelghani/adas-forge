"""Contrats de données de la simulation par vidéo (coordonnées normalisées 0..1 : indépendantes de la résolution)."""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

RoadLabel = Literal["person", "bicycle", "car", "motorcycle", "bus", "truck"]


class Detection(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, revalidate_instances="always")
    label: RoadLabel
    score: float = Field(ge=0, le=1)
    x: float = Field(gt=-1, lt=1)
    y: float = Field(gt=-1, lt=1)
    clipped: bool = False
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)
    frame: int | None = Field(None, ge=0)
    t: float | None = Field(None, ge=0)
    model_id: str | None = None
    inference: Literal["ok"] = "ok"
    track_id: int | None = None

    @model_validator(mode="after")
    def inside_frame(self):
        right, bottom = self.x + self.w, self.y + self.h
        if right <= 0 or bottom <= 0:
            raise ValueError("Box outside image")
        if self.x < 0 or self.y < 0 or right > 1 or bottom > 1:
            self.clipped = True
            self.x, self.y = max(0., self.x), max(0., self.y)
            self.w, self.h = min(1., right) - self.x, min(1., bottom) - self.y
        return self


class VideoFrame(BaseModel):
    t: float = Field(ge=0, allow_inf_nan=False)
    frame: int | None = Field(None, ge=0)
    inference: Literal["ok"] = "ok"
    track_id: int | None = None
    visual_closing_mps: float | None = None
    detections: list[Detection] = Field(default_factory=list)
    lead: int | None = None  # index dans `detections` du véhicule cible
    distance_m: float | None = None
    closing_mps: float | None = None
    ttc_s: float | None = None
    state: Literal["clear", "warning", "braking"] = "clear"


class VideoParams(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    sample_fps: float | None = Field(None, ge=1, le=30)
    confidence: float | None = Field(None, ge=0.05, le=0.95)
    classes: list[RoadLabel] | None = Field(None, min_length=1, max_length=6)
    run_id: str | None = Field(None, pattern=r"^[a-f0-9]{32}$")
    revision: int | None = Field(None, ge=1)
    ego_speed_kph: float = Field(50, ge=5, le=160)
    fov_deg: float = Field(90, ge=40, le=160)  # champ de vision horizontal de la caméra
    lane_mode: Literal["ego", "any"] = "ego"  # ego = seulement la voie du véhicule ; any = le véhicule le plus proche devant
    quality: Literal["fast", "accurate"] = "fast"  # accurate = modèle plus gros, meilleur sur les véhicules petits ou lointains
    detector: Literal["yolox_nano", "yolox_tiny", "yolox_s", "yolox_m"] | None = None  # None : déduit de quality
    confirm_frames: int = Field(3, ge=1, le=10)  # mesures consécutives sous le seuil avant de freiner
    closing_offset_kph: float = Field(0, ge=0, le=80)  # what-if : « et si on roulait X km/h plus vite que ce véhicule ? »
    ttc_threshold_s: float = Field(1.6, ge=0.3, le=4)
    # Only the hypothetical longitudinal solver has a range gate. Camera observations
    # remain independent. Old analyses have no supplied camera intrinsics.
    sensor_range_m: float = Field(200, gt=0, le=500)
    focal_length_px: float | None = Field(None, gt=0)
    calibration_width_px: int | None = Field(None, ge=16, le=16384)
    sensor_latency_s: float = Field(0.1, ge=0, le=1)
    actuation_delay_s: float = Field(0.15, ge=0, le=1)
    pressure_rise_s: float = Field(0.2, ge=0, le=2)  # longitudinal solver only
    brake_decel_mps2: float = Field(8.0, ge=1, le=12)

    @model_validator(mode="after")
    def linked_revision(self):
        if (self.run_id is None) != (self.revision is None):
            raise ValueError("Specify both run and revision")
        if self.classes and len(set(self.classes)) != len(self.classes):
            raise ValueError("Duplicate road class")
        return self

    @model_validator(mode="after")
    def camera_geometry(self):
        if (self.focal_length_px is None) != (self.calibration_width_px is None):
            raise ValueError("Provide both horizontal focal length and calibration width in pixels.")
        if self.focal_length_px is not None:
            angle = math.degrees(2 * math.atan(self.calibration_width_px / (2 * self.focal_length_px)))
            if not 40 <= angle <= 160 or not math.isclose(angle, self.fov_deg, abs_tol=1e-6):
                raise ValueError("Camera field of view must match the supplied focal length and width.")
        return self


class VideoSummary(BaseModel):
    frames_analyzed: int
    frames_with_target: int
    frames_with_detections: int = 0
    labels: dict[str, int] = Field(default_factory=dict)
    min_ttc_s: float | None
    first_brake_s: float | None
    distance_at_brake_m: float | None
    ttc_at_brake_s: float | None
    what_if: dict | None = None  # first eligible sensitivity case, never measured ground truth
    notes: list[str] = Field(default_factory=list)


class Track(BaseModel):
    id: int
    label: RoadLabel
    first: int
    last: int
    start_s: float
    end_s: float
    hits: int
    missed_samples: int
    mean_score: float
    termination: Literal["lost", "end"]


class RequirementLink(BaseModel):
    req_id: str
    uid: str
    version: int
    reason: str
    outcome: Literal["not_verifiable", "human_review"]


MatchState = Literal["confirmed", "candidate", "uncertain", "no_match"]


class CaseAssessment(BaseModel):
    # P0.4 snapshots and the initial speed filter use the legacy vocabulary.
    status: MatchState | Literal["mismatch", "insufficient_evidence"]
    reason: str


class RoadEvent(BaseModel):
    id: str
    kind: Literal["approach", "frontal_risk", "person_entering_path", "possible_lead_braking", "steady_gap"]
    track_id: int
    label: RoadLabel
    frames: list[int]
    start_s: float
    end_s: float
    anchor_s: float
    anchor_frame: int
    evidence: str
    scenario_id: str | None
    proposed_id: str | None = None
    match_state: MatchState | None = None
    geometry: str | None = None
    assessments: dict[str, CaseAssessment] = Field(default_factory=dict)
    estimated_closure_mps: float | None = None
    estimated_min_ttc_s: float | None = None
    match: str
    confidence: Literal["low", "moderate"]
    uncertainty: str
    requirements: list[RequirementLink] = Field(default_factory=list)
    simulation: dict | None = None
    simulation_note: str


class VideoNotFound(KeyError):
    pass


class VideoResult(BaseModel):
    id: str
    status: Literal["queued", "running", "done", "failed", "interrupted"] = "queued"
    schema_version: str = "legacy"
    created_at: float | None = None
    started_at: float | None = None
    finished_at: float | None = None
    video_sha256: str | None = None
    dataset: dict | None = None
    model_info: dict = Field(default_factory=dict)
    processing: dict = Field(default_factory=dict)
    revision_ref: dict | None = None
    tracks: list[Track] = Field(default_factory=list)
    events: list[RoadEvent] = Field(default_factory=list)
    validation: dict = Field(default_factory=dict)
    progress: float = 0.0
    error: str | None = None
    filename: str = ""
    fps: float = 0.0
    duration_s: float = 0.0
    width: int = 0
    height: int = 0
    params: VideoParams = Field(default_factory=VideoParams)
    frames: list[VideoFrame] = Field(default_factory=list)
    summary: VideoSummary | None = None
