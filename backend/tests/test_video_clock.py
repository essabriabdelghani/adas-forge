"""Presentation clock checks use timestamp records only, without generated footage."""
from fractions import Fraction
from types import SimpleNamespace

import pytest

from app.vision.frames import _decode


def decode(ticks, *, duration=300, tail=70, count=4, limit=1):
    stream = SimpleNamespace(width=640, height=360, frames=count, time_base=Fraction(1, 1000),
                             average_rate=15, duration=duration, start_time=10)
    frames = (SimpleNamespace(width=640, height=360, time_base=stream.time_base, pts=t,
                              duration=tail, rotation=0, is_corrupt=False, to_ndarray=lambda **kw: None)
              for t in ticks)
    meta = {}
    rows = list(_decode(frames, stream, limit, 15, meta, None))
    return [(i, t) for i, t, _ in rows], meta


def test_pts_offsets_uneven_intervals_and_last_duration():
    ticks = [10, 50, 110, 240]
    rows, meta = decode(ticks)
    assert rows == [(0, 0), (1, .04), (2, .1), (3, .23)]
    assert meta["first_pts"] == 10 and meta["uneven_pts"] and meta["duration_s"] == .3
    assert decode(ticks, tail=None)[1]["duration_source"] == "stream duration"
    rows, meta = decode(ticks, limit=.2)
    assert len(rows) == 3 and meta["truncated"] and meta["duration_s"] == .2
    assert decode(ticks, limit=.25)[1]["truncated"]


@pytest.mark.parametrize("ticks", [[10, 10], [10, None], [10, 9], [None], [11, 40]])
def test_ambiguous_clocks_are_rejected(ticks):
    with pytest.raises(ValueError, match="timestamps|start time"):
        decode(ticks)


def test_missing_or_inconsistent_end_is_never_estimated_from_fps():
    ticks = [10, 50, 110, 240]
    for overrides in (dict(tail=0, duration=None), dict(count=5), dict(count=3),
                      dict(duration=400), dict(duration=230)):
        with pytest.raises(ValueError, match="end|frames|duration"):
            decode(ticks, **overrides)
