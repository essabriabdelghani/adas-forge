# ADAS-Forge

![AEB scenario illustration](docs/aeb-cars.svg)

**Trace a braking requirement from a system diagram to a human decision.** ADAS-Forge drafts versioned requirements, runs deterministic checks, and lets a reviewer examine a real road video alongside a longitudinal braking model. The reviewer can attach a specific observation to an edit and retrieve the supporting evidence after restart.

[Windows demo and presentation script](docs/p06-demo.md) · [Verification results](docs/p06-verification.md) · [AEB equations and scenarios](docs/aeb-physics.md) · [Engineering history](docs/engineering-history.md)

> **Scope and safety**
>
> Run this workbench on a trusted local machine. The mock writer and hash embeddings work offline once dependencies and local assets are available. External providers can receive project content when enabled. The workbench sends no commands to a vehicle. Monocular range, closing speed and TTC depend on assumptions. A modeled outcome or a human approval provides no guarantee of collision avoidance, vehicle validation or automotive safety certification.

## A worked example

A 19-second Nexar dashcam recording produced **378 detections, 95 local tracks and one eligible projection** in a verified run. The reviewer followed event E001 to the TTC requirement, edited its rationale, inspected fresh checks and took a separate approval action in a disposable test.

| Observation from clip 00171 | Interpretation |
|---|---|
| Track 6, frame 234 at 7.800 s | Anchor for the event and the constant-target-speed projection |
| Request at 9.400 s, replay onset at 9.600 s | Controller response to sampled, delayed camera estimates |
| Projected onset at 11.210 s | Independent solver prediction from a 7.429 m estimated gap and 44.61 km/h inferred target speed |
| Matched speed with 2.045 m remaining | Modeled result under the recorded assumptions. No physical brake signal was available. |

A second real recording, 00208, produced a replay request but no eligible projection. Its anchor geometry failed the longitudinal check. These two observations show how the application handles different inputs. They do not measure detector accuracy.

## Architecture

```mermaid
flowchart LR
    Engineer[Engineer] --> UI[React workbench]
    UI <-->|HTTP and SSE| API[FastAPI]
    API --> Runs[Run service]
    API --> Video[Video service]
    Runs --> Graph[LangGraph]
    Graph --> Writer[Offline writer or LiteLLM]
    Graph --> Judge[Validation and AEB checks]
    Graph --> Gate[Human review gate]
    Gate -->|Decision and revision| DB[(Engineering history)]
    Runs --> DB
    Video -->|Completed analysis| DB
    Video --> Media[(Source and processed media)]
    Graph --> Checkpoints[(Checkpoints)]
    Graph --> Memory[(Retrieval memory)]
    DB -->|Evidence and history| API
```

- **Frontend** — React 18, TypeScript, Vite, Tailwind, React Flow and Mermaid. [App](frontend/src/App.tsx) coordinates the diagram, agent timeline, Review, Verification, Video replay, Traceability, Exports and memory views. [useRun](frontend/src/lib/useRun.ts) reconciles server events and snapshots. [useVideo](frontend/src/lib/useVideo.ts) manages status polling, retries and tab-local selection.
- **Backend** — Python, FastAPI, Pydantic, LangGraph and SQLite. [Application lifespan](backend/app/main.py) owns the [dependency container](backend/app/deps.py). The run and video services share [worker admission and shutdown](backend/app/workers.py). Use one local server process. Video concurrency is limited to two jobs per service.
- **Engineering** — The [graph](backend/app/graph/builder.py) parses the diagram, checks the model, retrieves context and drafts requirements. The [judge](backend/app/judge) checks requirements, executes applicable AEB tests and explores adverse scenarios. A generated draft can be revised before the gate. A person decides whether to approve the reviewed revision.
- **Storage** — Under `DATA_DIR`, `engineering.db` records runs, revisions, evidence, reviews, executions, simulations and video jobs. `checkpoints.db` stores graph progress with SQLite checkpointing. `memory.db` holds retrieval knowledge, memories and saved rules. Uploaded inputs and processed files live under `videos/{video_id}`. Back up the complete directory after stopping writers.

### What the verification checks

