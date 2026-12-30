# ADAS-Forge
![Démo AEB](docs/aeb-cars.svg)

**Generate versioned ADAS requirements, inspect the executed checks and record a human decision.**

See [Review, video export and Windows instructions](docs/review-and-video.md) for the complete workflow, optional reviewer token and local Chrome checks.

See [Engineering history and verification](docs/engineering-history.md) for the review API, evidence scope and SQLite storage. [Execution history and recovery](docs/engineering-history.md#execution-history-and-recovery) explains how to inspect retries and resume interrupted workers.

The [P0.3 agent reliability audit](docs/p03-agent-reliability-acceptance.md) records the acceptance checks, test results and remaining limitations.

Draw (or paste) a Mermaid block diagram of an automotive function such as AEB. A LangGraph pipeline parses it, drafts requirements with an LLM, has a **deterministic judge** check them, then **pauses for your review**. Engineering history records your edits, decisions and comments. You can also save feedback as a rule for later drafts. An AEB simulator lets you check the physics behind a requirement.

The built-in mock supports offline workflow tests. Live providers and uncached video detectors require separate setup.

For shutdown, storage checks, request IDs and deployment, see the [operations guide](docs/production-quality.md) and [local verification record](docs/production-quality-verification.md).

## Quick start
[Architecture](docs/architecture.md) · [Interface](docs/ui-ux-design.md) · [AEB equations, scenarios and validation](docs/aeb-physics.md)

```bash
# Backend (Python 3.11+)
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q                      # offline tests using temporary storage
python -m uvicorn app.main:app --reload --no-access-log  # http://localhost:8000/docs

# Frontend (Node 20+), in another terminal
cd frontend && npm ci && npm run dev   # http://localhost:5173
```

With a running Linux engine, follow the [Compose checks](docs/production-quality.md#local-compose-deployment) before opening http://127.0.0.1:8081. The configuration has passed static checks. Container execution still needs verification.

### Use a real (free) LLM

Create a local `backend/.env` and set the provider key and model. `LLM_PROVIDER=auto` switches from the mock to the real model as soon as a key is present.

| Option | Setup |
|---|---|
| Gemini (free tier, vision-capable) | `GEMINI_API_KEY=...` |
| Groq (free tier, very fast) | `GROQ_API_KEY=...`, `LLM_MODEL=groq/llama-3.3-70b-versatile` |
| Fully local | install Ollama, `LLM_MODEL=ollama/qwen2.5:7b` |
| Azure OpenAI | `LLM_MODEL=azure/<deployment>` plus the usual `AZURE_API_*` variables |

Live calls use [LiteLLM](https://docs.litellm.ai). On a transient failure, later attempts use `LLM_FALLBACK_MODEL` when configured. Set it to an empty string to retry only the primary model. Malformed proposals stop the run. Check which providers can receive the diagram, selected memories, reviewer feedback and any historical detector observations before using live models.

### Inspect or resume a run

Open **Traceability → Engineering history**, select a run and open **Agents → Execution history**. Expand a step for its memory, dataset and evidence references. If the worker stopped, check storage access and use **Resume execution** once the run shows **Interrupted**. SQLite recovery can reuse a saved decision. A run marked **Waiting for you** needs a human decision in **Review**.

For AEB diagrams the workflow looks for [local Nexar evaluations](docs/detectors-and-data.md#nexar-context-in-requirements-runs) under `DATASET_DIR/nexar` or `DATA_DIR/nexar` by default. Set `NEXAR_MODE=off` to skip them. A partial dataset stops generation in the default `auto` mode. No footage is downloaded during generation.

## Try this 3-minute demo

1. Open the app, keep the **AEB radar + camera fusion** example, click **Generate requirements**. Watch the pipeline: parser, judge, memory, requirements agent, judge again.
2. The run pauses for review. Enter a reviewer name. Write *"Missing a requirement about false activation of the AEB controller"*, tick *Remember as a rule*, click **Reject and send back to the agent**. The agent redraws with a new requirement. For a manual revision, **Request changes** keeps the draft open for editing.
3. Review the scenario results and individual tests. Choose **Improve**, edit a requirement, enter your name and select **Save improvements and rerun checks**. Review the saved revision before approving it separately. Download the full evidence from Traceability.
4. Generate again with the offline writer. In this example the saved rule prompts a false-activation requirement without another comment. Check *Long-term memory* for the rule. Live providers may respond differently.
5. Pick **Incomplete model (judge demo)**: the judge refuses to start the agents and lists the structural errors.
6. Open **Verification → Simulator → Compare all presets**. Select a row to replay a recorded execution. Change mass, friction, grade or response times and download the new evidence JSON.

## Video replay (real footage)

Open **Video replay** and choose an indexed Nexar clip or upload a forward-facing video. Install local YOLOX Tiny weights at `models/yolox_tiny.onnx` under the dataset or application data directory. Downloads are disabled by default. Use a published AEB revision to associate the replay with specific requirement versions. After processing, switch between **Original video**, **Interactive overlay** and **Processed video**. Choose **Download processed MP4** for a silent H.264 replay of the analyzed samples. The replay shows sampled detections and conditional estimates. Its event comparisons and longitudinal simulations require human interpretation.

See the [P0.4.1 final review and read-only viewer](docs/p04_1-final-review.md), [P0.4 baseline](docs/p04-acceptance.md) and [local evaluation commands](docs/detectors-and-data.md#road-video-evaluation). The experiment deferred some replay requests and left timely anticipation at 3 of 20 positive clips. Standard replay keeps the original controller. Human review is pending.

The [P0.4.2 optical replay](docs/p04_2-optimization-report.md) reached 8/20 timely onsets and alarms on 2/10 normal clips in the development-selected configuration. Positive off-window onsets increased to 11. The [acceptance decision](docs/p04_2-acceptance.md) remains on hold. This experiment runs separately from standard video analysis.

The [P0.4.5 offline experiment](docs/p04_5-acceptance.md) reached 13/20 timely onsets on previously inspected clips, including one onset exactly at the event. One of ten normal clips had an alarm. The [independent event scorer](docs/p04_5-dataset-integration.md#independent-event-ledger-interface) has synthetic tests only. Independent event accuracy and physical stopping performance remain unverified.

## Where is each step?

| Step | What | Files |
|---|---|---|
| 0 Foundations | Monorepo, Docker, CI, provider-agnostic LLM config | `docker-compose.yml`, `.github/workflows/ci.yml`, `backend/app/config.py`, `backend/app/llm/` |
| 1 Data contracts | Pydantic models shared everywhere | `backend/app/domain/models.py`, `frontend/src/types.ts` |
| 2 Judge | Mermaid parser, model checker, requirement validator, AEB simulator (no LLM) | `backend/app/judge/` |
| 3 Graph | LangGraph pipeline, critic loop, human gate, checkpoints, 3 long-term memory kinds | `backend/app/graph/`, `backend/app/agents/`, `backend/app/memory/` |
| 5 Verification | AEB suite, independent brake request timing tests and TTC suggestions | `backend/app/judge/param_extractor.py`, `verification.py` |
| 6 Adversary | Risk map, safety boundary, worst scenarios | `backend/app/judge/adversary.py`, `frontend/src/components/RiskMapPanel.tsx` |
| 7 Human review | Every approval requires a reviewer and revision | `backend/app/graph/gate.py` |
| 8 Exports | SysML v2 text and Mermaid requirement diagram | `backend/app/export/` |
| 9 Video replay | Real footage: vehicle detection, distance and time-to-collision, AEB overlay, what-if | `backend/app/vision/`, `frontend/src/pages/VideoPage.tsx` |
| 4 Frontend | React + Tailwind workbench: diagram canvas, live agent timeline, review card, simulation, memory | `frontend/src/` |

Architecture diagrams (context, state machine, HITL sequence, memory, data model, SysML-style traceability, deployment, roadmap) are in [`docs/architecture.md`](docs/architecture.md).

## Design decisions worth knowing

- **The LLM never judges itself.** Validators and the simulator are plain code. When the judge finds errors, the agent is re-run with those errors (up to 3 attempts), and a human edit is re-checked too.
- **The human gate is a real pause**, not a polling loop: LangGraph `interrupt()` plus a checkpointer. State survives a server restart with the SQLite backend.
- **Three kinds of long-term memory**: semantic (standards notes in `backend/knowledge/`), episodic (your past decisions), procedural (rules you chose to keep). Relevant rules receive a ranking bonus. The storage sits behind a small `MemoryStore` interface so SQLite can be swapped for pgvector or Qdrant.
- **Offline by default.** The mock LLM and hash embeddings make tests and demos deterministic. Embeddings are re-indexed lazily if you switch embedding provider.
- **Live view of the agents** through Server-Sent Events (`GET /api/runs/{id}/events`). SQLite retains the execution log across restarts at `GET /api/runs/{id}/executions`. Request recovery with `POST /api/runs/{id}/recover`.

## Honest limits

- The longitudinal AEB model includes force and grip limits, pressure rise, delays, grade and target motion. The 12 engineering cases are illustrative. No vehicle certification or protocol compliance is claimed.
- `backend/knowledge/adas_basics.md` holds short paraphrased starter notes. Verify them against ISO 26262, ISO 21448 and UN R152 before relying on them.
- ASIL values proposed by the agents are drafts for the human to challenge, not a hazard analysis.
- The parser handles the common `flowchart` syntax (nodes, chains, groups, labels, classes), not every Mermaid feature.
- Requirement values are read with regular expressions. When one is missing the simulator uses a default, flags it as *assumed* and asks the human.
- The adversary is a seeded random search on a 1D model: it finds weaknesses, it does not prove their absence.
- The SysML v2 export is generated deterministically and its syntax is not validated by a SysML tool.
- Video replay assumes object widths, camera field of view and ego speed. Distance and TTC errors are unknown. The optional speed offset affects replay only.
- Scenario and code agents, individual user accounts and production deployment remain open. A shared review token is optional.

## API at a glance

`GET/POST /api/runs` · `GET /api/runs/{id}/history` · `GET /api/runs/{id}` · `GET /api/runs/{id}/events` (SSE) · `POST /api/runs/{id}/review` · `POST /api/diagram/parse` · `POST /api/simulate` · `POST /api/simulate/preview` · `GET /api/simulate/scenarios` · `GET/POST /api/simulate/suite` · `GET /api/simulations` · `GET /api/simulations/{id}` · `POST /api/adversary` · `GET /api/runs/{id}/export/sysml` · `GET /api/runs/{id}/export/trace` · `GET/POST/DELETE /api/memory` · `GET /api/health` · `GET /api/ready`. Interactive docs at `/docs`.
