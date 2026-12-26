"""Contrats de données de la simulation par vidéo (coordonnées normalisées 0..1 : indépendantes de la résolution)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Detection(BaseModel):
    label: str
    score: float
    x: float  # coin haut-gauche
    y: float
    w: float
    h: float


class VideoFrame(BaseModel):
    t: float
    detections: list[Detection] = Field(default_factory=list)
    lead: int | None = None  # index dans `detections` du véhicule cible
    distance_m: float | None = None
    closing_mps: float | None = None
    ttc_s: float | None = None
    state: Literal["clear", "warning", "braking"] = "clear"


class VideoParams(BaseModel):
    ego_speed_kph: float = Field(50, ge=5, le=160)
    fov_deg: float = Field(90, ge=40, le=160)  # champ de vision horizontal de la caméra
    lane_mode: Literal["ego", "any"] = "ego"  # ego = seulement la voie du véhicule ; any = le véhicule le plus proche devant
    quality: Literal["fast", "accurate"] = "fast"  # accurate = modèle plus gros, meilleur sur les véhicules petits ou lointains
    detector: Literal["yolox_nano", "yolox_tiny", "yolox_s", "yolox_m"] | None = None  # None : déduit de quality
    confirm_frames: int = Field(3, ge=1, le=10)  # mesures consécutives sous le seuil avant de freiner
    closing_offset_kph: float = Field(0, ge=0, le=80)  # what-if : « et si on roulait X km/h plus vite que ce véhicule ? »
    ttc_threshold_s: float = Field(1.6, ge=0.3, le=4)
    sensor_latency_s: float = Field(0.1, ge=0, le=1)
    actuation_delay_s: float = Field(0.15, ge=0, le=1)
    brake_decel_mps2: float = Field(8.0, ge=1, le=12)


class VideoSummary(BaseModel):
    frames_analyzed: int
    frames_with_target: int
    frames_with_detections: int = 0
    labels: dict[str, int] = Field(default_factory=dict)
    min_ttc_s: float | None
    first_brake_s: float | None
    distance_at_brake_m: float | None
    ttc_at_brake_s: float | None
    what_if: dict | None = None  # résultat du simulateur physique à partir des conditions mesurées
    notes: list[str] = Field(default_factory=list)


class VideoResult(BaseModel):
    id: str
    status: Literal["queued", "running", "done", "failed"] = "queued"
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
