# P0.5 production quality verification

**Local review on 29 December 2026** · `feature/p05-production-quality` · starting point `b7c5154f9cc2320c0265400a8b97325e4a27605a`

Local application checks passed. **Release verification remains open** for Docker builds, container execution and branch CI. This work covers software reliability. The unchanged historical replay provides no independent safety evidence, measured physical braking validation or automotive certification. See the [operations guide](production-quality.md) for behavior, deployment and recovery.

## Milestone results

Each row records the cumulative working tree at that milestone. Counts exclude the three pre-existing, untracked research files. The branch and `main` stayed at the starting commit. Each check included the tracked diff, new files, whitespace, empty staging area and all three SHA-256 comparisons. Focused test sets overlap. Their passing totals are separate from the full regression count.

| Stage | Final check | New tests | Modified / new files | Research hashes |
| --- | --- | ---: | ---: | ---: |
| P0.5.1 | 93 passed in 96.04 s | 4 | 8 / 2 | 3/3 |
| P0.5.2 | 30 passed in 48.49 s | 4 | 11 / 3 | 3/3 |
| P0.5.3 | 50 passed in 27.54 s after correction | 5 | 13 / 6 | 3/3 |
| P0.5.4 | 60 passed in 69.86 s | 4 | 14 / 8 | 3/3 |
| P0.5.5 | 4 focused passed in 10.90 s and 401 total passed in 234.62 s | 4 | 14 / 9 | 3/3 |
| P0.5.6 | Static checks passed, runtime blocked | Deployment script | 18 / 13 | 3/3 |
| P0.5.7 | Links, diagram rendering, Git and file checks | Documentation only | 22 / 15 | 3/3 |

Each final pytest invocation had **zero failures, zero skipped and zero errors**. The full suite retained all 380 baseline tests and added 21 isolated tests across five files. No existing test file changed. Durations are observations from one Windows host, with some validation jobs running concurrently.

### P0.5.1 · Resource ownership

Startup previously had no matching teardown, and detached work could still use shared handles. Lifespan cleanup now handles partial construction, stops admission and drains workers before closing SQLite memory and LangGraph resources. Tests cover reopening a pending gate, startup failure, a slow video worker and thread creation failure. Hard process termination can still interrupt work.

`backend/app/config.py`, `backend/app/deps.py`, `backend/app/main.py`, `backend/app/memory/long_term.py`, `backend/app/memory/short_term.py`, `backend/app/reliability.py`, `backend/app/services.py`, `backend/app/vision/service.py`, `backend/app/workers.py`, `backend/tests/test_lifecycle.py`

### P0.5.2 · Storage integrity

Schema setup ran separate scripts and memory writes could leave a failed transaction pending. Initialization now validates the required fields inside the engineering schema transaction. Named inserts preserve compatible extensions. Memory writes roll back and seeding rechecks hashes under the write lock. Tests cover incompatible schema rollback, concurrent claims, seed recovery and failed memory writes. Existing incompatible databases need manual assessment.

`backend/app/engineering.py`, `backend/app/executions.py`, `backend/app/memory/long_term.py`, `backend/app/vision/history.py`, `backend/tests/test_storage_integrity.py`

### P0.5.3 · API behavior

Duplicated exception mapping, permissive multipart handling and a liveness-only probe made client recovery difficult. Central handling retains the existing detail format. Readiness tests used a real SQLite writer lock and a temporarily unavailable test database. Other cases cover disk-full handling, validation privacy and ambiguous uploads. The initial run had two collection errors from a single indentation mistake in the video interrupt handler. After correction, the identical selection passed. Multipart data can reach temporary storage before route validation.

`backend/app/api/errors.py`, `backend/app/api/routes.py`, `backend/app/main.py`, `backend/app/readiness.py`, `backend/app/vision/render.py`, `backend/tests/test_api_reliability.py`

### P0.5.4 · Operational evidence

Previously disconnected error logs lacked an HTTP correlation ID and a committed review event. JSON events follow requests through agent steps, worker state, saved simulations, video phases and review publication. Tests check that authorization tokens, request inputs, reviewer names, file paths and query values stay out of these events. External server and provider logs remain separate.

`backend/app/api/errors.py`, `backend/app/api/routes.py`, `backend/app/engineering.py`, `backend/app/graph/runtime.py`, `backend/app/main.py`, `backend/app/observability.py`, `backend/app/services.py`, `backend/app/vision/service.py`, `backend/tests/test_observability.py`

### P0.5.5 · Failure recovery and regression

The existing suite left gaps across component boundaries. The new tests reopen a draft and an approved run across two restarts, verify SQLite integrity and foreign keys, reject a failed approval transaction, wait for a late tool before disposing handles and withhold a failed video publication. They use disposable stores and real transactions, graph execution and video encoding.

`backend/tests/test_production_recovery.py`

### P0.5.6 · Deployment checks

The frontend install could silently replace a failed locked install, the build contexts admitted local material, and Compose started the frontend without checking API readiness. The configuration now requires `npm ci`, constrains direct Python versions, restricts inputs, keeps the named volume and waits for backend health. Both host bindings now default to loopback. Build-time dependency and import checks still require an actual image build.

`backend/.dockerignore`, `backend/Dockerfile`, `backend/constraints-docker.txt`, `backend/scripts/check_deployment.py`, `docker-compose.yml`, `frontend/.dockerignore`, `frontend/Dockerfile`, `frontend/nginx.conf`

### P0.5.7 · Documentation

The previous instructions omitted worker disposal, error codes, storage probes and runtime limits. The guide documents them and distinguishes configuration from runtime evidence. Both new Mermaid diagrams rendered in headless Chrome and matched the embedded sources. The documentation changes leave the application and regression inputs unchanged.

