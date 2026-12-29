"""Post-inference diagnostics and independent Nexar replay scoring."""
import math
import statistics

from app.vision.schemas import VideoResult


def onsets(times: list[float], states: list[str]) -> list[float]:
    return [t for i, (t, s) in enumerate(zip(times, states)) if s == "braking" and (i == 0 or states[i - 1] != "braking")]


def score_clip(starts: list[float], label: int, alert: float | None, event: float | None, early: float = 2.0) -> dict:
    if label == 0 and alert is None and event is None:
        return {"anticipated": False, "false_alarms": len(starts), "lead_time_s": None}
    if (label != 1 or alert is None or event is None or not math.isfinite(event)
            or not 0 <= alert <= event):
        raise ValueError("A positive clip requires a valid annotated alert and event.")
    lo = alert - early
    good = [t for t in starts if lo <= t <= event]
    return {"anticipated": bool(good), "false_alarms": len(starts) - len(good),
            "lead_time_s": round(event - good[0], 2) if good else None}


def diagnostics(result: VideoResult) -> dict:
    frames, tracks = result.frames, result.tracks
    scores = [d.score for f in frames for d in f.detections]
    starts = onsets([f.t for f in frames], [f.state for f in frames])
    missing = sum(t.missed_samples for t in tracks)
    out = {"detections": len(scores), "tracks": len(tracks),
           "multi_sample_tracks": sum(t.hits > 1 for t in tracks),
           "internal_missing_samples": missing,
           "track_coverage": len(scores) / (len(scores) + missing) if scores else None,
           "score_histogram": [sum(min(9, int(v * 10)) == i for v in scores) for i in range(10)],
           "median_score": statistics.median(scores) if scores else None,
           "box_ground_truth": False, "track_ground_truth": False, "human_reviewed": None,
           "braking_onsets_s": starts, "nexar": None,
           "scenario_result": "Candidates for review" if any(e.scenario_id for e in result.events)
                              else "Uncertain scenario evidence" if any(e.match_state == "uncertain" for e in result.events)
                              else "No matching scenario"}
    data = result.dataset
    if data and data.get("name") == "Nexar":
        if result.processing["truncated"] or result.params.closing_offset_kph:
            out["excluded"] = "Partial footage or modified closing speed"
        else:
            out["nexar"] = score_clip(starts, data["label"], data["alert_s"], data["event_s"])
    return out


def aggregate(rows: list[dict]) -> dict:
    """One positive if any replay onset lands in the annotated window. One negative per normal clip."""
    positive = [r for r in rows if r["label"] == 1]
    normal = [r for r in rows if r["label"] == 0]
    tp = sum(r["anticipated"] for r in positive)
    fp = sum(r["false_alarms"] > 0 for r in normal)
    fn, tn = len(positive) - tp, len(normal) - fp
    any_tp = sum(r["anticipated"] or r["false_alarms"] > 0 for r in positive)
    # Separate whole-clip discrimination from timing. Off-window onsets count here too.
    any_clip = {"tp": any_tp, "fp": fp, "tn": tn, "fn": len(positive) - any_tp,
                "precision": any_tp / (any_tp + fp) if any_tp + fp else None,
                "recall": any_tp / len(positive) if positive else None,
                "f1": 2 * any_tp / (any_tp + len(positive) + fp) if positive or fp else None}
    leads = [r["lead_time_s"] for r in positive if r["lead_time_s"] is not None]
    return {"any_onset": any_clip, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "off_window_positive": sum(r["false_alarms"] for r in positive),
            "median_lead_s": statistics.median(leads) if leads else None,
            "timely_recall": tp / len(positive) if positive else None,
            "miss_rate": fn / len(positive) if positive else None,
            "normal_alarm_rate": fp / len(normal) if normal else None}
