# P0.6 verification record

Windows development host, 30 December 2026. Local changes on `feature/p06-integration-demo-readiness`, based on merge `38d3d32d5e133a5f93058a7774e1ab465a5ed7df`. The original P0.5 commit is its second parent. This record covers a local software demonstration. It supplies no vehicle certification, calibrated accuracy measurement or real-world braking guarantee.

## What changed and why

| Area | Previous problem | Implemented check or behavior |
|---|---|---|
| Source clock | Decoder positions and an average FPS estimate were used to end the last frame. | PyAV decodes in presentation order. The analysis records source time base and first PTS, uses offsets from the first frame, checks monotonicity and uses the last interval or stream duration. Missing end evidence, inconsistent duration, count mismatch, corruption, rotation and resolution changes can stop the job. |
| Processing | A long continuous track retained every prior distance for the regression. | Evict values outside the existing regression window. The detector, association, controller and eligibility thresholds are unchanged. Results still retain all sampled observations in memory. |
| Output | Packet start times were checked without verifying each hold interval. | Verify H.264 packet PTS and duration, including the last hold, before publishing. Failed output stays inaccessible. The upload cleanup also covers cancellation. |
| Status | A failed poll dropped the video ID and a rejected upload could erase the current result. | Preserve the selected ID in the tab, retain the last valid response, abort stale reads and retry after 1, 2 and 4 seconds. Pause after the fourth failure and show a manual retry. An earlier result keeps its own media links. |
| Human review | The selector only displayed an analysis. The API accepted a rejection without a reason. | Select a completed event and a linked UID/version when available. Validate the selection inside the review claim. Require nonblank rejection reasons on new submissions. Old pending requests can still resume. |
| Draft and proposal | Navigation lost edits and the Improve action was ambiguous. | Save unsubmitted content by run and gate in tab session storage. Reviewer name and access token fields are excluded. A deterministic note cites the selected event, its uncertainty and the parameter link. A reviewer must choose to insert it, edit or save it, then separately decide on the rechecked revision. |
| History | A decision could not reconstruct selected observations or verify portable file bytes. | Store a server-resolved snapshot inside the existing reviewed-evidence JSON. Expose it as `video_evidence` alongside numeric stage IDs. Record the originating decision and input revision on edits. Include SHA-256 references for completed linked media and exact analysis JSON in `video_manifest`. No table migration. |

## Test evidence

Clean installation was checked separately in an empty ignored staging directory on D:. A fresh npm install from the lockfile added 251 packages and the production build passed. A Python 3.11 virtual environment installed `requirements-dev.txt` with `constraints-docker.txt`, passed `pip check`, opened the libx264 encoder and imported the FastAPI application, ONNX Runtime and OpenCV. The regression counts below use the prepared host environment with local media and caches. After the native demo, Vite quit normally and Uvicorn logged service stop and application shutdown complete. The interrupted PowerShell command returned 1 after Ctrl+C.

Run from the relevant directory in the prepared environment. Each pytest count describes one invocation. The focused selections overlap.

