import { RequirementsPanel } from '../components/RequirementsPanel'
import { ReviewWorkspace } from '../components/ReviewWorkspace'
import { EmptyState } from '../components/layout/EmptyState'
import { Icon, type IconName } from '../components/ui/Icon'
import { Stat } from '../components/ui/Card'
import type { Run, View } from '../lib/nav'

const NEXT: { view: View; title: string; text: string; icon: IconName }[] = [
  { view: 'verify', title: 'See the verification', text: 'Physics, scenarios and the risk map', icon: 'gauge' },
  { view: 'trace', title: 'Traceability', text: 'Scenario → requirement → block', icon: 'link' },
  { view: 'export', title: 'Export to SysML v2', text: 'Take it into your MBSE tool', icon: 'download' },
  { view: 'video', title: 'Try it on real footage', text: 'Your parameters on a dashcam clip', icon: 'film' },
]

export function ReviewPage({ run, go }: { run: Run; go: (v: View) => void }) {
  const snap = run.snap, pending = snap?.pending_review
  if (!run.runId) return <EmptyState icon="user" title="Nothing to review yet" text="Generate requirements first. The agents will pause here when they need your decision." action={<button className="btn-primary" onClick={() => go('diagram')}>Go to the diagram <Icon name="arrow" /></button>} />

  if (pending) {
    return <ReviewWorkspace key={pending.requirements.map((r) => r.text).join('|') + pending.issues.length} model={snap?.model} requirements={pending.requirements}
      issues={pending.issues} reasons={pending.reasons ?? []} verdicts={pending.verification?.verdicts ?? []} adversary={pending.adversary ?? []} onDecide={run.review} />
  }
  if (run.status === 'completed' && snap) {
    const critical = snap.requirements.filter((r) => r.asil === 'C' || r.asil === 'D').length
    const ver = snap.verification
    return (
      <div className="space-y-5">
        <div className="cockpit flex flex-wrap items-center gap-5 p-6 motion-safe:animate-rise">
          <span className="relative grid h-14 w-14 shrink-0 place-items-center rounded-full bg-[#3DD6A0] text-cockpit">
            <span className="absolute inset-0 rounded-full bg-[#3DD6A0] motion-safe:animate-ping2" />
            <Icon name="check" className="relative h-7 w-7" strokeWidth={2.6} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="eyebrow text-[#3DD6A0]">{snap.auto ? 'Approved by the gate' : 'Approved by you'}</p>
            <p className="font-display text-2xl font-bold text-white">{snap.requirements.length} requirements are verified and traced.</p>
            <p className="text-sm text-cockpit-text">{snap.auto ? 'Nothing was critical, the judge found no problem and the simulation passes — so the gate did not need you.' : 'Your decision is saved in long-term memory, and every requirement is linked to its blocks and scenarios.'}</p>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-4">
          <Stat icon="layers" label="Requirements" value={snap.requirements.length} />
          <Stat icon="alert" label="ASIL C or D" value={critical} tone={critical ? 'signal' : 'ink'} hint="Safety-critical" />
          <Stat icon="gauge" label="Scenarios passed" value={ver ? `${ver.outcomes.filter((o) => o.passed).length}/${ver.outcomes.length}` : '–'} tone={ver?.all_passed ? 'pass' : 'fail'} />
          <Stat icon="link" label="Trace links" value={snap.trace.length} />
        </div>
        <div>
          <p className="eyebrow mb-2 text-graphite">Where to go next</p>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {NEXT.map((n) => (
              <button key={n.view} onClick={() => go(n.view)} className="group flex items-center gap-3 rounded-xl border border-rule/80 bg-white p-3.5 text-left shadow-card transition hover:-translate-y-0.5 hover:shadow-lift">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-mist text-ink"><Icon name={n.icon} /></span>
                <span className="min-w-0 flex-1"><span className="block font-semibold">{n.title}</span><span className="text-xs text-graphite">{n.text}</span></span>
                <Icon name="arrow" className="h-4 w-4 text-graphite transition group-hover:translate-x-0.5" />
              </button>
            ))}
          </div>
        </div>
        <RequirementsPanel snap={snap} />
      </div>
    )
  }
  if (run.status === 'running') {
    return <EmptyState icon="sparkles" title="The agents are working" text="Your review will open here as soon as the draft has been checked by the judge and the simulator."
      action={<button className="btn-quiet" onClick={() => go('agents')}>Watch the agents</button>} />
  }
  return <EmptyState icon="alert" title="No review needed" text="This run stopped before reaching the review. Check the agents page for the reason." action={<button className="btn-quiet" onClick={() => go('agents')}>Open the agents page</button>} />
}
