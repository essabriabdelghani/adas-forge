# Review requirements and export an AEB replay

## Windows setup

From the repository root in PowerShell, use Python 3.11 or later and Node 20 or later. Use a local development environment. The commands below use offline requirements drafting and the real local detector.

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:LLM_PROVIDER = 'mock'
$env:EMBEDDING_PROVIDER = 'hash'
$env:VISION_ALLOW_DOWNLOAD = 'false'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another PowerShell window at the repository root, start the frontend.

```powershell
Set-Location frontend
npm.cmd ci
$env:VITE_PROXY_TARGET = 'http://127.0.0.1:8000'
npm.cmd run dev
```

Open http://localhost:5173. For Tiny, place the existing weights at `backend/data/models/yolox_tiny.onnx` or under `DATASET_DIR/models`. A missing model fails the job when downloads are off. PyAV supplies the MP4 encoder. Check the environment with `python -c "import av; print(av.codec.Codec('libx264','w'))"` using the same interpreter as the server.

### Review access

On a trusted local installation, an unset `REVIEW_TOKEN` retains the existing name-based workflow. Anyone with API access and the current gate can submit a decision in this mode. To restrict review writes, set a private, nonempty `REVIEW_TOKEN` in the server environment before launch. Use a random printable ASCII token and keep it out of Git. The Review page prompts for the token when `GET /api/health` reports `review_token_required`. Only the review POST carries the bearer token. The UI stores the current run ID in tab session storage and keeps the token out of the saved review and history.

The token is shared. A reviewer name is self-reported. This setting does not implement user accounts, protect downloads or restrict other endpoints. Keep the app private and use authenticated transport and access control before any shared deployment.

## Review a pending revision

1. Generate a draft or reopen a run under **Traceability → Engineering history**. Select **Review**. Check the revision, gate blockers and evidence. Linked video records are read-only.
2. **Improve** opens the requirement cards for wording, rationale, ASIL, verification method, block links, additions and removals. **Cancel edits** restores the saved requirements. Unsaved text is local to this page.
3. Enter a reviewer name. A comment is optional for an edit and required in the UI for a redraft, change request or saved rule. **Save improvements and rerun checks** submits the changed set. While editing, approval and rejection are unavailable. During submission, the controls lock. If the server rejects the submission, correct the error on the same pending draft.
4. A saved edit returns as a new revision with fresh checks and its own decision. Reloading the tab reopens the stored run. Check the confirmation, any blockers and the exact changed fields under Traceability. **Approve revision** accepts the wording only after the final checks. **Reject and send back to the agent** asks the writer for a new draft. **Request changes** keeps the current draft and blocks approval until it is changed or rejected.

`GET /api/runs/{id}` returns the authoritative pending revision and gate. `POST /api/runs/{id}/review` receives `reviewer`, `revision`, `gate_id`, `decision` and optionally `feedback` and `save_as_rule`. Only `edit` sends the entire replacement `requirements` array. Preserve existing UIDs and versions. Blank text, repeated IDs, unchanged sets or stale identities are invalid. The server rejects a stale gate, duplicate claim or blocked approval with HTTP 409. HTTP 200 acknowledges submission. Wait for the next snapshot to see the outcome.

SQLite records the review against the input revision, and LangGraph resumes using the claimed review ID. Validation errors return to review. Successful edits still need a separate approval. `GET /api/runs/{id}/history` exposes outcomes and version changes. Optional memory records comments and selected rules independently of the durable decision. See [engineering history](engineering-history.md) for recovery and persistence details.

## Processed video