| Check | Observed result |
|---|---|
| Baseline `python -B -m pytest -q -ra --tb=short` | 401 passed in 159.32 s |
| P0.6.1 clock, vision, road video, local road video, review output, detectors, API reliability and production recovery | 78 passed in 26.32 s |
| P0.6.2 video decision, review history, review output, production recovery and graph | 30 passed in 67.77 s |
| P0.6.3 video decision, engineering, review history, storage integrity and road video | 48 passed in 45.58 s |
| Full P0.6 backend | **410 passed in 149.64 s**, zero failures, errors or skips |
| TypeScript and production build | Passed. Vite warns about chunks over 500 kB after minification. |
| Real Chrome integration | Passed against Uvicorn serving the built client, temporary SQLite stores, local weights and two real uploads. |
| Vite development proxy | Both readiness endpoints returned ready, the root served HTTP 200, and the 00171 upload and download matched the browser run. |
| Docker | Compose configuration and static deployment checks passed. Docker CLI 29.5.3 could not find the Desktop Linux engine pipe. No container build, smoke test, volume restart or runtime health check was executed. |
| GitHub Actions | [Main CI](https://github.com/essabriabdelghani/adas-forge/actions/runs/52736603959) passed on the base merge with 358 passed and 43 skipped in 42.32 s and a successful frontend build. [P0.5 PR CI](https://github.com/essabriabdelghani/adas-forge/actions/runs/52736260904) also passed. No P0.6 commit or remote run. |

The sandbox blocked Windows loopback socket pairs. The first baseline attempt stalled at TestClient and was stopped. A socket-pair probe reproduced the timeout. The reported local test runs used working loopback access with disposable storage. CI uses a checkout without local Nexar media and model weights, archived observations, private evaluation databases, detector caches or the optional NGSIM slice. The affected test modules use skip guards. The old CI log shows the total only. No skips were needed on this host.

### Repeat the checks

Use the [installation and assets](p06-demo.md). The optional browser harness uses installed Chrome and Playwright Core 1.56.1 in an ignored directory. It never submits to an existing application instance.

```powershell
Set-Location frontend
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
Set-Location ..\backend
python -B -m pytest -q -ra --tb=short
# Only if the optional test runner is missing
npm.cmd install --prefix .pytest_cache/p041-playwright playwright-core@1.56.1
python -B scripts/check_review_output.py
Set-Location ..
docker compose config --quiet
python -B backend/scripts/check_deployment.py
docker version
```

The nine additional backend cases use isolated timing records and the repository's controlled tracker fixture. The real browser check uses no detector substitute. It tests invalid upload, a dropped status request per clip, automatic and manual retries, stream playback, a nonempty overlay canvas, file hashes, an unauthorized decision, double submission, cancellation, rejection, request changes, a drafted rationale, navigation, tab reload, separate approval, history download, older replay navigation and reopening the service from disk. Test clicks exercise the UI with a disposable reviewer identity. They have no authority over live drafts.

## Observed real-video run

The browser regression used the mock offline requirements writer. Perception used the local YOLOX Tiny model on CPU. See [the presentation guide](p06-demo.md) for source attribution, asset hashes and parameters. For the two rehearsed recordings, the old and new decoder paths produced identical BGR arrays for every sampled native frame. No benchmark or evaluation was rerun to replace a historical score.

| Observed output | 00171 | 00208 |
|---|---:|---:|
| Source frames at 30 fps | 570 | 1,297 |
| Analyzed samples | 95 | 217 |
| Detection instances | 378 | 426 |
| Video-local track IDs | 95 | 141 |
| First replay request | 9.4 s | 19.4 s |
| First simulated onset | 9.6 s | 19.6 s |
| Eligible projections | 1 | 0 |
| Downloaded H.264 MP4 bytes | 5,757,086 | 21,466,797 |

- Browser run `a25eace70ecd4ff8962183dc9288b79d` used a disposable database. The test selected revision 5, E001, track 6, REQ-004. It requested changes, saved a rationale edit and separately approved revision 6. The new revision referenced the source decision. The video retained its original revision. Reopening the service recovered matching history, manifest, approval, source and output digests.
- A separate fresh Vite run processed 00171 at revision 2. E001 was a frontal-risk estimate spanning 4.4–9.4 s. The anchor was native frame 234 at 7.8 s. Frame 276 supplied the delayed replay request. The constant-speed projection reached `speed_matched` with 2.044909 m remaining. The projection onset at 11.21 s and replay onset at 9.6 s are two predictions. There is no direct brake measurement.
- The 00171 processed MP4 had 95 frames, 1280 × 818 pixels, 19 s, no audio and SHA-256 `52517012baf9d394ae19b7d7b61cfdf46cf69299651916f18763036af98eed6d`. Re-encoding with a different encoder build can change bytes. Compare each download with its own manifest.
- All events on 00208 withheld projection because the anchor box missed the image centre. Do not use this clip to promise a simulated outcome.

## Limits that matter in the interview

Frame stride follows nominal average FPS even on variable-rate input. Sample intervals can differ. The flag reports unequal PTS increments, including quantization. No synthetic interpolation, missing-clock repair or variable-rate accuracy claim is made. Both road clips here were constant-rate. Unit coverage includes uneven, offset, missing, duplicate, reversed and inconsistent clocks. If a container omits a frame count, count-based truncation checks are unavailable. Decoder-reported timing is not an independent sensor clock. Browser codec support, edit lists and unusual audio/video offsets require separate validation. The default analysis window is 60 seconds. Longer clips are marked partial. Historical data is displayed as stored.

The video link is optional. Only completed evidence on the current run and revision can be newly attached. An event without an applicable link can be cited as context only. A new analysis is needed to test a changed revision. A history JSON contains snapshots and a manifest, not media binaries. An old decision without recorded provenance is marked unavailable. Hashes identify content and do not authenticate a reviewer. A shared reviewer token is optional. Keep the environment private. Unsaved drafts are tab-local and may disappear if browser data is cleared.

The model has no validated road-level accuracy from this demonstration. The scene estimates lack camera calibration, reliable lane geometry, ego telemetry and physical braking measurements. Experimental P0.4 algorithms remain separate from the standard workflow. A successful modeled case supplies no real-world collision-avoidance guarantee.

## Preservation and reproducibility

Compared an inventory of 224 pre-existing files before and after the engineering run. It covered all files under `backend/data` and `backend/evaluations`, `docs/p04*` files and `backend/app/vision/benchmark_results.json`. Total size 655,101,000 bytes. The SHA-256 over each sorted repository-relative POSIX path, a zero byte and its binary SHA-256 digest was `47303066fd1042dff7ad22cb61dda198fd192434727b9a13b8cd032ff23af754` both times. All three untracked P0.5 research files separately matched the [P0.5 hash record](production-quality-verification.md#historical-parity-and-protected-inputs). This checks content preservation only.

The separate local demonstration dataset lives under ignored `data/demo-p06`. It is independent of the temporary browser test and is not needed to run from a clean checkout. No stored test outcome is shipped as an engineering decision.

## Engineering corrections, 31 December 2026

The sections above describe the original P0.6 run. Later corrections separate brake onset from full deceleration, reject unsupported or contradictory AEB clauses, bind video citations to their evidence and test twelve individual timing checks. The simulation also uses the slowest pressure buildup allowed by the actuator requirement, tests the fusion rate with data one interval old and suggests a threshold only when the other checks still pass.

| Check on the Windows host | Result |
|---|---|
| Full backend, four parallel processes | **449 passed**, zero failures or skips |
| TypeScript and production build | Passed, with the existing chunk-size warning |
| Chrome review and exports without media | Passed |
| Chrome review with clips 00208 and 00171 | Passed. Clip 00171 kept its 2.045 m modeled gap |
| Static deployment checks | Passed |

### Video with AEB applied

This table covers the later addition that rebuilds a collision clip with modeled braking.

| Check on the Windows host | Result |
|---|---|
| Full backend, four parallel processes | **573 passed**, zero failures or skips. 124 cases are new |
| All 20 local collision clips at their annotated event, 50 km/h, TTC 1.8 s | The model avoids contact in all 20. No output shows an image at or after the event |
| Closing speed used | Tracked vehicle in 5 clips, stationary obstacle assumed in 15 |
| Camera replay on its own | Requested braking before the event in 3 of the 20 clips |
| Strongest camera jolt within 0.8 s of the event | 14 of 20 clips, and 15 of 20 among the three suggestions |
| Jolt accepted without asking | 6 of 20 collision clips, all near the event, and 2 of 10 normal clips. The reviewer must therefore state that the clip shows a collision |
| Chrome with clips 00208 and 00171 | Passed. Clip 00208 used its jolt at 19.80 s. Clip 00171 asked and used the first suggestion. Playback, download digest and unchanged analysis were checked |

The jolt thresholds were chosen on these same 30 clips, so the counts describe the sample and do not predict accuracy elsewhere. Avoidance in all 20 follows from the model inputs. It says nothing about how a real sensor or vehicle would have performed.

The Docker engine was not running on this host for that check.

### Containers and hardening

This table covers the later change that runs the containers without root, bundles the Tiny detector and pins every Python package by hash. It used Docker Desktop on the same Windows host.

| Check | Result |
|---|---|
| Full backend, four parallel processes | **592 passed**, zero failures or skips. 19 cases are new |
| Image build and health | Backend and frontend healthy. Backend runs as uid 10001 and nginx as uid 101 |
| Generated clip through the proxy | Analysis, AEB video and download digests passed with the bundled model |
| Recorded clip 00208 in Chrome against the containers | Passed in 82 s with no page error. The model stops closing with 5.4 m left |
| Restart | The pending review and its human gate survived |
| Volume owned by root, as written by earlier images | The `storage` task changed the ownership. The saved review stayed readable |
| Static deployment checks | Passed |

Local container runs used the offline writer and hash embeddings. No load test or public deployment was attempted.
