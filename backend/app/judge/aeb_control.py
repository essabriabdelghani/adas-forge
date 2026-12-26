"""Range-gated perception and latched TTC stages, independent of vehicle integration."""
from __future__ import annotations

import math
from dataclasses import dataclass

from app.domain.simulation import Phase, Scenario
from app.judge.dynamics import EPS


def ttc(gap: float, closing: float) -> float:
    return max(0.0, gap) / closing if closing > EPS else math.inf


@dataclass(slots=True)
class Controller:
    sc: Scenario
    detection: float = math.inf
    detection_ttc: float = math.inf
    warning: float = math.inf
    partial: float = math.inf
    emergency: float = math.inf
    partial_on: float = math.inf
    emergency_on: float = math.inf

    def observe(self, t: float, gap: float, closing: float, exit_time: float) -> None:
        """A capture schedules its delivery. A delayed command cannot act before it arrives."""
        sc = self.sc
        if gap > sc.sensor_range_m + EPS or self.emergency < math.inf:
            return
        time_left = ttc(gap, closing)
        if self.detection == math.inf:
            self.detection, self.detection_ttc = t, time_left
        if t + time_left >= exit_time - EPS:
            return  # no closing, or pedestrian clears before the projected arrival
        delivered = t + sc.sensor_latency_s
        request = delivered + sc.reaction_time_s
        if sc.warning_lead_s and time_left < sc.ttc_threshold_s + sc.warning_lead_s - EPS:
            self.warning = min(self.warning, delivered)
        if time_left < sc.ttc_threshold_s - EPS:
            self.emergency = request
            self.emergency_on = request + sc.actuation_delay_s
        elif sc.partial_lead_s and time_left < sc.ttc_threshold_s + sc.partial_lead_s - EPS:
            self.partial = min(self.partial, request)
            self.partial_on = self.partial + sc.actuation_delay_s

    def phase(self, t: float) -> Phase:
        if t + EPS >= self.emergency:
            return "emergency"
        if t + EPS >= self.partial:
            return "partial"
        return "warning" if t + EPS >= self.warning else "monitoring"

    def pressure(self, t: float) -> float:
        """Fraction of requested full brake effort. Continue from any partial pressure."""
        rise = self.sc.pressure_rise_s
        partial = 0.0
        if t + EPS >= self.partial_on:
            partial = min(self.sc.partial_fraction, (min(t, self.emergency_on) - self.partial_on) / rise
                          if rise else self.sc.partial_fraction)
        if t + EPS >= self.emergency_on:
            return min(1.0, partial + max(0.0, t - self.emergency_on) / rise) if rise else 1.0
        return max(0.0, partial)

    def boundaries(self) -> tuple[float, ...]:
        rise = self.sc.pressure_rise_s
        plateau = self.partial_on + self.sc.partial_fraction * rise
        full = self.emergency_on
        if math.isfinite(full):
            full += (1 - self.pressure(full)) * rise
        return self.warning, self.partial, self.emergency, self.partial_on, plateau, self.emergency_on, full
