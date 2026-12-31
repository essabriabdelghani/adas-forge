import { useEffect, useState } from 'react'
import { api } from '../api'
import { OrchestrationGraph } from '../components/Pipeline'
import { RoadScene } from '../components/RoadScene'
import { DEFAULT_SCENARIO } from '../components/SimulationPanel'
import { Icon, type IconName } from '../components/ui/Icon'
import { GLOSSARY, Term, type TermKey } from '../components/ui/Term'
import { ROLE, type Role } from '../lib/agents'
import type { Run, View } from '../lib/nav'
import type { Health, SimulationPreview } from '../types'

const FLOW: { n: number; title: string; text: string; who: Role; icon: IconName; view: View }[] = [
  { n: 1, title: 'Describe', text: 'Paste a block diagram of the function: sensors, controllers, actuators.', who: 'human', icon: 'diagram', view: 'diagram' },
  { n: 2, title: 'Draft', text: 'An LLM writes the requirements, guided by what memory recalls.', who: 'ai', icon: 'sparkles', view: 'agents' },
  { n: 3, title: 'Check', text: 'Plain code judges the rules, simulates the physics, hunts for failures.', who: 'code', icon: 'gauge', view: 'verify' },
  { n: 4, title: 'Decide', text: 'You approve, edit or send it back. Your comment can become a rule.', who: 'human', icon: 'user', view: 'review' },
  { n: 5, title: 'Trace & export', text: 'Follow each revision to its blocks and executed tests. Export approved requirements.', who: 'code', icon: 'link', view: 'trace' },
]

const PRINCIPLES: { icon: IconName; title: string; text: string; role: Role }[] = [
  { icon: 'scale', title: 'The LLM never judges itself', text: 'Deterministic checks evaluate each draft. Validation and simulation can request corrections.', role: 'code' },
  { icon: 'lock', title: 'A real human gate', text: 'The run truly pauses (LangGraph interrupt + checkpoint). Every approval requires a named reviewer.', role: 'human' },
  { icon: 'brain', title: 'Review memory', text: 'The writer can use relevant saved rules, past decisions and standards notes. Recall depends on the current diagram and feedback.', role: 'memory' },
]

const STACK: { title: string; icon: IconName; items: string[]; role: Role }[] = [
  { title: 'Generative AI', icon: 'sparkles', role: 'ai', items: ['LiteLLM: Gemini, Groq, Ollama, Azure', 'Offline mock for demos and tests'] },
  { title: 'Agentic orchestration', icon: 'loop', role: 'code', items: ['LangGraph state machine', 'Critic loops, interrupt, checkpoints', 'Live events over SSE'] },
  { title: 'Data visualisation', icon: 'eye', role: 'memory', items: ['Live pipeline, road replay', 'Risk map, verification matrix', 'Video overlay with TTC'] },
  { title: 'MBSE', icon: 'layers', role: 'human', items: ['Mermaid block diagrams', 'SysML v2 textual export', 'Requirement diagram & traceability'] },
]

const TERMS: TermKey[] = ['AEB', 'TTC', 'ASIL', 'HITL', 'SysML', 'NCAP']