`README.md`, `docs/architecture.md`, `docs/diagrams/01_context.mmd`, `docs/diagrams/08_deployment.mmd`, `docs/production-quality-verification.md`, `docs/production-quality.md`

## Reproduce the application checks

Windows, Python 3.11.9, Node 22.19.0, npm 10.9.3. Start in the repository root with project dependencies and local test assets available. The temporary environment applies only to this PowerShell session.

```powershell
$env:TEMP = 'D:\adas-forge-test-temp'
$env:TMP = $env:TEMP
$env:TMPDIR = $env:TEMP
[System.IO.Directory]::CreateDirectory($env:TEMP) | Out-Null
Set-Location backend

# P0.5.1
python -B -m pytest -q -ra --tb=short tests/test_lifecycle.py tests/test_graph.py tests/test_review_history.py tests/test_reliability.py tests/test_road_video.py tests/test_review_output.py

# P0.5.2
python -B -m pytest -q -ra --tb=short tests/test_storage_integrity.py tests/test_memory.py tests/test_engineering.py tests/test_lifecycle.py tests/test_review_history.py tests/test_api.py tests/test_reliability.py::test_publication_and_workflow_record_roll_back_together tests/test_reliability.py::test_recover_sqlite_failure_without_redrafting

# P0.5.3
python -B -m pytest -q -ra --tb=short tests/test_api_reliability.py tests/test_api.py tests/test_review_output.py tests/test_road_video.py tests/test_reliability.py::test_manual_memory_rejects_credentials_before_embedding tests/test_review_history.py::test_review_api_rejects_stale_unattributed_and_invalid_decisions

# P0.5.4
python -B -m pytest -q -ra --tb=short tests/test_observability.py tests/test_reliability.py tests/test_api_reliability.py tests/test_review_history.py tests/test_review_output.py

# P0.5.5
python -B -m pytest -q -ra --tb=short tests/test_production_recovery.py

# Full regression
python -B -m pytest -q -ra --tb=short
```

From the repository root, with the existing local frontend dependencies, the following checks passed.

```powershell
Set-Location frontend
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
Set-Location ..\backend
python -B scripts/check_review_output.py
```

The installed versions of all four direct dependencies and eight development dependencies matched the npm lockfile. The frontend has no separate npm test script. Vite completed in 20.83 s and warned about chunks larger than 500 kB. A clean npm install was not run locally.

Chrome 159 passed the [browser workflow](review-and-video.md) against a temporary SQLite store with an offline writer, local YOLOX Tiny weights and clips `00208` and `00171`. Checks covered authorization, duplicate submission, edit, reject, approval, saved feedback, original and processed playback, overlays, download, model and source hashes, revision links and simulation evidence. Live LLM calls were outside this test.

## Historical parity and protected inputs

The archived P0.4.5 manifest checks and both P0.4.6 result sets matched their recorded digests. In `backend`, the in-memory replay used `scripts.evaluate_p046.evaluate()`. For each returned table, the UTF-8 bytes of `json.dumps(table, sort_keys=True, allow_nan=False, indent=2)` matched both `evaluations/p04_6/run01` and `run02`. No archive export was run. Both arms retained 13 timely detections out of 20, seven misses, 12 strictly before the event and five off-window positives. See [Experiment 1](p04_6-experiment-1-results.md) for definitions and limitations.

The local SHA-256 inventory covered 270 files, including archives, local media and weights, P0.4 code and reports, and the three preserved P0.5 documents. The aggregate stayed `3d71c758f50a2fa1c53fe53fb2263caa45362f66982a8fcb595383b42b29a8df`. The three original research documents remain untracked.

| Protected path | SHA-256 |
| --- | --- |
| `docs/p05-evidence-feasibility.md` | `f8c9ceec4a3dc656c97cfc532b9d39d1b0a982f1bbf241e61b94f293747d2960` |
| `docs/p05-implementation-specification.md` | `1c06b1319c2727dbdc86a3897562b6d6f10ff06715aa480f7ab47a80064faeab` |
| `docs/p05-research-roadmap.md` | `7af73e2961c2c80a34c221b1f7550128532ac8a2a8d122a57af75c9f8b9f0b85` |

## Deployment evidence and outstanding checks

- **Passed locally** · Both Dockerfiles produced zero diagnostics with the installed Dockerfile language server. `docker compose config --quiet` and `python -B backend/scripts/check_deployment.py` passed, including defaults and overrides. All 13 direct Python pins matched installed versions and declared ranges.
- **Host dependency check failed** · The shared Python installation's `python -B -m pip check` reported MediaPipe 0.10.9 requiring protobuf below 4 while 7.37.0 is installed. MediaPipe is outside this project's dependency graph. A separate metadata traversal found no missing or conflicting requirements in the 96 active Windows runtime packages. No host packages were changed. Linux dependency resolution, including uvloop, remains unverified.
- **Blocked by infrastructure** · Docker CLI 29.5.3 and Compose 5.1.4 were present. The Desktop Linux engine pipe was missing. Docker's virtual disks were on C: with about 707 MiB free. Desktop was left stopped to avoid filling that drive. Image builds, clean container installs, nginx startup, live probes, persistent volume restart and graceful container shutdown remain open. The [smoke test](production-quality.md#local-compose-deployment) describes the checks.
- **Not executed for this branch** · The [workflow](../.github/workflows/ci.yml) runs on pushes and pull requests. These changes have no commit or push. [Earlier main CI](https://github.com/essabriabdelghani/adas-forge/actions/runs/52528478549) covers the baseline only. SonarCloud is outside the acceptance criteria.
