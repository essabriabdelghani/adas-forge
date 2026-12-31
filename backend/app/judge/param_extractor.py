"""Parse only complete, block-specific AEB clauses. Never infer a value from a substring."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from app.domain.models import Block, BlockKind, Requirement, SystemModel

DEFAULTS = {"ttc_threshold_s": 1.6, "sensor_latency_s": 0.1, "actuation_delay_s": 0.15, "brake_decel_mps2": 8.0}
# Fastest pressure buildup the brake model supports. A requirement may allow a slower one.
FASTEST_RISE_S = 0.2
_NUMBER = r"([0-9]+(?:[.,][0-9]+)?)"
_TIME = _NUMBER + r"\s*(?-i:(ms|s))"
_ACCELERATION = _NUMBER + r"\s*(?-i:m/s(?:²|\^2|2))"


def is_aeb_controller(block: Block) -> bool:
    return block.kind == BlockKind.controller and bool(
        re.search(r"\bAEB\b|\bautomatic emergency braking\b", f"{block.id} {block.label}", re.I))


@dataclass(frozen=True)
class Clause:
    kind: str
    values: tuple[float, ...]


def _number(value: str) -> float:
    return float(value.replace(",", "."))


def _seconds(value: str, unit: str) -> float:
    return _number(value) / (1000 if unit == "ms" else 1)


def parse_clause(req: Requirement, model: SystemModel) -> Clause | None:
    if len(req.block_ids) != 1 or not (block := model.block(req.block_ids[0])):
        return None
    text = " ".join(req.text.split())
    prefix = rf"The {re.escape(' '.join(block.label.split()))} shall "

    def match(pattern: str):
        return re.fullmatch(prefix + pattern + r"\.?", text, re.I)

    clause = None
    if is_aeb_controller(block):
        m = match(r"request (?:emergency )?braking when the time-to-collision is below "
                  + _TIME + r"(?: and the closing speed is positive)?")
        if m:
            clause = Clause("trigger", (_seconds(*m.groups()),))
        elif m := match(r"not request emergency braking when no obstacle is confirmed in the ego path "
                        r"for at least ([1-9][0-9]*) consecutive cycles"):
            clause = Clause("inhibit", (_number(m[1]),))
    elif block.kind == BlockKind.sensor:
        m = match(r"detect (?:a stationary vehicle at a range of at least|objects up to) "
                  + _NUMBER + r"\s*(?-i:m) with an end-to-end latency of at most " + _TIME)
        if m:
            clause = Clause("sensor", (_number(m[1]), _seconds(m[2], m[3])))
    elif block.kind == BlockKind.controller:
        if m := match(r"output a fused object list at a rate of at least " + _NUMBER + r"\s*(?-i:Hz)"):
            clause = Clause("rate", (_number(m[1]),))
        elif m := match(r"output the object list within " + _TIME + r" after the radar message"):
            clause = Clause("processing", (_seconds(*m.groups()),))
    elif block.kind == BlockKind.actuator:
        m = match(r"begin braking within " + _TIME + r" and achieve a deceleration of at least "
                  + _ACCELERATION + r" within " + _TIME + r" after receiving a braking request")
        if m:
            clause = Clause("actuator", (_seconds(m[1], m[2]), _number(m[3]), _seconds(m[4], m[5])))
    elif block.kind == BlockKind.hmi:
        if m := match(r"warn the driver at least " + _TIME + r" before the emergency braking request"):
            clause = Clause("warning", (_seconds(*m.groups()),))
    if clause and all(math.isfinite(x) for x in clause.values):
        return clause
    return None


@dataclass
class Extracted:
    params: dict[str, float] = field(default_factory=dict)
    sources: dict[str, list[str]] = field(default_factory=dict)
    assumed: list[str] = field(default_factory=list)


def extract_worst_case(reqs: list[Requirement], model: SystemModel) -> Extracted:
    """Aggregate parallel sensors and serial controller delays in the supported AEB profile."""
    ttc, decel, delay, rise, sensor, ranges = [], [], [], [], [], []
    ctrl: dict[str, tuple[float, str]] = {}
    for r in reqs:
        clause = parse_clause(r, model)
        if not clause:
            continue
        v = clause.values
        if clause.kind == "trigger":
            ttc.append((r.id, v[0]))
        elif clause.kind == "actuator":
            delay.append((r.id, v[0]))
            decel.append((r.id, v[1]))
            rise.append((r.id, round(v[2] - v[0], 9)))
        elif clause.kind == "sensor":
            ranges.append((r.id, v[0]))
            sensor.append((r.id, v[1]))
        elif clause.kind == "processing":
            bid = r.block_ids[0]
            if bid not in ctrl or v[0] > ctrl[bid][0]:
                ctrl[bid] = (v[0], r.id)

    ex = Extracted()

    def pick(name: str, items: list[tuple[str, float]], fn):
        ex.sources[name] = [i for i, _ in items]
        if items:
            ex.params[name] = fn(v for _, v in items)
        else:
            ex.params[name] = DEFAULTS[name]
            ex.assumed.append(name)

    pick("ttc_threshold_s", ttc, max)
    pick("brake_decel_mps2", decel, min)
    pick("actuation_delay_s", delay, max)
    if rise:
        # Simulate the slowest compliant buildup, so a loose deadline cannot borrow a fast brake.
        pick("pressure_rise_s", rise, lambda values: max(FASTEST_RISE_S, *values))
    if ranges:
        pick("sensor_range_m", ranges, min)
    pick("sensor_latency_s", sensor, max)
    if ctrl:
        ex.params["sensor_latency_s"] = round(ex.params["sensor_latency_s"] + sum(v for v, _ in ctrl.values()), 9)
        ex.sources["sensor_latency_s"].extend(rid for _, rid in ctrl.values())
    return ex
