"""Étape 5 — Extrait des exigences (texte) les paramètres du simulateur, en prenant le PIRE CAS autorisé.

Idée : un système qui respecte les exigences peut freiner plus tôt ou mieux que demandé, jamais moins bien.
On simule donc le système le plus faible qui reste conforme :
  seuil de freinage = le plus tardif autorisé (max des seuils TTC), décélération = la plus faible (min),
  délais et latences = les plus longs (max). Si une valeur manque, on prend un défaut et on le signale.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.domain.models import BlockKind, Requirement, SystemModel

_NUM = r"(\d+(?:[.,]\d+)?)"
_TTC = re.compile(r"time[- ]to[- ]collision[^.\d]{0,30}?(?:below|under|less than|lower than|≤|<=|<)\s*" + _NUM + r"\s*s\b", re.I)
_DECEL = re.compile(r"decelerat\w*[^.\d]{0,40}?" + _NUM + r"\s*m/s", re.I)
_TIME = re.compile(r"(?:latency|within|delay|response time|at most|no more than|not (?:greater|more|longer) than)[^.\d]{0,30}?"
                   + _NUM + r"\s*(ms|s)\b(?!/)", re.I)

DEFAULTS = {"ttc_threshold_s": 1.6, "sensor_latency_s": 0.1, "actuation_delay_s": 0.15, "brake_decel_mps2": 8.0}


@dataclass
class Extracted:
    params: dict[str, float]
    sources: dict[str, list[str]] = field(default_factory=dict)
    assumed: list[str] = field(default_factory=list)


def _f(x: str) -> float:
    return float(x.replace(",", "."))


def _seconds(text: str) -> float | None:
    m = _TIME.search(text)
    if not m:
        return None
    v = _f(m.group(1))
    return v / 1000 if m.group(2).lower() == "ms" else v


def extract_worst_case(reqs: list[Requirement], model: SystemModel) -> Extracted:
    ttc, decel, delay, sensor = [], [], [], []
    ctrl: dict[str, tuple[float, str]] = {}  # bloc contrôleur -> (délai max, exigence)
    for r in reqs:
        kinds = {b.kind for bid in r.block_ids if (b := model.block(bid))}
        t = _TTC.search(r.text)
        if t and BlockKind.controller in kinds:
            ttc.append((r.id, _f(t.group(1))))
        rest = _TTC.sub(" ", r.text)  # évite de confondre le seuil TTC avec un délai
        secs = _seconds(rest)
        if BlockKind.actuator in kinds:
            d = _DECEL.search(rest)
            if d:
                decel.append((r.id, _f(d.group(1))))
            if secs is not None:
                delay.append((r.id, secs))
        if BlockKind.sensor in kinds and secs is not None:
            sensor.append((r.id, secs))
        if BlockKind.controller in kinds and secs is not None:
            for bid in r.block_ids:
                b = model.block(bid)
                if b and b.kind == BlockKind.controller and secs > ctrl.get(bid, (0, ""))[0]:
                    ctrl[bid] = (secs, r.id)

    params, sources, assumed = {}, {}, []

    def pick(name: str, items: list[tuple[str, float]], fn):
        if items:
            params[name], sources[name] = fn(v for _, v in items), [i for i, _ in items]
        else:
            params[name], sources[name] = DEFAULTS[name], []
            assumed.append(name)

    pick("ttc_threshold_s", ttc, max)
    pick("brake_decel_mps2", decel, min)
    pick("actuation_delay_s", delay, max)
    chain = [(i, v) for i, v in sensor] + [(rid, v) for v, rid in ctrl.values()]
    if sensor or ctrl:  # latence bout en bout = pire capteur + somme des temps de décision
        params["sensor_latency_s"] = round((max((v for _, v in sensor), default=0.0)) + sum(v for v, _ in ctrl.values()), 4)
        sources["sensor_latency_s"] = sorted({i for i, _ in chain})
    else:
        params["sensor_latency_s"], sources["sensor_latency_s"] = DEFAULTS["sensor_latency_s"], []
        assumed.append("sensor_latency_s")
    return Extracted(params, sources, assumed)
