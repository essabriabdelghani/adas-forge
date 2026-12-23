import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import type { Scenario, SimResult } from '../types'
import { RoadScene } from './RoadScene'
import { DistanceBudget, StoryTimeline } from './SimExplainer'
import { Icon, type IconName } from './ui/Icon'
import { Term } from './ui/Term'

/** The original default scenario. Latency and actuation stay on the backend defaults (shown via FALLBACK). */
export const DEFAULT_SCENARIO: Partial<Scenario> = { ego_speed_kph: 50, obstacle_distance_m: 60, obstacle_speed_kph: 0, ttc_threshold_s: 1.6, brake_decel_mps2: 8 }
const FALLBACK: Partial<Record<keyof Scenario, number>> = { sensor_latency_s: 0.1, actuation_delay_s: 0.15 }

type Field = { key: keyof Scenario; label: React.ReactNode; min: number; max: number; step: number; unit: string; hint: string }
/** Two groups, because they answer two different questions: what is the situation, and what is the car able to do. */
const GROUPS: { title: string; hint: string; icon: IconName; fields: Field[] }[] = [
  { title: 'The situation', hint: 'Who drives where', icon: 'car', fields: [
    { key: 'ego_speed_kph', label: 'Your speed', min: 10, max: 130, step: 5, unit: 'km/h', hint: 'Faster = more energy to cancel.' },
    { key: 'obstacle_distance_m', label: 'Initial gap', min: 10, max: 150, step: 5, unit: 'm', hint: 'Distance to the car ahead at start.' },
    { key: 'obstacle_speed_kph', label: 'Target speed', min: 0, max: 80, step: 5, unit: 'km/h', hint: '0 = stopped car (the hardest case).' },
  ] },
  { title: 'The AEB system', hint: 'What your requirements promise', icon: 'zap', fields: [
    { key: 'ttc_threshold_s', label: <>Braking threshold (<Term k="TTC" />)</>, min: 0.5, max: 3, step: 0.1, unit: 's', hint: 'Brake when impact is closer than this. Higher = earlier.' },
    { key: 'brake_decel_mps2', label: 'Deceleration', min: 2, max: 10, step: 0.5, unit: 'm/s²', hint: '≈ 8 on dry road, ≈ 4 on wet.' },
    { key: 'sensor_latency_s', label: 'Sensing latency', min: 0, max: 0.6, step: 0.05, unit: 's', hint: 'Time to see and decide.' },
    { key: 'actuation_delay_s', label: 'Actuation delay', min: 0, max: 0.6, step: 0.05, unit: 's', hint: 'Time for brake pressure to build.' },
  ] },
]
const PRESETS: { label: string; sub: string; icon: IconName; patch: Partial<Scenario> }[] = [
  { label: 'City', sub: '30 km/h · stopped car 40 m', icon: 'car', patch: { ego_speed_kph: 30, obstacle_distance_m: 40, obstacle_speed_kph: 0 } },
  { label: 'Urban', sub: '50 km/h · stopped car 60 m', icon: 'car', patch: { ego_speed_kph: 50, obstacle_distance_m: 60, obstacle_speed_kph: 0 } },
  { label: 'Slower car ahead', sub: '50 → 20 km/h · 45 m', icon: 'radar', patch: { ego_speed_kph: 50, obstacle_distance_m: 45, obstacle_speed_kph: 20 } },
  { label: 'Highway', sub: '80 km/h · stopped car 70 m', icon: 'zap', patch: { ego_speed_kph: 80, obstacle_distance_m: 70, obstacle_speed_kph: 0 } },
  { label: 'Wet road', sub: '50 km/h · 4 m/s² brakes', icon: 'alert', patch: { ego_speed_kph: 50, obstacle_distance_m: 60, obstacle_speed_kph: 0, brake_decel_mps2: 4 } },
]
const SYSTEM_KEYS = ['ttc_threshold_s', 'brake_decel_mps2', 'sensor_latency_s', 'actuation_delay_s'] as const

