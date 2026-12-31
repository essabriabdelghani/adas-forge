"""Build an "AEB applied" video from the original frames. A modeled reconstruction, never evidence.

The unbraked approach is described by one contact time and one constant closing speed. The same
longitudinal solver as the acceptance suite brakes from that approach with the analysis settings.
Each output image is the original frame seen at the modeled gap, so the picture slows down with the
car and stops where the car stops. No image is generated or interpolated.
"""
from __future__ import annotations

from bisect import bisect_right
from contextlib import closing
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np

from app.domain.models import Scenario
from app.domain.simulation import SimResult
from app.judge.aeb_sim import simulate
from app.vision.frames import samples
from app.vision.schemas import VideoResult

SCHEMA = "aeb-video/v1"
STEP_S = 0.01
HOLD_S = 2.5            # keep the final image long enough to read the outcome
MIN_CLOSURE_MPS = 2.0   # a slower measured approach cannot explain an impact on its own
MATCH_S = 1.0           # a measured target must reach contact this close to the stated impact
MIN_JOLT_PX = 0.05      # vertical shake on the 256 px wide image, below this there is nothing to suggest
CLEAR_JOLT_PX = 0.5
JOLT_RATIO = 1.5        # strongest camera jolt against the next one elsewhere in the clip
FONT = cv2.FONT_HERSHEY_SIMPLEX
DARK, LIGHT = (35, 24, 15), (245, 242, 232)
COLORS = {"monitoring": (166, 220, 70), "warning": (45, 187, 255), "braking": (80, 90, 255),
          "avoided": (110, 200, 60), "collision": (60, 60, 235)}


def jolts(path: Path, seconds: float, progress=lambda t: None) -> tuple[np.ndarray, np.ndarray]:
    """Vertical camera shake between consecutive small gray images, on the presentation clock."""
    times, shifts = [], []
    previous = first = None
    window = cv2.createHanningWindow((256, 110), cv2.CV_32F)
    with av.open(str(path), options={"protocol_whitelist": "file"}) as container:
        stream = container.streams.video[0]
        stream.thread_count = 2
        for frame in container.decode(stream):
            first = frame.pts if first is None else first
            t = float((frame.pts - first) * stream.time_base)
            if t >= seconds:
                break
            # Skip the lowest rows. They usually show the bonnet or dashboard.
            image = frame.reformat(256, 144, "gray").to_ndarray()[:110].astype(np.float32)
            if previous is not None:
                (_, dy), _ = cv2.phaseCorrelate(previous, image, window)
                times.append(t)
                shifts.append(dy)
                if len(times) % 30 == 0:
                    progress(t)
            previous = image
    return np.array(times), np.array(shifts)


def impact_candidates(times: np.ndarray, shifts: np.ndarray) -> tuple[list[float], bool]:
    """Up to three jolt onsets, strongest first, and whether the first clearly stands out.

    A jolt is a hint, not a collision detector: speed bumps produce one too, and a soft impact may not.
    """
    if len(shifts) < 30:
        return [], False
    score = np.convolve(np.abs(np.diff(shifts)).clip(0, 40), np.ones(5) / 5, "same")
    at, left = times[1:], score.copy()
    onsets, peaks = [], []
    for _ in range(3):
        peak = int(np.argmax(left))
        if left[peak] < MIN_JOLT_PX:
            break
        start = peak
        while start and at[peak] - at[start - 1] <= 0.6 and score[start - 1] >= 0.3 * score[peak]:
            start -= 1
        onsets.append(round(float(at[start]), 2))
        peaks.append(float(left[peak]))
        left[np.abs(at - at[peak]) <= 1] = 0
    runner_up = peaks[1] if len(peaks) > 1 else 0.0
    return onsets, bool(peaks) and peaks[0] >= max(CLEAR_JOLT_PX, JOLT_RATIO * runner_up)


def closing_speed(result: VideoResult, contact_s: float) -> tuple[float, str]:
    """Use the tracked vehicle only if its own approach leads to the stated impact."""
    ego = result.params.ego_speed_kph / 3.6
    for row in reversed(result.frames):
        speed = row.visual_closing_mps
        if (contact_s - 1.5 <= row.t <= contact_s and row.distance_m is not None and speed is not None
                and speed >= MIN_CLOSURE_MPS and abs(row.t + row.distance_m / speed - contact_s) <= MATCH_S):
            return min(speed, ego), "tracked_vehicle"
    return ego, "stationary_obstacle"


