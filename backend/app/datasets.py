"""Read only the Nexar artifacts actually produced by the project's scripts."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import statistics
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

RESULT_FILE = re.compile(r"results_yolox_(?:nano|tiny|s|m|l|x)(?:_c[1-9][0-9]*)?\.csv")


def manifest_hash(files: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


class DatasetError(ValueError):
    """Safe to display. Never include a raw field, absolute path or file contents."""


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    file: str
    anticipated_ids: list[str]
    missed_ids: list[str]
    normal_alarm_ids: list[str]
    collision_off_window: int = Field(ge=0)
    median_lead_s: float | None = Field(ge=0)


class DatasetContext(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["available", "unavailable", "disabled", "not_applicable"]
    note: str
    fingerprint: str | None = None
    files: dict[str, str] = Field(default_factory=dict)
    labels: int = 0
    collision_ids: list[str] = Field(default_factory=list)
    normal_ids: list[str] = Field(default_factory=list)
    evaluations: list[Evaluation] = Field(default_factory=list)

    @model_validator(mode="after")
    def consistent_manifest(self):
        ids = self.collision_ids + self.normal_ids
        if self.status != "available":
            if self.fingerprint is not None or self.files or ids or self.evaluations or self.labels:
                raise ValueError("Inactive dataset has observations.")
            return self
        if (not self.collision_ids or not self.normal_ids or len(set(ids)) != len(ids)
                or any(not re.fullmatch(r"[0-9]{5}", key) for key in ids) or self.labels < len(ids)):
            raise ValueError("Invalid selected clip IDs.")
        tables = {item.file for item in self.evaluations}
        expected = {"train.csv", "selection.csv"} | tables
        expected.update(f"collision/{key}.mp4" for key in self.collision_ids)
        expected.update(f"normal/{key}.mp4" for key in self.normal_ids)
        if (not tables or len(tables) != len(self.evaluations) or set(self.files) != expected
                or any(not RESULT_FILE.fullmatch(name) for name in tables)
                or any(not re.fullmatch(r"[0-9a-f]{64}", value) for value in self.files.values())
                or self.fingerprint != manifest_hash(self.files)):
            raise ValueError("Dataset manifest does not match its fingerprint or selection.")
        for item in self.evaluations:
            alarms = item.normal_alarm_ids
            if (sorted(item.anticipated_ids + item.missed_ids) != sorted(self.collision_ids)
                    or len(set(alarms)) != len(alarms) or set(alarms) - set(self.normal_ids)
                    or bool(item.anticipated_ids) != (item.median_lead_s is not None)):
                raise ValueError("Archived detector results do not match the selected clips.")
        return self

    def observations(self) -> list[dict]:
        return [{"source": e.file, "anticipated": len(e.anticipated_ids), "collisions": len(self.collision_ids),
                 "normal_with_alarm": len(e.normal_alarm_ids), "normal": len(self.normal_ids),
                 "median_lead_s": e.median_lead_s, "off_window": e.collision_off_window}
                for e in self.evaluations]


def discover(root: Path) -> dict[str, list[str]]:
    """Inventory local artifacts. Never open databases or load models during discovery."""
    kinds = {".mp4": "videos", ".csv": "tables", ".md": "reports", ".onnx": "models",
             ".db": "sqlite", ".sqlite": "sqlite"}
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root.resolve()):
            kind = kinds.get(path.suffix.lower(), "other")
            result.setdefault(kind, []).append(path.relative_to(root).as_posix())
    return result


def _number(value: str, location: str) -> float:
    try:
        n = float(value)
    except ValueError:
        raise DatasetError(f"{location}: missing or invalid number.") from None
    if not math.isfinite(n) or n < 0:
        raise DatasetError(f"{location}: expected a finite nonnegative number.")
    return n


def _table(root: Path, name: str, fields: set[str], files: dict, *, extra_columns: set[str] | None = None) -> dict[str, dict]:
    path = root / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16_000_000:
        raise DatasetError(f"{name}: missing, redirected or oversized table.")
    raw = path.read_bytes()
    files[name] = hashlib.sha256(raw).hexdigest()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = reader.fieldnames or []
    if len(set(header)) != len(header) or set(header) not in (fields, fields | (extra_columns or set())):
        raise DatasetError(f"{name}: incorrect or duplicate CSV columns.")
    rows = {}
    for i, row in enumerate(reader, 2):
        if None in row or None in row.values() or not re.fullmatch(r"[0-9]{5}", row["id"]):
            raise DatasetError(f"{name} row {i}: invalid record or clip ID.")
        if row["id"] in rows or row.get("label", row.get("target")) not in ("0", "1"):
            raise DatasetError(f"{name} row {i}: duplicate ID or invalid label.")
        rows[row["id"]] = row
    if not rows:
        raise DatasetError(f"{name}: empty table.")
    return rows


def _timing(row: dict, name: str) -> tuple[float, float] | None:
    if row.get("label", row.get("target")) == "0":
        if row["time_of_alert"] or row["time_of_event"]:
            raise DatasetError(f"{name}: unexpected event on normal clip.")
        return None
    alert, event = (_number(row[k], name) for k in ("time_of_alert", "time_of_event"))
    if alert > event:
        raise DatasetError(f"{name}: alert follows event.")
    return alert, event


def _clip(root: Path, name: str, event: float | None) -> str:
    import cv2

    path = root / name
    if (path.is_symlink() or path.parent.is_symlink() or not path.is_file()
            or not path.resolve().is_relative_to(root.resolve())):
        raise DatasetError(f"{name}: missing or redirected video.")
    with path.open("rb") as handle:
        head = handle.read(12)
        if head[4:8] != b"ftyp":
            raise DatasetError(f"{name}: invalid MP4 header.")
        digest = hashlib.sha256(head)
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    video = cv2.VideoCapture(str(path))
    try:
        fps, count = video.get(cv2.CAP_PROP_FPS), video.get(cv2.CAP_PROP_FRAME_COUNT)
        if not (math.isfinite(fps) and fps > 0 and math.isfinite(count) and count > 0 and video.grab()):
            raise DatasetError(f"{name}: unreadable video.")
        if event is not None and event > count / fps + 1 / fps:
            raise DatasetError(f"{name}: event outside video.")
    finally:
        video.release()
    return digest.hexdigest()


def _evaluation(root, name, selected, files) -> Evaluation:
    rows = _table(root, name, {"id", "label", "target_seen", "anticipated", "false_alarms", "lead_time_s"}, files)
    if rows.keys() != selected.keys():
        raise DatasetError(f"{name}: expected exactly one result per selected clip.")
    hits, misses, alarms, leads = [], [], [], []
    outside = 0
    for key, row in sorted(rows.items()):
        loc = f"{name} clip {key}"
        if (row["label"] != selected[key]["label"] or _number(row["target_seen"], loc) > 1
                or row["anticipated"] not in ("True", "False")
                or not re.fullmatch(r"[0-9]{1,9}", row["false_alarms"])):
            raise DatasetError(f"{loc}: invalid result or label mismatch.")
        alarm_count = int(row["false_alarms"])
        timing = _timing(selected[key], loc)
        if row["anticipated"] == "True":
            lead = _number(row["lead_time_s"], loc)
            if timing is None or lead > timing[1] - max(0, timing[0] - 2) + 0.005:
                raise DatasetError(f"{loc}: lead time outside the scoring window.")
            hits.append(key)
            leads.append(lead)
        elif row["lead_time_s"]:
            raise DatasetError(f"{loc}: unexpected lead without anticipation.")
        elif timing:
            misses.append(key)
        if timing:
            outside += alarm_count
        elif alarm_count:
            alarms.append(key)
    return Evaluation(file=name, anticipated_ids=hits, missed_ids=misses, normal_alarm_ids=alarms,
                      collision_off_window=outside, median_lead_s=statistics.median(leads) if leads else None)


def load_nexar(data: Path, mode: Literal["auto", "required", "off"] = "auto") -> DatasetContext:
    if mode == "off":
        return DatasetContext(status="disabled", note="Nexar context disabled by configuration.")
    root = data / "nexar"
    if not root.exists() and not root.is_symlink() and mode == "auto":
        return DatasetContext(status="unavailable", note="No local Nexar data. No field evaluation was performed.")
    if not root.is_dir() or root.is_symlink():
        raise DatasetError("Missing or redirected Nexar directory.")
    try:
        files = {}
        common = {"id", "time_of_alert", "time_of_event"}
        labels = _table(root, "train.csv", common | {"target"}, files)
        # Archived selections use five columns. The download script also writes
        # descriptive metadata. Never use the remote "path" to locate a clip.
        selected = _table(root, "selection.csv", common | {"label", "local"}, files,
                          extra_columns={"path", "scene", "weather", "light"})
        times = {k: _timing(r, f"train.csv clip {k}") for k, r in labels.items()}
        positive, negative = [], []
        for key, row in sorted(selected.items()):
            timing = _timing(row, f"selection.csv clip {key}")
            if key not in labels or row["label"] != labels[key]["target"] or timing != times[key]:
                raise DatasetError(f"selection.csv clip {key}: mismatched label or timing.")
            expected = ("collision" if timing else "normal") + f"/{key}.mp4"
            if row["local"].replace("\\", "/") != expected:
                raise DatasetError(f"selection.csv clip {key}: invalid video path.")
            files[expected] = _clip(root, expected, timing[1] if timing else None)
            (positive if timing else negative).append(key)
        names = [p.name for p in sorted(root.glob("results_*.csv")) if RESULT_FILE.fullmatch(p.name)]
        if not names or not positive or not negative:
            raise DatasetError("Nexar evaluation requires result tables and both clip classes.")
        evaluations = [_evaluation(root, name, selected, files) for name in names]
        fingerprint = manifest_hash(files)
        return DatasetContext(status="available", fingerprint=fingerprint, labels=len(labels), files=files,
                              collision_ids=positive, normal_ids=negative, evaluations=evaluations,
                              note="Historical Nexar detector results only. No vehicle calibration or acceptance verdict.")
    except (OSError, UnicodeError, csv.Error) as exc:
        raise DatasetError("Unreadable Nexar input or invalid CSV encoding.") from exc
