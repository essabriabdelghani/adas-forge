import { useEffect, useState } from 'react'
import { api } from '../api'
import { VideoEvidence } from '../components/VideoEvidence'
import type { VideoRecord, VideoResult } from '../types'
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

function ReviewVideos({ id, revision }: { id: string; revision: number }) {
  const [videos, setVideos] = useState<VideoRecord[]>([])
  const [selected, setSelected] = useState('')
  const [result, setResult] = useState<VideoResult>()
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    api.history(id).then(history => {
      if (active) setVideos(history.videos.filter(v => v.run_id === id && v.revision === revision && v.status === 'done'))
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [id, revision])
  useEffect(() => {
    if (!selected) return
    let active = true
    api.getVideo(selected).then(data => {
      if (data.id !== selected || data.revision_ref?.run_id !== id || data.revision_ref.revision !== revision)
        throw new Error('Video evidence does not match this revision.')
      if (active) setResult(data)
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [selected, id, revision])
  if (!videos.length && !error) return null
  return <section className="mb-4 space-y-3 rounded-xl border border-rule bg-white p-4">
    <label className="block text-sm font-semibold">Video evidence for revision {revision}
      <select className="mt-2 block w-full" value={selected} onChange={e => {
        setError(''); setResult(undefined); setSelected(e.target.value)
      }}>
        <option value="">Select an analysis ({videos.length})</option>
        {videos.map(v => <option key={v.id} value={v.id}>{v.filename} · {v.id.slice(0, 8)}</option>)}
      </select>
    </label>
    {error && <p role="alert" className="text-fail">{error}</p>}
    {result && <div className="cockpit p-4"><VideoEvidence result={result} /></div>}
  </section>
}

export function ReviewPage({ run, go, tokenRequired }: { run: Run; go: (v: View) => void; tokenRequired?: boolean }) {
  const snap = run.snap, pending = snap?.pending_review
  if (!run.runId) return <EmptyState icon="user" title="Nothing to review yet" text="Generate requirements first. The agents will pause here when they need your decision." action={<button className="btn-primary" onClick={() => go('diagram')}>Go to the diagram <Icon name="arrow" /></button>} />

  if (pending) {
    return <>
    {snap?.origin === 'edited' && <p role="status" className="mb-4 rounded-xl bg-passsoft p-3 text-pass">
      Improvements saved as revision {pending.revision}. Review the updated checks before approval.
    </p>}
    <ReviewVideos key={run.runId + '/' + pending.revision} id={run.runId} revision={pending.revision} />
    <ReviewWorkspace key={run.runId + '/' + pending.gate_id} submitting={run.submitting} tokenRequired={tokenRequired}
      error={run.error} gateId={pending.gate_id} revision={pending.revision} blockers={pending.blockers} model={snap?.model} requirements={pending.requirements}
      issues={pending.issues} reasons={pending.reasons ?? []} verdicts={pending.verification?.verdicts ?? []} adversary={pending.adversary ?? []} onDecide={run.review} />
    </>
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
            <p className="eyebrow text-[#3DD6A0]">Revision {snap.revision} approved by {snap.approval?.reviewer}</p>
            <p className="font-display text-2xl font-bold text-white">{snap.requirements.length} requirements accepted.</p>
            <p className="text-sm text-cockpit-text">Approval covers wording only. Vehicle safety remains unverified.</p>
            <p className="text-sm text-cockpit-text">{ver?.verdicts.filter((v) => v.status === 'verified').length ?? 0} passed individual model tests. {ver?.verdicts.filter((v) => v.status === 'not_simulable').length ?? 0} remain untested.</p>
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