class Plan:
    """One modeled braking case and its mapping back to the original footage."""

    def __init__(self, result: VideoResult, contact_s: float, contact_source: str):
        p = result.params
        # Footage that starts inside the braking window would show an AEB that reacts too late by construction.
        earliest = round(p.ttc_threshold_s + p.sensor_latency_s, 3)
        if not earliest <= contact_s <= result.duration_s:
            raise ValueError(f"The impact must lie between {earliest:g} s and {result.duration_s:.2f} s of the analyzed footage.")
        self.contact_s, self.contact_source = contact_s, contact_source
        self.closure, self.basis = closing_speed(result, contact_s)
        self.ego_kph = p.ego_speed_kph
        # Start before the warning threshold so that every stage follows from the solver.
        lead = p.ttc_threshold_s + Scenario.model_fields["warning_lead_s"].default + 0.5
        self.start_s = max(0.0, contact_s - lead)
        scenario = Scenario(
            id="custom", name="Video with AEB", ego_speed_kph=p.ego_speed_kph,
            obstacle_speed_kph=max(0.0, round(p.ego_speed_kph - 3.6 * self.closure, 6)),
            obstacle_distance_m=self.closure * (contact_s - self.start_s),
            ttc_threshold_s=p.ttc_threshold_s, sensor_range_m=p.sensor_range_m,
            sensor_latency_s=p.sensor_latency_s, actuation_delay_s=p.actuation_delay_s,
            pressure_rise_s=p.pressure_rise_s, brake_decel_mps2=p.brake_decel_mps2)
        self.sim: SimResult = simulate(scenario, dt=STEP_S, sample_every=STEP_S)
        if self.sim.outcome not in ("collision", "stopped", "speed_matched"):
            raise ValueError("The braking model did not reach a conclusive outcome for these settings.")
        rows = self.sim.samples
        self._t = [self.start_s + s.t for s in rows]
        self._gap = [s.gap_m for s in rows]
        self._speed = [s.ego_kph for s in rows]
        m = self.sim.metrics
        clock = lambda v: None if v is None else round(self.start_s + v, 4)
        self.warning_s, self.request_s = clock(m.warning_s), clock(m.emergency_request_s)
        self.onset_s, self.end_s = clock(m.brake_onset_s), self._t[-1]
        self.collided = self.sim.collided

    def _at(self, values, t):
        i = bisect_right(self._t, t)
        if i == 0:
            return values[0]
        if i == len(values):
            return values[-1]
        a, b = self._t[i - 1], self._t[i]
        return values[i - 1] + (values[i] - values[i - 1]) * (t - a) / (b - a)

    def gap(self, t: float) -> float:
        return self.closure * (self.contact_s - t) if t <= self.start_s else self._at(self._gap, t)

    def speed_kph(self, t: float) -> float:
        return self.ego_kph if t <= self.start_s else self._at(self._speed, t)

    def source_time(self, t: float) -> float:
        """Original clip time that shows the modeled gap. Never later than the output clock."""
        return min(t, self.contact_s - self.gap(t) / self.closure)

    def state(self, t: float) -> str:
        if t >= self.end_s - 1e-9:
            return "collision" if self.collided else "avoided"
        if self.onset_s is not None and t >= self.onset_s:
            return "braking"
        if self.warning_s is not None and t >= self.warning_s:
            return "warning"
        return "monitoring"

    def summary(self, result: VideoResult) -> dict:
        m = self.sim.metrics
        seen = [q["at_s"] for q in result.validation.get("requests", [])
                if self.contact_s - 5 <= q["at_s"] <= self.contact_s]
        return {
            "schema": SCHEMA, "simulator": self.sim.simulator, "contact_s": round(self.contact_s, 4),
            "contact_source": self.contact_source, "closing_basis": self.basis,
            "closing_mps": round(self.closure, 4), "scenario": self.sim.scenario.model_dump(mode="json"),
            "warning_s": self.warning_s, "request_s": self.request_s, "brake_onset_s": self.onset_s,
            "end_s": round(self.end_s, 4), "outcome": self.sim.outcome, "collided": self.collided,
            "impact_speed_kph": self.sim.impact_speed_kph, "unbraked_impact_kph": round(self.closure * 3.6, 3),
            "remaining_gap_m": m.remaining_gap_m, "final_speed_kph": m.final_speed_kph,
            "last_source_s": round(self.source_time(self.end_s), 4),
            # What the recorded detections achieved on their own, for an honest comparison.
            "camera_request_s": seen[0] if seen else None,
        }


