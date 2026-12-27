# P0.3 Agent Reliability acceptance report

**Audit date** 27 December 2026 · **Decision** Partial acceptance

The automated workflow, persistence, real-data and regression checks passed. Full sign-off remains open. The workspace contains no standalone original P0.3 specification. This assessment uses the nine supplied audit items, the [workflow contract](engineering-history.md), the [graph](architecture.md) and the [Nexar data contract](detectors-and-data.md). The row numbers below refer to the supplied checklist. They do not imply access to any earlier unprovided acceptance criteria.

The most consequential defect was a retry budget that restarted after a worker crash. The audit reproduced process loss in disposable workers and verified the fix with one- and two-attempt budgets. The main open risk is inconsistent live provider output. The final live workflow reached human review with two engineering blockers.

## Requirement results

| # | Requirement | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Inspect existing changes and identify omissions | Partial | Inspected application, tests, configuration, scripts, frontend and documentation directly. No Git operations. Original brief and an exact baseline comparison are unavailable. Findings and fixes are below. |
| 2 | LangGraph orchestration, typed state, checkpoints, persistence and recovery | Completed | The real graph exercised conditional routing, human interrupts, decision resumption and deterministic rechecks. Tests covered both SQLite and memory, including mismatched state, duplicate claims, rollback and service reconstruction. |
| 3 | Failure handling, retries, timeouts and interruption | Completed | Injected provider timeouts, connection errors, rate limiting, duplicate JSON keys, invalid proposals, tool failure, late results, missing data, checkpoint loss and process exit. Verified bounded attempts, no duplicate revision and no unintended approval. |
| 4 | Load and use real project datasets | Completed | Read 1,500 labels and 30 selected MP4s. The writer received two detector summaries. Draft rationales and review reasons named the results. Two semantic memory hits matched the existing store. Six frames went through the local ONNX detector separately. |
| 5 | Dataset provenance and execution traceability | Completed | Independently recomputed hashes of 34 source files and the manifest. Checked clip membership, result counts, revision prompts, saved node transitions and evidence IDs. Recovery and rejection retained the dataset. |
| 6 | Failure injection and integration testing | Completed | A disposable Python process exited inside a model call. Other tests lost checkpoint writes, blocked publication, and reclaimed an expired decision. A separate HTTP test exercised the frontend API client, React server rendering, SSE and an isolated backend. |
| 7 | Configured live LLMs | Partial | Both configured Groq models passed standalone classifier and writer calls. The full graph also exposed a fallback failure. See the live-provider record below. |
| 8 | P0.1 and P0.2 regressions | Completed | Review and revision history, traceability and export checks, AEB physics, verification, adversary, persisted simulations and API replay passed in the full run. |
| 9 | Complete backend suite and frontend production build | Completed | 139 passed, zero skipped, zero failed. TypeScript and Vite passed. Browser interaction was unavailable and is tracked separately. |

## Issues fixed in the audit

| Finding | Change | Verification |
| --- | --- | --- |
| A process restart could renew the provider attempt budget. | Persist original limits in state. Count interrupted calls and honor the stricter of the original and current settings. Keep successful steps reusable. | `test_process_loss_does_not_reset_provider_budget` killed a child during the first call. Increasing the server limit to five allowed zero further calls with a budget of one, and one further call with a budget of two. |
| A well-typed checkpoint could differ from its recorded execution. | Compare run identity, title, source, route and the resulting state digest before review or recovery. Check the cached output against the same digest. | `test_inconsistent_checkpoint_or_pending_decision_cannot_resume` changed a valid field while retaining the original interrupt. Review was refused. |
| Invalid pending decisions could consume a recovery claim. | Validate the decision and its reviewer, revision, action and gate inside the lease transaction. | A corrupted pending request left the interrupted run, counter and journal unchanged. |
| Nested decisions, executed checks, trace links and dataset summaries had weak consistency checks. | Added typed decision and check records, exact trace validation and checks for manifest, class membership, clip partitions, duplicate IDs and missing lead times. | `test_state_validation_and_field_ownership`, `test_record_level_provenance_and_statistics` and graph approval tests. |
| Model routing was hard to audit and replayed SSE could distort draft counts. | Log model, provider and task at the call boundary. Use durable successful transitions for the graph after a restart. Distinguish journal persistence errors from checkpoint errors. | `test_provider_fallback_is_bounded_and_traceable` plus the HTTP and React test below. |
| The two model prompts used invalid JSON shorthand and the writer accepted IDs longer than rule R001 allows. Provider HTTP errors lost their status. | Specify the exact fields, types and identifier format. Retain a numeric HTTP failure status without the provider body. | The proposal tests reject four-digit IDs. HTTP 400 and 401 stop immediately. HTTP 429 and 503 are retryable within the budget. The live check is documented separately. |

