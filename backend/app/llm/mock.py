"""Provider hors-ligne déterministe : la démo et les tests tournent sans clé API ni réseau."""
from __future__ import annotations

import re

from app.judge.mermaid_parser import infer_kind


def mock_response(task: str, ctx: dict) -> dict:
    if task == "classify_blocks":
        return {"blocks": [{"id": b["id"], "kind": b["kind"] if b["kind"] != "other" else infer_kind(b["label"]).value,
                            "description": f"{b['label']} ({b['kind']})"} for b in ctx["blocks"]]}
    if task == "draft_requirements":
        return {"requirements": _draft(ctx)}
    raise ValueError(f"mock: unknown task {task}")


def _draft(ctx: dict) -> list[dict]:
    blocks, raw = ctx["blocks"], (ctx.get("feedback") or "")
    m = re.search(r"SUGGESTED_TTC_S=([\d.]+)", raw)
    ttc = float(m.group(1)) if m else 1.6  # la simulation a corrigé le seuil
    feedback = re.sub(r"VERIFICATION FAILED:.*?SUGGESTED_TTC_S=[\d.]+", "", raw).strip(" |")
    learned = " ".join(m["text"] for m in ctx.get("memories", []) if m["kind"] in ("procedural", "episodic"))
    want_false = "false" in (feedback + " " + learned).lower()
    reqs: list[dict] = []

    def add(text, bid, asil, ver, why):
        reqs.append({"id": f"REQ-{len(reqs) + 1:03d}", "text": text, "block_ids": [bid], "asil": asil,
                     "verification": ver, "rationale": why})

    first_controller = True
    for b in blocks:
        k, name = b["kind"], b["label"]
        if k == "sensor":
            add(f"The {name} shall detect a stationary vehicle at a range of at least 80 m with an end-to-end latency of at most 100 ms.", b["id"], "B", "test", "Perception range and latency drive the braking trigger.")
        elif k == "controller" and "fusion" in name.lower():
            add(f"The {name} shall output a fused object list at a rate of at least 20 Hz.", b["id"], "B", "test", "Stable update rate keeps TTC estimates consistent.")
        elif k == "controller":
            add(f"The {name} shall request emergency braking when the time-to-collision is below {ttc:.1f} s and the closing speed is positive.", b["id"], "C", "simulation", "Candidate TTC threshold for simulation.")
            if want_false and first_controller:
                add(f"The {name} shall not request emergency braking when no obstacle is confirmed in the ego path for at least 3 consecutive cycles.", b["id"], "C", "simulation", "Covers false activation (learned from past reviews).")
            first_controller = False
        elif k == "actuator":
            add(f"The {name} shall begin braking within 150 ms and achieve a deceleration of at least 8 m/s² within 350 ms after receiving a braking request.", b["id"], "C", "simulation", "Both limits run from the request. The model allows 200 ms for pressure buildup.")
        elif k == "hmi":
            add(f"The {name} shall warn the driver at least 0.8 s before the emergency braking request.", b["id"], "A", "simulation", "Gives the driver a chance to react first.")
    for observation in ctx.get("observations", []):
        for req in reqs:
            if "time-to-collision" in req["text"]:
                req["rationale"] += (
                    f" Review {observation['source']}: {observation['anticipated']}/{observation['collisions']} "
                    f"anticipated, alarms on {observation['normal_with_alarm']}/{observation['normal']} normal clips.")
    if feedback:
        for r in reqs:
            r["rationale"] += f" Reviewed after feedback: {feedback[:80]}"
    return reqs