def _text(out, text, y, scale, color, weight=1, right=14):
    """Shrink a line that would not fit on a narrow image."""
    room, size = out.shape[1] - 14 - right, cv2.getTextSize(text, FONT, scale, weight)[0][0]
    cv2.putText(out, text, (14, y), FONT, scale * min(1, room / size), color, weight, cv2.LINE_AA)


def _caption(image, plan: Plan, t: float):
    h, w = image.shape[:2]
    scale = min(1280 / w, 1280 / h, max(1, 640 / w))
    width, height = max(2, round(w * scale / 2) * 2), max(2, round(h * scale / 2) * 2)
    scene = cv2.resize(image, (width, height)) if (width, height) != (w, h) else image.copy()
    state = plan.state(t)
    color = COLORS[state]
    if state == "avoided":
        title = "STOPPED - NO COLLISION" if plan.sim.outcome == "stopped" else "SPEED MATCHED - NO COLLISION"
    else:
        title = {"collision": f"COLLISION AT {plan.sim.impact_speed_kph:.0f} km/h", "braking": "AEB BRAKING",
                 "warning": "WARNING", "monitoring": "MONITORING"}[state]
    if state in ("braking", "avoided", "collision"):
        cv2.rectangle(scene, (3, 3), (width - 4, height - 4), color, 6)
    pad = max(0, (640 - width) // 2)
    out = cv2.copyMakeBorder(scene, 0, 98, pad, pad, cv2.BORDER_CONSTANT, value=DARK)
    cv2.rectangle(out, (0, height), (out.shape[1], height + 3), color, -1)
    _text(out, f"SIMULATED AEB   /   {title}", height + 28, .61, color, 2, right=110)
    cv2.putText(out, f"{t:.2f} s", (out.shape[1] - 95, height + 28), FONT, .54, LIGHT, 1, cv2.LINE_AA)
    original = (f"Original: impact at {plan.contact_s:.2f} s" if t < plan.contact_s
                else f"Original: impact happened at {plan.contact_s:.2f} s")
    _text(out, f"Speed {plan.speed_kph(t):.0f} km/h    Modeled gap {plan.gap(t):.1f} m    {original}", height + 56, .49, LIGHT)
    target = "tracked vehicle" if plan.basis == "tracked_vehicle" else "stationary obstacle"
    _text(out, f"Original frames, new timing. Assumes {plan.ego_kph:g} km/h, {target}, ideal detection",
          height + 82, .46, LIGHT)
    return out


def render(path: Path, target: Path, fps: float, seconds: float, plan: Plan, progress) -> dict:
    """Single forward pass over the source. Frames at or after an avoided impact are never shown."""
    rate = Fraction(min(30.0, fps)).limit_denominator(1001)
    total = int((plan.end_s + HOLD_S) * rate) + 1
    last_shown = 0.0
    with closing(samples(path, seconds, 30, {})) as source, \
            av.open(str(target), "w", format="mp4", options={"movflags": "+faststart"}) as output:
        stream = output.add_stream("libx264", rate=rate, options={"preset": "veryfast", "crf": "20"})
        stream.pix_fmt = "yuv420p"
        stream.codec_context.thread_count = 2
        current = next(source)
        following = next(source, None)
        for k in range(total):
            t = float(k / rate)
            wanted = plan.source_time(min(t, plan.end_s))
            while following is not None and following[1] <= wanted + 1e-6:
                current, following = following, next(source, None)
            last_shown = current[1]
            if not plan.collided and last_shown >= plan.contact_s:
                raise ValueError("The reconstruction reached the original impact.")
            view = _caption(current[2], plan, t)
            if k == 0:
                stream.height, stream.width = view.shape[:2]
            output.mux(stream.encode(av.VideoFrame.from_ndarray(view, format="bgr24")))
            if k % 10 == 0:
                progress(k / total)
        output.mux(stream.encode(None))
    with av.open(str(target)) as check:
        video = check.streams.video[0]
        frames = sum(1 for p in check.demux(video) if p.pts is not None)
        if frames != total or video.codec_context.name != "h264":
            raise ValueError("The encoded reconstruction is incomplete.")
        return {"codec": "h264", "frames": frames, "width": video.width, "height": video.height,
                "duration_s": float(total / rate), "bytes": target.stat().st_size, "audio": False,
                "last_source_s": last_shown}
