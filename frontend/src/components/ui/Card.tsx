import { useEffect, useState } from 'react'
import { Icon, type IconName } from './Icon'

export function Card({ title, icon, actions, children, className = '', bodyClass = '' }:
  { title?: React.ReactNode; icon?: IconName; actions?: React.ReactNode; children: React.ReactNode; className?: string; bodyClass?: string }) {
  return (
    <section className={`sheet ${className}`}>
      {title && (
        <h2 className="sheet-title">
          <span className="flex items-center gap-2">{icon && <Icon name={icon} className="h-4 w-4 text-graphite" />}{title}</span>
          {actions && <span className="flex items-center gap-2 font-sans text-sm font-normal">{actions}</span>}
        </h2>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

const TONE = {
  ink: { text: 'text-ink', bar: 'bg-ink/80' },
  pass: { text: 'text-pass', bar: 'bg-pass' },
  fail: { text: 'text-fail', bar: 'bg-fail' },
  signal: { text: 'text-[#9A6500]', bar: 'bg-signal' },
}

export function Stat({ label, value, tone = 'ink', hint, icon }: { label: React.ReactNode; value: React.ReactNode; tone?: keyof typeof TONE; hint?: React.ReactNode; icon?: IconName }) {
  const t = TONE[tone]
  return (
    <div className="stat relative overflow-hidden">
      <span className={`absolute inset-x-0 top-0 h-1 ${t.bar}`} aria-hidden />
      <div className="flex items-center gap-1.5 text-xs font-medium text-graphite">{icon && <Icon name={icon} className="h-3.5 w-3.5" />}{label}</div>
      <div className={`mt-1.5 font-display text-3xl font-bold tabular-nums leading-none ${t.text}`}><CountUp value={value} /></div>
      {hint && <div className="mt-1.5 text-xs text-graphite">{hint}</div>}
    </div>
  )
}

/** Animates the leading integer of a value ("12", "4/6", "83%") from 0; anything else is shown as is. */
function CountUp({ value }: { value: React.ReactNode }) {
  const str = typeof value === 'number' || typeof value === 'string' ? String(value) : null
  const m = str?.match(/^\d+/)
  const target = m ? Number(m[0]) : 0
  const [n, setN] = useState(target)
  useEffect(() => {
    if (!m || target === 0 || window.matchMedia('(prefers-reduced-motion: reduce)').matches) { setN(target); return }
    let raf = 0; const t0 = performance.now()
    const tick = (now: number) => { const k = Math.min(1, (now - t0) / 700); setN(Math.round(target * (1 - Math.pow(1 - k, 3)))); if (k < 1) raf = requestAnimationFrame(tick) }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, !!m]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!m) return <>{value}</>
  return <>{n}{str?.slice(m[0].length)}</>
}
