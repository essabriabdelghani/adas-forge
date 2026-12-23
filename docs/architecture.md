# ADAS-Forge architecture
All diagrams are Mermaid: GitHub and the VS Code Mermaid extension render them. Sources live in `docs/diagrams/*.mmd`.

## System context

Who talks to whom. The LLM provider is behind LiteLLM, so switching Gemini, Groq, Ollama or Azure is a configuration change.

```mermaid
flowchart LR
  U([Engineer]) --> FE["Frontend<br/>React + Tailwind + React Flow"]
  FE <-->|REST + SSE| API["FastAPI gateway"]
  API --> RUN["Run service<br/>thread per run"]
  RUN --> G["LangGraph orchestrator<br/>agents + judge + human gate"]
  G --> LLM["LLM via LiteLLM<br/>Gemini / Groq / Ollama / Azure / mock"]
  G --> STM[("Short-term memory<br/>graph checkpoints (SQLite)")]
  G --> LTM[("Long-term memory<br/>semantic / episodic / procedural")]
  G --> J["Deterministic judge<br/>Mermaid parser, model checker,<br/>requirement validator, AEB simulator"]
  API --> J
```

## LangGraph state machine (steps 3 to 7)

Two automatic critics send the draft back to the agent: the structural judge and the physics simulation. The adversary runs before the conditional gate, which asks the human only when something is critical.

```mermaid
stateDiagram-v2
  [*] --> parse
  parse --> check_model
  check_model --> invalid_model: structural errors
  invalid_model --> [*]
  check_model --> retrieve_memory: model is consistent
  retrieve_memory --> draft_requirements
  draft_requirements --> validate
  validate --> draft_requirements: judge errors, attempts left
  validate --> verify: no errors
  verify --> draft_requirements: simulation fails, threshold suggested
  verify --> adversary: simulation passes
  adversary --> gate
  gate --> human_review: ASIL C or D, warnings, failures, or always mode
  gate --> apply_decision: nothing critical, auto-approved
  human_review --> reject_prep: reject with feedback
  reject_prep --> draft_requirements
  human_review --> apply_decision: approve or edit
  apply_decision --> human_review: judge refuses the version
  apply_decision --> reverify: valid
  reverify --> commit
  commit --> [*]
```

## Human-in-the-loop sequence

The run really pauses: state is checkpointed, the server holds no thread, and resuming works even after a restart with the SQLite checkpointer.

```mermaid
sequenceDiagram
  actor H as Engineer
  participant UI as Frontend
  participant API as FastAPI
  participant G as LangGraph
  participant CP as Checkpointer
  participant J as Judge
  participant M as Long-term memory
  H->>UI: Generate requirements
  UI->>API: POST /api/runs
  API->>G: start thread (run id)
  UI-->>API: GET /events (SSE)
  G->>M: search (blocks, feedback)
  M-->>G: rules, past reviews, knowledge
  G->>J: validate drafted requirements
  J-->>G: issues
  G->>CP: save state
  G-->>UI: interrupt (requirements + issues)
  Note over G,CP: run is paused, nothing is running
  H->>UI: edit / approve / send back
  UI->>API: POST /review
  API->>G: resume with the decision
  G->>J: re-check the human version
  G->>M: store episode (+ rule if requested)
  G-->>UI: run_completed (trace links)
```

## Short-term and long-term memory

Short-term is the per-run graph state. Long-term has three kinds, and explicit human rules are ranked first in retrieval.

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
  H(["Human review"]) -->|approve, edit, reject| L2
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
  class Scenario { ego_speed_kph; obstacle_distance_m; ttc_threshold_s; brake_decel_mps2 }
  class SimResult { collided; impact_speed_kph; min_ttc_s; passed }
  class ReviewDecision { decision; feedback; save_as_rule }
  SystemModel "1" *-- "many" Block
  SystemModel "1" *-- "many" Link
  Requirement "many" --> "1..*" Block : satisfied by
  Requirement "1" --> "many" TraceLink
  Scenario "1" --> "1" SimResult : simulated as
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

Local Docker is implemented. The free-cloud and Azure columns are targets: same containers, different configuration.

```mermaid
flowchart LR
  subgraph Local["Local: docker compose"]
    LF["frontend (nginx)"] --> LB["backend (FastAPI)"]
    LB --> LD[("volume: data/")]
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
