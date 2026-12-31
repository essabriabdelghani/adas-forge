import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import { DiagramPage } from './components/DiagramPanel'
import { ExportPanel } from './components/ExportPanel'
import { MemoryPanel } from './components/MemoryPanel'
import { currentStage } from './components/Pipeline'
import { RevisionHistory } from './components/RevisionHistory'
import { TraceView } from './components/TraceView'
import { EmptyState } from './components/layout/EmptyState'
import { PageHeader } from './components/layout/PageHeader'
import { Sidebar, type Step, type StepState } from './components/layout/Sidebar'
import { Toaster, toast } from './components/ui/Toast'
import { Icon, type IconName } from './components/ui/Icon'
import { Term } from './components/ui/Term'
import { ROLE } from './lib/agents'
import { useRun } from './lib/useRun'
import type { View } from './lib/nav'
import { AgentsPage } from './pages/AgentsPage'
import { OverviewPage } from './pages/OverviewPage'
import { ReviewPage } from './pages/ReviewPage'
import { VerifyPage } from './pages/VerifyPage'
import { VideoPage } from './pages/VideoPage'
import { DEFAULT_SCENARIO } from './components/SimulationPanel'
import type { Health, Policy, RunStatus, Scenario } from './types'

interface PageInfo { eyebrow: string; icon: IconName; title: string; subtitle: React.ReactNode; guide?: React.ReactNode[] }
const PAGES: Record<Exclude<View, 'overview'>, PageInfo> = {
  diagram: {
    eyebrow: 'Step 1 · Input', icon: 'diagram', title: 'Describe the function',
    subtitle: <>Pick an example or paste a <Term k="Mermaid" /> block diagram. The block model on the right is exactly what the agents will read.</>,
    guide: ['Left: the diagram as text. Edit it and the model updates as you type.', 'Right: the blocks the agents see, coloured by role — perceive, decide, act.', 'The structure check must be green before agents can start. Then press Generate.'],
  },
  agents: {
    eyebrow: 'Step 2 · Orchestration', icon: 'sparkles', title: 'Agents at work',
    subtitle: <>Eight stages from reading the diagram to your decision, orchestrated by <Term k="LangGraph" />. The parser and writer may use AI. Code evaluates the results.</>,
    guide: ['The graph lights up live: cyan = working, green = done, amber = waiting for you.', 'Curved arrows are feedback loops: a failed check sends the draft back to the Writer (×n shows retries).', 'The conversation below is the raw event stream, one avatar per agent.'],
  },
  review: {
    eyebrow: 'Step 3 · Human in the loop', icon: 'user', title: 'Your review',
    subtitle: <>You are the last line of defence (<Term k="HITL" />): edit, approve, or send the draft back with a comment the agents can remember.</>,
    guide: [<>Each card is one requirement. The coloured edge is the simulation verdict; the <Term k="ASIL" /> scale is its risk class.</>, 'Choose Improve to edit wording, rationale, ASIL, links or verification method.', 'Save changes to rerun checks. Approve the new revision separately.'],
  },
  verify: {
    eyebrow: 'Step 4 · Physics', icon: 'gauge', title: 'Simulation and risk',
    subtitle: 'Requirements are only worth something if the physics agrees. Check them, drive scenarios yourself, and find the breaking points.',
    guide: ['Verification: scenario outcomes and measured requirement tests.', 'Simulator: move the sliders and watch the car brake — or not.', 'Risk map: every speed × gap combination; click a cell to replay it.'],
  },
  video: {
    eyebrow: 'Step 5 · Real world', icon: 'film', title: 'Video replay',
    subtitle: <>Run the <Term k="AEB" /> logic on real dashcam footage: inspect detections, estimated <Term k="TTC">time-to-collision</Term> and simulated braking. Download the annotated replay.</>,
    guide: ['Get a clip filmed through the windscreen with a car ahead.', 'Set your speed; the AEB parameters come from the current revision.', 'Play the replay: boxes, distance and TTC are drawn on the video, synchronised with the charts.'],
  },
  trace: {
    eyebrow: 'Step 6 · Traceability', icon: 'link', title: 'Traceability',
    subtitle: 'Inspect revision history, executed tests and the blocks allocated to each requirement.',
  },
  export: {
    eyebrow: 'Step 7 · Hand-off', icon: 'download', title: 'Exports',
    subtitle: <>Take the result into your <Term k="MBSE" /> tools: <Term k="SysML" /> v2 text and a Mermaid requirement diagram.</>,
  },
  memory: {
    eyebrow: 'Workspace', icon: 'brain', title: 'Long-term memory',
    subtitle: 'What the agents remember between runs: your rules, your past decisions and reference knowledge.',
  },
}

