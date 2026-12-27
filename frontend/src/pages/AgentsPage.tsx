import { AgentTimeline, OrchestrationGraph, currentStage } from '../components/Pipeline'
import { ExecutionPanel, useExecutionHistory } from '../components/ExecutionPanel'
import { Issues } from '../components/Issues'
import { EmptyState } from '../components/layout/EmptyState'
import { Icon } from '../components/ui/Icon'
import { Card } from '../components/ui/Card'
import { ROLE } from '../lib/agents'
import { KIND_COLOR } from '../lib/layout'
import type { Run, View } from '../lib/nav'
import type { Kind } from '../types'

export function AgentsPage({ run, go }: { run: Run; go: (v: View) => void }) {
  const history = useExecutionHistory(run)
  if (!run.runId) {
    return (
      <div className="space-y-5">
        <OrchestrationGraph events={[]} status={null} auto={false} />
        <EmptyState icon="sparkles" title="No run yet" text="This is the pipeline your requirements will go through. Pick a diagram and generate requirements to watch each agent light up, live."
          action={<button className="btn-primary" onClick={() => go('diagram')}>Go to the diagram <Icon name="arrow" /></button>} />
      </div>
    )
  }
  const snap = run.snap
  const blocks = snap?.model?.blocks ?? []
  const counts = blocks.reduce<Record<string, number>>((a, b) => ({ ...a, [b.kind]: (a[b.kind] ?? 0) + 1 }), {})
  const memories = snap?.memories ?? []
  const now = currentStage(run.events)
  const role = now ? ROLE[now.agent.role] : null

  return (
    <div className="space-y-5">
      {run.status === 'running' && now && role && (
        <div className="flex items-center gap-3 rounded-xl border border-rule/80 bg-white px-4 py-3 shadow-card motion-safe:animate-rise" aria-live="polite">
          <span className="relative grid h-9 w-9 place-items-center rounded-full" style={{ background: role.soft, color: role.color }}>
            <span className="absolute inset-0 rounded-full motion-safe:animate-ping2" style={{ boxShadow: `0 0 0 2px ${role.color}` }} />
            <Icon name={now.agent.icon} className="h-4 w-4" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="eyebrow" style={{ color: role.color }}>Now working · {role.label}</p>
            <p className="truncate font-semibold">{now.agent.label}: <span className="font-normal text-graphite">{now.message}</span></p>
          </div>
        </div>
      )}

      <OrchestrationGraph events={run.events} status={run.status} auto={!!snap?.auto}
        executions={history.log?.status === run.status ? history.log.executions : undefined} />

      <ExecutionPanel key={run.runId} run={run} history={history} />

      {run.status === 'invalid_model' && (
        <div className="rounded-xl border-2 border-fail bg-white p-5 shadow-card">
          <h2 className="mb-1 flex items-center gap-2 font-display text-lg font-bold text-fail"><Icon name="scale" /> The judge stopped the run</h2>
          <p className="mb-3 text-sm text-graphite">The model failed structural validation. No requirements were drafted.</p>
          <Issues issues={snap?.model_issues ?? []} />
          <button className="btn-primary mt-4" onClick={() => go('diagram')}><Icon name="back" /> Fix the diagram</button>
        </div>
      )}

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Card title="Live conversation between agents" icon="loop" actions={<span className="pill bg-mist text-graphite">{run.events.length} events</span>}>
          <AgentTimeline events={run.events} />
        </Card>
        <div className="space-y-5">
          <Card title="Model read by the agents" icon="diagram" bodyClass="p-4">
            {snap?.model ? (
              <div className="space-y-3 text-sm">
                <p><span className="font-display text-2xl font-bold">{blocks.length}</span> blocks · <span className="font-display text-2xl font-bold">{snap.model.links.length}</span> links</p>
                <div className="flex h-2.5 overflow-hidden rounded-full bg-mist" aria-hidden>
                  {Object.entries(counts).map(([k, n]) => <span key={k} style={{ width: `${(n / blocks.length) * 100}%`, background: KIND_COLOR[k as Kind] }} />)}
                </div>
                <div className="flex flex-wrap gap-1.5">{Object.entries(counts).map(([k, n]) => <span key={k} className="chip"><span className="h-2 w-2 rounded-full" style={{ background: KIND_COLOR[k as Kind] }} />{n} {k}</span>)}</div>
              </div>
            ) : <div className="space-y-2"><div className="skeleton h-4 w-2/3" /><div className="skeleton h-4 w-1/2" /></div>}
          </Card>
          <Card title="Recalled from memory" icon="brain" bodyClass="p-4">
            {memories.length ? (
              <ul className="space-y-2.5 text-sm">
                {memories.slice(0, 5).map((m) => (
                  <li key={m.id} className="border-l-2 pl-2.5" style={{ borderColor: m.kind === 'procedural' ? ROLE.human.color : ROLE.memory.color }}>
                    <span className="eyebrow block text-graphite">{m.kind === 'procedural' ? 'your rule' : m.kind === 'episodic' ? 'past review' : 'knowledge'}</span>
                    {m.text.slice(0, 110)}{m.text.length > 110 ? '…' : ''}
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-graphite">{run.status === 'running' ? 'The memory agent is searching…' : 'Nothing relevant was recalled.'}</p>}
          </Card>
          {snap && snap.validation_issues.length > 0 && <Card title="Judge notes" icon="scale" bodyClass="p-4"><Issues issues={snap.validation_issues} /></Card>}
        </div>
      </div>
    </div>
  )
}
