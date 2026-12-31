from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.deps import Container, get_container
from app.domain.models import MemoryKind, Requirement, ReviewDecision, Scenario, SystemModel, VerificationReport
from app.examples import EXAMPLES
from app.export.sysml import to_sysml_v2
from app.export.trace import to_requirement_diagram
from app.judge.adversary import risk_map
from app.judge.aeb_sim import ENGINEERING_SUITE, run_suite, simulate
from app.judge.mermaid_parser import parse_mermaid
from app.judge.model_checker import check_model
from app.engineering import RunNotFound
from app.observability import event
from app.readiness import check_ready
from app.reliability import Failure, guard
from app.vision.render import validate_upload
from app.vision.schemas import VideoParams
from app.vision.service import ALLOWED

router = APIRouter(prefix="/api")


class StartRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=5, max_length=20000)
    title: str = Field("Untitled", max_length=256)
    policy: Literal["always", "conditional"] | None = None  # None = valeur par défaut du serveur


class AdversaryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ttc_threshold_s: float = Field(1.6, ge=0.3, le=4)
    sensor_range_m: float = Field(200, gt=0, le=500)
    sensor_latency_s: float = Field(0.1, ge=0, le=1)
    actuation_delay_s: float = Field(0.15, ge=0, le=1)
    pressure_rise_s: float = Field(0.2, ge=0, le=2)
    brake_decel_mps2: float = Field(8.0, ge=1, le=12)
    obstacle_speed_kph: float = Field(0, ge=0, le=100)


class MemoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: MemoryKind = "procedural"
    text: str = Field(min_length=3, max_length=1000)

    @field_validator("text")
    @classmethod
    def nonempty(cls, text: str):
        if len(text.strip()) < 3:
            raise ValueError("Provide at least three non-padding characters.")
        return text


def c() -> Container:
    return get_container()


@router.get("/health")
def health():
    k = c()
    return {"status": "ok", "llm": k.llm.label, "embeddings": k.memory.embedder.name, "checkpoints": k.settings.checkpoint_backend,
            "review_token_required": k.settings.review_token is not None, "hitl_policy": k.settings.hitl_policy,
            "video_max_seconds": k.settings.video_max_seconds, "video_max_mb": k.settings.video_max_mb}


@router.get("/ready", responses={503: {"description": "Local storage or service unavailable"}})
def ready():
    """Check worker admission and local storage. No model or provider calls."""
    check_ready(c())
    return {"status": "ready"}


@router.get("/examples")
def examples():
    return EXAMPLES


@router.post("/diagram/parse")
def parse(body: StartRun):
    model, issues = parse_mermaid(body.source, body.title)
    if not [i for i in issues if i.severity == "error"]:
        issues += check_model(model)
    return {"model": model, "issues": issues}


@router.post("/runs")
def start_run(body: StartRun):
    try:
        return {"run_id": c().runs.start(body.source, body.title, body.policy)}
    except Failure as exc:
        raise HTTPException(422, exc.info()) from None


@router.get("/runs")
def recent_runs():
    return c().runs.history.list_runs()


@router.get("/runs/{run_id}/history")
def run_history(run_id: str):
    return c().runs.history.history(run_id)


@router.get("/runs/{run_id}")
def get_run(run_id: str):
    return c().runs.snapshot(run_id)


@router.get("/runs/{run_id}/executions")
def run_executions(run_id: str):
    service = c().runs
    snapshot = service.history.snapshot(run_id, include_executions=True)
    return {"run_id": run_id, "status": snapshot["status"], "recoveries": snapshot["recoveries"],
            "durable": snapshot.get("checkpoint_backend", service.settings.checkpoint_backend) == "sqlite",
            "recovery_blocker": service.recovery_blocker(snapshot),
            "executions": snapshot["executions"]}


@router.post("/runs/{run_id}/recover")
def recover_run(run_id: str):
    c().runs.recover(run_id)
    return {"run_id": run_id}


@router.post("/runs/{run_id}/review")
def review(run_id: str, body: ReviewDecision, request: Request):
    token = c().settings.review_token
    if token is not None and not secrets.compare_digest(
            request.headers.get("authorization", "").encode(), f"Bearer {token.get_secret_value()}".encode()):
        event("review.denied", logging.WARNING, run_id=run_id)
        raise HTTPException(403, "A valid reviewer access token is required.")
    try:
        c().runs.review(run_id, body.model_dump(mode="json"))
    except Failure as exc:
        raise HTTPException(422, exc.info()) from None
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}


@router.get("/runs/{run_id}/events")
async def events(run_id: str, request: Request, after: int = Query(0, ge=0)):
    bus = c().bus

    async def gen():
        idx, idle = after, 0
        while not await request.is_disconnected():
            items = bus.get(run_id, idx)
            for e in items:
                idx = e["seq"]
                yield f"id: {idx}\ndata: {json.dumps(e)}\n\n"
            idle = 0 if items else idle + 1
            if idle and idle % 60 == 0:
                yield ": keepalive\n\n"
            await asyncio.sleep(0.25)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/simulate")