## Real-data and recovery evidence

The [dataset loader](../backend/app/datasets.py) read the existing `backend/data` directory. The audit used temporary databases for checkpoints, engineering history and a copy of the seven semantic memory entries. No project database received a test review. The source checkpoint database was empty. The recovery experiment used a newly generated checkpoint.

| Archived table | Positive clips anticipated | Missed | Normal clips with alarms | Median lead | Out-of-window braking onsets on positive clips |
| --- | ---: | ---: | ---: | ---: | ---: |
| `results_yolox_tiny.csv` | 15/20 | 5 | 7/10 | 1.89 s | 32 |
| `results_yolox_tiny_c3.csv` | 6/20 | 14 | 7/10 | 0.635 s | 9 |

The historical counts matched the two archived Markdown summaries. The manifest covers `train.csv`, `selection.csv`, the two result tables and 30 selected videos. The loader checks video headers, frame metadata and initial readability. The results are historical context for drafting and human review. They do not set simulation parameters or confer an acceptance verdict.

| Artifact | SHA-256 |
| --- | --- |
| Nexar manifest | `5d89da119a11865fc7a8271f65d055965330f47e97cfd6ed7404da05952a02b4` |
| Selection | `5e7afe307a2ca486cd477bf70a9dea008fdf5d6091d9b12292b7c01efbd45518` |
| Tiny results | `4450476a5bba4d714c2bac41cb2d02bb839b778c8f5ebec0d844c0bb60c9620e` |
| Tiny c3 results | `ac0ffb70b3b4f130a196ffd7358cf32559ea972cec732b88899a7cebb431d10d` |
| Separate YOLOX Tiny weights | `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7` |

The local detector returned 5, 6 and 2 detections on frames 0, 607 and 1092 of `collision/00822.mp4`. It returned 3, 7 and 4 on frames 0, 600 and 1080 of `normal/01924.mp4`. This checks decoding and local inference. The audit did not regenerate the two full detector evaluations or establish detection accuracy.

### HTTP integration with the production assets

Audit run `63890235aad34b39997696bb707f87ae` used the offline writer, real Nexar inputs and the AEB fusion example. The temporary server and databases were disposable. These IDs describe the observed run and are not permanent links.

1. The dataset loaded at step 3. Step 5 committed revision 1. Both the checkpoint write and pending task write then failed deliberately.
2. A fresh service opened the same databases. The frontend API client retrieved the interrupted run. React rendered the resume action. The recovery request succeeded once. A duplicate request returned HTTP 409.
3. Execution record 8 reused step 5. The requirements in revision 1 matched the saved copy. The first verification sent the draft back for a correction. Both writer prompts referenced both tables. Both revision records had the same dataset fingerprint.
4. The graph stopped at human review on revision 2. There were 17 journal rows, 12 completed logical steps, 6 requirements, 48 writing and allocation checks and 4 passing scenarios. Validation, verification, adversary and gate evidence IDs were 3, 4, 5 and 6. There was no approval and there were no published trace links. A premature export returned HTTP 409.
5. The server served the built HTML and JavaScript. The client received SSE recovery and interrupt events. Rendering the React graph with an empty event list and the saved journal showed two drafts and one physics correction. The panel showed the archive fingerprint and no resume action once review was pending.

