"""Render only verified observation rows. The controller and solver never consume this output."""
from contextlib import closing
from fractions import Fraction
from pathlib import Path

import av
import cv2

from app.vision.analyzer import TTC_CAP
from app.vision.frames import samples
from app.vision.schemas import VideoFrame, VideoResult

CLOCK = Fraction(1, 1_000_000)
FONT = cv2.FONT_HERSHEY_SIMPLEX
DARK = (35, 24, 15)
LIGHT = (245, 242, 232)
STATES = {
    "clear": ("INACTIVE", (166, 220, 70)),
    "warning": ("WARNING", (45, 187, 255)),
    "braking": ("SIMULATED BRAKING", (80, 90, 255)),
}


def validate_upload(path: Path, seconds: int) -> None:
    """Reject disguised files before passing the upload to a decoder or allocating a worker."""
    with path.open("rb") as source:
        head = source.read(12)
    if path.suffix in (".mov", ".mp4"):
        valid = head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free")
    elif path.suffix == ".avi":
        valid = head[:4] == b"RIFF" and head[8:] == b"AVI "
    else:
        valid = head.startswith(b"\x1a\x45\xdf\xa3")
    if not valid:
        raise ValueError("Video container does not match the file extension.")
    # The worker enforces the configured duration on the presentation clock, including VFR.
    try:
        with closing(samples(path, seconds, 1, {})) as stream:
            next(stream)
    except (cv2.error, OverflowError, StopIteration):
        raise ValueError("Video has no readable initial frame.") from None


def annotate(image, row: VideoFrame, result: VideoResult, request: dict | None):
    """Keep the entire scene above a separate replay strip, including on small inputs."""
    h, w = image.shape[:2]
    scale = min(1280 / w, 1280 / h, max(1, 640 / w))
    width, height = max(2, round(w * scale / 2) * 2), max(2, round(h * scale / 2) * 2)
    scene = cv2.resize(image, (width, height)) if (width, height) != (w, h) else image
    state, accent = STATES[row.state]
    placed = []
    for i in sorted(range(len(row.detections)), key=lambda i: i != row.lead):
        d = row.detections[i]
        color = accent if i == row.lead else (255, 218, 124)
        x, y = int(d.x * width), int(d.y * height)
        right, bottom = round((d.x + d.w) * width), round((d.y + d.h) * height)
        cv2.rectangle(scene, (x, y), (right, bottom), color, 3 if i == row.lead else 2)
        identity = f" #{d.track_id}" if d.track_id is not None else ""
        label = f"{d.label}{identity}  {d.score:.0%}"
        size = cv2.getTextSize(label, FONT, .46, 1)[0][0] + 10
        left = max(0, min(x, width - size))
        for top in (y - 21, bottom + 1, y + 1, y - 43, bottom + 23):
            if 0 <= top <= height - 20 and not any(
                    a < left + size and left < b and abs(top - c) < 21 for a, b, c in placed):
                cv2.rectangle(scene, (left, top), (left + size, top + 20), DARK, -1)
                cv2.putText(scene, label, (left + 5, top + 15), FONT, .46, color, 1, cv2.LINE_AA)
                placed.append((left, left + size, top))
                break

    pad = max(0, (640 - width) // 2)
    out = cv2.copyMakeBorder(scene, 0, 98, pad, pad, cv2.BORDER_CONSTANT, value=DARK)
    cv2.rectangle(out, (0, height), (out.shape[1], height + 3), accent, -1)
    cv2.putText(out, f"AEB REPLAY   /   {state}", (14, height + 28), FONT, .61, accent, 2, cv2.LINE_AA)
    cv2.putText(out, f"{row.t:.3f} s   F{row.frame}", (out.shape[1] - 215, height + 28),
                FONT, .54, LIGHT, 1, cv2.LINE_AA)
    ttc = "--" if row.ttc_s is None else (f">={TTC_CAP:g} s" if row.ttc_s >= TTC_CAP else f"{row.ttc_s:.2f} s")
    gap = "--" if row.distance_m is None else f"{row.distance_m:.1f} m"
    lead = f"#{row.track_id}" if row.track_id is not None else "--"
    line = f"Lead {lead}    Est. gap {gap}    Est. TTC {ttc}    Trigger < {result.params.ttc_threshold_s:g} s"
    cv2.putText(out, line, (14, height + 56), FONT, .49, LIGHT, 1, cv2.LINE_AA)
    detail = f"Assumed ego {result.params.ego_speed_kph:g} km/h"
    if request:
        detail = f"Last request {request['at_s']:.3f} s / #{request['track_id']}"
    if result.params.closing_offset_kph:
        detail += f"    Offset +{result.params.closing_offset_kph:g} km/h"
    cv2.putText(out, detail + "    |    Simulation only", (14, height + 82),
                FONT, .46, LIGHT, 1, cv2.LINE_AA)
    return out


def render(path: Path, target: Path, result: VideoResult, progress) -> dict:
    """Second decode of the exact source, no repeat inference or interpolated detections."""
    meta = result.processing
    requests = {q["at_s"]: q for q in result.validation["requests"]}
    request = None
    timestamps = [round(row.t / CLOCK) for row in result.frames]
    end = round(result.duration_s / CLOCK)
    durations = {t: u - t for t, u in zip(timestamps, timestamps[1:] + [end])}
    if not timestamps or len(durations) != len(timestamps) or min(durations.values()) <= 0:
        raise ValueError("Cannot represent the sample clock in the output video.")

    rate = Fraction(meta["nominal_sample_fps"]).limit_denominator(10000)
    source = samples(path, meta["max_seconds"], meta["requested_fps"], {}, progress)
    with closing(source), av.open(str(target), "w", format="mp4", options={"movflags": "+faststart"}) as output:
        stream = output.add_stream("libx264", rate=rate, options={"preset": "veryfast", "crf": "19", "bf": "0"})
        stream.pix_fmt = "yuv420p"
        stream.time_base = stream.codec_context.time_base = CLOCK
        stream.codec_context.thread_count = 2

        def write(frame):
            for packet in stream.encode(frame):
                packet.duration = durations[packet.pts]
                output.mux(packet)

        for index, ((native, time_s, image), row) in enumerate(zip(source, result.frames, strict=True)):
            if (native, time_s) != (row.frame, row.t) or image.shape[:2] != (result.height, result.width):
                raise ValueError("Source frame or timestamp changed during rendering.")
            request = requests.get(row.t, request)
            view = annotate(image, row, result, request)
            if index == 0:
                stream.height, stream.width = view.shape[:2]
            frame = av.VideoFrame.from_ndarray(view, format="bgr24")
            frame.pts, frame.time_base = timestamps[index], CLOCK
            write(frame)
        write(None)

    with av.open(str(target)) as check:
        video = check.streams.video[0]
        actual = [(round(p.pts * p.time_base / CLOCK), round(p.duration * p.time_base / CLOCK))
                  for p in check.demux(video) if p.pts is not None]
        if actual != list(durations.items()) or video.codec_context.name != "h264":
            raise ValueError("Encoded frame timestamps or durations do not match the analysis.")
        return {"codec": "h264", "frames": len(actual), "width": video.width, "height": video.height,
                "duration_s": float(end * CLOCK),
                "audio": False, "bytes": target.stat().st_size, "clock": "sample timestamps, microseconds"}
