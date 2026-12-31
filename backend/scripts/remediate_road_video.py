"""Paired P0.4.1 replay using the verified private P0.4 Tiny cache, with no writes to the source."""
import argparse
import csv
import hashlib
import io
import json
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.datasets import load_nexar
from app.paths import inside
from app.vision.analyzer import derive_events
from app.vision.audit import audit_links, window_diagnostics
from app.vision.detector import YoloxDetector
from app.vision.evaluation import clip_row, event_rows, read_evidence, replay_standard, review_totals, verify_report
from app.vision.provenance import attach_revision, nexar_index, revision_context
from app.vision.schemas import VideoParams
from app.vision.validation import aggregate
from scripts.validate_road_video import resume_run

BASE = "8d8c96d33ec720d7e7c9991d65bb2d2cbde92023"
# Digests of the two public Git blobs, independent of checkout line endings.
FROZEN_INPUTS = {
    "report.json": "5b56eed059424d4730ddb9b3298f4ee1671f9b30dca722b5e701a6463adae32c",
    "events.csv": "87fe31b37139d76d79fd4000db3724622f79c86b6820590ea86ddc8fe3c26a1a",
}


def frozen_input(source: Path, name: str) -> bytes:
    raw = (source / name).read_bytes()
    if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != FROZEN_INPUTS[name]:
        raise ValueError(f"{name} does not match the frozen P0.4 baseline at {BASE}.")
    return raw


def verify_checkpoint(history, snap, base):
    gate = snap.get("pending_review") or {}
    record = history.history(snap["id"])
    revisions = record["revisions"]
    if (snap["id"] != base["run_id"] or snap["revision"] != base["revision"]
            or snap["status"] != "waiting_review" or snap.get("approval")
            or gate.get("gate_id") != 6 or gate.get("revision") != snap["revision"]
            or gate.get("requirements") != snap["requirements"] or gate.get("verification") != snap["verification"]
            or snap["dataset"]["fingerprint"] != base["manifest"]
            or not revisions or revisions[-1]["revision"] != snap["revision"]
            or revisions[-1]["requirements"] != snap["requirements"] or any(r["reviews"] for r in revisions)):
        raise ValueError("Expected the original P0.4 review gate with zero decisions.")
    if (len(record["videos"]) != len(base["clips"])
            or any(v["revision"] != snap["revision"] or v["status"] != "done" for v in record["videos"])):
        raise ValueError("Expected the original P0.4 video history.")


def summary(results):
    events = [e for r in results for e in r.events]
    rows = [clip_row(r) for r in results]
    cases = [a.status for e in events for a in e.assessments.values()]
    return dict(metrics=aggregate(rows), events=len(events), comparisons=len(cases),
                states=Counter(cases), links=sum(len(e.requirements) for e in events),
                simulations=sum(e.simulation is not None for e in events),
                normal_onsets=sum(r["false_alarms"] for r in rows if not r["label"]))


def paired_clip(original, revised, context):
    def side(r):
        return {"execution": r.id, "score": clip_row(r), "requests": r.validation["requests"],
                "onsets_s": r.validation["braking_onsets_s"], "window": window_diagnostics(r),
                "audit": audit_links(r, context)}

    return {"clip": original.dataset["clip_id"], "file": original.dataset["file"],
            "video_sha256": original.video_sha256, "source_result_sha256": revised.processing["source_result_sha256"],
            "before": side(original), "after": side(revised),
            "deferred_requests": revised.validation["deferred_requests"]}


