"""Évalue la logique AEB sur les clips Nexar téléchargés (data/nexar/selection.csv), sans what-if.

    python scripts/evaluate_nexar.py --detector yolox_s --fov 120

Définitions (à citer avec les chiffres) :
- collision « anticipée » : un début de freinage entre (alerte - 2 s) et l'événement ;
- « fausse alerte » : un début de freinage hors de cette fenêtre, ou n'importe lequel sur un clip normal.
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def onsets(times: list[float], states: list[str]) -> list[float]:
    return [t for i, (t, s) in enumerate(zip(times, states)) if s == "braking" and (i == 0 or states[i - 1] != "braking")]


def score_clip(starts: list[float], label: int, alert: float | None, event: float | None, early: float = 2.0) -> dict:
    if label == 0 or event is None:
        return {"anticipated": False, "false_alarms": len(starts), "lead_time_s": None}
    lo = (alert if alert is not None else event - 5) - early
    good = [t for t in starts if lo <= t <= event]
    return {"anticipated": bool(good), "false_alarms": len(starts) - len(good),
            "lead_time_s": round(event - good[0], 2) if good else None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/nexar")
    ap.add_argument("--detector", default="yolox_s")
    ap.add_argument("--fov", type=float, default=120)
    ap.add_argument("--lane", choices=["ego", "any"], default="ego")
    ap.add_argument("--confirm", type=int, default=3, help="mesures consécutives sous le seuil avant de freiner")
    a = ap.parse_args()
    from app.config import get_settings
    from app.vision.analyzer import analyze_video
    from app.vision.schemas import VideoParams
    from app.vision.service import VideoService

    sel = Path(a.data) / "selection.csv"
    if not sel.exists():
        print(f"{sel} introuvable. Lancez d'abord scripts/download_nexar_sample.py")
        return 1
    detector = VideoService(get_settings()).detector(a.detector)
    params = VideoParams(detector=a.detector, fov_deg=a.fov, lane_mode=a.lane, confirm_frames=a.confirm)
    rows = []
    with open(sel, encoding="utf-8") as fh:
        clips = list(csv.DictReader(fh))
    if not clips:
        print(f"Aucun clip dans {sel}")
        return 1
    for i, c in enumerate(clips, 1):
        res = analyze_video(Path(a.data) / c["local"], detector, params, max_seconds=60)
        starts = onsets([f.t for f in res.frames], [f.state for f in res.frames])
        num = lambda v: float(v) if v not in ("", "None") else None  # noqa: E731
        s = score_clip(starts, int(c["label"]), num(c["time_of_alert"]), num(c["time_of_event"]))
        seen = res.summary.frames_with_target / max(res.summary.frames_analyzed, 1)
        rows.append({"id": c["id"], "label": c["label"], "target_seen": round(seen, 2), **s})
        print(f"[{i}/{len(clips)}] {c['id']} {s}")
    pos = [r for r in rows if r["label"] == "1"]
    neg = [r for r in rows if r["label"] == "0"]
    leads = [r["lead_time_s"] for r in pos if r["lead_time_s"] is not None]
    text = (f"# Évaluation Nexar ({a.detector}, FOV {a.fov:g}°, voie {a.lane}, confirmation {a.confirm})\n\n"
            f"- Collisions anticipées : {len(leads)} / {len(pos)}\n"
            f"- Avance médiane : {statistics.median(leads) if leads else '–'} s\n"
            f"- Clips normaux avec au moins un freinage : {sum(1 for r in neg if r['false_alarms'])} / {len(neg)}\n"
            f"- Freinages hors fenêtre sur les clips avec collision : {sum(r['false_alarms'] for r in pos)}\n\n"
            "Petit échantillon, distances monoculaires : indicatif, pas une validation.\n")
    Path(a.data, f"summary_{a.detector}_c{a.confirm}.md").write_text(text, encoding="utf-8")
    with open(Path(a.data, f"results_{a.detector}_c{a.confirm}.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("\n" + text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