The AEB profile accepts [specific requirement forms](docs/engineering-history.md#executed-evidence) with one named block per physical clause. In the fusion example, four scenarios check three timing requirements each. They compare the brake request with the TTC threshold, measure the warning lead and check both brake onset and deceleration. The generated actuator requirement allows 150 ms for onset and 350 ms to reach 8 m/s², both measured from the request. The simulation uses the slowest pressure buildup that these limits allow. A collision-free run can still fail an individual requirement and block approval.

The limiting sensor range and latency are model inputs. Each sensor needs independent measurements, and the fusion update rate needs a timestamped stream. The verifier also repeats the suite with fused data one update interval old and blocks a rate that is too slow for the braking threshold. In the example, 20 Hz passes this repeat with only 4 cm left in the 80 km/h case. These three example requirements remain marked untested. The exports record the verdict for each requirement version. Human approval covers the wording.

### Perception, replay and simulation

```mermaid
flowchart TD
    Upload[Upload or indexed clip] --> Clock[Validate and decode presentation timestamps]
    Clock --> Tiny[YOLOX Tiny via ONNX Runtime]
    Tiny --> Tracking[Per-class detections and local tracks]
    Tracking --> Estimate[Lead selection and estimated closure]
    Estimate --> Replay[Delayed TTC controller]
    Replay --> Events[Event intervals and supporting observations]
    Events --> Eligible{Projection eligible?}
    Eligible -->|Yes| Physics[Longitudinal sensitivity case]
    Eligible -->|No| Reason[Record reason for withholding]
    Physics --> Evidence[Stored analysis]
    Reason --> Evidence
    Evidence --> MP4[Render and verify H.264 MP4]
    MP4 --> Review[Select event and requirement for review]
```

1. The [upload route](backend/app/api/routes.py) checks parameters, extension, size, container signature and a decoded image. [PyAV](backend/app/vision/frames.py) uses presentation timestamps relative to the first frame. A nominal frame stride determines which images reach the detector. On variable-rate sources the time between samples varies. Missing or non-increasing timestamps fail explicitly.
2. [YOLOX](backend/app/vision/detector.py) fits BGR pixels onto a padded canvas, runs float32 inference on CPU, decodes boxes, filters road classes and applies class-specific nonmaximum suppression. The analysis records model SHA-256, runtime and settings. [Tracking](backend/app/vision/tracking.py) uses same-class overlap and bounded centre prediction. Occlusion can break an identity.
3. The [analyzer](backend/app/vision/analyzer.py) estimates distance from apparent width and horizontal field of view. Supply horizontal focal length and the matching decoded image width in pixels when known. Otherwise the analysis labels the field of view as assumed. The recorded 90° and 120° distance factors show sensitivity to this choice for the same box and object width. They give no statistical confidence interval. The analyzer fits recent distances on the same lead track to estimate closure. The [controller](backend/app/vision/controller.py) consumes distinct delayed readings. A lead change or missing reading resets confirmation. The request and simulated actuation can occur on different ticks.
4. [Event logic](backend/app/vision/events.py) retains the interval, track, source frames, anchor, uncertainty and candidate assessments. Eligible events automatically run the [solver](backend/app/judge/aeb_sim.py) using an estimated gap and a constant target speed. The saved case includes its scenario, metrics and baseline comparison. Extra assumed closure affects replay only.
5. The [renderer](backend/app/vision/render.py) decodes the source again and checks frame indices and timing before encoding a silent H.264 MP4. It verifies packet timestamps and durations. Source and output retrieval check available digests. Playback supports HTTP range requests.

### The same video with AEB applied

Tick **This video shows a collision** before the analysis, or use **Build the video with AEB** on a finished one. The page then plays the original clip beside a version in which the car brakes. It is a simulation built from the original images.

1. The [impact time](backend/app/vision/counterfactual.py) comes from the reviewer, then from a dataset annotation, then from a camera jolt that clearly stands out. Without a clear jolt the page suggests up to three moments and waits for a choice.
2. The unbraked approach uses the closing speed of the tracked vehicle if that vehicle would reach contact within one second of the impact. Otherwise it assumes a stationary obstacle at the assumed ego speed.
3. The same solver as the acceptance suite brakes from that approach with the TTC threshold, latency, actuation delay, pressure buildup and deceleration of the analysis.
4. Each output image is the original frame at the modeled gap, so the picture slows down and holds where the car stops. No image is generated. If the model still collides, the video shows the impact and its reduced speed.

The model assumes the obstacle is detected on time. On the 20 local collision clips the camera replay itself requested braking before the annotated event in three. The page shows the camera's own request time beside the result. Other traffic slows down with the picture, and swerving is not modeled. The [job](backend/app/vision/aeb_video.py) stores its MP4 and a hashed record beside the analysis and leaves the analysis unchanged, so this video cannot support a review decision.

### Review and traceability

For evidence-linked work, **open a pending AEB revision before uploading**. Keep its simulation parameters selected. An unlinked upload cannot be retroactively attributed to that revision.

- Expand an event and choose **Review event**. Select an associated requirement when available. The proposed rationale uses that observation and explains the uncertainty. **Add note to editable draft** inserts it locally and keeps the event and requirement linked through reload. The server checks new citation identifiers against the attached evidence. **Improve manually** opens the general editor. Neither action publishes a change.
- **Request changes** holds the current revision. **Reject and send back to the agent** asks for a redraft. Both require a reason. Saving edits creates a new version and reruns checks. **Approve revision** is a separate action and is unavailable while editing or blocked. Wait for the durable outcome.
- [SQLite history](backend/app/engineering.py) checks the current gate and [resolves selected video evidence](backend/app/vision/history.py) in the review transaction. A snapshot preserves the event, track, supporting observations, linked UID/version, parameters and simulation. The edited revision references its source decision. Earlier footage remains evidence for the original revision.
- In **Traceability**, expand the input and resulting revisions. Download history JSON and the separate source, analysis and processed artifacts. The manifest identifies the exact analysis bytes and available media hashes. Missing historical provenance remains explicitly unavailable. Tab-local drafts are temporary. The reviewer token field is never saved with the draft.

## Run with Docker

Start Docker, then run this from the repository root.

```powershell
docker compose up -d --build --wait
```

Open http://127.0.0.1:8081. The image includes the Tiny detector, so video replay needs no extra file. Reviews and videos stay in the `adasforge-data` volume after `docker compose down`. Settings go in the optional `backend/.env`. The ports accept local connections only. The [operations guide](docs/production-quality.md) covers ports, recovery and checks.

## Run on Windows

Use Python 3.11, Node 22, npm and a current H.264-capable browser. The tested setup uses CPU inference, offline text drafting and local files. Docker and provider keys are optional. The [demo guide](docs/p06-demo.md) lists verified hashes, attribution, exact setup and recovery steps.

On a clean checkout, from the repository root

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -c constraints-docker.txt
Set-Location ..\frontend
npm.cmd ci
```

Place authorized [Tiny weights](https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx) at `backend/data/models/yolox_tiny.onnx`. For the rehearsed example use `backend/data/nexar/collision/00171.mp4`. The [Nexar dataset](https://huggingface.co/datasets/nexar-ai/nexar_collision_prediction) is credited to Nexar Inc., Daniel C. Moura and Orly Zvitia, 2025. Follow the [license](https://huggingface.co/datasets/nexar-ai/nexar_collision_prediction/blob/main/LICENSE). Weights and footage are excluded from Git.

**Terminal A** — from the repository root

```powershell
Set-Location backend
$env:LLM_PROVIDER = 'mock'
$env:EMBEDDING_PROVIDER = 'hash'
$env:CHECKPOINT_BACKEND = 'sqlite'
$env:HITL_POLICY = 'always'
$env:NEXAR_MODE = 'off'
$env:VISION_ALLOW_DOWNLOAD = 'false'
$env:DATASET_DIR = (Resolve-Path .\data).Path
$env:DATA_DIR = [IO.Path]::GetFullPath((Join-Path (Get-Location) '..\data\demo-p06'))
.\.venv\Scripts\python.exe -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

**Terminal B** — from the repository root

```powershell
Set-Location frontend
$env:VITE_PROXY_TARGET = 'http://127.0.0.1:8000'
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

**Ready check** — in a third terminal

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:5173/api/ready
```

Open [the workbench](http://127.0.0.1:5173/). Choose **Run the AEB demo**, leave the draft pending, and open **Video replay**. Upload 00171 with Tiny, 50 km/h, 120° FOV, zero offset, ego lane, 5 samples/s, confidence 0.35 and three confirmations. Use the [presentation script](docs/p06-demo.md) to inspect E001 and record a human decision. For shutdown, finish active work, stop Vite and then Uvicorn with Ctrl+C, and wait for the shutdown message.

### Configuration

The [settings](backend/app/config.py) read environment variables and an optional private `backend/.env`. The example sets an isolated writable root at `data/demo-p06` and reads models from `backend/data`. SQLite initializes automatically.

| Setting | Behavior |
|---|---|
| `LLM_PROVIDER`, `LLM_MODEL`, `EMBEDDING_PROVIDER` | The demo uses a deterministic mock writer and hash embeddings. A live LiteLLM provider needs separate configuration and may transmit submitted text. |
| `CHECKPOINT_BACKEND`, `HITL_POLICY` | SQLite supports restart recovery. The demo sets explicit review. |
| `REVIEW_TOKEN` | Optional shared bearer token for review writes. Reviewer names are self-reported. Other endpoints remain accessible. Keep the service private. |
| `NEXAR_MODE`, `VISION_ALLOW_DOWNLOAD` | Indexed context and automatic model downloads are disabled in this demo. Ordinary uploads remain available. |
| `VIDEO_MAX_MB`, `VIDEO_MAX_SECONDS` | Defaults are 300 MB and a 60-second analysis window. Longer input is marked partial. |
| `SHUTDOWN_GRACE_S` | Default worker drain period of 30 seconds. Hard termination can interrupt work. |

## API and verification

See [interactive API documentation](http://127.0.0.1:8000/docs) after launch. All paths below use the `/api` prefix.

| Method and path | Purpose |
|---|---|
| `GET /health`, `GET /ready`, `GET /detectors` | Process, storage and model availability |
| `GET /examples`, `POST /diagram/parse`, `POST /runs` | Select a diagram, parse and start |
| `GET /runs/{id}`, `GET /runs/{id}/events`, `GET /runs/{id}/executions`, `POST /runs/{id}/recover` | Snapshot, SSE, execution log and recovery |
| `POST /runs/{id}/review`, `GET /runs/{id}/history` | Decision and versioned history. Optional `video` carries `video_id`, `event_id` and, for linked requirements, `requirement_uid` and `requirement_version`. |
| `POST /video`, `GET /video`, `GET /video/{id}`, `POST /video/{id}/interrupt` | Submit, list, poll and interrupt |
| `GET /video/{id}/file`, `GET /video/{id}/processed?download=true`, `GET /video/{id}/evidence` | Original, processed attachment and exact stored JSON |
| `POST /video/{id}/aeb`, `GET /video/{id}/aeb`, `GET /video/{id}/aeb/file?download=true` | Build the AEB version with an optional `contact_s`, poll it and download it |
| `POST /simulate/preview`, `POST /simulate`, `GET /simulations`, `POST /adversary` | Preview, persist simulations, inspect history and explore risk |
| `GET /runs/{id}/export/sysml`, `GET /runs/{id}/export/trace` | Human-approved exports |

From the root with the backend environment active

```powershell
Set-Location backend
python -B -m pytest -q -ra --tb=short
Set-Location ..\frontend
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
```

On 31 December 2026 the local suite passed **593 tests with no skips**. The original P0.6 suite had 410. TypeScript and the production build passed with a Vite chunk-size warning. The [Chrome regression](backend/scripts/check_review_output.py) requires Chrome and the optional Playwright harness. Use `--without-media` for review and exports alone. The full check also uses two local recordings and Tiny weights in an isolated store. See the [verification record](docs/p06-verification.md) for exact commands and results.

[GitHub Actions](https://github.com/essabriabdelghani/adas-forge/actions/workflows/ci.yml) runs three jobs on each push. They cover the backend suite without private recordings, the review and export checks in Chrome, and a Docker Compose build that must preserve a pending review across a restart and process a generated clip with the bundled detector. All three passed on 31 December 2026 in [this run](https://github.com/essabriabdelghani/adas-forge/actions/runs/53003410666). An [earlier backend run](https://github.com/essabriabdelghani/adas-forge/actions/runs/52981114535) that day failed. Tests that depend on local recordings are skipped there. The Compose stack was also run with Docker Desktop on the Windows development host, including a recorded collision clip in Chrome. See the [operations guide](docs/production-quality.md) for recovery and Compose checks.

## Limits and next work

The verified runs use fixed-rate footage. Variable-rate timing has unit coverage, with no broad codec or camera validation. A model confidence score is not a calibrated distance or a collision probability. Useful next steps include independently labeled recordings, synchronized telemetry, wider variable-rate coverage and authenticated reviewer identities.

Historical work remains available in the [P0.4 baseline](docs/p04-acceptance.md), [P0.4.1 audit](docs/p04_1-final-review.md), [optical replay](docs/p04_2-optimization-report.md), [independent data study](docs/p04_5-acceptance.md), [temporal experiment](docs/p04_6-experiment-1-results.md) and [P0.5 verification](docs/production-quality-verification.md). Experimental replays remain separate from the standard video workflow.
