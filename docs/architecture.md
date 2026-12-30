# ADAS-Forge architecture
All diagrams are Mermaid: GitHub and the VS Code Mermaid extension render them. Sources live in `docs/diagrams/*.mmd`.

## System context

Who talks to whom. The LLM provider is behind LiteLLM, so switching Gemini, Groq, Ollama or Azure is a configuration change.

```mermaid
flowchart LR
  U([Engineer]) --> FE["Frontend<br/>React + Tailwind + React Flow"]
  FE <-->|REST + SSE| API["FastAPI gateway"]
  API --> W["Worker admission and shutdown"]
  W --> RUN["Run service<br/>thread per active run or review"]
  W --> V["Video service<br/>two concurrent jobs per process"]
  V --> DB
  V --> FILES[("Original and rendered videos")]
  RUN --> G["LangGraph orchestrator<br/>agents + judge + human gate"]
  RUN --> DB[("Engineering history<br/>revisions, evidence, reviews, workers")]
  G --> DB
  G --> DATA["Read-only Nexar archive<br/>labels, clips and detector results"]
  G --> LLM["LLM via LiteLLM<br/>Gemini / Groq / Ollama / Azure / mock"]
  G --> STM[("Short-term memory<br/>graph checkpoints (SQLite)")]
  G --> LTM[("Long-term memory<br/>semantic / episodic / procedural")]
  G --> J["Deterministic judge<br/>Mermaid parser, model checker,<br/>requirement validator, AEB simulator"]
  API --> J
```

The FastAPI lifespan owns one container per process. Its run and video services share worker admission and shutdown tracking. The memory database and the SQLite checkpoint saver stay open while admitted work drains. Engineering history uses short-lived transactions. The [operations guide](production-quality.md) explains storage probes, timeouts and recovery.

## LangGraph state machine (steps 3 to 7)

Generated revisions can retry validation and simulation. Every edit creates a new revision for human review. Approval reruns the checks against the exact reviewed revision. See [Engineering history](engineering-history.md) for evidence and approval semantics.

```mermaid
stateDiagram-v2
  [*] --> parse
  parse --> check_model
  check_model --> [*]: invalid model
  check_model --> load_dataset: valid model
  load_dataset --> retrieve_memory: context recorded
  retrieve_memory --> draft_requirements
  draft_requirements --> validate: save generated revision
  validate --> draft_requirements: errors and retries available
  validate --> gate: invalid or unsupported
  validate --> verify: valid AEB revision
  verify --> draft_requirements: suggested correction and retries available
  verify --> gate: invalid parameters or incomplete suite
  verify --> adversary: suite recorded
  adversary --> gate
  gate --> human_review: new revision, blocker or changed evidence
  human_review --> apply_decision: named reviewer, revision and gate ID
  apply_decision --> retrieve_memory: reject
  apply_decision --> gate: request changes holds the same revision
  apply_decision --> validate: edit creates revision or approve rechecks
  gate --> commit: explicit approval and unchanged passing evidence
  commit --> [*]
```

## Human-in-the-loop sequence

A paused run releases its worker. Resuming after a restart requires the matching SQLite checkpoint and engineering database.

