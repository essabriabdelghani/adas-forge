import type { Scenario, SimResult } from '../types'
import { Icon, type IconName } from './ui/Icon'

/**
 * Explains one simulator run in plain language. Every number is read from `SimResult`
 * (samples, brake_start_s, scenario). The only derived quantity is the textbook braking distance
 * v²/(2a) at the moment the brakes bite, which is exactly the kinematics the 1D simulator uses.
 */
const KPH = 1 / 3.6

function gapAt(r: SimResult, t: number) {
  const s = r.samples
  if (!s.length) return 0
  if (t <= s[0].t) return s[0].gap_m
  for (let i = 1; i < s.length; i++) {
    if (s[i].t >= t) { const a = s[i - 1], b = s[i], f = (t - a.t) / Math.max(1e-6, b.t - a.t); return a.gap_m + (b.gap_m - a.gap_m) * f }
  }
  return s[s.length - 1].gap_m
}

export interface Story {
  g0: number; tEnd: number
  see: number | null; cmd: number | null; bite: number | null
  gapSee: number; gapCmd: number; gapBite: number
  vBite: number; closeBite: number; needed: number | null; margin: number | null
}

export function buildStory(r: SimResult): Story {
  const s = r.samples, sc = r.scenario
  const g0 = s[0]?.gap_m ?? sc.obstacle_distance_m
  const tEnd = s[s.length - 1]?.t ?? 0
  const cmd = r.brake_start_s
  // The simulator decides at `cmd` on a measurement taken one sensing latency earlier
  // (at least one 10 ms step): that is the moment the danger really appeared.
  const see = cmd !== null ? Math.max(0, cmd - Math.max(0.01, sc.sensor_latency_s)) : (s.find((x) => x.ttc_s < sc.ttc_threshold_s)?.t ?? null)
  const biteS = s.find((x) => x.braking) ?? null
  const bite = biteS?.t ?? null
  const gapSee = see !== null ? gapAt(r, see) : g0
  const gapCmd = cmd !== null ? gapAt(r, cmd) : gapSee
  const gapBite = biteS ? biteS.gap_m : 0
  const vBite = biteS ? biteS.ego_kph : 0
  const closeBite = biteS ? Math.max(0, (biteS.ego_kph - biteS.obstacle_kph) * KPH) : 0
  const needed = biteS ? (closeBite * closeBite) / (2 * sc.brake_decel_mps2) : null
  const margin = needed !== null ? gapBite - needed : null
  return { g0, tEnd, see, cmd, bite, gapSee, gapCmd, gapBite, vBite, closeBite, needed, margin }
}