const STATUS: Record<RunStatus, { text: string; cls: string; dot: string }> = {
  running: { text: 'Agents working', cls: 'border-code/30 bg-code-soft text-code', dot: 'bg-code' },
  interrupted: { text: 'Interrupted', cls: 'border-signal bg-signalsoft text-[#7A4A06]', dot: 'bg-signal' },
  waiting_review: { text: 'Waiting for you', cls: 'border-signal bg-signalsoft text-[#7A4A06]', dot: 'bg-signal' },
  completed: { text: 'Approved', cls: 'border-pass/40 bg-passsoft text-pass', dot: 'bg-pass' },
  invalid_model: { text: 'Diagram needs fixes', cls: 'border-fail/40 bg-failsoft text-fail', dot: 'bg-fail' },
  failed: { text: 'Run failed', cls: 'border-fail/40 bg-failsoft text-fail', dot: 'bg-fail' },
}

export default function App() {
  const [view, setView] = useState<View>('overview')
  const [source, setSource] = useState('')
  const [policy, setPolicy] = useState<Policy>()
  const [scenario, setScenario] = useState<Partial<Scenario>>(DEFAULT_SCENARIO)
  const [health, setHealth] = useState<Health | null>(null)
  const run = useRun()
  const prev = useRef(run.status)

  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)) }, [])
  // Navigation guidée : on suit le run, sans jamais retirer l'utilisateur d'une page qu'il consulte déjà pour rien.
  useEffect(() => {
    const was = prev.current
    prev.current = run.status
    if (run.browsing) return
    if (run.status === 'running' && was === null) setView('agents')
    if (run.status === 'invalid_model' && was !== 'invalid_model') setView('agents')
    if (run.status === 'waiting_review' && was !== 'waiting_review') setView('review')
    if (run.status === 'completed' && was !== 'completed') setView('review')
  }, [run.status, run.browsing])
  useEffect(() => { window.scrollTo({ top: 0 }) }, [view])
  // Feedback only: a toast when the run changes state (the navigation above is untouched).
  const told = useRef(run.status)
  useEffect(() => {
    const was = told.current; told.current = run.status
    if (run.browsing || run.status === was) return
    if (run.status === 'running' && (was === null || was === 'waiting_review')) toast(was === null ? 'Run started' : 'Decision sent', { sub: 'The agents are working. Follow them live on the Agents page.' })
    if (run.status === 'waiting_review') toast('Your decision is needed', { sub: 'The human gate paused the run.', tone: 'signal' })
    if (run.status === 'completed') toast('Requirements approved', { sub: 'Traceability and exports are ready.', tone: 'pass' })
    if (run.status === 'invalid_model') toast('The diagram needs fixes', { sub: 'The structure check stopped drafting.', tone: 'fail' })
    if (run.status === 'interrupted') toast('Run interrupted', { sub: 'Inspect the execution history in Agents.', tone: 'signal' })
    if (run.status === 'failed') toast('The run failed', { tone: 'fail' })
  }, [run.status, run.browsing])

  const snap = run.snap, status = run.status
  const hasReqs = (snap?.requirements.length ?? 0) > 0
  const busy = status === 'running' || status === 'waiting_review'

  // One-click demo: same example and same API call as the Diagram page, just without the detour.
  const launchDemo = async () => {
    try {
      const ex = await api.examples()
      const e = ex.find((x) => x.id === 'aeb-fusion') ?? ex[0]
      if (!e) { setView('diagram'); return }
      setSource(e.source)
      setView('agents')
      await run.start(e.source, e.title, policy ?? health?.hitl_policy ?? 'always')
    } catch { setView('diagram') }
  }

  const stepState: Record<View, StepState> = {
    overview: 'idle',
    diagram: run.runId ? 'done' : 'idle',
    agents: status === 'running' ? 'active' : status === 'invalid_model' || status === 'failed' || status === 'interrupted' ? 'error' : status ? 'done' : 'idle',
    review: status === 'waiting_review' ? 'attention' : status === 'completed' ? 'done' : 'idle',
    verify: snap?.blockers.length ? 'error' : snap?.verification ? 'done' : 'idle',
    video: 'idle',
    trace: status === 'completed' ? 'done' : 'idle',
    export: status === 'completed' ? 'done' : 'idle',
    memory: 'idle',
  }
  const steps: Step[] = [
    { id: 'overview', n: null, label: 'Overview', hint: 'What is ADAS-Forge?', state: 'idle', icon: 'home' },
    { id: 'diagram', n: 1, label: 'Diagram', hint: 'Describe the function', state: stepState.diagram, icon: 'diagram' },
    { id: 'agents', n: 2, label: 'Agents', hint: 'Watch them work', state: stepState.agents, icon: 'sparkles' },
    { id: 'review', n: 3, label: 'Review', hint: 'Your decision', state: stepState.review, icon: 'user' },
    { id: 'verify', n: 4, label: 'Verification', hint: 'Simulation and risk', state: stepState.verify, icon: 'gauge' },
    { id: 'video', n: 5, label: 'Video replay', hint: 'Real footage, AEB overlay', state: stepState.video, icon: 'film' },
    { id: 'trace', n: 6, label: 'Traceability', hint: 'Scenario, requirement, block', state: stepState.trace, icon: 'link' },
    { id: 'export', n: 7, label: 'Exports', hint: 'SysML v2 and Mermaid', state: stepState.export, icon: 'download' },
    { id: 'memory', n: null, label: 'Long-term memory', hint: 'Rules and past reviews', state: 'idle', icon: 'brain' },
  ]
  const st = status ? STATUS[status] : null
  const now = status === 'running' ? currentStage(run.events) : null
  const page = view === 'overview' ? null : PAGES[view]

  return (
    <div className="min-h-screen lg:flex">
      <Sidebar steps={steps} current={view} onSelect={setView} llm={health?.llm ?? 'API offline'} online={!!health}
        memory={health ? `${health.embeddings}, ${health.checkpoints} checkpoints` : '–'}
        onNewRun={() => { run.reset(); setView('diagram') }} />
      <main className="min-w-0 flex-1 p-4 sm:p-6 xl:p-9">
        <div className="mx-auto max-w-[1280px]">
          {/* Run status bar: always answers "what is happening right now?" */}
          <div className={`sticky top-0 z-30 -mx-4 mb-5 flex min-h-[50px] flex-wrap items-center gap-2 border-b border-rule/60 bg-paper/80 px-4 py-2 text-sm backdrop-blur-md -mt-4 sm:-mx-6 sm:-mt-6 sm:px-6 xl:-mx-9 xl:-mt-9 xl:px-9 ${!run.runId && view === 'overview' ? 'hidden' : ''}`}>
            {run.runId ? (
              <>
                <span className="chip !px-2 !py-1 font-mono">run {run.runId.slice(0, 8)} · r{snap?.revision ?? 0}</span>
                {st && <span className={`pill border ${st.cls}`}><span className={`h-1.5 w-1.5 rounded-full ${st.dot} ${status === 'running' ? 'motion-safe:animate-pulse' : ''}`} />{st.text}</span>}
                {now && <span className="hidden min-w-0 truncate text-graphite sm:inline"><span className="font-semibold" style={{ color: ROLE[now.agent.role].color }}>{now.agent.label}</span> · {now.message}</span>}
                {snap?.policy && <span className="ml-auto hidden text-xs text-graphite md:inline">Review mode: human approval required</span>}
              </>
            ) : view !== 'overview' && (
              <span className="flex items-center gap-2 text-graphite"><span className="h-1.5 w-1.5 rounded-full bg-rule" />No run yet — <button className="font-semibold text-trace underline-offset-2 hover:underline" onClick={launchDemo}>run the AEB demo</button> or start from a diagram.</span>
            )}
          </div>

          {run.error && !(view === 'review' && snap?.pending_review) && <p role="alert" className="mb-5 flex gap-2 rounded-xl border border-fail/40 bg-failsoft p-3 text-sm text-fail"><Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />{run.error}</p>}
          {status === 'interrupted' && view !== 'agents' && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-signal bg-signalsoft p-4">
              <p className="font-semibold">This run was interrupted. Check its history and recovery options.</p>
              <button className="btn-signal" onClick={() => setView('agents')}>Open execution history <Icon name="arrow" /></button>
            </div>
          )}
          {status === 'waiting_review' && view !== 'review' && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-signal bg-signalsoft px-5 py-3 shadow-card motion-safe:animate-rise">
              <p className="flex items-center gap-2.5 font-semibold"><span className="relative h-2.5 w-2.5"><span className="absolute inset-0 rounded-full bg-signal motion-safe:animate-ping2" /><span className="absolute inset-0 rounded-full bg-signal" /></span>The agents paused and are waiting for your decision.</p>
              <button className="btn-signal !py-1.5" onClick={() => setView('review')}>Open the review <Icon name="arrow" /></button>
            </div>
          )}

          <div key={view} className="motion-safe:animate-rise">
          {page && <PageHeader eyebrow={page.eyebrow} icon={page.icon} title={page.title} subtitle={page.subtitle} guide={page.guide} />}

          {view === 'overview' && <OverviewPage run={run} go={setView} health={health} onDemo={launchDemo} busy={busy} />}
          {view === 'diagram' && <DiagramPage source={source} setSource={setSource} policy={policy ?? health?.hitl_policy ?? 'always'} setPolicy={setPolicy} busy={busy} onRun={(t) => run.start(source, t, policy ?? health?.hitl_policy ?? 'always')} />}
          {view === 'agents' && <AgentsPage run={run} go={setView} />}
          {view === 'review' && <ReviewPage run={run} go={setView} tokenRequired={health?.review_token_required} />}
          {view === 'verify' && <VerifyPage run={run} scenario={scenario} setScenario={setScenario} />}
          {view === 'video' && <VideoPage run={run} health={health} go={setView} />}
          {view === 'trace' && <RevisionHistory run={run} go={setView} />}
          {view === 'trace' && (hasReqs
            ? <TraceView snap={snap} />
            : <EmptyState icon="link" title="Nothing to trace yet" text="Requirements, the scenarios that verify them and the blocks that satisfy them are linked here once a run has produced a draft." />)}
          {view === 'export' && <ExportPanel runId={status === 'completed' ? run.runId : null} version={`${status}-${snap?.requirements.map((r) => r.text).join('').length}`} />}
          {view === 'memory' && <MemoryPanel refreshKey={status} />}
          </div>

          <footer className="mt-12 border-t border-rule/70 pt-4 text-xs text-graphite">
            ADAS-Forge · requirements drafted by AI, checked by code, decided by people. Longitudinal simulation for engineering studies only. Results do not certify vehicle safety.
          </footer>
        </div>
      </main>
      <Toaster />
    </div>
  )
}