Every node validates its inputs and proposed changes. It records the next node it selected along with the state update. A worker can resume an interrupted run using the [execution history and recovery procedure](engineering-history.md#execution-history-and-recovery). The review endpoint accepts decisions only for a published human review.

```mermaid
sequenceDiagram
  actor H as Engineer
  participant UI as Frontend
  participant API as FastAPI
  participant G as LangGraph
  participant CP as SQLite checkpoint
  participant DB as Engineering history
  H->>UI: Generate requirements
  UI->>API: POST /api/runs
  API->>DB: Persist input and run ID
  API->>G: Start run
  loop Draft correction
    G->>DB: Save revision, identity, checks and executed evidence
  end
  G->>CP: Interrupt for human decision
  API->>DB: Publish waiting snapshot
  API-->>UI: Review required
  H->>UI: Approve, request changes, edit or reject
  UI->>API: POST /review with reviewer, revision and gate ID
  API->>DB: Claim current review and record request
  API->>G: Resume matching checkpoint
  G->>DB: Append new evidence
  alt Explicit approval with matching passing checks
    API->>DB: Publish approval and trace atomically
  else Changes requested, rejected, edited or evidence changed
    G->>CP: Interrupt again
    API->>DB: Publish new review and decision outcome
  end
```

## Short-term and long-term memory

Short-term is the per-run graph state. Long-term has three kinds, and relevant procedural rules receive a ranking bonus.

```mermaid
flowchart TB
  subgraph ST["Short-term memory (per run)"]
    S1["Graph state: model, requirements, issues, feedback"]
    S2[("Checkpoints: SQLite, resumable after restart")]
    S1 --> S2
  end
  subgraph LT["Long-term memory (across runs)"]
    L1["Semantic: standards and writing rules<br/>loaded from knowledge/*.md"]
    L2["Episodic: what the human decided<br/>and why"]
    L3["Procedural: rules the human chose<br/>to remember"]
  end
  H(["Human review"]) -->|approve, request changes, edit, reject| L2
  H -->|"remember as a rule"| L3
  L1 & L2 & L3 -->|similarity search, rules ranked first| R["Requirements agent prompt"]
  R --> S1
```

## Data contracts (step 1)

Pydantic models shared by agents, judge, API and (as TypeScript types) the frontend.

```mermaid
classDiagram
  class SystemModel { title }
  class Block { id; label; kind; description }
  class Link { source; target; label }
  class Requirement { id; text; asil; verification; rationale; status }
  class TraceLink { source_id; target_id; relation }
  class Issue { code; severity; message }
  class Scenario { target; ego_speed_kph; obstacle_distance_m; mass_kg; friction_mu; grade_pct; ttc_threshold_s; brake_decel_mps2; step_s }
  class SimResult { simulator; outcome; impact_speed_kph; min_ttc_s; metrics; checks; samples; passed }
  class ReviewDecision { decision; feedback; save_as_rule }
  SystemModel "1" *-- "many" Block
  SystemModel "1" *-- "many" Link
  Requirement "many" --> "1..*" Block : satisfied by
  Requirement "1" --> "many" TraceLink
  Scenario "1" --> "*" SimResult : simulated as
  ReviewDecision "1" --> "many" Requirement : approves or edits
```

## Traceability as a SysML-style requirement diagram

Requirement, element and `satisfies` / `verifies` relations. The app exports this diagram from a run.

```mermaid
requirementDiagram
  requirement REQ_001 {
    id: REQ_001
    text: Front radar detection range and latency
    risk: medium
    verifymethod: test
  }
  requirement REQ_003 {
    id: REQ_003
    text: AEB controller requests braking below TTC threshold
    risk: high
    verifymethod: analysis
  }
  element Front_Radar {
    type: sensor
  }
  element AEB_Controller {
    type: controller
  }
  element Scenario_CCRs_50 {
    type: simulation
  }
  Front_Radar - satisfies -> REQ_001
  AEB_Controller - satisfies -> REQ_003
  Scenario_CCRs_50 - verifies -> REQ_003
```

## Longitudinal simulation

The [AEB model](aeb-physics.md) shares a single solver between the requirements judge, the adversary, interactive simulation and video estimates. Sensor observations and TTC stages are handled by `judge/aeb_control.py`. Force limits, target trajectories and contact roots are in `judge/dynamics.py`. The integrator in `judge/aeb_sim.py` returns deterministic samples, metrics and physics checks. Execution timestamps and IDs are assigned outside the solver. The SQLite history store records interactive runs separately from revision evidence.

## Example input: AEB block diagram

The default example in the UI. Types come from `:::class` suffixes or are inferred from labels.

```mermaid
flowchart LR
  RAD[Front Radar]:::sensor --> FUS[Sensor Fusion]:::controller
  CAM[Front Camera]:::sensor --> FUS
  FUS -->|object list| AEB[AEB Controller]:::controller
  AEB -->|warning| HMI[Driver Warning]:::hmi
  AEB -->|brake request| BRK[Brake Actuator]:::actuator
  DRV[Driver]:::actor -->|override| AEB
  classDef sensor fill:#dbeafe,stroke:#2456d6
  classDef controller fill:#e0e7ff,stroke:#4338ca
  classDef actuator fill:#fde68a,stroke:#b45309
  classDef hmi fill:#d1fae5,stroke:#047857
  classDef actor fill:#f1f5f9,stroke:#475569
```

## Deployment targets

The local Compose configuration waits for the API storage probe before starting nginx. [Runtime verification is pending](production-quality-verification.md). The cloud and Azure diagrams describe possible future deployments.

```mermaid
flowchart LR
  subgraph Local["Local Compose configuration"]
    LF["nginx on 127.0.0.1 port 8081"] -->|API and SSE| LB["FastAPI on 127.0.0.1 port 8000"]
    LP["GET /api/ready"] --> LB
    LP -. healthy before startup .-> LF
    LB --> LD[("adasforge-data mounted at /data")]
  end
  subgraph Free["Zero-cost cloud (target)"]
    VF["Vercel / Cloudflare Pages"] --> HB["Hugging Face Spaces / Render"]
    HB --> SB[("Supabase Postgres + pgvector")]
    HB --> GM["Gemini / Groq free tiers"]
  end
  subgraph Az["Azure (optional)"]
    AF["Static Web Apps"] --> AB["Container Apps"]
    AB --> AS[("AI Search")]
    AB --> AO["Azure OpenAI"]
  end
```

## Roadmap

Dates are a proposal for the time left before the deadline.

```mermaid
gantt
  title Roadmap to the 2027-01-01 deadline
  dateFormat YYYY-MM-DD
  axisFormat %d %b
  section Done in this starter
  Step 0 foundations           :done, s0, 2026-12-12, 1d
  Step 1 data contracts        :done, s1, 2026-12-12, 1d
  Step 2 judge and AEB sim     :done, s2, 2026-12-12, 1d
  Step 3 graph, memory, HITL   :done, s3, 2026-12-12, 1d
  Step 4 frontend              :done, s4, 2026-12-12, 1d
  section Next
  Architect agent (SysML v2 text)   :a1, 2026-12-13, 3d
  Scenario + code agents            :a2, after a1, 4d
  Adversary agent (find failures)   :a3, after a2, 4d
  Traceability view + evals         :a4, after a3, 3d
  Deploy + polish UX                :a5, after a4, 3d
  Demo video + README + form        :a6, after a5, 2d
```
