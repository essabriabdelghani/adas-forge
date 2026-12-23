import { ASIL_COLOR } from '../lib/agents'
import type { Snapshot } from '../types'
import { Icon } from './ui/Icon'

export function RequirementsPanel({ snap }: { snap: Snapshot | null }) {
  const reqs = snap?.requirements ?? []
  const label = (id: string) => snap?.model?.blocks.find((b) => b.id === id)?.label ?? id
  const exportJson = () => {
    const blob = new Blob([JSON.stringify({ model: snap?.model, requirements: reqs, trace: snap?.trace }, null, 2)], { type: 'application/json' })
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `requirements-${snap?.id}.json` })
    a.click(); URL.revokeObjectURL(a.href)
  }
  return (
    <section className="sheet" aria-label="Requirements">
      <h2 className="sheet-title">
        <span className="flex items-center gap-2"><Icon name="layers" className="h-4 w-4 text-graphite" />Requirements and traceability</span>
        {snap?.status === 'completed' && <button className="btn-quiet !px-2.5 !py-1 font-sans text-xs" onClick={exportJson}><Icon name="download" className="h-3.5 w-3.5" /> Export JSON</button>}
      </h2>
      {!reqs.length ? (
        <p className="p-4 text-sm text-graphite">Approved requirements appear here with their links to the blocks that satisfy them.</p>
      ) : (
        <ul className="divide-y divide-rule/70">
          {reqs.map((r) => {
            const a = ASIL_COLOR[r.asil]
            return (
              <li key={r.id} className="grid gap-3 px-5 py-3.5 text-sm sm:grid-cols-[auto_minmax(0,1fr)]">
                <span className="grid h-11 w-11 place-items-center rounded-lg font-display text-sm font-bold" style={{ background: a.bg, color: a.fg }} title={`ASIL ${r.asil}: ${a.label}`}>
                  <span className="text-center leading-none"><span className="block text-[9px] font-semibold opacity-80">ASIL</span>{r.asil}</span>
                </span>
                <div className="min-w-0 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-semibold">{r.id}</span>
                    <span className="chip">verified by {r.verification}</span>
                    {r.status !== 'draft' && <span className={`pill ${r.status === 'approved' ? 'bg-passsoft text-pass' : 'bg-code-soft text-code'}`}>{r.status}</span>}
                  </div>
                  <p className="text-[15px] leading-snug">{r.text}</p>
                  <p className="flex flex-wrap items-center gap-1.5 text-xs text-graphite"><Icon name="link" className="h-3 w-3" />satisfied by
                    {r.block_ids.map((b) => <span key={b} className="rounded-md bg-trace px-1.5 py-0.5 font-semibold text-white">{label(b)}</span>)}</p>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
