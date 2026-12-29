"""US DOT NGSIM trajectory diagnostic only. No video, collision, lane or brake labels."""
import argparse
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.vision.p045_motion import trend

SOURCE = "https://data.transportation.gov/resource/8ect-6jqj.json"
LICENSE = "https://creativecommons.org/licenses/by-sa/3.0/"
STORE = ROOT / "data/external/ngsim"
# split -> location, local file, response cap, SHA-256 of unmodified JSON
SLICES = {
    "development": ("i-80", "i80.json", 20000, "f396516fc8303da7a70407fcc94f8c63a746af17502a1b796c1e4d95e7d2c736"),
    "validation": ("us-101", "us101_full.json", 50000, "251c8dfb0b0fec76fd36618527b30c1ce2e62332989e2172bacf05c8b545f105"),
}


def source_url(split):
    site, _, cap, _ = SLICES[split]
    return SOURCE + "?" + urlencode({
        "$select": "vehicle_id,frame_id,global_time,local_x,local_y,location",
        "$where": f"location='{site}' AND frame_id between 1000 and 1049",
        "$order": "global_time,vehicle_id,local_x,local_y", "$limit": str(cap)})


def load(split, fetch=False):
    site, name, cap, pin = SLICES[split]
    path = STORE / name
    if not path.exists() and fetch:
        with urlopen(source_url(split), timeout=60) as response:
            raw = response.read(5_000_000)
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ValueError("Changed external response, review a new release separately")
        STORE.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("Unrecognized NGSIM slice")
    return normalize(json.loads(raw), site, cap)


def normalize(rows, site, cap):
    if not 0 < len(rows) < cap:
        raise ValueError("Empty or possibly truncated source")
    blocks = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        tick = int(row["frame_id"])
        ms = int(row["global_time"])
        actor = int(row["vehicle_id"])
        xy = float(row["local_x"]), float(row["local_y"])
        if (row["location"] != site or not 1000 <= tick <= 1049 or ms <= 0
                or actor < 0 or not all(map(math.isfinite, xy))):
            raise ValueError("Invalid observation")
        # IDs repeat. Never join across collection intervals or sites.
        track = blocks[(site, ms - tick * 100)][actor]
        if tick in track:
            raise ValueError("Ambiguous actor at timestamp")
        track[tick] = xy
    for actors in blocks.values():
        if set().union(*actors.values()) != set(range(1000, 1050)):
            raise ValueError("Incomplete recording interval")
    return blocks


def forecast(history):
    """Nine observed local front centers, prediction two native ticks ahead."""
    return tuple(history[-1][axis] + 2 * trend([(i, p[axis]) for i, p in enumerate(history)])
                 for axis in (0, 1))


def predictions(actors, t):
    observed = {}
    for actor, track in actors.items():
        if all(i in track for i in range(t - 8, t + 1)):
            observed[actor] = (track[t], forecast([track[i] for i in range(t - 8, t + 1)]))
    for actor, (xy, future) in observed.items():
        yield "road", actor, None, xy, future
        # A moving origin tests translation only. No identity as a camera
        # vehicle, coordinate rotation, vehicle heading or path is assumed.
        forward = [(math.dist(xy, p), k) for k, (p, _) in observed.items() if p[1] > xy[1]]
        if forward:
            _, target = min(forward)
            now, ahead = observed[target]
            yield "relative", target, actor, difference(now, xy), difference(ahead, future)


def difference(a, b):
    return a[0] - b[0], a[1] - b[1]


def diagnostic(split, fetch=False):
    blocks = load(split, fetch)
    errors = defaultdict(list)
    censored = defaultdict(int)
    for actors in blocks.values():
        for t in range(1008, 1048, 11):
            # Freeze all actor choices and predictions before seeing outcomes.
            batch = list(predictions(actors, t))
            for kind, target, origin, now, future in batch:
                if any(i not in actors[a] for a in (target, origin) if a is not None for i in (t+1, t+2)):
                    censored[kind] += 1
                    continue
                ref = actors[target][t+2]
                if origin is not None:
                    ref = difference(ref, actors[origin][t+2])
                for method, estimate in (("hold", now), ("trend", future)):
                    errors[kind, method].append(tuple(abs(e) * .3048 for e in difference(estimate, ref)))
    scores = []
    for (kind, method), pairs in sorted(errors.items()):
        x, y = zip(*pairs)
        scores.append(dict(frame=kind, method=method, count=len(pairs), censored=censored[kind],
                           lateral_mae_m=mean(x), longitudinal_mae_m=mean(y),
                           lateral_median_abs_m=median(x), longitudinal_median_abs_m=median(y)))
    return dict(split=split, source=source_url(split), license=LICENSE, sha256=SLICES[split][-1],
                blocks=len(blocks), tracks=sum(map(len, blocks.values())),
                observations=sum(len(track) for a in blocks.values() for track in a.values()),
                horizon_ms=200, scores=scores, collision_labels=None, intervention=None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SLICES, default="development")
    parser.add_argument("--fetch", action="store_true", help="Fetch only the specified pinned slice if absent")
    args = parser.parse_args()
    print(json.dumps(diagnostic(args.split, args.fetch), indent=2, allow_nan=False))