Additional component renders checked the eligible interrupted state, two blocked interruptions (in-memory storage and exhausted recovery budget), and all five other statuses. Only the eligible interruption offered recovery. A synthetic event history with a provider retry and a reused node still counted two logical drafts and one correction.

Separately, `test_project_data_survives_checkpoint_loss_and_redraft` interrupted immediately after the dataset commit, prohibited a second archive read and recovered the stored context. A reviewer rejection and subsequent redraft retained the same evidence source.

## Live-provider record

The existing configuration selected Groq through LiteLLM. The tests used the existing credential without printing it. Only a generic four-block radar, controller, brake and indicator example was sent. The live tests used no Nexar data, user memory or review history. The offline sandbox initially blocked the connection. The following observations come from network-enabled runs.

| Configured model | Standalone classification | Standalone writer | Deterministic writing checks |
| --- | ---: | ---: | --- |
| `groq/openai/gpt-oss-120b` | 4 blocks | 5 requirements | 0 errors, 0 warnings |
| `groq/openai/gpt-oss-20b` | 4 blocks | 7 requirements | 0 errors, 0 warnings |

The integration test used the live primary classifier, then injected a timeout **before** the first writer request was transmitted. The second attempt used the live fallback writer. Each test run allowed two provider attempts and a single engineering draft cycle. The following are separate test runs.

| Temporary run | Observed outcome |
| --- | --- |
| `9b9a5c3d9a1f4189a1b610d8c99fe092` | Fallback raised a provider error. No revision, approval or trace was published. |
| `30acd21ea8a04c77a33af40bb6a42a11` | Fallback returned HTTP 400. The workflow stopped at the attempt limit with no revision, approval or trace. |
| `763c0171e9874c3792685acdb9ad996b` | The fallback generated six requirements. Validation, simulation and adversarial exploration ran. The gate reported one blocker and paused for a reviewer. |
| `8e485ef04f7b44b1a2ba5280b6a2fc23` | With the revised prompts, the primary classified the blocks and the fallback returned three requirements. The writing validator recorded no errors. Verification flagged four assumed inputs. The gate reported two blockers and paused. No approval or trace was published. |

The final draft left the TTC threshold, brake deceleration, actuation delay and sensor latency unspecified or unrecognized by the extractor. The gate prevented those assumptions from supporting approval. The first three runs preceded the prompt clarification. HTTP 400 alone does not identify the cause. The final successful call cannot establish that the earlier failure has been eliminated.

## Regression and build evidence

The final backend run passed 139 tests in 197.53 seconds with no failures, errors or skips. The run used Windows, Python 3.11.9, LangGraph 1.3.3, langgraph-checkpoint-sqlite 3.2.0, Pydantic 2.14.4, LiteLLM 1.113.3, Node 22.19.0 and Vite 5.4.21. The FastAPI test client needed Windows loopback sockets outside the offline sandbox. The local JUnit result is in `backend/.pytest_cache/p03-results.xml`.

| Group | Tests | Coverage |
| --- | ---: | --- |
| [Engineering](../backend/tests/test_engineering.py) and [review history](../backend/tests/test_review_history.py) | 11 | P0.1 revision identity, changed evidence, stale reviews, rollback and SQLite restart |
| [Graph](../backend/tests/test_graph.py), judge, memory and export | 19 | Human gate, rejection, remembered rules, corrections, model checks and trace exports |
| [AEB physics](../backend/tests/test_aeb_physics.py) and [verification](../backend/tests/test_verification.py) | 33 | P0.2 analytical motion, delays, pressure ramp, relative impact, grip, grade, horizon, scenario regressions, TTC tests and adversarial search |
| [API](../backend/tests/test_api.py) | 6 | Review conflicts, preview isolation, simulation persistence and replay, exports and video upload |
| Detectors and vision | 22 | Scoring, tracking, timing and video-processing regressions |
| [Project data](../backend/tests/test_project_data.py) | 13 | Archive, hashing, invalid inputs, model decoding, prompt influence and recovery |
| [Reliability](../backend/tests/test_reliability.py) | 35 | Contracts, retries, provider errors, bounded execution, process loss and journal recovery |