def sim(sc: Scenario):
    saved = c().runs.history.save_simulations([simulate(sc)])[0]
    event("simulation.saved", count=1)
    return saved


@router.post("/simulate/preview")
def preview(sc: Scenario):
    """Compute the overview replay without adding a run to engineering history."""
    return {**simulate(sc).model_dump(mode="json"), "executed_at": time.time()}


@router.get("/simulate/scenarios")
def scenarios():
    return ENGINEERING_SUITE


@router.get("/simulate/suite")
def preview_suite():
    """Keep the original read-only endpoint safe for prefetching."""
    return {"scenarios": ENGINEERING_SUITE, "results": [preview(sc) for sc in ENGINEERING_SUITE]}


@router.post("/simulate/suite")
def suite():
    saved = c().runs.history.save_simulations(run_suite())
    event("simulation.saved", count=len(saved))
    return {"scenarios": ENGINEERING_SUITE, "results": saved}


@router.get("/simulations")
def recent_simulations():
    return c().runs.history.recent_simulations()


@router.get("/simulations/{simulation_id}")
def saved_simulation(simulation_id: str):
    try:
        return c().runs.history.simulation(simulation_id)
    except RunNotFound:
        raise HTTPException(404, "Unknown simulation")


@router.get("/memory")
def list_memory(kind: MemoryKind | None = None):
    return c().memory.list(kind)


@router.post("/memory")
def add_memory(body: MemoryIn):
    try:
        guard(body.text)
    except Failure as exc:
        raise HTTPException(422, exc.info()) from None
    return c().memory.add(body.kind, body.text, {"source": "manual"})


@router.delete("/memory/{item_id}")
def delete_memory(item_id: str):
    if not c().memory.delete(item_id):
        raise HTTPException(404, "Unknown memory item")
    return {"ok": True}


@router.post("/adversary")
def adversary(body: AdversaryIn):
    params = body.model_dump(exclude={"obstacle_speed_kph"})
    return {**risk_map(params, body.obstacle_speed_kph).model_dump(mode="json"), "executed_at": time.time()}


def _export_inputs(run_id: str):
    snap = c().runs.snapshot(run_id)
    if snap["status"] != "completed" or not snap.get("approval"):
        raise HTTPException(409, "Only a human-approved revision can be exported.")
    ver = snap.get("verification")
    return (SystemModel(**snap["model"]), [Requirement(**q) for q in snap["requirements"]],
            VerificationReport(**ver) if ver else None, snap["revision"])


@router.get("/runs/{run_id}/export/sysml", response_class=PlainTextResponse)
def export_sysml(run_id: str):
    model, reqs, ver, revision = _export_inputs(run_id)
    return to_sysml_v2(model, reqs, ver) + f"// ADAS-Forge run {run_id} revision {revision}\n"


@router.get("/runs/{run_id}/export/trace", response_class=PlainTextResponse)
def export_trace(run_id: str):
    model, reqs, ver, revision = _export_inputs(run_id)
    return to_requirement_diagram(model, reqs, ver) + f"%% ADAS-Forge run {run_id} revision {revision}\n"


# ---------- Simulation par vidéo ----------
@router.get("/video")
def recent_videos():
    return c().videos.history.recent_videos()


@router.get("/video/nexar")
def nexar_clips():
    return [{key: entry[key] for key in ("clip_id", "label", "alert_s", "event_s")}
            for entry in c().videos.archive().values()]


@router.post("/video/nexar/{clip_id}")
def analyze_nexar(clip_id: str, params: VideoParams):
    return {"video_id": c().videos.start_nexar(clip_id, params)}


@router.post("/video/{video_id}/interrupt")
def interrupt_video(video_id: str):
    c().videos.interrupt(video_id)
    return {"ok": True}


def _store_upload(source, dest, limit_mb: int) -> None:
    """Copy in bounded chunks. Runs in a worker thread so a slow disk cannot stall other requests."""
    size = 0
    with open(dest, "xb") as out:
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            if size > limit_mb * 1024 * 1024:
                raise HTTPException(413, f"Video too large (limit {limit_mb} MB).")
            out.write(chunk)
    if not size:
        raise HTTPException(422, "Empty video.")


