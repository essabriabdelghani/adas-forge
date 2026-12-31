"""Run the local Nexar selection once, without overwriting data or approving a revision."""
import argparse
import csv
import json
import sqlite3
import sys
import time
import uuid
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.datasets import load_nexar
from app.deps import build_container
from app.engineering import EngineeringStore
from app.examples import EXAMPLES
from app.paths import inside
from app.vision.analyzer import analyze_video
from app.vision.detector import YoloxDetector
from app.vision.evaluation import clip_row, event_rows, reuse_clip, review_totals, verify_summary
from app.vision.provenance import attach_revision, nexar_index, revision_context
from app.vision.schemas import VideoParams
from app.vision.validation import aggregate


def new_run(root, out):
    service = build_container(Settings(data_dir=str(out), dataset_dir=str(root), llm_provider="mock",
                                       embedding_provider="hash", nexar_mode="required", _env_file=None)).runs
    example = next(e for e in EXAMPLES if e["id"] == "aeb-fusion")
    rid = service.start(example["source"], example["title"])
    deadline = time.monotonic() + 120
    while (snap := service.snapshot(rid))["status"] == "running" and time.monotonic() < deadline:
        time.sleep(.1)
    return service.history, snap


def resume_run(source, out):
    # Create an isolated evidence store. Never migrate or publish into the prior run.
    uri = (source / "engineering.db").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as original, closing(sqlite3.connect(out / "engineering.db")) as db:
        original.backup(db)
    history = EngineeringStore(out / "engineering.db")
    runs = history.list_runs()
    if len(runs) != 1:
        raise ValueError("Expected one isolated evaluation run.")
    return history, history.snapshot(runs[0]["id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New output directory outside the dataset")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--fps", type=float, default=5)
    parser.add_argument("--resume", type=Path, help="Read-only prior output. Infer only missing clips.")
    args = parser.parse_args()
    root, out = inside(args.data), args.out.resolve()
    source = args.resume.resolve() if args.resume else None
    if out.exists() or out.is_relative_to(root) or (source and out.is_relative_to(source)):
        parser.error("Choose a fresh directory outside the dataset and prior output.")
    inventory = load_nexar(root, "required")
    clips = nexar_index(root)
    detector = YoloxDetector(root / "models/yolox_tiny.onnx")
    out.mkdir(exist_ok=False, parents=True)
    history, snap = resume_run(source, out) if source else new_run(root, out)
    rid = snap["id"]
    if (snap["status"] != "waiting_review" or inventory.fingerprint != snap["dataset"]["fingerprint"]
            or snap.get("approval") or not snap.get("pending_review")):
        raise RuntimeError("Expected matching, unapproved revision")
    params = VideoParams(run_id=rid, revision=snap["revision"], sample_fps=args.fps, detector="yolox_tiny",
                         fov_deg=120, **snap["verification"]["params"])
    context = revision_context(history, params)
    prior = verify_summary(source, clips, detector.info, params, inventory.fingerprint,
                           standard_resume=True) if source else {}
    rows, results, reused = [], [], []
    for key, entry in clips.items():
        path = root / "nexar" / entry["file"]
        entry.update(sha256=inventory.files[entry["file"]], manifest=inventory.fingerprint)
        if source and (source / f"{key}.json").exists():
            result = reuse_clip(source / f"{key}.json", entry, detector.info, params, context, prior.get(key))
            if history.read_video(result.id) is not None:
                result.processing["source_video_id"] = result.id
                result.id = uuid.uuid4().hex
            reused.append(key)
        else:
            result = analyze_video(path, detector, params, video_id=uuid.uuid4().hex, dataset=entry)
        attach_revision(result, context)
        row = clip_row(result)
        result.processing["events_derived_at"] = time.time()
        (out / f"{key}.json").write_text(result.model_dump_json(), encoding="utf8")
        results.append(result)
        rows.append(row)
        print(len(rows), row, flush=True)
    if prior and aggregate(rows) != aggregate(list(prior.values())):
        raise ValueError("Replay metrics changed.")
    # Keep all previous executions intact when resuming an output that already contains video history.
    history.store_evaluation(results)
    if history.snapshot(rid) != snap:
        raise RuntimeError("Unexpected change to engineering revision.")
    events = [row for result in results for row in event_rows(result)]
    if events:
        with (out / "events.csv").open("x", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=events[0])
            writer.writeheader()
            writer.writerows(events)
    summary = {"run_id": rid, "revision": snap["revision"], "params": params.model_dump(),
               "reused_clips": reused, "review": review_totals(results), "revision_ref": context,
               "model": detector.info, "manifest": inventory.fingerprint, "clips": rows, "metrics": aggregate(rows)}
    (out / "report.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(summary["metrics"], summary["review"])


if __name__ == "__main__":
    main()
