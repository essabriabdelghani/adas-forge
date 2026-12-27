"""Read-only, opt-in by presence. Never invent substitutes for absent project files."""
import csv
import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.datasets import DatasetContext, DatasetError, discover, load_nexar
from app.deps import build_container
from app.vision.detector import YoloxDetector
from scripts.download_nexar_sample import choose
from tests.conftest import AEB, wait_status

DATA = Path(__file__).resolve().parents[1] / "data"
NEXAR = DATA / "nexar"
real = pytest.mark.skipif(not NEXAR.is_dir(), reason="Local Nexar artifacts are not distributed with the code")


def test_discovery_and_missing_data(tmp_path):
    assert discover(tmp_path) == {}
    assert load_nexar(tmp_path).status == "unavailable"
    with pytest.raises(DatasetError):
        load_nexar(tmp_path, "required")
    (tmp_path / "nexar").mkdir()
    with pytest.raises(DatasetError):
        load_nexar(tmp_path)
    assert load_nexar(tmp_path, "off").status == "disabled"


@pytest.mark.parametrize("broken", [b"\xff", b"", b"id,target,id\n", b"id,time_of_event,time_of_alert,target\n1,,,0"])
def test_corrupt_table_fails_closed(tmp_path, broken):
    directory = tmp_path / "nexar"
    directory.mkdir()
    (directory / "train.csv").write_bytes(broken)
    with pytest.raises(DatasetError):
        load_nexar(tmp_path)


