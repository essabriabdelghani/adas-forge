"""One-to-one association within a video. Never synthesize detections for missing samples."""
from dataclasses import dataclass

from app.vision.metrics import iou
from app.vision.schemas import Detection, Track

MIN_IOU = 0.25
MAX_MISSES = 2


def box(d: Detection):
    return d.x, d.y, d.w, d.h


@dataclass
class Active:
    summary: Track
    last: Detection
    previous: Detection | None = None
    missing: int = 0

    def affinity(self, d: Detection) -> float:
        a, b = self.previous, self.last
        overlap = iou(box(b), box(d))
        if a is None:
            return overlap
        # Bounded extrapolation of the centre only. Size changes are evidence, not predictions.
        ratio = min(2.0, (d.t - b.t) / (b.t - a.t))
        dx = b.x - a.x + (b.w - a.w) / 2
        dy = b.y - a.y + (b.h - a.h) / 2
        prediction = (b.x + ratio * dx, b.y + ratio * dy, b.w, b.h)
        return max(0.85 * overlap, iou(prediction, box(d)))


class Tracker:
    def __init__(self, interval: float):
        self.active: dict[int, Active] = {}
        self.tracks: list[Track] = []
        self.max_gap = max(0.5, interval * (MAX_MISSES + 1) + 0.01)
        self.t = -1.0
        self.frame = -1

    def update(self, detections: list[Detection], frame: int, t: float):
        if not t > self.t or frame <= self.frame:
            raise ValueError("Non-monotonic track input")
        self.t, self.frame = t, frame
        for key, item in list(self.active.items()):
            if item.missing > MAX_MISSES or t - item.last.t > self.max_gap:
                item.summary.termination = "lost"
                del self.active[key]
        pairs = []
        for i, d in enumerate(detections):
            d.frame, d.t, d.track_id = frame, t, None
            for key, item in self.active.items():
                if d.label == item.last.label and (score := item.affinity(d)) >= MIN_IOU:
                    pairs.append((-score, key, i))
        used = set()
        for _, key, i in sorted(pairs):
            d = detections[i]
            if key in used or d.track_id is not None:
                continue
            used.add(key)
            item = self.active[key]
            s = item.summary
            d.track_id = key
            s.last, s.end_s = frame, t
            s.missed_samples += item.missing
            s.mean_score += (d.score - s.mean_score) / (s.hits + 1)
            s.hits += 1
            item.previous, item.last, item.missing = item.last, d, 0
        for key in self.active.keys() - used:
            self.active[key].missing += 1
        for d in detections:
            if d.track_id is None:
                d.track_id = len(self.tracks) + 1
                track = Track(id=d.track_id, label=d.label, first=frame, last=frame, start_s=t,
                              end_s=t, hits=1, missed_samples=0, mean_score=d.score, termination="end")
                self.tracks.append(track)
                self.active[d.track_id] = Active(track, d)
