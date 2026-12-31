"""Évalue la logique AEB sur les clips Nexar téléchargés (data/nexar/selection.csv), sans what-if.

    python scripts/evaluate_nexar.py --detector yolox_tiny --fov 120 --out evaluations/new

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


from app.paths import inside  # noqa: E402
from app.vision.validation import onsets, score_clip  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/nexar")
    ap.add_argument("--out", type=Path, required=True, help="New directory outside the input archive")
    ap.add_argument("--detector", default="yolox_tiny")
    ap.add_argument("--fov", type=float, default=120)
    ap.add_argument("--lane", choices=["ego", "any"], default="ego")
    ap.add_argument("--confirm", type=int, default=3, help="mesures consécutives sous le seuil avant de freiner")
    a = ap.parse_args()
    from app.vision.detector import YoloxDetector
    from app.vision.registry import DETECTORS
    from app.vision.provenance import nexar_index
    from app.vision.analyzer import analyze_video
    from app.vision.schemas import VideoParams

    root = inside(a.data)
    if a.out.resolve().is_relative_to(root) or a.out.exists():
        ap.error("Choose a new output directory outside the dataset.")
    if a.detector not in DETECTORS:
        ap.error("Unknown detector")
    detector = YoloxDetector(root.parent / "models" / DETECTORS[a.detector]["file"])
    params = VideoParams(detector=a.detector, fov_deg=a.fov, lane_mode=a.lane, confirm_frames=a.confirm)
    rows = []
    clips = nexar_index(root.parent, directory=root.name)
    for i, c in enumerate(clips.values(), 1):
        res = analyze_video(root / c["file"], detector, params, max_seconds=60)
        if res.processing["truncated"]:
            raise ValueError("Cannot score a partial clip.")
        starts = onsets([f.t for f in res.frames], [f.state for f in res.frames])
        s = score_clip(starts, c["label"], c["alert_s"], c["event_s"])
        seen = res.summary.frames_with_target / max(res.summary.frames_analyzed, 1)
        rows.append({"id": c["clip_id"], "label": c["label"], "target_seen": round(seen, 2), **s})
        print(f"[{i}/{len(clips)}] {c['clip_id']} {s}")
    pos = [r for r in rows if r["label"] == 1]
    neg = [r for r in rows if r["label"] == 0]
    leads = [r["lead_time_s"] for r in pos if r["lead_time_s"] is not None]
    text = (f"# Évaluation Nexar ({a.detector}, FOV {a.fov:g}°, voie {a.lane}, confirmation {a.confirm})\n\n"
            f"- Collisions anticipées : {len(leads)} / {len(pos)}\n"
            f"- Avance médiane : {statistics.median(leads) if leads else '–'} s\n"
            f"- Clips normaux avec au moins un freinage : {sum(1 for r in neg if r['false_alarms'])} / {len(neg)}\n"
            f"- Freinages hors fenêtre sur les clips avec collision : {sum(r['false_alarms'] for r in pos)}\n\n"
            "Petit échantillon, distances monoculaires : indicatif, pas une validation.\n")
    a.out.mkdir(exist_ok=False, parents=True)
    (a.out / f"summary_{a.detector}_c{a.confirm}.md").write_text(text, encoding="utf-8")
    with open(a.out / f"results_{a.detector}_c{a.confirm}.csv", "x", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("\n" + text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
