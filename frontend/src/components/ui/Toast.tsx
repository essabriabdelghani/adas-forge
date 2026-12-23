import { useEffect, useState } from 'react'
import { Icon, type IconName } from './Icon'

/** Minimal toast bus: UI feedback only, no state of the run lives here. */
type Tone = 'info' | 'pass' | 'signal' | 'fail'
interface Toast { id: number; text: string; sub?: string; tone: Tone }
const listeners = new Set<(t: Toast) => void>()
let seq = 0
export function toast(text: string, opts: { sub?: string; tone?: Tone } = {}) {
  const t = { id: ++seq, text, sub: opts.sub, tone: opts.tone ?? 'info' }
  listeners.forEach((l) => l(t))
}

const STYLE: Record<Tone, { icon: IconName; color: string }> = {
  info: { icon: 'info', color: '#3B7BF0' },
  pass: { icon: 'check', color: '#16855F' },
  signal: { icon: 'user', color: '#F2A516' },
  fail: { icon: 'alert', color: '#C83A2B' },
}

export function Toaster() {
  const [items, setItems] = useState<Toast[]>([])
  useEffect(() => {
    const on = (t: Toast) => {
      setItems((xs) => [...xs.slice(-2), t])
      setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== t.id)), 4200)
    }
    listeners.add(on)
    return () => { listeners.delete(on) }
  }, [])
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2" role="status" aria-live="polite">
      {items.map((t) => {
        const s = STYLE[t.tone]
        return (
          <div key={t.id} className="pointer-events-auto flex items-start gap-3 rounded-xl border border-white/10 bg-cockpit/95 p-3 pr-2 text-cockpit-text shadow-lift backdrop-blur motion-safe:animate-rise">
            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full" style={{ background: `${s.color}33`, color: s.color }}><Icon name={s.icon} className="h-3.5 w-3.5" /></span>
            <span className="min-w-0 flex-1 text-sm"><span className="block font-semibold text-white">{t.text}</span>{t.sub && <span className="block text-xs text-cockpit-dim">{t.sub}</span>}</span>
            <button aria-label="Dismiss" className="rounded p-1 text-cockpit-dim hover:text-white" onClick={() => setItems((xs) => xs.filter((x) => x.id !== t.id))}><Icon name="x" className="h-3.5 w-3.5" /></button>
          </div>
        )
      })}
    </div>
  )
}
