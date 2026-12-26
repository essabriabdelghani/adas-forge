# ADAS-Forge — UI/UX design notes

The interface was redesigned so a first-time visitor understands **what ADAS-Forge does in about ten seconds**, and an engineer can **see the agents reason** instead of reading logs. Backend, API contracts, data types and the run/SSE hook are unchanged: this is a presentation-layer redesign only.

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
| `components/RoadScene.tsx` | Animated top-down replay of a simulator run: radar cone, brake lights, gap, TTC gauge, scrubber, slow-mo |
| `components/VerificationPanel.tsx` | Donut verdict, worst-case parameters with sources, verification matrix, verdict per requirement |
| `components/TraceView.tsx` | 3-column trace graph with hover-to-follow-chain and coverage stats |
| `components/ui/Term.tsx` | Accessible glossary tooltips |
| `lib/agents.ts` | Single source for agent roles, colours, icons, descriptions and the ASIL ramp |

## 6. Accessibility

Keyboard-reachable glossary (`focus-within`), `aria-live` on the timeline and status, radiogroups for exclusive choices, `prefers-reduced-motion` disables autoplay and animations, contrast-checked text on both surfaces, code ligatures disabled so `-->` stays `-->`.

## 7. Second pass: a simulator anyone can read

The first redesign showed the simulator; this pass makes it *explain itself*, so someone who runs the project for the first time understands why a scenario crashes and what would fix it. Nothing in the physics changed: every number is read from the `SimResult` the backend returns.

| Question a visitor asks | Answer on screen | Component |
|---|---|---|
| "Where do I start?" | Five presets (City, Urban, Slower car ahead, Highway, Wet road) | `SimulationPanel` |
| "What do the sliders mean?" | Two groups (*the situation* / *the AEB system*), a one-line hint under each slider, and new sliders for sensing latency and actuation delay (they used to be hidden) | `SimulationPanel` |
| "What happened, and when?" | A phase bar (cruising → latency → actuation → braking) with a playhead, and four moments (danger detected, AEB decides, brakes bite, impact/safe). Click a moment to jump the replay there | `SimExplainer.StoryTimeline`, `RoadScene` `seek` prop |
| "Why did it crash?" | The initial gap split into *before danger / reaction delay / braking / margin* (or a hatched *missing* segment), plus one plain-language sentence | `SimExplainer.DistanceBudget` |
| "What would fix it?" | One-click experiments: brake earlier, stronger brakes, drive slower, faster reactions. Each re-runs the real simulator | `SimExplainer.DistanceBudget` |
| "Does my run pass?" | *Load revision parameters* loads the AEB values the agents produced | `VerifyPage` → `SimulationPanel verified` |

The gap and speed curves are still there, folded under **Engineering view** for experts.

```mermaid
sequenceDiagram
  participant U as Visitor
  participant P as Presets / sliders
  participant S as /api/simulate (unchanged)
  participant R as Road replay
  participant E as Explainer
  U->>P: pick "Highway"
  P->>S: Scenario
  S-->>R: SimResult (samples, brake_start_s)
  S-->>E: same SimResult
  E-->>U: "Why it crashes: 0.6 m missing"
  U->>E: click "Stronger brakes"
  E->>P: brake_decel 8 → 9.5
  P->>S: Scenario
  S-->>U: "No collision, 4.2 m to spare"
```

### Finishing touches (fluid, professional)
- **Page transitions**: each view fades and rises in (`animate-rise`, turned off with reduced motion).
- **Sticky frosted status bar**: the run id, its state and the agent working now stay visible while scrolling.
- **Toasts** for run events: run started, decision needed, decision sent, approved, failed. They are announced to screen readers (`aria-live`).
- **Count-up figures** on the key statistics.
- **Hover lift** on every clickable card.