function Chart({ r, now }: { r: SimResult; now: number }) {
  const W = 560, H = 190, P = { l: 44, r: 52, t: 14, b: 28 }
  const s = r.samples, tMax = Math.max(0.5, s[s.length - 1]?.t ?? 1)
  const gMax = Math.max(10, ...s.map((x) => x.gap_m)), vMax = Math.max(10, ...s.map((x) => x.ego_kph))
  const x = (t: number) => P.l + (t / tMax) * (W - P.l - P.r)
  const yG = (g: number) => H - P.b - (g / gMax) * (H - P.t - P.b)
  const yV = (v: number) => H - P.b - (v / vMax) * (H - P.t - P.b)
  const line = (f: (p: (typeof s)[number]) => number) => s.map((p, i) => `${i ? 'L' : 'M'}${x(p.t).toFixed(1)},${f(p).toFixed(1)}`).join(' ')
  const b0 = r.brake_start_s
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Gap and ego speed over time">
      {[0, 0.5, 1].map((k) => <line key={k} x1={P.l} x2={W - P.r} y1={yG(gMax * k)} y2={yG(gMax * k)} stroke="#E2E8F0" />)}
      {b0 !== null && <rect x={x(b0)} y={P.t} width={Math.max(0, x(tMax) - x(b0))} height={H - P.t - P.b} fill="#FF5A47" opacity="0.08" />}
      {b0 !== null && <line x1={x(b0)} x2={x(b0)} y1={P.t} y2={H - P.b} stroke="#C83A2B" strokeDasharray="3 3" />}
      <path d={line((p) => yG(p.gap_m))} fill="none" stroke="#2456D6" strokeWidth="2.4" />
      <path d={line((p) => yV(p.ego_kph))} fill="none" stroke="#D9731A" strokeWidth="2.2" strokeDasharray="6 4" />
      <line x1={x(now)} x2={x(now)} y1={P.t} y2={H - P.b} stroke="#0F1B2E" strokeWidth="1.5" />
      <circle cx={x(now)} cy={P.t} r={3} fill="#0F1B2E" />
      <text x={P.l - 6} y={P.t + 8} textAnchor="end" fontSize="10" fill="#2456D6">{Math.round(gMax)} m</text>
      <text x={P.l - 6} y={H - P.b} textAnchor="end" fontSize="10" fill="#55637A">0</text>
      <text x={W - P.r + 6} y={P.t + 8} fontSize="10" fill="#D9731A">{Math.round(vMax)} km/h</text>
      <text x={P.l} y={H - 9} fontSize="10" fill="#55637A">0 s</text>
      <text x={W - P.r} y={H - 9} textAnchor="end" fontSize="10" fill="#55637A">{tMax.toFixed(1)} s</text>
      {b0 !== null && <text x={x(b0) + 5} y={P.t + 11} fontSize="10.5" fontWeight="600" fill="#C83A2B">brake request at {b0.toFixed(2)} s</text>}
    </svg>
  )
}