1. Open **Video replay**. Upload a forward-facing MP4, MOV, WebM, MKV or AVI, or select a local Nexar recording. Format and codec support depend on the installed decoder. The source player also needs a browser-compatible codec. The default upload limit is 300 MB. The default analysis window is the first 60 seconds. Configure `VIDEO_MAX_MB` and `VIDEO_MAX_SECONDS` on the backend. Adjust proxy limits for larger uploads.
2. Select the installed detector and check sampling, confidence, field of view, speed, threshold and delays. Use the current revision's parameters to link a published AEB revision. Select **Analyse the video**. Upload validation checks the extension, container signature, size, video metadata and first sampled image. Decoding checks monotonic presentation times, frame completeness and the duration limit. Longer recordings retain their original file and display a partial-analysis notice.
3. The worker runs the existing YOLOX ONNX detector on each selected image. The tracker associates detections by overlap. The lead estimate uses the selected corridor, apparent width and assumed camera geometry. The closing-speed estimate uses the lead's recent distance history. The UI shows the detections, local IDs, confidence, estimated gap, TTC, replay requests, delayed onsets, event intervals and uncertainty when available.
4. The replay consumes delayed TTC readings. A warning can occur below 1.6 times the threshold. A request requires consecutive readings strictly below the threshold on the same track. A missing reading or a target change resets the count. A request becomes simulated braking only on a sampled tick after the actuation delay. The controller may hold a state across a change in the visible lead. A late request can end without an onset.
5. Eligible visual events separately run the existing longitudinal solver from an estimated gap, assumed ego speed and inferred constant target speed. Inspect event details for the modeled speeds, peak deceleration, final gap, projected onset and replay onset. Camera geometry, heading, continuity or implausible speed can block the projection. The extra closing-speed setting affects the replay only. A replay request alone cannot justify a projection.
6. Choose **Original video**, **Interactive overlay** or **Processed video**. The interactive view holds the latest observation over native playback. The exported silent H.264 MP4 shows exactly the sampled images. Each image holds to the next timestamp. Busy scenes may lack space for every label. The evidence JSON retains all detections. Use **Download processed MP4** to save the file. Older analyses without an export keep the interactive player. Run a new analysis to obtain an MP4.

### Files and endpoints

`POST /api/video` accepts multipart upload and parameters. `POST /api/video/nexar/{clip_id}` uses the local index. Poll `GET /api/video/{id}` through upload, analysis and encoding. A failed or interrupted job has no accessible processed file. Use **Saved analyses** or `GET /api/video` to reopen a job. All newly processed files stay under `DATA_DIR/videos/{id}`. Indexed originals remain in the dataset.

The renderer reopens the source and checks the native index, timestamp and dimensions of every analyzed image. It draws recorded boxes and replay states without predicting intermediate observations. Encoding uses a microsecond time base. The worker checks packet timestamps and the source digest, then publishes the file and its digest in the SQLite video record. Both media endpoints support range requests.

| Endpoint | Content |
|---|---|
| `GET /api/video/{id}/file` | Original file |
| `GET /api/video/{id}/processed` | Verified processed MP4 |
| `GET /api/video/{id}/processed?download=true` | MP4 attachment |
| `GET /api/video/{id}` | Evidence, progress, errors and output metadata |
| `POST /api/video/{id}/interrupt` | Stop an active job |

No control command reaches a vehicle. The camera provides no verified physical brake signal, calibrated range or independent collision attribution. No detection or no alarm cannot establish road safety. The P0.4.5 and P0.4.6 research replays remain separate from the application.

## Verification in PowerShell

Run from the root with the backend environment active. The regular tests use temporary storage. The browser test requires Chrome, the built frontend, the local Tiny weights and local clips 00208 and 00171. It creates a temporary SQLite store and uses a mock requirements writer. Both videos go through real upload and detector inference.

```powershell
Set-Location frontend
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
Set-Location ..\backend
python -B -m pytest -q -ra --tb=short tests/test_review_output.py
python -B -m pytest -q -ra --tb=short
npm.cmd install --prefix .pytest_cache/p041-playwright playwright-core
python -B scripts/check_review_output.py
```

The browser test verifies editing, cancellation, access denial, duplicate protection, persistence across reload, rejection, approval, a malformed upload, original and processed playback, download integrity and both simulation eligibility outcomes. Add `--keep-outputs` to preserve the two private MP4s and their evidence in a new ignored `data/replay-examples` subdirectory. Keep private footage and review records out of commits.