export function OverviewPage({ run, go, health, onDemo, busy }: { run: Run; go: (v: View) => void; health: Health | null; onDemo: () => void; busy: boolean }) {
  const [demo, setDemo] = useState<SimulationPreview | null>(null)
  useEffect(() => { api.preview(DEFAULT_SCENARIO).then(setDemo).catch(() => setDemo(null)) }, [])

  return (
    <div className="space-y-8">
      {/* Hero: what it is, in one sentence, next to the physics it checks. */}
      <section className="cockpit cockpit-grid">
        <div className="grid items-center gap-8 p-6 sm:p-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
          <div className="motion-safe:animate-rise">
            <p className="eyebrow flex items-center gap-2 text-radar"><span className="h-1.5 w-1.5 rounded-full bg-radar" /> Agentic AI for automotive safety engineering</p>
            <h1 className="mt-3 font-display text-[34px] font-extrabold leading-[1.08] tracking-tight text-white sm:text-[42px]">
              From a block diagram to <span className="bg-gradient-to-r from-radar to-ai-glow bg-clip-text text-transparent">reviewed, traceable</span> <Term k="ADAS" dark>ADAS</Term> requirements.
            </h1>
            <p className="mt-4 max-w-xl text-[15.5px] leading-relaxed text-cockpit-text">
              AI agents draft the requirements. <strong className="text-white">Deterministic code and a physics simulator check them.</strong> You make the final call — and the system remembers how you decide.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <button className="btn-glow !px-5 !py-3 text-[15px]" onClick={onDemo} disabled={busy}>
                <Icon name="play" /> {busy ? 'A run is in progress…' : 'Run the AEB demo'}
              </button>
              <button className="btn-ghost-dark !px-5 !py-3 text-[15px]" onClick={() => go('diagram')}>Start from a diagram <Icon name="arrow" /></button>
            </div>
            <div className="mt-6 flex flex-wrap gap-2 text-xs">
              <span className="pill border border-cockpit-line bg-white/5 text-cockpit-text"><Icon name="sparkles" className="h-3.5 w-3.5 text-ai-glow" />{health?.llm ?? 'API offline'}</span>
              <span className="pill border border-cockpit-line bg-white/5 text-cockpit-text"><Icon name="lock" className="h-3.5 w-3.5 text-radar" />{health?.llm === 'mock (offline)' ? 'Offline writer' : 'Check provider settings'}</span>
              <span className="pill border border-cockpit-line bg-white/5 text-cockpit-text"><Icon name="clock" className="h-3.5 w-3.5 text-signal" />3-minute demo</span>
            </div>
          </div>
          <div className="min-w-0">
            {demo ? <RoadScene result={demo} loop compact /> : <div className="grid h-64 place-items-center rounded-xl border border-cockpit-line text-sm text-cockpit-dim">Start the backend to see the live simulation.</div>}
            <p className="mt-2 text-xs text-cockpit-dim">Live from the judge’s simulator: <Term k="AEB" dark /> at 50 km/h towards a stopped car. The car brakes when the <Term k="TTC" dark>time-to-collision</Term> falls below 1.6 s.</p>
          </div>
        </div>
      </section>

      {/* How it works: five moves, two loops. */}
      <section>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="eyebrow text-graphite">How it works</p>
            <h2 className="font-display text-2xl font-bold tracking-tight">Five moves, two feedback loops</h2>
          </div>
          <div className="flex flex-wrap gap-3 text-xs">
            {(Object.keys(ROLE) as Role[]).map((r) => <span key={r} className="flex items-center gap-1.5 text-graphite"><span className="h-2.5 w-2.5 rounded-full" style={{ background: ROLE[r].color }} />{ROLE[r].label}</span>)}
          </div>
        </div>
        <ol className="grid gap-3 md:grid-cols-5">
          {FLOW.map((f, i) => {
            const r = ROLE[f.who]
            return (
              <li key={f.n} className="relative">
                <button onClick={() => go(f.view)} className="group flex h-full w-full flex-col rounded-xl border border-rule/80 bg-white p-4 text-left shadow-card transition hover:-translate-y-0.5 hover:shadow-lift motion-safe:animate-rise" style={{ animationDelay: `${i * 60}ms` }}>
                  <span className="mb-3 flex items-center justify-between">
                    <span className="grid h-10 w-10 place-items-center rounded-xl" style={{ background: r.soft, color: r.color }}><Icon name={f.icon} className="h-5 w-5" /></span>
                    <span className="font-display text-3xl font-extrabold text-rule">{f.n}</span>
                  </span>
                  <span className="font-display text-lg font-bold">{f.title}</span>
                  <span className="mt-1 flex-1 text-sm text-graphite">{f.text}</span>
                  <span className="mt-3 text-xs font-semibold" style={{ color: r.color }}>{r.label}</span>
                </button>
                {i < FLOW.length - 1 && <span className="absolute -right-3 top-1/2 z-10 hidden h-6 w-6 -translate-y-1/2 place-items-center rounded-full border border-rule bg-white text-graphite md:grid"><Icon name="arrow" className="h-3.5 w-3.5" /></span>}
              </li>
            )
          })}
        </ol>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <p className="flex items-center gap-2.5 rounded-xl border border-dashed border-code/50 bg-code-soft/50 px-4 py-2.5 text-sm"><Icon name="loop" className="h-4 w-4 shrink-0 text-code" /><span><strong>Check → Draft:</strong> any failed check sends the draft back to the writer, with the reason.</span></p>
          <p className="flex items-center gap-2.5 rounded-xl border border-dashed border-signal/60 bg-signalsoft/60 px-4 py-2.5 text-sm"><Icon name="brain" className="h-4 w-4 shrink-0 text-[#9A6500]" /><span><strong>Decide → Memory:</strong> your feedback is stored and recalled on the next runs.</span></p>
        </div>
      </section>

      {/* The real pipeline */}
      <section>
        <p className="eyebrow text-graphite">Under the hood</p>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <h2 className="font-display text-2xl font-bold tracking-tight">The agentic pipeline, as it really runs (<Term k="LangGraph" />)</h2>
          {run.runId && <button className="btn-quiet" onClick={() => go('agents')}>Open the live view <Icon name="arrow" /></button>}
        </div>
        <OrchestrationGraph events={run.events} status={run.status} auto={!!run.snap?.auto} />
      </section>

      {/* Principles */}
      <section>
        <p className="eyebrow text-graphite">Why you can trust the output</p>
        <h2 className="mb-4 font-display text-2xl font-bold tracking-tight">Three design decisions</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {PRINCIPLES.map((p) => {
            const r = ROLE[p.role]
            return (
              <div key={p.title} className="relative overflow-hidden rounded-xl border border-rule/80 bg-white p-5 shadow-card">
                <span className="absolute inset-x-0 top-0 h-1" style={{ background: r.color }} />
                <span className="grid h-10 w-10 place-items-center rounded-xl" style={{ background: r.soft, color: r.color }}><Icon name={p.icon} className="h-5 w-5" /></span>
                <h3 className="mt-3 font-display text-lg font-bold">{p.title}</h3>
                <p className="mt-1 text-sm leading-relaxed text-graphite">{p.text}</p>
              </div>
            )
          })}
        </div>
      </section>

      {/* Stack + glossary */}
      <section className="grid gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <div>
          <p className="eyebrow text-graphite">Technology</p>
          <h2 className="mb-4 font-display text-2xl font-bold tracking-tight">What it is built with</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {STACK.map((s) => (
              <div key={s.title} className="rounded-xl border border-rule/80 bg-white p-4">
                <p className="flex items-center gap-2 font-display font-bold"><Icon name={s.icon} className="h-4 w-4" strokeWidth={2.2} /><span>{s.title}</span></p>
                <ul className="mt-2 space-y-1 text-sm text-graphite">{s.items.map((it) => <li key={it} className="flex gap-2"><span className="mt-2 h-1 w-1 shrink-0 rounded-full" style={{ background: ROLE[s.role].color }} />{it}</li>)}</ul>
              </div>
            ))}
          </div>
        </div>
        <div>
          <p className="eyebrow text-graphite">Glossary</p>
          <h2 className="mb-4 font-display text-2xl font-bold tracking-tight">Six words to know</h2>
          <dl className="grid gap-2 sm:grid-cols-2">
            {TERMS.map((k) => (
              <div key={k} className="rounded-xl border border-rule/80 bg-white p-3">
                <dt className="font-display font-bold">{k} <span className="text-xs font-normal text-graphite">· {GLOSSARY[k].name}</span></dt>
                <dd className="mt-0.5 text-xs leading-relaxed text-graphite">{GLOSSARY[k].text}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 text-xs text-graphite">Dotted words anywhere in the app show their meaning on hover.</p>
        </div>
      </section>
    </div>
  )
}
