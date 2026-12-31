import { safeId } from '../lib/ids'
import { useEffect, useState } from 'react'
import { API, api } from '../api'
import { VIDEO_KEY } from '../lib/useVideo'
import type { Run, View } from '../lib/nav'
import type { EngineeringHistory, RunSummary } from '../types'

function download(history: EngineeringHistory) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(history, null, 2)], { type: 'application/json' }))
  Object.assign(document.createElement('a'), { href: url, download: 'engineering-' + history.id + '.json' }).click()
  URL.revokeObjectURL(url)
}

export function RevisionHistory({ run, go }: { run: Run; go: (view: View) => void }) {
  const replay = (id: string) => {
    sessionStorage.setItem(VIDEO_KEY, safeId(id))
    go('video')
  }
  const [runs, setRuns] = useState<RunSummary[]>([])
  const [history, setHistory] = useState<EngineeringHistory>()
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setError('')
    setHistory(undefined)
    const id = run.runId
    const fail = (e: Error) => { if (active) setError(e.message) }
    api.recentRuns().then((rows) => { if (active) setRuns(rows) }).catch(fail)
    if (id) api.history(id).then((data) => { if (active) setHistory(data) }).catch(fail)
    return () => { active = false }
  }, [run.runId, run.status, run.snap?.revision])

  return (
    <section className="mb-5 space-y-3 rounded-xl border border-rule bg-white p-5 shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-lg font-bold">Engineering history</h2>
        <label className="text-sm font-semibold">Open a run
          <select className="ml-2 max-w-[18rem]" value={run.runId ?? ''} onChange={(e) => void run.open(e.target.value)}>
            <option value="" disabled>Select a recent run</option>
            {runs.map((row) => <option key={row.id} value={row.id}>{row.title} · {row.id.slice(0, 8)} · {row.status}</option>)}
          </select>
        </label>
        {history && <button className="btn-quiet" onClick={() => download(history)}>Download history JSON</button>}
      </div>
      {error && <p role="alert" className="text-sm text-fail">{error}</p>}
      {history && <>
        <details className="text-sm"><summary className="cursor-pointer font-semibold">Source diagram</summary>
          <pre className="mt-2 overflow-auto rounded-lg bg-mist p-3 text-xs">{history.source}</pre>
        </details>
        {[...history.revisions].reverse().map((rev) => (
          <details key={rev.revision} className="rounded-lg border border-rule p-3 text-sm">
            <summary className="cursor-pointer font-semibold">
              Revision {rev.revision} · {rev.origin} by {rev.provenance.reviewer ?? rev.provenance.model ?? 'writer'} · {rev.changes.length} changes
              <span className="ml-2 text-xs font-normal text-graphite">{new Date(rev.created_at * 1000).toLocaleString()}</span>
            </summary>
            <div className="mt-3 space-y-3">
              {rev.provenance.review_id && <p className="rounded bg-code-soft p-2">
                Edited from revision {rev.provenance.input_revision} by decision #{rev.provenance.review_id}.
                {rev.provenance.video && <> Supporting event {rev.provenance.video.event_id} belongs to the input revision.{' '}
                  <button className="underline" onClick={() => replay(rev.provenance.video!.video_id)}>Open supporting replay</button>
                </>}
              </p>}
              {rev.reviews.map((r) => <div key={r.id} className="break-words rounded bg-mist p-3">
                Decision #{r.id} · <strong>{r.reviewer}</strong> · {r.decision.replace(/_/g, ' ')} · {r.outcome.replace(/_/g, ' ')} {r.request.feedback && ' — ' + r.request.feedback}
                <span className="block text-xs text-graphite">Submitted <time dateTime={new Date(r.created_at * 1000).toISOString()}>{new Date(r.created_at * 1000).toLocaleString()}</time>
                  {r.finished_at && <> · Finished <time dateTime={new Date(r.finished_at * 1000).toISOString()}>{new Date(r.finished_at * 1000).toLocaleString()}</time></>}
                  {r.resulting_revision != null && <> · Resulting revision {r.resulting_revision}</>}
                </span>
                <span className="block text-xs text-graphite">Reviewed evidence {Object.values(r.reviewed_evidence).map((id) => '#' + id).join(', ')}</span>
                {r.final_evidence && <span className="block text-xs text-graphite">Resulting evidence {Object.values(r.final_evidence).map((id) => '#' + id).join(', ')}</span>}
                {r.video_evidence ? <div className="mt-2 space-y-1 rounded-lg bg-white p-3">
                  <p className="font-semibold">Recorded event {r.video_evidence.event.id} · track #{r.video_evidence.event.track_id} · {r.video_evidence.event.anchor_s.toFixed(3)} s</p>
                  <p>{r.video_evidence.artifacts.source.name} · {r.video_evidence.video_id}</p>
                  <p>{r.video_evidence.requirement ? `${r.video_evidence.requirement.req_id} v${r.video_evidence.requirement.version}` : 'No requirement link'} · {r.video_evidence.observations.length} supporting observations</p>
                  <p>{r.video_evidence.event.evidence} {r.video_evidence.event.uncertainty}</p>
                  <details><summary className="cursor-pointer">Frozen evidence and simulation</summary>
                    <pre className="max-h-80 overflow-auto text-xs">{JSON.stringify(r.video_evidence, null, 2)}</pre>
                  </details>
                </div> : <span className="block text-xs text-graphite">{r.request.video === null
                  ? 'No video attached to this decision.' : 'Historical video selection unavailable.'}</span>}
              </div>)}
              {history.videos.filter(v => v.revision === rev.revision).map(v => {
                const entry = history.video_manifest?.entries.find(a => a.video_id === v.id)
                const snapshot = rev.reviews.find(r => r.video_evidence?.video_id === v.id)?.video_evidence
                const mismatch = snapshot && snapshot.artifacts.analysis.sha256 !== entry?.artifacts.analysis.sha256
                return <div key={v.id} className="space-y-1 break-all rounded-lg border border-rule p-3">
                  <strong>{v.filename}</strong> · {v.id} · {v.status}
                  {mismatch ? <p role="alert" className="text-fail">Stored analysis differs from the decision. Inspect the frozen evidence above.</p>
                    : <button className="ml-2 underline" onClick={() => replay(v.id)}>Open replay</button>}
                  {entry && Object.entries(entry.artifacts).map(([name, artifact]) => artifact &&
                    <p key={name} className="text-xs text-graphite">
                      <a className="font-semibold underline" href={API + artifact.url} download={artifact.name}>{name}</a>
                      {' · SHA-256 '}{artifact.sha256 || 'unavailable'}
                    </p>)}
                </div>
              })}
              {rev.changes.map((change) => <div key={change.uid}>
                <p className="font-semibold">{change.id} v{change.version} · {change.action}</p>
                <p className="break-all font-mono text-xs text-graphite">{change.uid}</p>
                {Object.entries(change.fields).map(([key, value]) => <p key={key} className="break-words">
                  <strong>{key}</strong> {JSON.stringify(value.before)} → {JSON.stringify(value.after)}
                </p>)}
              </div>)}
              {rev.evidence.map((e) => (
                <details key={e.id}>
                  <summary className="cursor-pointer font-semibold">Evidence #{e.id} · {e.stage}
                    {e.payload.checks && ' · ' + e.payload.checks.length + ' checks'}
                    {e.payload.outcomes && ' · ' + e.payload.outcomes.filter((o) => o.passed).length + '/' + e.payload.outcomes.length + ' scenarios passed'}
                  </summary>
                  <pre className="mt-1 max-h-80 overflow-auto rounded-lg bg-mist p-3 text-xs">{JSON.stringify(e.payload, null, 2)}</pre>
                </details>
              ))}
            </div>
          </details>
        ))}
      </>}
    </section>
  )
}
