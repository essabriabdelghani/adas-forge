# ADAS-Forge — UI/UX design notes

The interface introduces the workflow through a live view of the agents. **Agents → Execution history** shows durable step records, retries and data references even after the live stream restarts. An interrupted run links to the [recovery procedure](engineering-history.md#execution-history-and-recovery).

## 1. Problems found in the previous UI

| # | Problem | Consequence |
|---|---|---|
| 1 | The app opened on raw Mermaid code | A visitor could not tell what the product is for |
| 2 | Agents shown as a flat 8-card checklist | The core idea (AI drafts, code checks, human decides, loops back) was invisible |
| 3 | Simulation shown only as two line charts | Nothing looked "simulated"; braking was abstract |
| 4 | TTC, ASIL, SOTIF, SysML never explained | Jargon wall for non-specialists |
| 5 | Review: long uniform cards, no summary | No at-a-glance risk picture; per-requirement verdicts and the verification matrix returned by the API were never displayed |

## 2. Design principles

1. **Two surfaces, one meaning.** Dark *cockpit* panels = live or simulated (pipeline, road replay, video, code). Light *paper* sheets = what you read and edit (requirements, memory, exports).
2. **Colour = role, everywhere.** Violet = generative AI (Parser enrichment and Writer), blue = deterministic code, cyan = memory, amber = you. Status colours (green pass, red fail, amber "needs you") are never reused for anything else.
3. **ASIL is a heat ladder.** QM → D on one warm ramp, so "higher = hotter" reads without a legend.
4. **Show the real thing, not an illustration.** The road scene replays `SimResult.samples`; the orchestration graph is driven by SSE events; loop counters come from the event stream.
5. **Progressive explanation.** Every page has an eyebrow ("Step 2 · Orchestration"), a one-line purpose, a folded *How to read this page*, and dotted glossary terms with hover/focus definitions.

## 3. Information architecture

```mermaid
flowchart LR
  O([Overview<br/>what & why]) --> D[1 Diagram]
  D --> A[2 Agents<br/>live LangGraph]
  A --> R{3 Review<br/>human gate}
  R -->|send back| A
  R -->|approve| V[4 Verification<br/>verify · simulate · risk map]
  V --> VR[5 Video replay]
  V --> T[6 Traceability]
  T --> E[7 Exports<br/>SysML v2 · Mermaid]
  M[(Long-term memory)] -.recalled by.-> A
  R -.feedback & rules.-> M
  O -. one-click demo .-> A
```

## 4. Visitor journey (3-minute demo)

```mermaid
journey
  title First visit
  section Understand
    Read hero + live braking replay: 5: Visitor
    Scan "five moves, two loops": 5: Visitor
  section Watch
    Click "Run the AEB demo": 5: Visitor
    See agents light up, loops counted: 5: Visitor
  section Decide
    Review risk profile and verdicts: 4: Visitor
    Send back with a comment as a rule: 4: Visitor
    Approve: 5: Visitor
  section Explore
    Drive the 80 km/h case and watch it crash: 5: Visitor
    Hover a block to follow its trace chain: 4: Visitor
    Download SysML v2: 4: Visitor
```

## 5. Component map

| Component | Purpose |
|---|---|
| `pages/OverviewPage.tsx` | Hero with live simulation, 5-step flow, real pipeline, principles, stack, glossary |
| `components/Pipeline.tsx` → `OrchestrationGraph` | SVG LangGraph view: 8 agents, 3 critic loops (with ×n counters), mandatory review, judge stop branch |
| `components/ExecutionPanel.tsx` | Node history, input and output checks, recovery eligibility and Nexar observations |
| `components/RoadScene.tsx` | Animated top-down replay of a simulator run: radar cone, brake lights, gap, TTC gauge, scrubber, slow-mo |
| `components/VerificationPanel.tsx` | Donut verdict, worst-case parameters with sources, verification matrix, verdict per requirement |
| `components/TraceView.tsx` | 3-column trace graph with hover-to-follow-chain and coverage stats |
| `components/ui/Term.tsx` | Accessible glossary tooltips |
| `lib/agents.ts` | Single source for agent roles, colours, icons, descriptions and the ASIL ramp |

## 6. Accessibility

Keyboard-reachable glossary (`focus-within`), `aria-live` on the timeline and status, radiogroups for exclusive choices, `prefers-reduced-motion` disables autoplay and animations, contrast-checked text on both surfaces, code ligatures disabled so `-->` stays `-->`.

## 7. Longitudinal AEB dashboard

In **Verification → Simulator**, `SimulationPanel` loads the scenario catalog from the backend. The controls group traffic, vehicle and road, AEB stages, response delays and integration settings. Changing an input runs a new experiment. **Load revision parameters** copies the selected revision's controller inputs into the experiment.

**Compare all presets** executes the twelve [documented cases](aeb-physics.md#recorded-comparison). Each row shows the outcome, input values, request timing, braking performance, clearance and relative impact speed. Selecting a row or a saved execution restores the recorded samples. A time limit leaves the result inconclusive.

- `RoadScene` replays recorded vehicle and target motion, including lead braking and crossing occupancy.
- `StoryTimeline` seeks to measured events, including warning, partial and emergency requests, and force onset.
- `MotionPlots` synchronizes the speed, deceleration and longitudinal gap charts with the replay.
- `DistanceBudget` separates the distance before force onset from travel under braking. It compares relative impact speed with an unbraked trajectory.

The execution record shows model version, timestep, timestamp, ID and consistency checks. **Evidence JSON** exports the complete interactive result. These experiments cannot approve requirements.

### Finishing touches (fluid, professional)
- **Page transitions**: each view fades and rises in (`animate-rise`, turned off with reduced motion).
- **Sticky frosted status bar**: the run id, its state and the agent working now stay visible while scrolling.
- **Toasts** for run events: run started, decision needed, decision sent, approved, failed. They are announced to screen readers (`aria-live`).
- **Count-up figures** on the key statistics.
- **Hover lift** on every clickable card.