The production build ran `tsc --noEmit && vite build` and transformed 1,609 modules. Vite warned about chunks larger than 500 kB. The application entry was 507.63 kB, Mermaid core 665.86 kB and the Cynefin module 690.59 kB after minification.

### Reproduce the automated checks

Run the backend commands from `backend` with development dependencies installed. The first command runs all tests. The second isolates reliability and project data. Real-data cases require the archived local sample, reports and matching model weights. Inspect skips when testing on another machine.

```powershell
python -m pytest -q --tb=short -ra --durations=5 --junitxml=.pytest_cache/p03-results.xml
python -m pytest -q -ra tests/test_reliability.py tests/test_project_data.py
```

Run `npm run build` from `frontend` with the project dependencies installed. The live Groq and loopback React checks were separate audit exercises. The default test suite does not send provider traffic.

### Code inspected

- [Container wiring](../backend/app/deps.py), [configuration](../backend/app/config.py), [state](../backend/app/graph/state.py), [routes and human gate](../backend/app/graph/builder.py), [node validation and retries](../backend/app/graph/runtime.py).
- [Proposal contracts](../backend/app/agents/contracts.py), [classifier](../backend/app/agents/parser.py), [writer](../backend/app/agents/requirements.py), [provider selection](../backend/app/llm/client.py), [offline writer](../backend/app/llm/mock.py), [timeouts and failure handling](../backend/app/reliability.py).
- [Dataset loading](../backend/app/datasets.py), [selection download](../backend/scripts/download_nexar_sample.py), [evaluation](../backend/scripts/evaluate_nexar.py), [embeddings](../backend/app/memory/embeddings.py), [memory](../backend/app/memory/long_term.py) and [checkpoint creation](../backend/app/memory/short_term.py).
- [Worker service](../backend/app/services.py), [execution journal](../backend/app/executions.py), [engineering store](../backend/app/engineering.py) and [API](../backend/app/api/routes.py).
- [App](../frontend/src/App.tsx), [API client](../frontend/src/api.ts), [types](../frontend/src/types.ts), [run hook](../frontend/src/lib/useRun.ts), [Agents page](../frontend/src/pages/AgentsPage.tsx), [pipeline](../frontend/src/components/Pipeline.tsx), [execution panel](../frontend/src/components/ExecutionPanel.tsx) and [revision history](../frontend/src/components/RevisionHistory.tsx).

## Partial, missing and unverified items

- **Original scope.** The standalone original P0.3 brief was unavailable. No omitted implementation was identified against the supplied checklist after the fixes. Any additional criteria in that brief remain unassessed.
- **Live reliability.** Both models responded, but fallback results varied. A small sample cannot establish provider availability, output quality or production latency. The project’s other provider options were not configured and were not tested.
- **Browser coverage.** Both the browser access host and native desktop pipe were unavailable on retry. The API client, served production assets, React server render and event stream were checked. Clicking through recovery, reconnecting in a browser, keyboard operation and visual layout remain unverified.
- **Recovery boundaries.** The interrupted-worker tests forced lease expiry in temporary storage. They did not wait out a real outage. An external request can continue after a local timeout and may incur costs. Late outputs cannot publish a revision. SQLite recovery requires matching databases. In-memory runs cannot recover after a restart. Older journal entries may lack state digests.
- **Evidence scope.** The local archive contains historical results and a small selected sample. Hashes support consistency checks. They do not authenticate the data or establish real-world performance. All reviewer decisions in automated tests are fixtures.

The audit covered P0.3 only. P0.4 was not started. No Git operations were performed during this audit.
