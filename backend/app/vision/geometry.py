"""Image-space evidence. No lane map, heading, calibrated range or camera pose is inferred."""
from collections.abc import Sequence

from app.vision.schemas import Detection, VideoFrame

VEHICLES = {"car", "truck", "bus", "motorcycle"}


def covers_axis(box: Detection) -> bool:
    return box.x <= .5 <= box.x + box.w


def passing_evidence(rows: Sequence[VideoFrame], stride: int) -> dict | None:
    """Test only the observed confirmation span, never later frames or clip labels."""
    if len(rows) < 2 or rows[0].track_id is None:
        return None
    boxes = []
    for i, row in enumerate(rows):
        if row.lead is None or row.track_id != rows[0].track_id:
            return None
        if i and (row.t <= rows[i-1].t or row.frame != rows[i-1].frame + stride):
            return None
        d = row.detections[row.lead]
        if (d.track_id != row.track_id or d.clipped or covers_axis(d) or d.label not in VEHICLES
                or (boxes and d.label != boxes[0].label)):
            return None
        boxes.append(d)
    signed = [d.x + d.w / 2 - .5 for d in boxes]
    if any(x * signed[0] <= 0 for x in signed) or boxes[-1].w <= boxes[0].w:
        return None
    offset = list(map(abs, signed))
    edge = [x - d.w / 2 for x, d in zip(offset, boxes)]
    lateral = [x / d.w for x, d in zip(offset, boxes)]
    # Receding image edges alone also occur during a potential cut-in. Compare
    # centre displacement in apparent object widths to account for expansion.
    if (any(b <= a for series in (offset, edge) for a, b in zip(series, series[1:]))
            or lateral[-1] <= max(lateral[:-1])):
        return None
    return {"track_id": rows[-1].track_id, "frames": [r.frame for r in rows],
            "source_s": rows[-1].t, "side": "left" if signed[0] < 0 else "right",
            "edge_clearance": edge, "offset_in_widths": lateral,
            "reason": "Expanding off-axis vehicle moving outward. Path uncertain, warning retained."}


def geometry(boxes: list[Detection], anchor: Detection) -> tuple[bool, str]:
    """Necessary visual support for a hypothesis, never physical confirmation."""
    if any(d.clipped for d in boxes):
        return False, "Clipped observation. Geometry unresolved."
    if anchor.label == "person":
        if not any(covers_axis(d) for d in boxes) and boxes[-1].h < boxes[0].h:
            return False, "Shrinking off-axis person. Corridor entry may reflect camera motion."
        return True, "Apparent corridor entry only. Crossing speed, path and overlap unknown."
    if not covers_axis(anchor):
        return False, "Anchor box misses image centre. Lane overlap and heading unknown."
    if any(d.x > .5 for d in boxes) and any(d.x + d.w < .5 for d in boxes):
        return False, "Track traverses the image axis. Longitudinal alignment unresolved."
    return True, "Anchor overlaps image centre. Lane, heading and true gap remain unverified."
