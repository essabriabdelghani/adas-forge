# Engineering history and human approval

## Review workflow

Open **Traceability → Engineering history** to reopen a recent run. The source diagram, changes, evidence and review outcomes are grouped by run revision. Download history JSON for the complete record, including failed attempts and the writer's prompt. Treat this file as sensitive engineering data.

1. Generate a draft. Each generation attempt creates an immutable revision, including drafts returned to the writer for correction.
2. Inspect the **Review** and **Verification** pages. The first shows blockers, warnings, the individual test status and exploratory failures. The second shows modeled collision outcomes and a separate timing test matrix.
3. Choose **Improve** to edit the cards. Use **Cancel edits** to restore the saved set, or enter your name and **Save improvements and rerun checks** to create a new revision. Outside edit mode, **Request changes** records a comment and holds the same draft with approval blocked. **Reject and send back to the agent** sends a comment to the writer for a generated redraft.
4. Approve the exact revision after reviewing its results. The workflow reruns validation, simulation and the exploratory search. Changed evidence requires a fresh decision. A failed or missing mandatory check prevents approval.
5. Export the approved revision as JSON, SysML text or a Mermaid diagram. The history JSON remains available independently of approval.

Approval accepts the specification. It makes no claim that untested requirements have passed. The UI and the API preserve the planned verification method separately from the measured test status.

## Identity and persistence

The first run with this version initializes `DATA_DIR/engineering.db` using SQLite. There are no schema changes to `memory.db` or `checkpoints.db`. Pre-existing checkpoints lack the engineering records and are not imported. Back up all three databases together while the service is stopped.

| Table | Contents |
| --- | --- |
| `runs` | Run UUID, title, original Mermaid source, creation time, status, last published revision and stable snapshot including model and block links |
| `revisions` | Primary key `(run_id, revision)`, immutable requirement set, generation or edit provenance and time |
| `evidence` | Execution ID, run/revision foreign key, stage, timestamp and executed results |
| `reviews` | Submitted decision, reviewer, reviewed revision, request, reviewed evidence IDs, resulting revision, final evidence IDs, timestamps and outcome |
| `executions` | Node attempts, workflow events, validation results, timestamps, next nodes, data references, errors and successful state updates |
| `workers` | Current worker ownership, lease expiry and recovery count for each run |

The human-readable `REQ-nnn` can change after a new draft. Follow `uid` across the revisions in a run. A requirement version increments on changes to the label, text, blocks, ASIL, planned verification method or rationale. Review status is recorded independently. The source diagram and parsed model are fixed for a run.

The writer cannot assign persistent identity. Generated rows reuse a UID for unique matches of the same block set and text, allowing the graph's numeric TTC correction. Ambiguous matches and other rewrites become additions and removals. Human edits retain the supplied current UID and version. The server assigns new UIDs for new rows. Run-to-run equivalence requires a future explicit engineering mapping.

Every revision has a field-level `changes` array. For a given UID, follow the recorded before and after values, then the matching validation checks and requirement test links. An edit or rejection is attached to its input revision. Its `resulting_revision` points to the resulting review state. Each approval links the precise execution IDs that were reviewed and the fresh checks performed before publication. Times are Unix seconds.

The review claim uses a conditional SQLite update. The final snapshot and review outcome publish in one transaction. A successful graph node alone cannot publish an approval. Long-term memory is updated separately after publication. Its failure is reported as a memory event and leaves the engineering record intact.

## Execution history and recovery

