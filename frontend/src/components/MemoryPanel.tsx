import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { ROLE } from '../lib/agents'
import type { MemoryItem, MemoryKind } from '../types'
import { Icon, type IconName } from './ui/Icon'

const TABS: { kind: MemoryKind; label: string; tech: string; help: string; icon: IconName; color: string; soft: string }[] = [
  { kind: 'procedural', label: 'Your rules', tech: 'procedural memory', help: 'Rules you asked the agents to remember. They are recalled first, on every new run.', icon: 'gate', color: ROLE.human.color, soft: ROLE.human.soft },
  { kind: 'episodic', label: 'Past reviews', tech: 'episodic memory', help: 'What you decided on earlier runs, with your comments.', icon: 'clock', color: ROLE.memory.color, soft: ROLE.memory.soft },
  { kind: 'semantic', label: 'Knowledge', tech: 'semantic memory', help: 'Reference notes loaded at startup (safety standards, writing rules).', icon: 'book', color: ROLE.code.color, soft: ROLE.code.soft },
]
const date = (ts: number) => new Date(ts * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })

export function MemoryPanel({ refreshKey }: { refreshKey: unknown }) {
  const [kind, setKind] = useState<MemoryKind>('procedural')
  const [items, setItems] = useState<MemoryItem[]>([])
  const [counts, setCounts] = useState<Record<string, number>>({})
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const load = useCallback(() => {
    api.memory(kind).then(setItems).catch(() => setItems([]))
    api.memory().then((all) => setCounts(all.reduce<Record<string, number>>((a, m) => ({ ...a, [m.kind]: (a[m.kind] ?? 0) + 1 }), {}))).catch(() => {})
  }, [kind])
  useEffect(() => { void load() }, [load, refreshKey])
  const tab = TABS.find((t) => t.kind === kind)!
  const change = async (action: () => Promise<unknown>, failed: string) => {
    setError('')
    try { await action(); load() } catch (e) { setError(`${failed} ${(e as Error).message}`) }
  }
  const addRule = async () => { await api.addMemory('procedural', text.trim()); setText('') }

  return (
    <div className="space-y-4">
      {/* How memory reaches the writer, in one line. */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-rule/80 bg-white px-4 py-3 text-sm">
        {TABS.map((t, i) => <span key={t.kind} className="flex items-center gap-2"><span className="pill" style={{ background: t.soft, color: t.color }}><Icon name={t.icon} className="h-3.5 w-3.5" />{t.label}</span>{i < TABS.length - 1 && <span className="text-graphite">+</span>}</span>)}
        <Icon name="arrow" className="mx-1 h-4 w-4 text-graphite" />
        <span className="pill bg-mem-soft text-mem"><Icon name="brain" className="h-3.5 w-3.5" />similarity search, rules first</span>
        <Icon name="arrow" className="mx-1 h-4 w-4 text-graphite" />
        <span className="pill bg-ai-soft text-ai"><Icon name="sparkles" className="h-3.5 w-3.5" />Writer's prompt</span>
      </div>

      <div className="grid gap-3 md:grid-cols-3" role="tablist">
        {TABS.map((t) => {
          const on = kind === t.kind
          return (
            <button key={t.kind} role="tab" aria-selected={on} onClick={() => setKind(t.kind)}
              className={`relative overflow-hidden rounded-xl border-2 bg-white p-4 text-left transition ${on ? 'shadow-card' : 'border-transparent opacity-80 hover:opacity-100'}`} style={{ borderColor: on ? t.color : undefined }}>
              <span className="flex items-center justify-between">
                <span className="grid h-10 w-10 place-items-center rounded-lg" style={{ background: t.soft, color: t.color }}><Icon name={t.icon} /></span>
                <span className="font-display text-3xl font-bold">{counts[t.kind] ?? '–'}</span>
              </span>
              <span className="mt-2 block font-display font-bold">{t.label}</span>
              <span className="text-xs text-graphite">{t.tech}</span>
            </button>
          )
        })}
      </div>

      <section className="sheet">
        <h2 className="sheet-title"><span className="flex items-center gap-2"><Icon name={tab.icon} className="h-4 w-4" />{tab.label}</span></h2>
        <div className="p-4">
          <p className="mb-3 text-sm text-graphite">{tab.help}</p>
          {kind === 'procedural' && (
            <form className="mb-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) void change(addRule, 'The rule was not saved.') }}>
              <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Add a rule, e.g. Always state the operating speed range" className="flex-1" aria-label="New rule" />
              <button type="submit" className="btn-primary" disabled={!text.trim()}><Icon name="plus" /> Add rule</button>
            </form>
          )}
          {error && <p role="alert" className="mb-3 text-sm text-fail">{error}</p>}
          <ul className="max-h-[420px] space-y-2 overflow-auto text-sm">
            {!items.length && <li className="rounded-xl border-2 border-dashed border-rule p-6 text-center text-graphite">Nothing stored here yet.{kind === 'procedural' && ' Tick “Remember as a rule” during a review, or add one above.'}</li>}
            {items.map((m) => (
              <li key={m.id} className="flex items-start gap-3 rounded-xl border border-rule/80 bg-white p-3">
                <span className="mt-1 h-2 w-2 shrink-0 rounded-full" style={{ background: tab.color }} />
                <span className="min-w-0 flex-1">
                  <span className="block leading-snug">{m.text}</span>
                  <span className="text-xs text-graphite">{date(m.created_at)}</span>
                </span>
                {kind !== 'semantic' && <button className="rounded-md px-2 py-1 text-xs font-semibold text-fail hover:bg-failsoft" onClick={() => void change(() => api.deleteMemory(m.id), 'The entry was not deleted.')}>Forget</button>}
              </li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  )
}
