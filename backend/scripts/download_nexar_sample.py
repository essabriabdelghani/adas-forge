"""Télécharge un PETIT échantillon du dataset Nexar Collision Prediction depuis Hugging Face.

Contenu téléchargé : le fichier CSV d'annotations + N vidéos positives (collision ou quasi-collision)
+ N vidéos négatives (conduite normale). Rien d'autre : le dataset complet est beaucoup plus lourd.

Usage :
    pip install huggingface_hub
    python scripts/download_nexar_sample.py --list                 # voir la structure du dépôt (rien n'est téléchargé)
    python scripts/download_nexar_sample.py --pos 20 --neg 10      # télécharger l'échantillon dans data/nexar/

Si le dépôt demande une connexion : créez un token sur huggingface.co/settings/tokens, acceptez les conditions
du dataset sur sa page, puis lancez  `huggingface-cli login`  (ou `hf auth login`) et relancez ce script.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.paths import inside  # noqa: E402

REPO = "nexar-ai/nexar_collision_prediction"
EMPTY = {"", "nan", "none", "null"}


def _present(value) -> bool:
    return value is not None and str(value).strip().lower() not in EMPTY


def _num(value) -> float | None:
    try:
        return float(value) if _present(value) else None
    except ValueError:
        return None


def clip_stem(row: dict) -> str | None:
    """Identifiant de la vidéo : 'id' (éventuellement « 1.0 » → 00001) ou nom de fichier."""
    for key in ("id", "file_name", "video", "path"):
        v = row.get(key)
        if _present(v):
            try:
                return f"{int(float(v)):05d}"
            except ValueError:
                return Path(str(v)).stem
    return None


def choose(files: list[str], rows: list[dict], n_pos: int, n_neg: int, min_alert: float = 5.0) -> list[dict]:
    """Choisit les clips (fonction pure, testable sans réseau)."""
    videos = {Path(f).stem: f for f in files if f.lower().endswith(".mp4")}
    pos, neg = [], []
    for r in rows:
        stem = clip_stem(r)
        if stem not in videos:
            continue
        event, alert = _num(r.get("time_of_event")), _num(r.get("time_of_alert"))
        item = {"id": stem, "path": videos[stem], "time_of_alert": alert, "time_of_event": event,
                "scene": r.get("scene", ""), "weather": r.get("weather", ""), "light": r.get("light_conditions", "")}
        if event is not None:
            if alert is None or alert >= min_alert:  # on garde du contexte avant l'alerte
                pos.append({**item, "label": 1})
        else:
            neg.append({**item, "label": 0})
    pos.sort(key=lambda x: x["id"])
    neg.sort(key=lambda x: x["id"])
    return pos[:n_pos] + neg[:n_neg]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--out", default="data/nexar")
    ap.add_argument("--pos", type=int, default=20)
    ap.add_argument("--neg", type=int, default=10)
    ap.add_argument("--min-alert", type=float, default=5.0, help="ignore les positifs dont l'alerte survient avant cet instant (s)")
    ap.add_argument("--list", action="store_true", help="affiche la structure du dépôt puis s'arrête")
    a = ap.parse_args()

    try:
        from huggingface_hub import HfApi, hf_hub_download
    except ImportError:
        print("Installez d'abord :  pip install huggingface_hub")
        return 1

    try:
        files = HfApi().list_repo_files(a.repo, repo_type="dataset")
    except Exception as exc:  # dépôt privé / conditions non acceptées / réseau
        print(f"Impossible de lire le dépôt {a.repo}: {exc}\nSi une connexion est demandée : huggingface-cli login (ou hf auth login).")
        return 1
    videos = [f for f in files if f.lower().endswith(".mp4")]
    csvs = [f for f in files if f.lower().endswith(".csv")]
    print(f"{len(files)} fichiers, {len(videos)} vidéos, CSV : {csvs}")
    if a.list or not csvs:
        print("Exemples :", files[:20])
        return 0

    out = inside(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ann = next((c for c in csvs if Path(c).name.lower() == "train.csv"), csvs[0])
    ann_path = hf_hub_download(a.repo, ann, repo_type="dataset", local_dir=out)
    with open(ann_path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    print("Colonnes du CSV :", list(rows[0].keys()) if rows else "(vide)")

    picked = choose(files, rows, a.pos, a.neg, a.min_alert)
    if not picked:
        print("Aucun clip sélectionné : envoyez-moi les colonnes du CSV et quelques noms de fichiers pour que j'adapte le script.")
        return 1
    print(f"{len(picked)} clips à télécharger ({sum(p['label'] for p in picked)} positifs).")
    for i, p in enumerate(picked, 1):
        local = hf_hub_download(a.repo, p["path"], repo_type="dataset", local_dir=out)
        p["local"] = Path(local).resolve().relative_to(out.resolve()).as_posix()
        print(f"  [{i}/{len(picked)}] {p['id']} ({'collision' if p['label'] else 'normal'}) {Path(local).stat().st_size / 1e6:.0f} Mo")
    sel = out / "selection.csv"
    with open(sel, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(picked[0].keys()))
        w.writeheader()
        w.writerows(picked)
    print(f"Terminé. Sélection enregistrée dans {sel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
