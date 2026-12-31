import { useEffect, useState } from 'react'
import { api } from '../api'
import { EmptyState } from './layout/EmptyState'
import { MermaidPreview } from './MermaidPreview'
import { Icon, type IconName } from './ui/Icon'

type Kind = 'sysml' | 'trace'
const FORMATS: { k: Kind; title: string; file: string; text: string; icon: IconName; use: string }[] = [
  { k: 'sysml', title: 'SysML v2 textual model', file: 'model.sysml', icon: 'layers', text: 'Parts, requirements and satisfaction links in SysML v2 notation.', use: 'For MBSE tools (SysML v2 pilot, Cameo, Capella bridges)' },
  { k: 'trace', title: 'Mermaid requirement diagram', file: 'traceability.mmd', icon: 'diagram', text: 'A requirementDiagram that renders on GitHub, GitLab, VS Code and docs sites.', use: 'For docs, pull requests and reviews' },
]

/** Exports : texte SysML v2 (agent Architecte) et diagramme d'exigences Mermaid. */
export function ExportPanel({ runId, version }: { runId: string | null; version: string }) {
  const [kind, setKind] = useState<Kind>('sysml')
  const [text, setText] = useState<Record<Kind, string>>({ sysml: '', trace: '' })
  const [err, setErr] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    let active = true
    setText({ sysml: '', trace: '' })
    if (!runId) return
    setErr(null)
    Promise.all([api.exportText(runId, 'sysml'), api.exportText(runId, 'trace')]).then(([sysml, trace]) => {
      if (active) setText({ sysml, trace })
    }).catch((e) => { if (active) setErr(e.message) })
    return () => { active = false }
  }, [runId, version])

  const download = () => {
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([text[kind]], { type: 'text/plain' })), download: kind === 'sysml' ? 'model.sysml' : 'traceability.mmd' })
    a.click(); URL.revokeObjectURL(a.href)
  }
  const copy = () => { void navigator.clipboard.writeText(text[kind]).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1600) }) }
  if (!runId) return <EmptyState icon="download" title="Nothing to export yet" text="Approve a checked revision to enable exports. Draft history is available on Traceability." />
  const lines = text[kind].split('\n')
  const f = FORMATS.find((x) => x.k === kind)!

  return (
    <div className="space-y-4">
      <div className="grid gap-3 md:grid-cols-2" role="radiogroup" aria-label="Export format">
        {FORMATS.map((x) => {
          const on = kind === x.k
          return (
            <button key={x.k} role="radio" aria-checked={on} onClick={() => setKind(x.k)}
              className={`flex gap-3 rounded-xl border-2 p-4 text-left transition ${on ? 'border-ink bg-white shadow-card' : 'border-transparent bg-white/70 hover:border-rule'}`}>
              <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-lg ${on ? 'bg-ink text-white' : 'bg-mist text-graphite'}`}><Icon name={x.icon} /></span>
              <span className="min-w-0">
                <span className="flex flex-wrap items-center gap-2 font-display font-bold">{x.title}<span className="chip font-mono">{x.file}</span></span>
                <span className="mt-0.5 block text-sm text-graphite">{x.text}</span>
                <span className="mt-1 block text-xs text-graphite/80">{x.use}</span>
              </span>
            </button>
          )
        })}
      </div>
      <p className="text-sm text-graphite">Satisfaction links describe design allocation. File comments record individual model verdicts and untested requirements. Validate SysML syntax in the receiving tool.</p>
      {err && <p className="rounded-xl border border-fail/40 bg-failsoft p-3 text-sm text-fail">{err}</p>}
      {kind === 'trace' && text.trace && (
        <section className="sheet overflow-hidden">
          <p className="sheet-title"><span className="flex items-center gap-2"><Icon name="eye" className="h-4 w-4 text-graphite" />Rendered preview</span></p>
          <div className="max-h-[440px] overflow-auto bg-white"><MermaidPreview source={text.trace} /></div>
        </section>
      )}
      <section className="cockpit">
        <div className="flex flex-wrap items-center gap-2 border-b border-cockpit-line px-4 py-2.5">
          <span className="flex gap-1.5" aria-hidden><span className="h-2.5 w-2.5 rounded-full bg-[#FF6B5A]/70" /><span className="h-2.5 w-2.5 rounded-full bg-signal/70" /><span className="h-2.5 w-2.5 rounded-full bg-[#3DD6A0]/70" /></span>
          <span className="ml-2 font-mono text-xs text-cockpit-dim">{f.file} · {lines.length} lines</span>
          <span className="ml-auto flex gap-2">
            <button className="btn-ghost-dark !px-3 !py-1.5 text-xs" disabled={!text[kind]} onClick={copy}><Icon name={copied ? 'check' : 'copy'} className="h-3.5 w-3.5" />{copied ? 'Copied' : 'Copy'}</button>
            <button className="btn-glow !px-3 !py-1.5 text-xs" disabled={!text[kind]} onClick={download}><Icon name="download" className="h-3.5 w-3.5" />Download</button>
          </span>
        </div>
        <pre className="max-h-[460px] overflow-auto py-3 font-mono text-[12px] leading-relaxed text-[#DCE6F7]">
          {text[kind] ? lines.map((l, i) => <div key={i} className="flex hover:bg-white/5"><span className="w-12 shrink-0 select-none pr-4 text-right text-cockpit-dim">{i + 1}</span><span className="whitespace-pre pr-4">{l}</span></div>) : <span className="px-4 text-cockpit-dim">Nothing to show yet.</span>}
        </pre>
      </section>
      {kind === 'sysml' && <p className="flex gap-2 text-xs text-graphite"><Icon name="info" className="h-3.5 w-3.5 shrink-0" />Generated deterministically from the model, the requirements and the traceability. The text follows the SysML v2 textual notation but is not validated automatically: open it in a SysML v2 tool before relying on it.</p>}
    </div>
  )
}
