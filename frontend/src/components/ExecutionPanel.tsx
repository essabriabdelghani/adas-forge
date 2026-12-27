import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Run } from '../lib/nav'
import type { ExecutionLog } from '../types'
import { Card } from './ui/Card'

const validation = (value: boolean | null) => value === null ? '—' : value ? 'Valid' : 'Failed'
const label = (value: string) => value.replace(/_/g, ' ')

export function useExecutionHistory(run: Run) {
  const [log, setLog] = useState<ExecutionLog>()
  const [error, setError] = useState('')
  useEffect(() => {
    const id = run.runId
    setError('')
    if (!id) return
    let live = true
    let timer: number
    async function update(key: string) {
      try {
        const data = await api.executions(key)
        if (live) { setLog(data); setError('') }
      } catch (e) { if (live) setError((e as Error).message) }
      if (live && run.status === 'running') timer = window.setTimeout(() => void update(key), 1500)
    }
    void update(id)
    return () => { live = false; window.clearTimeout(timer) }
  }, [run.runId, run.status, run.snap?.recoveries])
  return { log: log?.run_id === run.runId ? log : undefined, error }
}

export function ExecutionPanel({ run, history }: { run: Run; history: ReturnType<typeof useExecutionHistory> }) {
  const { log, error } = history
  const [busy, setBusy] = useState(false)
  const dataset = run.snap?.dataset
  const rows = log?.executions ?? []
  const latest = [...rows].reverse().find(row => row.node !== 'workflow')
  const failure = run.snap?.error
  const recover = async () => {
    setBusy(true)
    try { await run.recover() } finally { setBusy(false) }
  }

  return <Card title="Execution history" icon="clock" bodyClass="space-y-4 p-4 text-sm">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <code className="break-all text-xs text-graphite">{run.runId}</code>
      <span className="pill bg-mist text-graphite">{label(run.status ?? 'loading')}</span>
    </div>
    {error && <p role="alert" className="text-fail">{error}</p>}
    {failure && <p role="alert" className="text-fail">{typeof failure === 'string' ? failure : failure.message}</p>}
    {log && <>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        {latest && <strong>{label(latest.node)} · {label(latest.status === 'running' && log.status === 'interrupted' ? 'interrupted' : latest.status)}</strong>}
        <span>{rows.filter(r => r.status === 'retry').length} retries</span>
        <span>{log.recoveries} recovery attempts</span>
        <span>{log.durable ? 'SQLite checkpoints' : 'In-memory checkpoints'}</span>
      </div>
      {run.status === 'interrupted' && log.status === 'interrupted' && <div role="status" className="rounded-xl bg-signalsoft p-3">
        {log.recovery_blocker ?? <>
          <p>Check storage access before resuming. The worker will use the last saved checkpoint and any recorded decision.</p>
          <button className="btn-primary mt-3" onClick={recover} disabled={busy}>{busy ? 'Resuming…' : 'Resume execution'}</button>
        </>}
      </div>}
      {rows.length > 0 ? <>
        <p className="text-xs text-graphite">A step can run successfully and still find an engineering issue. Check the validation column for the result.</p>
        <div className="max-h-96 overflow-auto rounded-lg border border-rule">
        <table aria-label="Workflow execution history" className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-mist text-graphite"><tr>
            {['Step / time', 'Node → next', 'Status', 'Attempt', 'Duration', 'Input / output', 'Validation'].map(h =>
              <th key={h} className="whitespace-nowrap px-3 py-2">{h}</th>)}
          </tr></thead>
          <tbody>{rows.map(row => <tr key={row.id} className="border-t border-rule align-top">
            <td className="whitespace-nowrap px-3 py-2">{row.step || '—'} · {new Date(row.started_at * 1000).toLocaleTimeString()}</td>
            <td className="min-w-40 px-3 py-2">
              <details><summary className="cursor-pointer font-semibold">{label(row.node)}</summary>
                <p className="my-1">#{row.id} · {row.agent} · revision {row.revision || '—'}</p>
                {row.data_refs?.model_call && <p className="mb-1 break-all">{row.data_refs.model_call.model} · {label(row.data_refs.model_call.task)}</p>}
                {row.data_refs && <pre className="max-w-72 whitespace-pre-wrap break-all text-graphite">{JSON.stringify(row.data_refs, null, 2)}</pre>}
              </details>
              {row.next_node && <span className="text-graphite">→ {row.next_node === '__end__' ? 'end' : label(row.next_node)}</span>}
            </td>
            <td className="px-3 py-2">{row.status === 'running' && log.status === 'interrupted' ? 'interrupted' : label(row.status)}</td>
            <td className="px-3 py-2">{row.step ? row.attempt : '—'}</td>
            <td className="whitespace-nowrap px-3 py-2">{row.duration_ms === null ? '—' : row.duration_ms.toFixed(1) + ' ms'}</td>
            <td className="whitespace-nowrap px-3 py-2">{validation(row.input_valid)} / {validation(row.output_valid)}</td>
            <td className="min-w-40 px-3 py-2">{row.validation && label(row.validation)}
              {row.error && <p className="text-fail">{label(row.error.category)} · {row.error.message}</p>}</td>
          </tr>)}</tbody>
        </table>
        </div>
      </> : <p className="text-graphite">No node records available for this run.</p>}
    </>}
    {dataset && <details className="rounded-lg border border-rule p-3">
      <summary className="cursor-pointer font-semibold">Nexar data · {label(dataset.status)}</summary>
      <p className="my-2 text-graphite">{dataset.note}</p>
      {dataset.fingerprint && <>
        <code className="block break-all text-xs">SHA-256 {dataset.fingerprint}</code>
        {dataset.evaluations.map(item => <div key={item.file} className="mt-3 border-t border-rule pt-2">
          <strong>{item.file}</strong>
          <p>{item.anticipated_ids.length} / {dataset.collision_ids.length} anticipated · {item.normal_alarm_ids.length} / {dataset.normal_ids.length} normal clips with alarms</p>
          <p>Median lead time · {item.median_lead_s === null ? 'Unavailable' : item.median_lead_s + ' s'} · {item.collision_off_window} alarms outside the scoring window on collision clips</p>
          <p className="text-xs text-graphite">Anticipated clips · {item.anticipated_ids.join(', ') || 'None'}</p>
          <p className="text-xs text-graphite">Missed clips · {item.missed_ids.join(', ') || 'None'}</p>
          <p className="text-xs text-graphite">Normal clips with alarms · {item.normal_alarm_ids.join(', ') || 'None'}</p>
        </div>)}
        <details className="mt-3"><summary className="cursor-pointer">{dataset.labels} labels · {Object.keys(dataset.files).length} source files</summary>
          <pre className="max-h-48 overflow-auto text-xs">{JSON.stringify(dataset.files, null, 2)}</pre>
        </details>
      </>}
    </details>}
  </Card>
}
