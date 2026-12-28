"""Offline scoring of sealed, independently annotated event ledgers. Never an AEB verdict."""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.vision.metrics import iou

ID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")]
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Time = Annotated[int, Field(ge=0)]
Unit = Annotated[float, Field(ge=0, le=1)]
Split = Literal["development", "validation", "test"]
Endpoint = Literal["warning", "optical_onset", "request", "measured_response"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class Policy(Record):
    requirement_revision: ID
    domain: ID
    endpoint: Endpoint
    approval_record_sha256: Digest
    min_iou: Annotated[float, Field(gt=0, le=1)]
    skew_ns: Time
    min_samples: Annotated[int, Field(ge=1)]
    history_ns: Annotated[int, Field(gt=0)]
    reset_ns: Time


class Entry(Record):
    clip: ID
    split: Split
    drive: ID
    recording: ID
    incident_group: ID
    actors: tuple[ID, ...]
    video_sha256: Digest
    truth_sha256: Digest
    predictions_sha256: Digest


class Plan(Record):
    schema_id: Literal["p045/events-v1"]
    source: ID
    release: ID
    terms_sha256: Digest
    rights_record_sha256: Digest
    annotation_protocol_sha256: Digest
    model_sha256: Digest
    pipeline_sha256: Digest
    clock: ID
    policy: Policy
    entries: Annotated[tuple[Entry, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def disjoint(self):
        groups = {}
        for key in ("clip", "recording", "drive"):
            if len({getattr(e, key) for e in self.entries}) != len(self.entries):
                raise ValueError(f"Duplicate {key}. Consolidate into one ledger per drive")
        # A digest names a single file regardless of its declared role or split.
        payloads = set()
        for e in self.entries:
            for digest in (e.video_sha256, e.truth_sha256, e.predictions_sha256):
                if digest in payloads:
                    raise ValueError("Duplicate payload digest across manifest entries or roles")
                payloads.add(digest)
            if len(set(e.actors)) != len(e.actors):
                raise ValueError("Duplicate actor")
            for key in [("incident", e.incident_group), *(("actor", a) for a in e.actors)]:
                if groups.setdefault(key, e.split) != e.split:
                    raise ValueError("Group crosses split")
        return self


class Box(Record):
    actor: ID
    label: ID
    xywh: tuple[Unit, Unit, Unit, Unit]

    @model_validator(mode="after")
    def bounds(self):
        x, y, w, h = self.xywh
        if min(w, h) <= 0 or x+w > 1 or y+h > 1:
            raise ValueError("Invalid normalized visible extent")
        return self


class Detection(Box):
    confidence: Unit


class Frame(Record):
    t: Time
    uncertainty: Time
    boxes: tuple[Box, ...]

    @model_validator(mode="after")
    def unique(self):
        if len(set(b.actor for b in self.boxes)) != len(self.boxes):
            raise ValueError("Duplicate identity in frame")
        return self


class Output(Frame):
    boxes: tuple[Detection, ...]


class Event(Record):
    id: ID
    actor: ID
    kind: ID
    endpoint: Endpoint
    start: tuple[Time, Time]
    end: tuple[Time, Time]
    reference: tuple[Time, Time]
    scenario_status: Literal["unsupported", "partial", "confirmed", "incompatible"]
    scenario_evidence_sha256: Digest | None = None

    @model_validator(mode="after")
    def order(self):
        if not (self.start[0] <= self.start[1] <= self.end[0] <= self.end[1]
                and self.reference[0] <= self.reference[1]):
            raise ValueError("Unordered or uncertain empty window")
        if self.scenario_status != "unsupported" and not self.scenario_evidence_sha256:
            raise ValueError("Missing independent scenario disposition record")
        return self


class Episode(Record):
    id: ID
    track: ID
    kind: ID
    endpoint: Endpoint
    decision: Time
    response: tuple[Time, Time]
    release: Time


class Ledger(Record):
    clip: ID
    video_sha256: Digest
    clock: ID
    endpoint: Endpoint


class Truth(Ledger):
    start: Time
    end: Time
    domain: ID
    annotators: tuple[ID, ID]
    adjudicator: ID
    adjudication_sha256: Digest
    exposure: Literal["negative", "events", "incomplete"]
    frames: tuple[Frame, ...]
    events: tuple[Event, ...]


class Predictions(Ledger):
    model_sha256: Digest
    pipeline_sha256: Digest
    frames: tuple[Output, ...]
    episodes: tuple[Episode, ...]


def validate(truth, pred, entry, plan):
    p = plan.policy
    if (truth.start >= truth.end or truth.domain != p.domain
            or len({*truth.annotators, truth.adjudicator}) != 3
            or (truth.exposure == "negative" and truth.events)
            or (truth.exposure == "events" and not truth.events)
            or pred.model_sha256 != plan.model_sha256 or pred.pipeline_sha256 != plan.pipeline_sha256):
        raise ValueError("Invalid annotation quality, exposure or model")
    for ledger in (truth, pred):
        if (ledger.clip, ledger.video_sha256, ledger.clock, ledger.endpoint) != (
                entry.clip, entry.video_sha256, plan.clock, p.endpoint):
            raise ValueError("Mismatched ledger")
        times = [f.t for f in ledger.frames]
        if times != sorted(set(times)) or any(not truth.start <= t < truth.end for t in times):
            raise ValueError("Invalid clock")
    actors = {b.actor for f in truth.frames for b in f.boxes} | {e.actor for e in truth.events}
    if actors != set(entry.actors):
        raise ValueError("Undeclared or missing actor")
    for items in (truth.events, pred.episodes):
        if len({e.id for e in items}) != len(items) or any(e.endpoint != p.endpoint for e in items):
            raise ValueError("Duplicate event or incompatible endpoint")
    for e in truth.events:
        if not (truth.start <= e.start[0] and e.end[1] < truth.end
                and truth.start <= e.reference[0] <= e.reference[1] < truth.end):
            raise ValueError("Unreviewed window or reference")
    last_release = None
    for e in sorted(pred.episodes, key=lambda a: a.decision):
        if not (truth.start <= e.decision <= e.response[0] <= e.response[1] <= e.release <= truth.end
                and e.response[1] < truth.end):
            raise ValueError("Noncausal or censored episode")
        if last_release is not None and e.decision <= last_release + p.reset_ns:
            raise ValueError("Overlapping episodes, merge held states before scoring")
        last_release = e.release


def assign(costs):
    """Unit-capacity min-cost maximum matching, with stable sorted tie breaks.

    Each augmentation may displace earlier pairs via negative reverse edges.
    Integer costs retain exact ns resolution. Intended for sparse offline ledgers.
    """
    selected = {}
    while True:
        occupied = set(selected.values())
        distance = {(0, a): 0 for a, _ in costs if a not in selected}
        parent = {}
        edges = []
        for (a, b), cost in sorted(costs.items()):
            if selected.get(a) == b:
                edges.append(((1, b), (0, a), -cost))
            else:
                edges.append(((0, a), (1, b), cost))
        for _ in range(2 * len(selected) + 1):
            changed = False
            for u, v, w in edges:
                if u in distance and (v not in distance or distance[u] + w < distance[v]):
                    distance[v], parent[v] = distance[u] + w, u
                    changed = True
            if not changed:
                break
        free = [(d, v) for v, d in distance.items() if v[0] == 1 and v[1] not in occupied]
        if not free:
            return selected
        _, right = min(free)
        while True:
            left = parent[right]
            selected[left[1]] = right[1]
            if left not in parent:
                break
            right = parent[left]


def alignment(truth, pred, p):
    """Reject ambiguous time joins. An image must have at most one reference within budget."""
    from bisect import bisect_left, bisect_right

    ts = [f.t for f in truth.frames]
    used, history, frames = set(), defaultdict(list), []
    previous, switches = {}, 0
    for f in pred.frames:
        targets = [g for g in truth.frames[bisect_left(ts, f.t-p.skew_ns):bisect_right(ts, f.t+p.skew_ns)]
                   if abs(g.t-f.t) + g.uncertainty + f.uncertainty <= p.skew_ns]
        if len(targets) > 1 or targets and targets[0].t in used:
            raise ValueError("Ambiguous clock alignment")
        g = targets[0] if targets else None
        if g:
            used.add(g.t)
        costs, candidates = {}, []
        for b in f.boxes:
            for a in g.boxes if g else ():
                quality = iou(b.xywh, a.xywh)
                accepted = b.label == a.label and quality >= p.min_iou
                if accepted:
                    costs[b.actor, a.actor] = round((1-quality) * 1_000_000_000)
                candidates.append((b.actor, a.actor, quality, accepted, b.confidence))
        mapping = assign(costs)
        # A deterministic tie is useful for diagnostics, but cannot prove identity.
        ambiguous = set()
        optimum = sum(costs[pair] for pair in mapping.items())
        for pair in mapping.items():
            if not any(a == pair[0] and b != pair[1] or b == pair[1] and a != pair[0] for a, b in costs):
                continue
            alt = assign({k: v for k, v in costs.items() if k != pair})
            if len(alt) == len(mapping) and sum(costs[k] for k in alt.items()) == optimum:
                ambiguous.add(pair[0])
        for b in f.boxes:
            actor = None if b.actor in ambiguous else mapping.get(b.actor)
            history[b.actor].append((f, g, actor))
        for track, actor in mapping.items():
            if track in ambiguous:
                continue
            switches += int(actor in previous and previous[actor] != track)
            previous[actor] = track
        frames.append(dict(t=f.t, uncertainty=f.uncertainty, aligned=g.t if g else None,
                           aligned_uncertainty=g.uncertainty if g else None, mapping=mapping,
                           ambiguous=sorted(ambiguous), candidates=candidates))
    return frames, history, switches


def identity(e, history, p, reviewed_start):
    """Require consistent tracks and enough samples wholly inside the causal window."""
    start = max(reviewed_start, e.decision - p.history_ns)
    actors = set()
    samples = 0
    for output, reference, actor in history.get(e.track, ()):
        if not start <= output.t <= e.decision:
            continue
        if reference is None or reference.t > e.decision or actor is None:
            return None
        # Boundary uncertainty cannot erase an ID conflict or add a confirmation.
        actors.add(actor)
        if all(start <= f.t - f.uncertainty and f.t + f.uncertainty <= e.decision
               for f in (output, reference)):
            samples += 1
    if samples < p.min_samples or len(actors) != 1:
        return None
    return actors.pop()


def metrics(tp, fp, fn):
    def ratio(n, d):
        return n / d if d else None
    return dict(tp=tp, fp=fp, fn=fn, precision=ratio(tp, tp+fp), recall=ratio(tp, tp+fn),
                f1=ratio(2*tp, 2*tp+fp+fn))


def compare(e, q, actor):
    if e.kind != q.kind:
        return "wrong_type"
    if actor is not None and actor != e.actor:
        return "wrong_actor"
    if q.response[1] < e.start[0]:
        return "early"
    if q.response[0] > e.end[1]:
        return "late"
    if actor is None:
        return "uncertain_actor"
    if e.start[1] <= q.response[0] and q.response[1] <= e.end[0]:
        return "definite"
    return "uncertain_boundary"


def score(truth: Truth, pred: Predictions, entry: Entry, plan: Plan):
    validate(truth, pred, entry, plan)
    frames, history, switches = alignment(truth, pred, plan.policy)
    actors = {q.id: identity(q, history, plan.policy, truth.start) for q in pred.episodes}
    pairs, definite, possible = [], {}, {}
    for e in truth.events:
        for q in pred.episodes:
            reason = compare(e, q, actors[q.id])
            cost = abs(sum(e.reference) - sum(q.response))  # twice absolute midpoint residual
            if reason == "definite":
                definite[e.id, q.id] = cost
            if reason.startswith("uncertain") or reason == "definite":
                possible[e.id, q.id] = cost
            pairs.append(dict(event=e.id, response=q.id, reason=reason, residual_x2_ns=cost,
                              lead_ns=[e.reference[0]-q.response[1], e.reference[1]-q.response[0]]))
    selected = assign(definite)
    for pair in pairs:
        pair["selected"] = selected.get(pair["event"]) == pair["response"]
    complete = truth.exposure != "incomplete"
    def counts(n):
        return metrics(n, len(pred.episodes)-n, len(truth.events)-n) if complete else None

    negative = truth.exposure == "negative"
    return dict(clip=entry.clip, drive=entry.drive, exposure=truth.exposure,
                policy_endpoint=plan.policy.endpoint, events=len(truth.events), episodes=len(pred.episodes),
                unmatched_events=[e.id for e in truth.events if e.id not in selected],
                uncredited=[q.id for q in pred.episodes if q.id not in selected.values()],
                confirmed_only=counts(len(selected)), optimistic_bound=counts(len(assign(possible))),
                unresolved_exposure_episodes=0 if complete else len(pred.episodes),
                negative_ns=truth.end-truth.start if negative else 0,
                negative_episodes=len(pred.episodes) if negative else 0,
                switches=switches, identities=actors, pairs=pairs, frames=frames,
                annotation_status=dict(Counter(e.scenario_status for e in truth.events)),
                missing_prediction_stream=not pred.frames, physical_verdict=None)


def sealed(root: Path, digest: str, cls):
    path = root / (digest + ".json")
    if path.resolve().parent != root.resolve():
        raise ValueError("Outside ledger store")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Changed sealed input")
    return cls.model_validate_json(raw)


def evaluate(root: Path, manifest_sha256: str, split: Split = "development", *, test_release=None):
    """Custodian supplies an out-of-band digest. Only open files for the requested split."""
    from scripts.evaluate_p043 import pinned
    from pydantic import TypeAdapter

    digest = TypeAdapter(Digest).validate_python(manifest_sha256)
    if split == "test" and test_release != digest:
        raise ValueError("Sealed test requires explicit frozen manifest release")
    plan = sealed(root, digest, Plan)
    historical = {r["video_sha256"] for r in pinned("inputs")}
    if historical.intersection(e.video_sha256 for e in plan.entries):
        raise ValueError("Historical video in independent manifest")
    videos = []
    for entry in plan.entries:
        if entry.split == split:
            pred = sealed(root, entry.predictions_sha256, Predictions)
            truth = sealed(root, entry.truth_sha256, Truth)
            videos.append(score(truth, pred, entry, plan))
    if not videos:
        raise ValueError("No entries in split")
    reviewed = [v for v in videos if v["confirmed_only"] is not None]
    def total(key):
        if reviewed:
            return metrics(*(sum(v[key][k] for v in reviewed) for k in ("tp", "fp", "fn")))
        return None

    hours = sum(v["negative_ns"] for v in videos) / 3.6e12
    alarms = sum(v["negative_episodes"] for v in videos)
    return dict(manifest_sha256=digest, source=plan.source, release=plan.release,
                policy=plan.policy.model_dump(), split=split, reviewed_drives=len(reviewed),
                confirmed_only=total("confirmed_only"), optimistic_bound=total("optimistic_bound"),
                negative_hours=hours, negative_episodes=alarms, negative_affected=sum(
                    bool(v["negative_episodes"]) for v in videos),
                per_negative_hour=alarms/hours if hours else None, videos=videos)