@real
def test_downloader_selection_with_windows_filenames(tmp_path):
    root = tmp_path / "nexar"
    root.mkdir()
    shutil.copyfile(NEXAR / "train.csv", root / "train.csv")
    with (NEXAR / "selection.csv").open(encoding="utf-8-sig") as reader:
        files = [row["local"].replace("\\", "/") for row in csv.DictReader(reader)]
    with (root / "train.csv").open(encoding="utf-8-sig") as reader:
        chosen = choose(files, list(csv.DictReader(reader)), n_pos=1, n_neg=1)
    assert len(chosen) == 2
    for row in chosen:
        filename = row["path"]
        (root / filename).parent.mkdir(exist_ok=True)
        shutil.copyfile(NEXAR / filename, root / filename)
        row["local"] = filename.replace("/", "\\")
    with (root / "selection.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=chosen[0].keys())
        writer.writeheader()
        writer.writerows(chosen)
    report = "results_yolox_tiny_c3.csv"
    ids = {r["id"] for r in chosen}
    with (NEXAR / report).open() as source, (root / report).open("w", newline="") as dest:
        reader = csv.DictReader(source)
        writer = csv.DictWriter(dest, fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerows(row for row in reader if row["id"] in ids)
    loaded = load_nexar(tmp_path, "required")
    assert set(loaded.normal_ids + loaded.collision_ids) == ids
    assert all(row["path"] in loaded.files for row in chosen)


@real
def test_record_level_provenance_and_statistics():
    inventory = discover(DATA)
    d = load_nexar(DATA, "required")
    assert len(inventory["videos"]) >= 30 and d.labels == 1500
    assert len(d.collision_ids) == 20 and len(d.normal_ids) == 10
    assert set(d.files) >= {"train.csv", "selection.csv", "collision/00822.mp4", "normal/01924.mp4"}
    assert d.files["selection.csv"] == hashlib.sha256((NEXAR / "selection.csv").read_bytes()).hexdigest()
    for name, digest in d.files.items():
        with (NEXAR / name).open("rb") as source:
            assert hashlib.file_digest(source, "sha256").hexdigest() == digest
    assert d.fingerprint == hashlib.sha256(json.dumps(d.files, sort_keys=True).encode()).hexdigest()
    bad = d.model_dump()
    bad["files"]["selection.csv"] = "0" * 64
    with pytest.raises(ValidationError):
        DatasetContext.model_validate(bad)
    bad = d.model_dump()
    bad["evaluations"][0]["missed_ids"].append(d.collision_ids[0])
    with pytest.raises(ValidationError):
        DatasetContext.model_validate(bad)
    for item in d.evaluations:
        assert set(item.anticipated_ids + item.missed_ids) == set(d.collision_ids)
        assert set(item.normal_alarm_ids) <= set(d.normal_ids)
        # Independent check against the original archived reports.
        summary = (NEXAR / item.file.replace("results_", "summary_").replace(".csv", ".md")).read_text("utf8")
        assert f"{len(item.anticipated_ids)} / {len(d.collision_ids)}" in summary
        assert f"{item.median_lead_s} s" in summary
        assert f"{len(item.normal_alarm_ids)} / {len(d.normal_ids)}" in summary
        assert f": {item.collision_off_window}\n" in summary


@real
@pytest.mark.parametrize("field,value", [("local", "../private.mp4"), ("time_of_alert", "nan"), ("label", "0")])
def test_selection_cannot_redirect_or_relabel(tmp_path, field, value):
    root = tmp_path / "nexar"
    root.mkdir()
    shutil.copyfile(NEXAR / "train.csv", root / "train.csv")
    with (NEXAR / "selection.csv").open() as reader:
        row = next(r for r in csv.DictReader(reader) if r["label"] == "1")
    row[field] = value
    with (root / "selection.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=row.keys())
        writer.writeheader()
        writer.writerow(row)
    with pytest.raises(DatasetError, match="selection.csv"):
        load_nexar(tmp_path)


@real
def test_nexar_informs_real_graph_and_remains_separate_from_acceptance(tmp_path):
    # Copy only the semantic memory store, never write a checkpoint or a review into project data.
    if (DATA / "memory.db").exists():
        with sqlite3.connect((DATA / "memory.db").as_uri() + "?mode=ro", uri=True) as src:
            with sqlite3.connect(tmp_path / "memory.db") as dst:
                src.backup(dst)
    s = Settings(data_dir=str(tmp_path), dataset_dir=str(DATA), nexar_mode="required", checkpoint_backend="sqlite",
                 llm_provider="mock", embedding_provider="hash", _env_file=None)
    c = build_container(s)
    rid = c.runs.start(AEB)
    snap = wait_status(c.runs, rid, "waiting_review", timeout=90)
    dataset = snap["dataset"]
    assert len(dataset["files"]) >= 34 and len(dataset["fingerprint"]) == 64
    journal = c.runs.history.history(rid)
    for rev in journal["revisions"]:
        assert rev["provenance"]["dataset"] == dataset["fingerprint"]
        assert "results_yolox_tiny_c3.csv" in rev["provenance"]["prompt"]
        assert any("results_yolox_tiny" in q["rationale"] for q in rev["requirements"])
    assert len(snap["verification"]["outcomes"]) == 4
    assert not snap.get("approval") and not snap["trace"]
    assert all(q["status"] == "draft" for q in snap["requirements"])
    assert sum(e["node"] == "load_dataset" for e in journal["executions"]) == 1
    assert journal["executions"][-1]["data_refs"]["dataset"] == dataset["fingerprint"]
    assert any("normal clips" in r for r in snap["gate_reasons"])


@real
def test_project_data_survives_checkpoint_loss_and_redraft(tmp_path, monkeypatch):
    from app.graph import builder

    settings = Settings(data_dir=str(tmp_path), dataset_dir=str(DATA), nexar_mode="required",
                        checkpoint_backend="sqlite", llm_provider="mock", embedding_provider="hash", _env_file=None)
    first = build_container(settings)
    saver = first.runs.graph.checkpointer
    put, writes = saver.put, saver.put_writes

    def missing_checkpoint(config, checkpoint, *args, **kwargs):
        if checkpoint["channel_values"].get("next_node") == "retrieve_memory":
            raise sqlite3.OperationalError("checkpoint lost after dataset commit")
        return put(config, checkpoint, *args, **kwargs)

    def missing_writes(config, items, *args, **kwargs):
        if any(key == "dataset" for key, _ in items):
            raise sqlite3.OperationalError("dataset writes lost")
        return writes(config, items, *args, **kwargs)

    monkeypatch.setattr(saver, "put", missing_checkpoint)
    monkeypatch.setattr(saver, "put_writes", missing_writes)
    rid = first.runs.start(AEB)
    wait_status(first.runs, rid, "interrupted", 90)
    saved = next(e["output"]["dataset"] for e in first.runs.history.executions(rid)
                 if e["node"] == "load_dataset" and e["status"] == "succeeded")
    # A resumed run must not silently substitute an updated archive.
    def no_reload(*args):
        raise AssertionError("unexpected dataset reload")

    monkeypatch.setattr(builder, "load_nexar", no_reload)
    second = build_container(settings)
    second.runs.recover(rid)
    snap = wait_status(second.runs, rid, "waiting_review", 45)
    assert snap["dataset"] == saved and saved["status"] == "available"
    second.runs.review(rid, {"decision": "reject", "reviewer": "Test fixture", "revision": snap["revision"],
                             "gate_id": snap["pending_review"]["gate_id"], "feedback": "Review false activation"})
    revised = wait_status(second.runs, rid, "waiting_review", 45)
    journal = second.runs.history.history(rid)
    assert revised["revision"] > snap["revision"] and revised["dataset"] == saved
    assert [e["status"] for e in journal["executions"] if e["node"] == "load_dataset"] == ["succeeded", "reused"]
    for rev in journal["revisions"]:
        assert rev["provenance"]["dataset"] == saved["fingerprint"]
        assert all(e["file"] in rev["provenance"]["prompt"] for e in saved["evaluations"])
    assert not revised.get("approval") and not revised["trace"]


@real
def test_real_model_and_clip_decode_offline():
    import cv2

    weights = DATA / "models/yolox_tiny.onnx"
    if not weights.exists():
        pytest.skip("Local detector weights unavailable")
    detector = YoloxDetector(weights)
    video = cv2.VideoCapture(str(NEXAR / "collision/00822.mp4"))
    try:
        ok, frame = video.read()
        assert ok and frame.size
        detections = detector.detect(frame)
        assert isinstance(detections, list)
        assert all(0 <= d.score <= 1 for d in detections)
    finally:
        video.release()
