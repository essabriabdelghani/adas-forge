"""Métriques de détection (fonctions pures) : précision et rappel au seuil d'utilisation, AP à IoU 0,5."""
from __future__ import annotations

Box = tuple[float, float, float, float]  # x, y, w, h (normalisés)


def iou(a: Box, b: Box) -> float:
    ix = max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def evaluate(preds: list[list[tuple[str, float, Box]]], truths: list[list[tuple[str, Box]]], conf: float = 0.35, thr: float = 0.5) -> dict:
    """preds[i] = (classe, score, boîte) pour l'image i ; truths[i] = (classe, boîte)."""
    classes = sorted({c for t in truths for c, _ in t})
    per_class = {}
    for cls in classes:
        n_gt = sum(1 for t in truths for c, _ in t if c == cls)
        scored = sorted(((s, i, b) for i, p in enumerate(preds) for c, s, b in p if c == cls), key=lambda x: -x[0])
        used: set[tuple[int, int]] = set()
        hits = []
        for s, i, b in scored:
            best, best_j = 0.0, -1
            for j, (c, gt) in enumerate(truths[i]):
                if c == cls and (i, j) not in used and iou(b, gt) > best:
                    best, best_j = iou(b, gt), j
            ok = best >= thr
            if ok:
                used.add((i, best_j))
            hits.append((s, ok))
        tp, recalls, precisions = 0, [], []
        for k, (_, ok) in enumerate(hits, 1):
            tp += ok
            recalls.append(tp / n_gt)
            precisions.append(tp / k)
        ap, prev = 0.0, 0.0
        for k, r in enumerate(recalls):  # aire sous la courbe avec précision interpolée
            ap += (r - prev) * max(precisions[k:])
            prev = r
        op = [ok for s, ok in hits if s >= conf]
        per_class[cls] = {"instances": n_gt, "ap50": round(ap, 3), "precision": round(sum(op) / len(op), 3) if op else 0.0,
                          "recall": round(sum(op) / n_gt, 3), "tp": sum(op), "predicted": len(op)}
    total_gt = sum(v["instances"] for v in per_class.values())
    tp = sum(v["tp"] for v in per_class.values())
    pred = sum(v["predicted"] for v in per_class.values())
    return {"classes": per_class, "map50": round(sum(v["ap50"] for v in per_class.values()) / len(per_class), 3) if per_class else 0.0,
            "precision": round(tp / pred, 3) if pred else 0.0, "recall": round(tp / total_gt, 3) if total_gt else 0.0, "instances": total_gt}
