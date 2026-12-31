"""Stream decoded samples in display order. Reject unusable clocks and incomplete input."""
from pathlib import Path

import av

ALLOWED = {".mp4", ".mov", ".webm", ".avi", ".mkv"}


def samples(path: Path, seconds: float, sample_fps: float, metadata: dict, progress=None):
    if path.suffix.lower() not in ALLOWED or not path.is_file() or path.stat().st_size == 0:
        raise ValueError("Missing, unsupported or empty video")
    if not 0 < seconds <= 3600 or not 0 < sample_fps <= 30:
        raise ValueError("Invalid analysis window")
    try:
        with av.open(str(path), options={"protocol_whitelist": "file"}) as container:
            if not container.streams.video:
                raise ValueError("No video stream")
            stream = container.streams.video[0]
            stream.thread_count = 2
            stream.codec_context.options = {"err_detect": "explode"}
            yield from _decode(container.decode(stream), stream, seconds, sample_fps, metadata, progress)
    except (av.FFmpegError, OverflowError) as exc:
        raise ValueError("Unreadable or corrupt video stream") from exc


def _decode(frames, stream, seconds, sample_fps, metadata, progress):
    w, h, count = stream.width, stream.height, stream.frames
    fps = float(stream.average_rate or 0)
    clock = stream.time_base
    if (not 0 < fps <= 240 or min(w, h) < 16 or w * h > 4096 * 2160
            or not clock or clock <= 0 or count < 0):
        raise ValueError("Unsupported stream metadata")
    # Preserve the established native-index stride. FPS never supplies a timestamp.
    step = max(1, round(fps / sample_fps))
    duration = stream.duration * clock if stream.duration is not None else None
    if duration is not None and duration <= 0:
        raise ValueError("Invalid stream duration")
    metadata.update(fps=fps, width=w, height=h, source_frames=count or None, stride=step,
                    requested_fps=sample_fps, nominal_sample_fps=fps / step,
                    timestamp_source="PyAV presentation timestamps", time_base=str(clock),
                    source_duration_s=float(duration) if duration else None,
                    pyav=av.__version__, batch_size=1, max_seconds=seconds, truncated=False)
    first = last = tail = interval = None
    decoded = 0
    variable = False
    for i, frame in enumerate(frames):
        if frame.is_corrupt or (frame.width, frame.height) != (w, h):
            raise ValueError("Corrupt frame or resolution change")
        if frame.rotation:
            raise ValueError("Rotate the source to upright pixels before uploading.")
        if frame.pts is None or frame.time_base != clock or (last is not None and frame.pts <= last):
            raise ValueError("Missing or non-increasing presentation timestamps")
        if first is None:
            first = frame.pts
            metadata["first_pts"] = first
            if stream.start_time is not None and first != stream.start_time:
                raise ValueError("First frame disagrees with the stream start time")
        if last is not None:
            delta = frame.pts - last
            interval = interval or delta
            variable |= delta != interval
        t = (frame.pts - first) * clock
        if t >= seconds:
            metadata["truncated"] = True
            break
        if count and i >= count:
            raise ValueError("More frames than declared")
        if i % step == 0:
            yield i, float(t), frame.to_ndarray(format="bgr24")
        last, tail, decoded = frame.pts, frame.duration, i + 1
        if progress and i % 10 == 0:
            progress(min(.99, max(decoded / count if count else 0, float(t) / seconds)))
    if not decoded:
        raise ValueError("No frames in requested window")
    if metadata["truncated"]:
        end, origin = seconds, "analysis limit"
    else:
        if count and decoded != count:
            raise ValueError("Unexpected end of stream")
        elapsed = (last - first) * clock
        if duration is not None and duration <= elapsed:
            raise ValueError("Stream duration ends before the last frame")
        if tail and tail > 0:
            end, origin = elapsed + tail * clock, "last presentation interval"
            if duration and abs(duration - end) > clock:
                raise ValueError("Frame timing disagrees with the stream duration")
        elif duration:
            end, origin = duration, "stream duration"
        else:
            raise ValueError("No reliable end time for the last frame")
        metadata["truncated"] = end > seconds
        metadata["source_duration_s"] = float(end)
        metadata["source_frames"] = decoded
    metadata.update(decoded_frames=decoded, duration_s=float(min(seconds, end)),
                    duration_source=origin, uneven_pts=variable)
