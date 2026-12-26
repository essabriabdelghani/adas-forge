"""Longitudinal point masses. SI units internally, positive grade uphill."""
from __future__ import annotations

import math
from dataclasses import dataclass

from app.domain.simulation import GRAVITY, Scenario

KPH = 1 / 3.6
EPS = 1e-10


def force_limits(sc: Scenario) -> tuple[float, float]:
    theta = math.atan(sc.grade_pct / 100)
    grip = sc.friction_mu * sc.mass_kg * GRAVITY * math.cos(theta)
    return min(grip, sc.max_brake_force_n), GRAVITY * math.sin(theta)


def contact_time(gap: float, closing: float, relative_accel: float, duration: float) -> float | None:
    """First root of gap - closing*t - relative_accel*t²/2 on a smooth interval."""
    if gap <= EPS:
        return 0.0
    if max(closing, closing + relative_accel * duration) * duration < gap - EPS:
        return None
    disc = closing * closing + 2 * relative_accel * gap
    if disc < -EPS:
        return None
    denominator = closing + math.sqrt(max(0.0, disc))
    if denominator <= 0:
        return None
    root = 2 * gap / denominator
    return min(root, duration) if root <= duration + EPS else None


@dataclass(frozen=True, slots=True)
class Target:
    x0: float
    v0: float
    brake: float
    decel: float
    stop: float
    entry: float
    exit: float

    @classmethod
    def from_scenario(cls, sc: Scenario) -> Target:
        speed = sc.obstacle_speed_kph * KPH
        brake = sc.lead_brake_s if sc.target == "braking_vehicle" else math.inf
        entry = sc.crossing_start_s if sc.target == "pedestrian" else 0.0
        exit_time = entry + sc.crossing_width_m / sc.pedestrian_speed_mps if sc.target == "pedestrian" else math.inf
        return cls(sc.obstacle_distance_m, speed, brake, sc.lead_decel_mps2,
                   brake + speed / sc.lead_decel_mps2, entry, exit_time)

    def at(self, t: float) -> tuple[float, float, float]:
        if t < self.brake:
            return self.x0 + self.v0 * t, self.v0, 0.0
        x = self.x0 + self.v0 * self.brake
        if t >= self.stop:
            return x + self.v0**2 / (2 * self.decel), 0.0, 0.0
        elapsed = t - self.brake
        return (x + self.v0 * elapsed - self.decel * elapsed**2 / 2,
                self.v0 - self.decel * elapsed, -self.decel)

    def baseline(self, v: float, horizon: float) -> tuple[bool, float]:
        """Exact unbraked cruise against the same piecewise trajectory and occupancy."""
        end = min(self.exit, horizon)
        if self.entry > end or self.x0 < v * self.entry - EPS:
            return False, 0.0
        start = self.entry
        for boundary in (self.brake, self.stop, end):
            until = min(boundary, end)
            x, speed, acc = self.at(start)
            hit = contact_time(x - v * start, v - speed, -acc, until - start)
            if hit is not None and start + hit < self.exit - EPS:
                return True, max(0.0, v - speed - acc * hit) / KPH
            if until == end:
                break
            start = until
        return False, 0.0