The **Agents** page shows an execution log stored in `engineering.db`. Its input and output columns describe checks on the workflow data. A successful node can still report an engineering issue, for example when a simulation finds a collision. Expand a row for references to memories, evidence and the [Nexar dataset](detectors-and-data.md#nexar-context-in-requirements-runs). The live event stream belongs to one server process and can restart with an empty timeline.

1. Open **Traceability → Engineering history** and select the run. A run marked `waiting_review` already has a published decision point. Use **Review** with the matching SQLite checkpoint.
2. If the server stopped during active work, restore access to the same databases and open **Agents → Execution history**. A lost worker appears as `interrupted` after its lease expires. The initial lease is 60 seconds. During processing the worker renews it for the longer of the two configured timeouts plus 120 seconds. A detected checkpoint I/O failure can suspend a run immediately.
3. Check for an existing review request in the history. **Resume execution** claims the interrupted worker and continues from its checkpoint. Any pending reviewer decision stays attached to the original gate. Do not submit it again. Reading history never starts work.
4. Wait for the next published status. A missing or inconsistent checkpoint can still prevent recovery. A terminal `failed` or `invalid_model` run needs a new run after the cause is corrected. In-memory checkpoints support review only in the original process and cannot recover interrupted runs.

The store commits each successful step and its revision or evidence together. If the checkpoint write failed afterward, recovery can reuse the recorded output when the step, node and input match. New runs also store a SHA-256 digest of each resulting state in `data_refs.state_sha256`. The service compares that digest before reusing an output or accepting a checkpoint for review or recovery. These comparisons detect inconsistent records. They cannot prove authenticity if both stores have been modified.

An interrupted model call consumes an attempt. Recovery may call the provider again if attempts remain. The original step and model attempt limits still apply if a restarted service allows higher limits. Model calls that reached the client include the task, provider and model in `data_refs.model_call` when the attempt is logged. Earlier interruptions can leave these details unavailable. A completed run still requires matching human approval and fresh passing evidence. History and the downloaded JSON can contain source text, prompts, reviewer details, feedback and node outputs. Restrict access accordingly.

| Setting | Default | Effect |
| --- | --- | --- |
| `CHECKPOINT_BACKEND` | `sqlite` | Persistent graph state in `DATA_DIR/checkpoints.db`. The alternative is `memory`. |
| `LLM_TIMEOUT_S` / `TOOL_TIMEOUT_S` | 60 / 60 | Seconds allowed per model call or bounded tool operation. The worker discards late results. |
| `LLM_MAX_ATTEMPTS` | 3 | Total attempts per parser or writer invocation on a transient provider failure or timeout. |
| `RETRY_BACKOFF_S` | 0.5 | Delay in seconds before the first retry. Each subsequent delay doubles. |
| `MAX_VALIDATION_ATTEMPTS` | 3 | Generated drafts per correction cycle. A reviewer rejection starts a new cycle. |
| `MAX_GRAPH_STEPS` | 100 | Step budget across the entire run, including human decisions. |
| `MAX_RECOVERIES` | 3 | Maximum recovery claims across the run. |

## API

| Request | Result |
| --- | --- |
| `POST /api/runs` | Start a run with `source`, optional `title` and legacy `policy` |
| `GET /api/runs` | Latest 100 run summaries |
| `GET /api/runs/{id}` | Published state, revision, evidence IDs, pending review, blockers and any approval |
| `GET /api/runs/{id}/history` | Source, snapshot, revisions, diffs, evidence, generation context, decisions and full execution log |
| `GET /api/runs/{id}/executions` | Status, checkpoint durability, recovery count, recovery blocker and execution rows without state outputs |
| `POST /api/runs/{id}/recover` | Request recovery of an interrupted SQLite run. No body required. HTTP 409 indicates an ineligible or already claimed run. |
| `POST /api/runs/{id}/review` | Submit an edit, change request, rejection or approval |
| `GET /api/runs/{id}/export/{sysml or trace}` | Approved artifacts with run and revision references |

When `REVIEW_TOKEN` is configured, send it as a bearer token in the Authorization header. The server rejects an absent or incorrect token with HTTP 403 before dispatching a decision. See [setup and limits](review-and-video.md#review-access).

A decision uses the current `pending_review.revision` and `pending_review.gate_id`. The gate ID identifies the precise review even when the same text is checked again. Every decision requires a nonblank reviewer name. Engineering history displays submission and finish times, the outcome, comments, resulting revision and evidence references.

| Decision | Effect |
|---|---|
| `request_changes` | Requires nonblank feedback. Records `changes_requested` against the same revision. The old gate expires. A subsequent edit must change requirement content or membership. A rejection can instead initiate a redraft. |
| `reject` | Records `rejected` and sends feedback to the writer. A successful redraft returns for a new decision. |
| `edit` | Requires a changed set with unique IDs and nonblank text. Records `edited` and checks the replacement set. Approval requires a separate decision. |
| `approve` | Rechecks the identified revision and evidence. A successful decision approves the wording. Unverified properties and video assumptions remain open. |

Use the real values from the current snapshot. Only `edit` accepts a non-empty `requirements` array. Submit the entire edited set and preserve existing UID and version fields. Omitted rows are removed. A new row needs an unused display ID and no UID. Send optional `feedback` and `save_as_rule` to retain a reusable rule.

HTTP 200 acknowledges the request. Wait for a new stable snapshot to determine its outcome. HTTP 409 indicates blockers, stale evidence, an unavailable checkpoint or a concurrent review. HTTP 422 indicates malformed input. Both legacy policy values require explicit human review. The reviewer name is self-declared. Authentication, tamper-resistant storage and project isolation are outside this implementation.

## Executed evidence

The writing ruleset `requirements/v2` records a pass or failure at each executed scope. R000 checks the set. R001 checks identifier format, R002 uniqueness, R003 one normative shall, R004 each block reference, R005 nonempty allocation, R007 numeric presence and R009 vague wording. R008 checks each mandatory block for coverage. R007 and R009 are warnings. Numeric presence does not establish unit consistency.

For AEB, R010–R022 check supported wording, allocation, conflicting values, positive rates, processing times and warning leads, range and latency bounds, ordered deadlines, verification method and required timing clauses. See the [clause parser](../backend/app/judge/param_extractor.py) for accepted alternatives. Use the block label from the diagram, one block per physical clause, seconds or milliseconds for times, metres for range, Hz for rates and m/s² for deceleration. R022 is a warning for a driver warning lead under 0.1 s, which usually indicates a unit mistake. Unsupported wording on sensors, controllers, actuators or the driver warning blocks approval. A separate false-activation constraint remains untested.

The example treats sensor channels as parallel, with the shortest specified range and longest latency. It adds explicit serial processing delays once per controller. A minimum update rate by itself supplies no measured delay and leaves the main suite unchanged. The verifier repeats the suite with fused data one full update interval old. If a case then fails, the rate requirement fails and blocks approval. If all cases pass, the rate stays untested, because no measured stream exists. The range limits the longitudinal solver. It does not change detections in the video.

The AEB profile currently recognizes a controller whose ID or label contains the word AEB or the phrase automatic emergency braking. Other profiles remain blocked and receive no AEB verdict. Invalid extracted parameters produce V001. Missing values are listed as assumptions and block approval. Missing, duplicate or mismatched scenario results produce V002. Their partial evidence is saved and the suite cannot confer a pass.

The system suite records the scenario parameters, simulator identifier, time step, horizon, collision outcome, relative impact speed, minimum TTC and brake request time. The existing four illustrative cases use a 10 ms step and 20 s horizon. The [v2 longitudinal model](aeb-physics.md) reports vehicle and road inputs, calculated metrics and consistency checks. An unresolved horizon blocks approval. The separate `simulations` table stores interactive executions and comparison runs. The seeded adversarial search remains exploratory. Review its results separately from the fixed acceptance suite.

### Individual test aeb.ttc-request/v1

This test applies to a single linked AEB controller with the simulation method. Brackets indicate optional words.

> The <controller label> shall request [emergency] braking when the time-to-collision is below <number> s [and the closing speed is positive].

Before the first request the modeled vehicles have constant speeds. For positive closing speed, compute the expected command time independently as initial gap divided by relative speed in m/s, minus the specified TTC threshold, plus combined latency and reaction time. Compare it with the simulator's first brake request using one integration step of tolerance. The recorded link contains the requirement UID and version, scenario ID, expected time, actual time, tolerance and result.

A missing command in an observable case fails. A crossing before the start or outside the observation window cannot establish a pass. Partial timing coverage is marked `incomplete` and blocks approval. A verified timing verdict requires passing observations for every suite case and no assumed parameters. A timing test can pass while the vehicle collides. Such a collision still blocks approval.

### Warning and brake response

> The Driver Warning shall warn the driver at least 0.8 s before the emergency braking request.

The `aeb.warning-lead/v1` test subtracts the modeled warning time from the emergency request time. A missing warning or a shorter lead fails. A 2.4 s TTC threshold can avoid all four collisions yet leave too little warning in the 80 km/h case. After a collision, the verifier suggests a higher threshold only if every supported requirement check also passes with it. Otherwise it names the requirement in conflict.

> The Brake Actuator shall begin braking within 150 ms and achieve a deceleration of at least 8 m/s² within 350 ms after receiving a braking request.

The `aeb.actuator/v1` test compares the first application of brake force and first observed target deceleration with separate deadlines from the same request. The simulated pressure ramp is the time between the two deadlines, 200 ms in the example, so a loose deadline is tested at its slowest. The brake model never builds pressure faster than 200 ms. A stricter requirement therefore fails. Ramps above 2 s are outside the model and block approval. A force or friction limit can prevent attainment. If a run ends before a deadline and the response cannot be observed, it cannot earn a full pass.

The generated example has twelve timing checks across three requirements and four scenarios. Sensor range and latency, fusion cadence and actual vehicle behavior need independent measurements. The UI and exports label obligations without individual tests as untested (`not_simulable` in the API). Existing stored reports retain the evidence produced by their original checks.

## Regression checks

From `backend`, run `python -m pytest -q`. The review-history tests exercise actual graph interrupts, the SQLite store and service reconstruction using temporary databases. They select the built-in offline writer. From `frontend`, run `npm ci` followed by `npm run build` for TypeScript and production bundling.

### Historical P0.1 run using aeb-1d/v1

These historical numbers predate the P0.2 brake ramp. The AEB fusion regression used the existing offline writer, the deterministic validator, the 1D simulator and temporary SQLite databases. The reviewer in this run was a test fixture. This record documents a workflow test only.

| Revision | Origin | REQ-004 version | TTC threshold | Collision cases passed | Result |
| --- | --- | --- | --- | --- | --- |
| 1 | Generated | 1 | 1.6 s | 3/4 | Returned to writer |
| 2 | Generated | 2 | 1.7 s | 4/4 | Awaited review |
| 3 | Edited | 3 | 0.3 s | 0/4 | Approval blocked |
| 4 | Edited | 4 | 2.4 s | 4/4 | Separate approval request and recheck succeeded |

The UID stayed `3219ca62e86748b29b13b891e5a375d9`. The final revision had 48 executed validation checks. Its 30 km/h stationary-target case recorded a brake request at 2.49 s against an expected 2.50 s with a 0.01 s tolerance. One requirement passed the timing test and five remained untested. After reopening SQLite, the decision referenced evidence IDs 11–14 for review and 15–18 for final checks. IDs vary on subsequent runs.

## P0.1 file inventory

Each path in the last column is relative to its directory. The inventory covers this implementation, excluding independent detector work in the same workspace.

| Directory | Change | Files |
| --- | --- | --- |
| `backend/app` | Created | `engineering.py`, `domain/revisions.py` |
| `backend/app` | Modified | `agents/requirements.py`, `api/routes.py`, `deps.py`, `domain/models.py`, `services.py` |
| `backend/app` | Modified | `graph/builder.py`, `graph/gate.py`, `graph/state.py`, `judge/requirements_validator.py`, `judge/verification.py` |
| `backend/app` | Modified | `export/sysml.py`, `export/trace.py`, `llm/client.py`, `llm/mock.py` |
| `backend/tests` | Created | `test_engineering.py`, `test_review_history.py` |
| `backend/tests` | Modified | `test_api.py`, `test_graph.py`, `test_verification.py` |
| `frontend/src` | Created | `components/RevisionHistory.tsx` |
| `frontend/src` | Modified | `App.tsx`, `api.ts`, `types.ts`, `lib/agents.ts`, `lib/useRun.ts` |
| `frontend/src/components` | Modified | `DiagramPanel.tsx`, `ExportPanel.tsx`, `Pipeline.tsx`, `RequirementsPanel.tsx`, `ReviewWorkspace.tsx`, `SimulationPanel.tsx`, `TraceView.tsx`, `VerificationPanel.tsx` |
| `frontend/src/pages` | Modified | `AgentsPage.tsx`, `OverviewPage.tsx`, `ReviewPage.tsx`, `VerifyPage.tsx`, `VideoPage.tsx` |
| Repository root | Created | `docs/engineering-history.md` |
| Repository root | Modified | `README.md`, `docs/architecture.md`, `docs/ui-ux-design.md`, `docs/diagrams/02_langgraph.mmd`, `docs/diagrams/03_hitl_sequence.mmd` |
