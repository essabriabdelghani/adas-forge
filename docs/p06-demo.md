# ADAS-Forge live demonstration

Use this as a presenter’s checklist. Plan for about eight minutes plus local CPU processing time. A recorded camera view gives us an estimate of a closing gap. Can a reviewer tell what the replay requested, what the physics model predicted and what remains unknown?

## Prepare the room

Use a private Windows session with PowerShell, Chrome, Python 3.11 and Node 22 on PATH. The verified host had Python 3.11.9, Node 22.19.0, npm 10.9.3, PyAV 17.1.0, ONNX Runtime 1.32.0 and Chrome 159.0.8154.113. CPU inference needs no GPU. Allow space on the data volume for uploads, derived videos, SQLite files and temporary files. Close other instances on ports 8000 and 5173. Check the [verification record](p06-verification.md) before quoting results.

### Media and model

Use the local copy of **Nexar training clip 00171**, H.264 MP4, 1280 × 720, 30 fps, 570 frames, 19.000 seconds. Its row in `backend/data/nexar/selection.csv` agrees with `train.csv`. The positive label includes both collisions and near misses. The dataset alert and event times are 6.833 and 10.067 seconds. The upload path does not submit these labels to the detector or score the clip. The app's event ID is local to an analysis.

Credit on screen or in the presentation notes: © 2025 Nexar Inc. Moura, Daniel C., and Zvitia, Orly. “Nexar Collison Dataset.” [Hugging Face, 2025](https://huggingface.co/datasets/nexar-ai/nexar_collision_prediction). See the [Nexar license](https://huggingface.co/datasets/nexar-ai/nexar_collision_prediction/blob/main/LICENSE) and the [challenge data description](https://www.kaggle.com/competitions/nexar-collision-prediction/data). Use authorized training footage for a local engineering presentation. Respect privacy, attribution, ethical-use and redistribution terms. Do not reidentify people, sell footage, post private exports or describe a projection as a filmed result. No media or model weights are included in Git.

Provision these existing assets before disconnecting the network. The [YOLOX Tiny release](https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx) is the source configured in `backend/app/vision/registry.py`. Check the exact files used on the demonstration host from the repository root.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath backend/data/models/yolox_tiny.onnx,backend/data/nexar/collision/00171.mp4,backend/data/nexar/collision/00208.mp4 | Format-List
```

| File | Verified SHA-256 |
|---|---|
| yolox_tiny.onnx | `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7` |
| 00171.mp4 | `0be1430a280d148c3da39d8f4fcfbc6f5cf07ab87481e216375005bbb4ec07e7` |
| 00208.mp4 | `5284b250eed0053407960d8a97d47ad45b6a4cdde72a5bfdd17a7c777e49bc20` |

The second clip is optional for the live demo and required by the Chrome regression. It illustrates a withheld simulation. Different bytes require a fresh rehearsal.

### Install once on a clean checkout

Use separate terminals at the repository root. Run the following only for a new environment. Keep existing installations intact. Activation is unnecessary if you use the virtual environment’s Python executable directly.

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -c constraints-docker.txt
.\.venv\Scripts\python.exe -B -c "import av; print(av.codec.Codec('libx264','w'))"
Set-Location ..\frontend
npm.cmd ci
npm.cmd run build
```

### Launch

In terminal A, start from the repository root with the prepared Python environment active. On a fresh setup substitute `.\.venv\Scripts\python.exe` for `python` after changing into backend. The local detector reads `DATASET_DIR/models`. The demo uses **an offline mock requirements writer** and hash embeddings. The video pipeline uses the real ONNX model. Disable indexed archive access for this upload demonstration.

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
python -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

SQLite needs no server. This creates or reopens `data/demo-p06` under the repository root. It keeps engineering history, checkpoints, memory and video files together, separate from `backend/data`. Preserve that directory for restarts. To rehearse from scratch, choose a different unused directory. Use one backend process. Keep this local-only setup private. If `REVIEW_TOKEN` is configured, use it only in the review form and keep it out of exports, slides and command history. The reviewer name is self-reported.

In terminal B, start from the repository root. The PATH line is for a default Windows Node installation.

```powershell
Set-Location frontend
$env:Path = 'C:\Program Files\nodejs;' + $env:Path
$env:VITE_PROXY_TARGET = 'http://127.0.0.1:8000'
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

In terminal C verify both the service and the proxy.

```powershell
$ErrorActionPreference = 'Stop'
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:8000/api/ready
(Invoke-RestMethod http://127.0.0.1:8000/api/detectors).models | Where-Object name -eq 'yolox_tiny' | Format-List name,local
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:5173/).StatusCode
Invoke-RestMethod http://127.0.0.1:5173/api/ready
```

Expect health `ok`, offline writer, SQLite, both readiness responses `ready`, Tiny local `True` and HTTP 200. A local file check alone cannot establish inference. Open [the workbench](http://127.0.0.1:5173/). Use this same origin throughout the rehearsal so tab state stays available.

To stop, let analysis and review submissions finish. Use Ctrl+C in the Vite terminal, then Ctrl+C in the Uvicorn terminal. Wait for application shutdown before copying any database or media. Do not remove volumes or SQLite sidecars.

## Screen-by-screen script

| Time | Show and do | What to say and how to verify it |
|---|---|---|
| 0:00 | Overview → **Run the AEB demo**. Alternatively choose **Diagram**, **AEB — radar + camera fusion**, **Always review**, **Generate requirements**. | “The diagram describes a proposed braking function. The offline writer prepares a draft. The camera is our only real input today.” Show the parsed blocks and the waiting review. Leave the draft open. |
| 0:45 | **Review**. Show the pending revision, REQ-004 and its checks. Then choose **Video replay**. | “I need a revision before I can attach observations to a specific version.” Keep **Use this revision’s simulation parameters** checked. A previously completed run cannot accept a new decision. |
| 1:15 | Choose **00171.mp4** through the upload control. Select Tiny. Use 50 km/h, horizontal FOV 120°, extra speed 0, My lane only, 5 samples/s, confidence 0.35, three confirmations. Check the draft supplies TTC 1.8 s, sensing 0.10 s, actuation 0.15 s and deceleration 8 m/s². Click **Analyse the video** once. | “These are the recorded rehearsal inputs. Speed and FOV are assumptions.” If the draft differs, inspect its provenance before quoting the comparison. Show upload, analysis and encoding progress. Do not tune to obtain an alarm. |
| 2:15 | In **Video evidence** play **Original video**, **Interactive overlay** and **Processed video**. Open **Source and assumptions**. Download evidence and **Download processed MP4**. | “Tiny detects objects on sampled images. Tracks associate boxes over time.” Show the source hash, detector version, 95 samples, 378 detections and 95 local tracks. A track ID does not identify a person or vehicle outside this clip. The rendered file is silent and holds each observation until the next timestamp. |
| 3:00 | Expand **E001**, seek to frame 234 at 7.800 s. Show track 6, the 4.4–9.4 s interval, the minimum visual TTC estimate of 0.81 s, and the controller summary. | “The estimated gap is closing. Three qualifying readings produced a replay request at 9.400 s from frame 276. Simulated braking first appeared on a sample at 9.600 s.” The event anchor, trigger frame and delayed controller action are different observations. |
| 3:45 | Show **First longitudinal simulation** and the event’s modeled result. | “The solver ran automatically because this event passed its eligibility checks. Starting from 7.429 m and an inferred constant target speed of 44.61 km/h, it reached matched speed with about 2.045 m remaining.” The projection predicts onset at 11.21 s on the clip clock. It differs from replay onset by 1.61 s. Neither is a measured brake signal. A named scenario match is separate from eligibility. |
| Optional | In **The same video with AEB applied** enter the impact time, build the video and choose **Play both from 4 s before the impact**. Clip 00208 gives the clearest picture. | “These are the original images on a new clock. The car brakes in the physics model with the settings of this revision. The model assumes the obstacle is detected on time, and the page shows when the camera replay itself asked for braking.” Do not call it a filmed result or a prediction of what a real car would have done. |
| 4:45 | In E001 click **Review event E001**. In **Associated requirement** select **REQ-004**. Read the proposed rationale, limitations and validation. | “The detector did not author a new threshold. This proposed note explains why timing needs independent evidence.” Show the exact ID, track and requirement version. **Improve manually** opens the general editor. |
| 5:15 | Optionally enter a reviewer name and a reason, then **Request changes**. Check that approval is held. Choose **Add note to editable draft**. Inspect the rationale and edit it. Navigate away and return or reload the same tab. | “The draft belongs to this gate and is still local. A change request holds the revision. Rejection sends it back for a redraft.” A suggested addition is “Confirm the estimate against independent telemetry.” Use a separate disposable run to demonstrate rejection. |
| 6:00 | Enter your name, token if needed and a comment. Choose **Save improvements and rerun checks**. Compare the new revision, gate, timing verdicts and limitations. | “This review created a new version. The video remains attached to the input revision.” Show the input reference. If the revision needs fresh video evidence, analyze it again with the new settings. |
| 6:45 | A human reviewer decides whether to **Approve revision**, **Request changes** or **Reject and send back to the agent**. Wait for the published outcome. | “A successful HTTP submission acknowledges a request. The saved outcome records the decision.” Only approve wording you accept. Show any blockers. Approval cannot certify a vehicle. |
| 7:15 | Refresh, open **Traceability**, select the run, expand the input and resulting revisions. Show **Frozen evidence and simulation**, review IDs, check records, **Open replay**, and **Download history JSON**. | “We can work backwards from a decision to the revision, specific track, supporting frames and media digests.” The history includes a manifest and selected observations. Download the source, analysis JSON and MP4 separately for an authorized private archive. |

### Recovery during a presentation

- **Backend offline or busy** — Check both readiness URLs, active ports, drive space and SQLite locks. Restart with the same data directory. Reopen the run in Traceability. A missing SSE event does not prove the job failed.
- **Model unavailable** — Match the asset hash and location. Restart after replacing an invalid local weight file. Do not present a successful health response as proof that Tiny loaded.
- **Bad upload or unsupported clock** — Read the error. Verify file size, format and digest. Retry with the known original. Do not repair timestamps by assuming FPS. A partial analysis covers only the displayed window.
- **Polling stopped** — Use **Retry status** or **Saved analyses** for the same ID. Inspect the error before resubmitting. An expired worker lease can produce an interrupted record. Preserve that record and analyze again only if necessary.
- **Playback or download failed** — Check Chrome codec support, the processed endpoint and SHA-256. A conflict means the bytes differ. Use a previously verified original or processed file from a saved run and label it as an earlier result. Never substitute it for the current job.
- **No event or missing link** — Verify the pending revision, linked checkbox, detector, assumptions and exact source hash. Unlinked uploads cannot be assigned to a revision retroactively. Clip **00208** is a real contrast case with a replay request and no eligible projection. Explain the failed geometry condition.
- **Review failed or seems lost** — Inspect the exact gate and saved decision before retrying. Re-enter the token if required. Reopen the run from history after restart. A stale gate requires a new inspection. A draft saved only in the tab is not a decision. If the evidence cannot be retrieved, present the limitation and stop that part of the demo.

## Twelve-slide presentation outline

1. **Motivation** — What can a camera observation actually support in requirements review?
2. **Objective** — Follow one verifiable observation through a human engineering decision.
3. **System** — React, FastAPI, LangGraph, SQLite, the worker pool and local media.
4. **Perception** — The Tiny model digest, BGR preprocessing, CPU ONNX Runtime and class filtering.
5. **Tracking and time** — Same-class association, identity loss, PTS, apparent scale and closure.
6. **Risk** — E001, its source frames, threshold, confirmation, latency and uncertainty.
7. **Physics** — Eligibility, a constant-speed target, the replay clock and the projected clock.
8. **Human control** — Proposal, manual edits, hold, rejection, fresh checks and explicit approval.
9. **Traceability** — Stable requirement identity, versions, review IDs, frozen observations and media hashes.
10. **Verification** — Local regression, Chrome evidence, restart recovery and CI coverage.
11. **Limits** — Calibration, telemetry, missed tracks, external evaluation, Docker runtime and future work.
12. **Live demonstration** — Run the script and finish by tracing one decision back to frame 234.
