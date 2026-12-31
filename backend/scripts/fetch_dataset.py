"""Récupère des données compatibles avec le projet, via des sources officielles et en respectant les licences.

    python scripts/fetch_dataset.py coco128                       # 128 images annotées (~7 Mo) : comparer les détecteurs
    python scripts/fetch_dataset.py commons --query "dashcam" --n 5  # vidéos libres de Wikimedia Commons + licences
    python scripts/download_nexar_sample.py --pos 20 --neg 10     # accidents annotés : évaluer l'instant de freinage

Pas de scraping de YouTube ni de sites dont les conditions l'interdisent.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.paths import inside  # noqa: E402

UA = {"User-Agent": "ADAS-Forge-dataset-fetcher/1.0 (student research project)"}
COCO128_URL = "https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
FREE = ("cc0", "public domain", "cc by", "cc-by")


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def _clean(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def parse_commons(payload: dict, max_mb: float) -> list[dict]:
    """Garde les vidéos webm/mp4 sous licence libre et pas trop lourdes (fonction pure)."""
    out = []
    for page in (payload.get("query", {}).get("pages", {}) or {}).values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata", {})
        licence = _clean(meta.get("LicenseShortName", {}).get("value", ""))
        low = licence.lower()
        if info.get("mime") not in ("video/webm", "video/mp4"):
            continue
        if not low.startswith(FREE) or "nc" in low.split() or "-nc" in low:
            continue
        size_mb = info.get("size", 0) / 1e6
        if size_mb == 0 or size_mb > max_mb:
            continue
        out.append({"title": page.get("title", ""), "url": info.get("url", ""), "page": info.get("descriptionurl", ""),
                    "license": licence, "author": _clean(meta.get("Artist", {}).get("value", "")), "size_mb": round(size_mb, 1)})
    return out


def coco128(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    zip_path = out / "coco128.zip"
    print("Téléchargement de COCO128…")
    zip_path.write_bytes(_get(COCO128_URL))
    with zipfile.ZipFile(zip_path) as z:
        root = out.resolve()
        for n in z.namelist():  # protection contre les chemins qui sortent du dossier
            if not (out / n).resolve().is_relative_to(root):
                raise RuntimeError(f"Chemin suspect dans l'archive : {n}")
        z.extractall(out)
    zip_path.unlink()
    print(f"OK : {len(list((out / 'coco128').rglob('*.jpg')))} images dans {out / 'coco128'}")
    return 0


def commons(out: Path, query: str, n: int, max_mb: float) -> int:
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": "6", "gsrsearch": f"{query} filetype:video",
              "gsrlimit": "50", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata"}
    found = parse_commons(json.loads(_get(f"{COMMONS_API}?{urllib.parse.urlencode(params)}")), max_mb)[:n]
    if not found:
        print("Aucune vidéo libre trouvée : essayez un autre --query (ex. 'driving highway') ou augmentez --max-mb.")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    for i, v in enumerate(found, 1):
        ext = Path(urllib.parse.urlparse(v["url"]).path).suffix or ".webm"
        v["local"] = f"commons_{i:02d}{ext}"
        print(f"[{i}/{len(found)}] {v['title']} ({v['size_mb']} Mo, {v['license']})")
        (out / v["local"]).write_bytes(_get(v["url"]))
    with open(out / "manifest.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(found[0]))
        w.writeheader()
        w.writerows(found)
    print(f"Licences et auteurs : {out / 'manifest.csv'} (à citer si vous montrez une vidéo)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", choices=["coco128", "commons"])
    ap.add_argument("--out", default="data/datasets")
    ap.add_argument("--query", default="dashcam")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--max-mb", type=float, default=60)
    a = ap.parse_args()
    out = inside(a.out)
    return coco128(out) if a.source == "coco128" else commons(out / "commons", a.query, a.n, a.max_mb)


if __name__ == "__main__":
    sys.exit(main())
