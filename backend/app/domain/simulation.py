"""Physical inputs, time history and deterministic evidence for longitudinal AEB."""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MODEL_VERSION = "aeb-longitudinal/v2"
GRAVITY = 9.81
Outcome = Literal["collision", "stopped", "speed_matched", "non_closing", "cleared", "horizon"]
Phase = Literal["monitoring", "warning", "partial", "emergency"]


class Scenario(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid", revalidate_instances="always")

    id: str = Field("custom", min_length=1, max_length=96)
    name: str = Field("Custom", min_length=1, max_length=200)
    ego_speed_kph: float = Field(50, ge=0, le=160)
    obstacle_distance_m: float = Field(40, ge=0, le=300)
    obstacle_speed_kph: float = Field(0, ge=0, le=160)
    target: Literal["vehicle", "braking_vehicle", "pedestrian"] = "vehicle"
    lead_brake_s: float = Field(1, ge=0, le=60)
    lead_decel_mps2: float = Field(6, gt=0, le=12)
    crossing_start_s: float = Field(1, ge=0, le=60)
    crossing_width_m: float = Field(3, gt=0, le=10)
    pedestrian_speed_mps: float = Field(1.5, gt=0, le=10)
    mass_kg: float = Field(1500, ge=300, le=12000)
    friction_mu: float = Field(0.9, ge=0, le=1.5)
    grade_pct: float = Field(0, ge=-20, le=20)
    max_brake_force_n: float = Field(16000, ge=0, le=150000)
    sensor_range_m: float = Field(200, gt=0, le=500)
    sensor_latency_s: float = Field(0.1, ge=0, le=1)
    reaction_time_s: float = Field(0, ge=0, le=3)
    actuation_delay_s: float = Field(0.15, ge=0, le=1)
    pressure_rise_s: float = Field(0.2, ge=0, le=2)
    brake_decel_mps2: float = Field(8.0, ge=1, le=12)
    ttc_threshold_s: float = Field(1.6, ge=0.3, le=4)
    warning_lead_s: float = Field(1, ge=0, le=5)
    partial_lead_s: float = Field(0, ge=0, le=5)
    partial_fraction: float = Field(0.3, gt=0, lt=1)
    step_s: float = Field(0.01, ge=0.001, le=0.1)
    horizon_s: float = Field(20, ge=0.1, le=120)

    @model_validator(mode="before")
    @classmethod
    def velocity_units(cls, data):
        if isinstance(data, dict) and "ego_speed_mps" in data:
            data = data.copy()
            mps = data.pop("ego_speed_mps")
            if isinstance(mps, bool) or not isinstance(mps, (int, float)):
                raise ValueError("ego_speed_mps must be numeric")
            kph = mps * 3.6
            if "ego_speed_kph" in data and (not isinstance(data["ego_speed_kph"], (float, int))
                                           or not math.isclose(kph, data["ego_speed_kph"])):
                raise ValueError("Conflicting initial velocities")
            data["ego_speed_kph"] = kph
        return data

    @model_validator(mode="after")
    def coherent(self):
        if self.target == "pedestrian" and self.obstacle_speed_kph:
            raise ValueError("A crossing pedestrian has zero longitudinal velocity")
        if self.target == "braking_vehicle" and self.obstacle_speed_kph <= 0:
            raise ValueError("A braking lead must be moving initially")
        if self.warning_lead_s and self.partial_lead_s > self.warning_lead_s:
            raise ValueError("Warning must precede or coincide with partial braking")
        return self


class SimSample(BaseModel):
    t: float
    gap_m: float
    ego_kph: float
    obstacle_kph: float
    ttc_s: float
    braking: bool
    ego_x_m: float
    obstacle_x_m: float
    target_in_path: bool
    lateral_m: float | None
    acceleration_mps2: float
    pressure: float
    brake_force_n: float
    phase: Phase


class PhysicsCheck(BaseModel):
    rule: str
    passed: bool


class Metrics(BaseModel):
    initial_speed_mps: float
    initial_speed_kph: float
    detection_s: float | None
    detection_ttc_s: float | None
    warning_s: float | None
    partial_request_s: float | None
    emergency_request_s: float | None
    brake_onset_s: float | None
    brake_response_s: float | None
    peak_decel_mps2: float
    available_brake_force_n: float
    peak_brake_force_n: float
    min_gap_m: float
    remaining_gap_m: float
    distance_m: float
    braking_distance_m: float
    stopping_distance_m: float | None
    stopping_time_s: float | None
    duration_s: float
    final_speed_kph: float
    baseline_collision: bool
    baseline_impact_kph: float
    impact_reduction_kph: float | None
    effectiveness_pct: float | None


class SimResult(BaseModel):
    scenario: Scenario
    simulator: str = MODEL_VERSION
    gravity_mps2: float = GRAVITY
    step_s: float
    horizon_s: float
    sample_every_s: float
    outcome: Outcome
    collided: bool
    impact_speed_kph: float
    min_ttc_s: float
    brake_start_s: float | None
    passed: bool
    metrics: Metrics
    checks: list[PhysicsCheck]
    samples: list[SimSample]