/* ---------- 1. The story in four moments ---------- */
export function StoryTimeline({ r, now, onSeek }: { r: SimResult; now: number; onSeek: (t: number) => void }) {
  const st = buildStory(r), sc = r.scenario
  const T = Math.max(st.tEnd, 0.1)
  const pct = (t: number) => `${Math.min(100, Math.max(0, (t / T) * 100))}%`
  const moments: { t: number | null; icon: IconName; title: string; detail: string; color: string }[] = [
    { t: st.see, icon: 'radar', title: 'Danger detected', detail: st.see !== null ? `TTC < ${sc.ttc_threshold_s} s · ${st.gapSee.toFixed(1)} m left` : 'TTC never reached the threshold', color: '#F2A516' },
    { t: st.cmd, icon: 'cpu', title: 'AEB decides', detail: st.cmd !== null ? `after ${sc.sensor_latency_s} s sensing latency` : 'no braking needed', color: '#F2A516' },
    { t: st.bite, icon: 'zap', title: 'Brakes bite', detail: st.bite !== null ? `after ${sc.actuation_delay_s} s actuation · ${st.gapBite.toFixed(1)} m left` : r.collided ? 'too late: impact first' : '—', color: '#FF5A47' },
    { t: st.tEnd, icon: r.collided ? 'alert' : 'check', title: r.collided ? `Impact ${r.impact_speed_kph.toFixed(0)} km/h` : 'Safe', detail: r.collided ? 'the gap ran out' : `${sc.obstacle_speed_kph > 0 ? 'matched speed' : 'stopped'} with ${(r.samples[r.samples.length - 1]?.gap_m ?? 0).toFixed(1)} m to spare`, color: r.collided ? '#C83A2B' : '#16855F' },
  ]
  const phases = [
    { from: 0, to: st.see ?? T, label: 'cruising', cls: 'bg-code/25' },
    ...(st.see !== null && st.cmd !== null ? [{ from: st.see, to: st.cmd, label: 'latency', cls: 'bg-signal/50' }] : []),
    ...(st.cmd !== null ? [{ from: st.cmd, to: st.bite ?? T, label: 'actuation', cls: 'bg-signal/80' }] : []),
    ...(st.bite !== null ? [{ from: st.bite, to: T, label: 'braking', cls: 'bg-fail/60' }] : []),
  ]

  return (
    <section className="rounded-xl border border-rule/80 bg-white p-4">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="flex items-center gap-2 font-display font-bold"><Icon name="clock" className="h-4 w-4 text-graphite" />What happened, moment by moment</h3>
        <p className="text-xs text-graphite">Click a moment to jump the replay there</p>
      </div>
      {/* Phase bar with live playhead */}
      <div className="relative h-3 overflow-hidden rounded-full bg-mist" aria-hidden>
        {phases.map((p) => <span key={p.label} className={`absolute inset-y-0 ${p.cls}`} style={{ left: pct(p.from), width: `calc(${pct(p.to)} - ${pct(p.from)})` }} />)}
        <span className="absolute inset-y-0 left-0 bg-ink/10" style={{ width: pct(now) }} />
        <span className="absolute -top-0.5 h-4 w-1 rounded-full bg-ink shadow" style={{ left: `calc(${pct(now)} - 2px)` }} />
      </div>
      <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-graphite">
        {phases.map((p) => <span key={p.label} className="flex items-center gap-1.5"><span className={`h-2 w-3 rounded-sm ${p.cls}`} />{p.label} {(p.to - p.from).toFixed(2)} s</span>)}
      </div>
      <ol className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {moments.map((m) => {
          const reached = m.t !== null && now >= m.t - 1e-3
          return (
            <li key={m.title}>
              <button disabled={m.t === null} onClick={() => m.t !== null && onSeek(m.t)}
                className={`group flex h-full w-full gap-2.5 rounded-lg border p-2.5 text-left transition ${reached ? 'border-ink/20 bg-white shadow-card' : 'border-dashed border-rule bg-mist/40'} enabled:hover:-translate-y-0.5 disabled:cursor-default disabled:opacity-60`}>
                <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full text-white transition" style={{ background: reached ? m.color : '#CBD5E1' }}><Icon name={m.icon} className="h-3.5 w-3.5" /></span>
                <span className="min-w-0">
                  <span className="readout block text-[11px] font-semibold text-graphite">{m.t !== null ? `t = ${m.t.toFixed(2)} s` : '—'}</span>
                  <span className="block text-sm font-semibold leading-tight">{m.title}</span>
                  <span className="block text-xs text-graphite">{m.detail}</span>
                </span>
              </button>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

/* ---------- 2. Distance budget + plain-language verdict + one-click experiments ---------- */
export function DistanceBudget({ r, onTry }: { r: SimResult; onTry: (patch: Partial<Scenario>) => void }) {
  const st = buildStory(r), sc = r.scenario
  const cruise = Math.max(0, st.g0 - st.gapSee), latency = Math.max(0, st.gapSee - st.gapCmd), actuation = Math.max(0, st.gapCmd - st.gapBite)
  const needed = st.needed ?? 0
  const short = st.margin !== null && st.margin < 0 ? -st.margin : 0
  const total = Math.max(st.g0 + short, 1)
  const w = (m: number) => `${(m / total) * 100}%`
  const noAction = st.see === null
  const segments = noAction
    ? [{ m: st.g0, label: 'never needed', cls: 'bg-pass/30' }]
    : [
        { m: cruise, label: 'before danger', cls: 'bg-code/25' },
        { m: latency + actuation, label: 'reaction delay', cls: 'bg-signal' },
        { m: Math.min(needed, Math.max(0, st.gapBite)), label: 'braking', cls: short ? 'bg-fail' : 'bg-[#E9965A]' },
        ...(st.margin !== null && st.margin > 0 ? [{ m: st.margin, label: 'margin', cls: 'bg-pass' }] : []),
      ]

  const speed = sc.ego_speed_kph, target = sc.obstacle_speed_kph
  const story = noAction
    ? `The target never came close enough for the AEB to act: the time-to-collision always stayed above ${sc.ttc_threshold_s} s.`
    : st.bite === null
      ? `The danger was detected at ${st.gapSee.toFixed(1)} m, but the collision happened before the brakes could engage.`
      : `Driving at ${speed} km/h towards a ${target ? `car at ${target} km/h` : 'stopped car'}, the AEB saw the danger at ${st.gapSee.toFixed(1)} m. ` +
        `During the ${(sc.sensor_latency_s + sc.actuation_delay_s).toFixed(2)} s reaction delay the car covered another ${(latency + actuation).toFixed(1)} m, ` +
        `so the brakes bit with ${st.gapBite.toFixed(1)} m left. At ${sc.brake_decel_mps2} m/s² it needs ≈${needed.toFixed(1)} m to cancel a ${(st.closeBite / KPH).toFixed(0)} km/h closing speed — ` +
        (short ? `${short.toFixed(1)} m too many.` : `so it stops with ≈${(st.margin ?? 0).toFixed(1)} m to spare.`)

  const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, +v.toFixed(2)))
  const tries: { label: string; hint: string; patch: Partial<Scenario>; icon: IconName }[] = [
    { label: 'Brake earlier', hint: `threshold ${sc.ttc_threshold_s} → ${clamp(sc.ttc_threshold_s + 0.4, 0.5, 3)} s`, patch: { ttc_threshold_s: clamp(sc.ttc_threshold_s + 0.4, 0.5, 3) }, icon: 'radar' },
    { label: 'Stronger brakes', hint: `${sc.brake_decel_mps2} → ${clamp(sc.brake_decel_mps2 + 1.5, 2, 10)} m/s²`, patch: { brake_decel_mps2: clamp(sc.brake_decel_mps2 + 1.5, 2, 10) }, icon: 'zap' },
    { label: 'Drive slower', hint: `${speed} → ${clamp(speed - 15, 10, 130)} km/h`, patch: { ego_speed_kph: clamp(speed - 15, 10, 130) }, icon: 'car' },
    { label: 'Faster reactions', hint: `delays ÷ 2`, patch: { sensor_latency_s: clamp(sc.sensor_latency_s / 2, 0, 1), actuation_delay_s: clamp(sc.actuation_delay_s / 2, 0, 1) }, icon: 'cpu' },
  ]

  return (
    <section className={`rounded-xl border-2 p-4 ${r.collided ? 'border-fail/30 bg-failsoft/40' : 'border-pass/30 bg-passsoft/40'}`}>
      <h3 className="flex items-center gap-2 font-display font-bold"><Icon name="gauge" className="h-4 w-4 text-graphite" />Was there enough room to stop?</h3>
      <p className="mt-0.5 text-xs text-graphite">The initial gap of {st.g0.toFixed(0)} m, split by what consumed it.</p>

      <div className="relative mt-4">
        <div className="flex h-9 overflow-hidden rounded-lg bg-white ring-1 ring-rule">
          {segments.map((s) => s.m > 0.05 && (
            <span key={s.label} className={`flex items-center justify-center overflow-hidden whitespace-nowrap border-r border-white/70 text-[11px] font-semibold text-ink/80 transition-all duration-500 ${s.cls}`} style={{ width: w(s.m) }} title={`${s.label}: ${s.m.toFixed(1)} m`}>
              {s.m / total > 0.09 ? `${s.m.toFixed(1)} m` : ''}
            </span>
          ))}
          {short > 0 && <span className="flex items-center justify-center bg-[repeating-linear-gradient(135deg,#C83A2B_0_6px,#E6685A_6px_12px)] text-[11px] font-bold text-white transition-all duration-500" style={{ width: w(short) }}>{short / total > 0.08 ? `−${short.toFixed(1)} m` : ''}</span>}
        </div>
        {/* The target's bumper */}
        <span className="absolute -top-2 bottom-[-8px] w-0.5 bg-ink" style={{ left: w(st.g0) }} aria-hidden />
        <span className="absolute -top-6 -translate-x-1/2 whitespace-nowrap rounded bg-ink px-1.5 py-0.5 text-[10px] font-semibold text-white" style={{ left: w(st.g0) }}>target</span>
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-graphite">
        {segments.map((s) => <span key={s.label} className="flex items-center gap-1.5"><span className={`h-2.5 w-2.5 rounded-sm ${s.cls}`} />{s.label} <strong className="readout text-ink">{s.m.toFixed(1)} m</strong></span>)}
        {short > 0 && <span className="flex items-center gap-1.5 font-semibold text-fail"><span className="h-2.5 w-2.5 rounded-sm bg-fail" />missing {short.toFixed(1)} m → impact</span>}
      </div>

      <p className="mt-4 rounded-lg bg-white/80 p-3 text-sm leading-relaxed ring-1 ring-rule/70">
        <span className={`mr-1.5 font-semibold ${r.collided ? 'text-fail' : 'text-pass'}`}>{r.collided ? 'Why it crashes:' : 'Why it is safe:'}</span>{story}
      </p>

      <div className="mt-4">
        <p className="eyebrow mb-2 text-graphite">{r.collided ? 'Try a fix — one click, instant result' : 'Experiment — what changes the margin?'}</p>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
          {tries.map((t) => (
            <button key={t.label} onClick={() => onTry(t.patch)} className="group flex items-center gap-2.5 rounded-lg border border-rule bg-white px-3 py-2 text-left text-sm transition hover:-translate-y-0.5 hover:border-ink/40 hover:shadow-card">
              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-mist text-graphite transition group-hover:bg-ink group-hover:text-white"><Icon name={t.icon} className="h-3.5 w-3.5" /></span>
              <span className="min-w-0"><span className="block font-semibold leading-tight">{t.label}</span><span className="readout block text-[11px] text-graphite">{t.hint}</span></span>
            </button>
          ))}
        </div>
      </div>
    </section>
  )
}