export function SimulationPanel({ scenario: sc, setScenario: setSc, verified }:
  { scenario: Partial<Scenario>; setScenario: (s: Partial<Scenario>) => void; verified?: Record<string, number> }) {
  const [res, setRes] = useState<SimResult | null>(null)
  const [suite, setSuite] = useState<SimResult[] | null>(null)
  const [suiteBusy, setSuiteBusy] = useState(false)
  const [loading, setLoading] = useState(false)
  const [now, setNow] = useState(0)
  const [seek, setSeek] = useState<{ t: number; n: number } | undefined>()
  const onTime = useCallback((t: number) => setNow(t), [])
  useEffect(() => {
    setLoading(true)
    const t = setTimeout(() => api.simulate(sc).then(setRes).catch(() => {}).finally(() => setLoading(false)), 150)
    return () => clearTimeout(t)
  }, [sc])

  const val = (k: keyof Scenario) => Number(sc[k] ?? FALLBACK[k] ?? 0)
  const usingVerified = !!verified && SYSTEM_KEYS.every((k) => verified[k] === undefined || val(k) === verified[k])
  const applyVerified = () => verified && setSc({ ...sc, ...Object.fromEntries(SYSTEM_KEYS.filter((k) => verified[k] !== undefined).map((k) => [k, verified[k]])) })
  // The most specific preset that matches wins (e.g. "Wet road" over "Urban").
  const activePreset = PRESETS.reduce((best, p, i) => Object.entries(p.patch).every(([k, v]) => val(k as keyof Scenario) === v)
    && (best < 0 || Object.keys(p.patch).length > Object.keys(PRESETS[best].patch).length) ? i : best, -1)

  return (
    <div className="space-y-5 p-4 sm:p-5">
      {/* Presets: understandable starting points, no slider fiddling needed. */}
      <div>
        <p className="eyebrow mb-2 text-graphite">Start from a situation</p>
        <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-5" role="radiogroup" aria-label="Scenario presets">
          {PRESETS.map((p, i) => {
            const on = i === activePreset
            return (
              <button key={p.label} role="radio" aria-checked={on} onClick={() => setSc({ ...sc, ...p.patch })}
                className={`flex items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left transition hover:-translate-y-0.5 ${on ? 'border-ink bg-ink text-white shadow-lift' : 'border-rule/80 bg-white hover:border-graphite hover:shadow-card'}`}>
                <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ${on ? 'bg-white/15' : 'bg-mist text-graphite'}`}><Icon name={p.icon} className="h-4 w-4" /></span>
                <span className="min-w-0"><span className="block text-sm font-semibold leading-tight">{p.label}</span><span className={`block truncate text-[11px] ${on ? 'text-white/70' : 'text-graphite'}`}>{p.sub}</span></span>
              </button>
            )
          })}
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,290px)_minmax(0,1fr)]">
        <div className="space-y-4">
          {verified && (
            <button onClick={applyVerified} disabled={usingVerified}
              className={`flex w-full items-center gap-2.5 rounded-xl border-2 px-3 py-2.5 text-left text-sm transition ${usingVerified ? 'border-pass/40 bg-passsoft text-pass' : 'border-dashed border-trace/50 bg-code-soft/60 hover:border-trace'}`}>
              <Icon name={usingVerified ? 'check' : 'link'} className="h-4 w-4 shrink-0" />
              <span><span className="block font-semibold">{usingVerified ? 'Using your verified requirements' : 'Use my verified requirements'}</span><span className="text-xs text-graphite">AEB values from the current run</span></span>
            </button>
          )}
          {GROUPS.map((g) => (
            <fieldset key={g.title} className="rounded-xl border border-rule/80 bg-white p-4">
              <legend className="flex items-center gap-1.5 px-1 font-display text-sm font-bold"><Icon name={g.icon} className="h-4 w-4 text-graphite" />{g.title}</legend>
              <p className="-mt-1 mb-3 text-xs text-graphite">{g.hint}</p>
              <div className="space-y-3.5">
                {g.fields.map((f) => (
                  <label key={f.key} className="block text-sm">
                    <span className="mb-1.5 flex items-center justify-between gap-2"><span className="font-medium">{f.label}</span><span className="readout rounded-md bg-mist px-1.5 text-xs font-semibold leading-5">{val(f.key)} {f.unit}</span></span>
                    <input type="range" className="w-full" min={f.min} max={f.max} step={f.step} value={val(f.key)}
                      onChange={(e) => setSc({ ...sc, [f.key]: Number(e.target.value) })} />
                    <span className="mt-1 block text-[11px] text-graphite">{f.hint}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          ))}
          <p className="text-xs leading-relaxed text-graphite">Every change re-runs the deterministic simulator of the judge — the same code that checks the agents.</p>
        </div>

        <div className={`min-w-0 space-y-4 transition-opacity duration-300 ${loading && res ? 'opacity-70' : ''}`}>
          {res ? (
            <>
              <div className={`flex flex-wrap items-center gap-3 rounded-xl border-2 px-4 py-3 transition-colors duration-300 ${res.passed ? 'border-pass/40 bg-passsoft' : 'border-fail/40 bg-failsoft'}`}>
                <span className={`grid h-10 w-10 place-items-center rounded-full text-white ${res.passed ? 'bg-pass' : 'bg-fail'}`}><Icon name={res.passed ? 'check' : 'alert'} /></span>
                <div className="min-w-0 flex-1">
                  <p className={`font-display text-xl font-bold leading-tight ${res.passed ? 'text-pass' : 'text-fail'}`}>{res.passed ? 'No collision — the AEB stops in time' : `Collision at ${res.impact_speed_kph.toFixed(0)} km/h`}</p>
                  <p className="text-sm text-graphite">Minimum time-to-collision {(Math.abs(res.min_ttc_s) < 0.005 ? 0 : res.min_ttc_s).toFixed(2)} s{res.brake_start_s !== null && ` · brake request at ${res.brake_start_s.toFixed(2)} s`}</p>
                </div>
              </div>
              <RoadScene result={res} onTime={onTime} seek={seek} />
              <StoryTimeline r={res} now={now} onSeek={(t) => setSeek((s) => ({ t, n: (s?.n ?? 0) + 1 }))} />
              <DistanceBudget r={res} onTry={(p) => setSc({ ...sc, ...p })} />
              <details className="group rounded-xl border border-rule/80 bg-white">
                <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-sm font-semibold [&::-webkit-details-marker]:hidden">
                  <Icon name="eye" className="h-4 w-4 text-graphite" />Engineering view: gap and speed curves
                  <Icon name="arrow" className="ml-auto h-4 w-4 text-graphite transition group-open:rotate-90" />
                </summary>
                <div className="border-t border-rule/70 p-3">
                  <Chart r={res} now={now} />
                  <p className="flex flex-wrap gap-x-4 px-1 text-xs text-graphite">
                    <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 bg-trace" />Gap to the target</span>
                    <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 border-t-2 border-dashed border-[#D9731A]" />Your speed</span>
                    <span className="flex items-center gap-1.5"><span className="h-3 w-3 bg-fail/20" />Braking</span>
                    <span className="flex items-center gap-1.5"><span className="h-3 w-0.5 bg-ink" />Replay position</span>
                  </p>
                </div>
              </details>
            </>
          ) : <div className="space-y-3"><div className="skeleton h-16" /><div className="skeleton h-72" /><div className="skeleton h-40" /></div>}

          <div className="rounded-xl border border-rule/80 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-display font-bold">Standard scenario suite</p>
                <p className="text-xs text-graphite">Rear-end families inspired by <Term k="NCAP">Euro NCAP</Term>, with the default system. Click one to load it.</p>
              </div>
              <button className="btn-quiet" disabled={suiteBusy} onClick={() => { setSuiteBusy(true); api.suite().then((r) => setSuite(r.results)).finally(() => setSuiteBusy(false)) }}>
                <Icon name="play" /> {suiteBusy ? 'Running…' : suite ? 'Run again' : 'Run the scenario suite'}
              </button>
            </div>
            {suite && (
              <ul className="mt-3 grid gap-2 sm:grid-cols-2">
                {suite.map((r) => (
                  <li key={r.scenario.id}>
                    <button onClick={() => setSc({ ...r.scenario })} className={`flex w-full items-center gap-3 rounded-lg border px-3 py-2.5 text-left text-sm transition hover:-translate-y-0.5 hover:shadow-card ${r.passed ? 'border-pass/40 bg-passsoft/60' : 'border-fail/40 bg-failsoft/70'}`}>
                      <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-white ${r.passed ? 'bg-pass' : 'bg-fail'}`}><Icon name={r.passed ? 'check' : 'x'} className="h-3.5 w-3.5" /></span>
                      <span className="min-w-0 flex-1">
                        <span className="block font-semibold">{r.scenario.name}</span>
                        <span className="text-xs text-graphite">{r.passed ? `Safe · min TTC ${r.min_ttc_s.toFixed(2)} s` : `Impact at ${r.impact_speed_kph.toFixed(0)} km/h`}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
