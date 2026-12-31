"""Bind archived labels and revision references without granting any approval."""
from pathlib import Path

from app.datasets import DatasetError, _table, _timing
from app.engineering import RunConflict
from app.vision.schemas import RequirementLink, VideoParams, VideoResult


def nexar_index(data: Path, *, directory="nexar") -> dict:
    root = data / directory
    if not root.is_dir() or root.is_symlink():
        raise DatasetError("Missing Nexar directory.")
    files = {}
    common = {"id", "time_of_alert", "time_of_event"}
    labels = _table(root, "train.csv", common | {"target"}, files)
    rows = _table(root, "selection.csv", common | {"label", "local"}, files,
                  extra_columns={"path", "scene", "weather", "light"})
    entries = {}
    for key, row in rows.items():
        timing = _timing(row, "selection.csv")
        name = ("collision" if timing else "normal") + f"/{key}.mp4"
        path = root / name
        if (key not in labels or labels[key]["target"] != row["label"] or
                _timing(labels[key], "train.csv") != timing or row["local"].replace(chr(92), "/") != name
                or path.is_symlink() or path.parent.is_symlink() or not path.is_file()
                or not path.resolve().is_relative_to(root.resolve())):
            raise DatasetError("Invalid Nexar reference.")
        entries[key] = {"name": "Nexar", "clip_id": key, "file": name, "label": int(row["label"]),
                        "alert_s": timing[0] if timing else None, "event_s": timing[1] if timing else None,
                        "tables": files}
    return entries


def revision_context(history, params: VideoParams, dataset: dict | None = None):
    if not params.run_id:
        return None
    snap = history.snapshot(params.run_id)
    if (snap["revision"] != params.revision or snap["status"] not in ("waiting_review", "completed")
            or not snap.get("verification") or snap.get("profile") != "aeb"):
        raise RunConflict("Select the current published AEB revision with simulation parameters.")
    ver = snap["verification"]
    if any(getattr(params, key, None) != value for key, value in ver["params"].items()):
        raise RunConflict("Analysis settings differ from the selected revision.")
    if dataset:
        archive = snap.get("dataset") or {}
        files = archive.get("files", {})
        if (archive.get("status") != "available" or dataset["file"] not in files
                or any(files.get(name) != digest for name, digest in dataset["tables"].items())):
            raise RunConflict("Nexar clip or labels do not match the selected revision.")
        dataset.update(sha256=files[dataset["file"]], manifest=archive["fingerprint"])
    return {"run_id": params.run_id, "revision": params.revision, "status_at_start": snap["status"],
            "sources": ver["sources"], "assumed": ver["assumed"], "params": ver["params"],
            "requirements": [{k: r[k] for k in ("uid", "version", "id", "block_ids", "text", "status")}
                             for r in snap["requirements"]]}


REASONS = {
    "ttc_threshold_s": "TTC trigger in the replay. Confirm target and timing with telemetry.",
    "sensor_range_m": "Sensing range in the longitudinal model. No independent distance measurement.",
    "sensor_latency_s": "Sensing delay used in replay. The vehicle sensor clock is unavailable.",
    "brake_decel_mps2": "Deceleration input to the what-if. No measured acceleration.",
    "actuation_delay_s": "Actuation delay in replay. No recorded actuator response.",
    "pressure_rise_s": "Brake pressure buildup in the what-if. No measured brake pressure.",
}


def attach_revision(result: VideoResult, context: dict | None):
    result.revision_ref = context
    for event in result.events:
        event.requirements.clear()
        if not context or event.kind == "steady_gap":
            continue
        triggered = any(r["source_frame"] in event.frames and r["track_id"] == event.track_id
                        for r in result.validation.get("requests", []))
        for req in context["requirements"]:
            keys = [k for k, sources in context["sources"].items() if req["id"] in sources
                    and k in REASONS and (k not in ("brake_decel_mps2", "sensor_range_m", "pressure_rise_s") or event.simulation)
                    and (k != "actuation_delay_s" or event.simulation or triggered)]
            # Keep parameter provenance separate when a requirement's target is out of scope.
            if "stationary" in req["text"].lower() and event.scenario_id not in {"ccrs-30", "ccrs-50", "ccrs-80"}:
                continue
            if not keys:
                continue
            if event.kind == "person_entering_path":
                # A person track alone does not exercise a stationary-vehicle requirement.
                keys = [k for k in keys if k == "ttc_threshold_s" and "vehicle" not in req["text"].lower()]
                if not keys:
                    continue
                reason = "Potential path entry warrants controller review. No calibrated pedestrian TTC."
            else:
                reason = " ".join(REASONS[k] for k in keys)
            event.requirements.append(RequirementLink(req_id=req["id"], uid=req["uid"], version=req["version"],
                                      reason=reason, outcome="human_review" if "ttc_threshold_s" in keys
                                      else "not_verifiable"))