@router.post("/video")
async def upload_video(request: Request, file: UploadFile = File(...), ego_speed_kph: float = Form(50), fov_deg: float = Form(90),
                       closing_offset_kph: float = Form(0), lane_mode: str = Form("ego"), quality: str = Form("fast"),
                       detector: str = Form(""), confirm_frames: int = Form(3),
                       sample_fps: float | None = Form(None), confidence: float | None = Form(None),
                       classes: list[str] | None = Form(None), run_id: str | None = Form(None),
                       revision: int | None = Form(None), sensor_range_m: float = Form(200),
                       focal_length_px: float | None = Form(None), calibration_width_px: int | None = Form(None),
                       ttc_threshold_s: float = Form(1.6), sensor_latency_s: float = Form(0.1),
                       actuation_delay_s: float = Form(0.15), pressure_rise_s: float = Form(0.2),
                       brake_decel_mps2: float = Form(8.0)):
    import pathlib

    from pydantic import ValidationError

    k = c()
    form = await request.form()
    if any(name != "file" and name not in VideoParams.model_fields for name in form):
        raise HTTPException(422, "Unknown video parameter.")
    if any(name != "classes" and len(form.getlist(name)) != 1 for name in form):
        raise HTTPException(422, "Specify one file and one value per video parameter.")
    if not file.filename or len(file.filename) > 255 or any(ord(ch) < 32 for ch in file.filename):
        raise HTTPException(422, "Invalid video filename.")
    if file.size is not None and file.size > k.settings.video_max_mb * 1024 * 1024:
        raise HTTPException(413, f"Video too large (limit {k.settings.video_max_mb} MB).")
    ext = pathlib.Path(file.filename).suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(415, "Unsupported file type. Use an MP4 (H.264) file.")
    try:
        params = VideoParams(ego_speed_kph=ego_speed_kph, fov_deg=fov_deg, closing_offset_kph=closing_offset_kph,
                             lane_mode=lane_mode, quality=quality, detector=detector or None,
                             sample_fps=sample_fps, confidence=confidence, classes=classes,
                             run_id=run_id, revision=revision, sensor_range_m=sensor_range_m,
                             focal_length_px=focal_length_px, calibration_width_px=calibration_width_px,
                             confirm_frames=confirm_frames, ttc_threshold_s=ttc_threshold_s,
                             sensor_latency_s=sensor_latency_s, actuation_delay_s=actuation_delay_s,
                             pressure_rise_s=pressure_rise_s, brake_decel_mps2=brake_decel_mps2)
    except ValidationError as e:
        raise HTTPException(422, e.errors()[0]["msg"])
    vid, folder = k.videos.new_dir()
    dest = folder / f"video{ext}"
    try:
        await run_in_threadpool(_store_upload, file.file, dest, k.settings.video_max_mb)
        try:
            await run_in_threadpool(validate_upload, dest, k.settings.video_max_seconds)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        k.videos.start(vid, file.filename or dest.name, params)
    except (Exception, asyncio.CancelledError):
        dest.unlink(missing_ok=True)
        folder.rmdir()
        raise
    return {"video_id": vid}


@router.get("/video/{video_id}")
def get_video(video_id: str):
    return c().videos.get(video_id)


@router.get("/video/{video_id}/evidence")
def video_evidence(video_id: str):
    import re

    if not re.fullmatch(r"[a-f0-9]{8}(?:[a-f0-9]{24})?", video_id):
        raise HTTPException(404, "Unknown analysis")
    payload = c().videos.history.evidence_json(video_id)
    if payload is None:
        raise HTTPException(404, "No completed analysis in engineering history")
    return Response(payload, media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="analysis-{video_id}.json"'})


@router.get("/video/{video_id}/file")
def video_file(video_id: str):
    import mimetypes

    path = c().videos.video_path(video_id)
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "video/mp4")


@router.get("/video/{video_id}/processed")
def processed_video(video_id: str, download: bool = False):
    path = c().videos.processed_path(video_id)
    return FileResponse(path, media_type="video/mp4",
                        filename=f"adas-replay-{video_id}.mp4" if download else None)


class AebVideoIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    contact_s: float | None = Field(None, ge=0, le=3600)  # None: dataset annotation, then a clear camera jolt


@router.post("/video/{video_id}/aeb", status_code=202)
def build_aeb_video(video_id: str, body: AebVideoIn):
    try:
        c().videos.aeb.start(video_id, body.contact_s)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return c().videos.aeb.get(video_id)


@router.get("/video/{video_id}/aeb")
def aeb_video(video_id: str):
    return c().videos.aeb.get(video_id)


@router.get("/video/{video_id}/aeb/file")
def aeb_video_file(video_id: str, download: bool = False):
    path = c().videos.aeb.path(video_id)
    return FileResponse(path, media_type="video/mp4",
                        filename=f"aeb-applied-{video_id}.mp4" if download else None)


@router.get("/detectors")
def detectors():
    """Modèles disponibles + résultats du dernier banc d'essai (scripts/benchmark_detectors.py)."""
    import pathlib

    from app.vision.registry import DETECTORS

    f = pathlib.Path(__file__).resolve().parent.parent / "vision" / "benchmark_results.json"
    bench = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    measured = {r["name"]: r for r in bench["results"]} if bench else {}
    videos = c().videos
    models = [{"name": n, "label": m["label"], "size_mb": m["size_mb"], "map_coco": m["map_coco"],
               "local": videos.model_path(n).is_file(), "analysis_fps": m["analysis_fps"],
               "ms_per_image": measured.get(n, {}).get("ms_per_image"), "map50": measured.get(n, {}).get("map50"),
               "recall": measured.get(n, {}).get("recall"), "precision": measured.get(n, {}).get("precision")} for n, m in DETECTORS.items()]
    return {"models": models, "benchmark": bench["meta"] if bench else None,
            "allow_download": videos.s.vision_allow_download}