def replay(root, source, out):
    if out.exists() or out.is_relative_to(root) or out.is_relative_to(source):
        raise ValueError("Use a new directory outside the dataset and prior output.")
    report_bytes = frozen_input(source, "report.json")
    event_bytes = frozen_input(source, "events.csv")
    base = json.loads(report_bytes)
    inventory, entries = load_nexar(root, "required"), nexar_index(root)
    model = YoloxDetector(root / "models/yolox_tiny.onnx").info
    params = VideoParams(**base["params"])
    prior = verify_report(base, entries, model, params, inventory.fingerprint)
    out.mkdir(parents=True, exist_ok=False)
    history, snap = resume_run(source, out)
    verify_checkpoint(history, snap, base)
    context = revision_context(history, params)
    if context != base["revision_ref"]:
        raise ValueError("Revision mismatch.")
    before, after, comparisons = [], [], []
    for key, entry in entries.items():
        entry.update(sha256=inventory.files[entry["file"]], manifest=inventory.fingerprint)
        path = source / f"{key}.json"
        original, digest = read_evidence(path, entry, model, params, context, prior[key])
        if history.read_video(original.id) != original or "requests" not in original.validation:
            raise ValueError(f"Stored evidence differs for {key}")
        current = original.model_copy(deep=True)
        replay_standard(current)
        current.id = uuid.uuid5(uuid.UUID(original.id), "p04_1").hex
        current.created_at = current.started_at = time.time()
        current.filename = f"P0.4.1 Nexar {key}.mp4"
        current.processing.update(source_video_id=original.id, source_result_sha256=digest,
                                  reused_inference=True, baseline_commit=BASE)
        derive_events(current, experimental_path_check=True)
        attach_revision(current, context)
        current.processing["events_derived_at"] = current.finished_at = time.time()
        if (original.tracks != current.tracks or len(original.frames) != len(current.frames)
                or any(a.model_copy(update={"state": b.state}) != b for a, b in zip(original.frames, current.frames))):
            raise ValueError(f"Unexpected change to detector, tracking or estimates for {key}")
        comparisons.append(paired_clip(original, current, context))
        before.append(original)
        after.append(current)
    if review_totals(before) != base["review"]:
        raise ValueError("Original totals mismatch")
    with io.StringIO(event_bytes.decode("utf8"), newline="") as stream:
        expected = [{k: "" if v is None else str(v) for k, v in row.items()}
                    for r in before for row in event_rows(r)]
        if list(csv.DictReader(stream)) != expected:
            raise ValueError("Original event table mismatch")
    history.store_evaluation(after)
    if history.snapshot(params.run_id) != snap:
        raise RuntimeError("Review snapshot changed")
    for r in after:
        (out / (r.dataset["clip_id"] + ".json")).write_text(r.model_dump_json(), encoding="utf8")
    rows = [row for r in after for row in event_rows(r)]
    with (out / "events.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    comparison = dict(baseline_commit=BASE, run_id=params.run_id, revision=params.revision,
                      manifest=inventory.fingerprint, model=model["id"], before=summary(before),
                      after=summary(after), clips=comparisons)
    clips = [clip_row(r) for r in after]
    report = dict(baseline_commit=BASE, source_report_sha256=hashlib.sha256(report_bytes).hexdigest(),
                  source_events_sha256=hashlib.sha256(event_bytes).hexdigest(), review_status=snap["status"],
                  gate_id=snap["pending_review"]["gate_id"], run_id=params.run_id, revision=params.revision,
                  params=params.model_dump(), revision_ref=context, reused_clips=list(entries), model=model,
                  manifest=inventory.fingerprint, clips=clips, review=review_totals(after), metrics=aggregate(clips),
                  totals=summary(after), event_states=Counter(e.match_state for r in after for e in r.events),
                  comparisons=[dict(clip=r.dataset["clip_id"], event=e.id, proposal=e.proposed_id,
                                    assessments={k: v.model_dump() for k, v in e.assessments.items()})
                               for r in after for e in r.events],
                  protocol="Experimental image-path qualification. Reference requests and onsets in comparison.json.",
                  physical_ground_truth=None, approval=None)
    for name, payload in (("comparison", comparison), ("report", report)):
        (out / f"{name}.json").write_text(json.dumps(payload, indent=2), encoding="utf8")
    print(report["totals"], report["event_states"], report["review"]["linked_events"])
    print("Changed onsets", [(c["clip"], c["before"]["onsets_s"], c["after"]["onsets_s"])
                              for c in comparisons if c["before"]["onsets_s"] != c["after"]["onsets_s"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--source", type=Path, default=Path("evaluations/p04"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    replay(inside(args.data), args.source.resolve(), args.out.resolve())
