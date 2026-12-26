import type { Outcome, SimResult, SimSample, SimulationPreview } from '../types'

export const outcomeName: Record<Outcome, string> = {
  stopped: 'Stopped before contact', speed_matched: 'Matched target speed', non_closing: 'No closing motion',
  cleared: 'Crossing cleared', horizon: 'Inconclusive · time limit', collision: 'Collision',
}

export function fmt(value: number | null, unit = '', precision = 2) {
  return value === null ? '—' : value.toFixed(precision) + (unit ? ' ' + unit : '')
}

/** Use the same interpolated position and speed at the cursor in every view.
 * Commands are discrete and pressure can jump when the configured rise time is zero.
 */
export function replaySample(r: SimulationPreview, time: number): SimSample {
  const samples = r.samples
  let lo = 0, hi = samples.length - 1
  while (lo < hi) {
    const mid = Math.ceil((lo + hi) / 2)
    if (samples[mid].t <= time) lo = mid
    else hi = mid - 1
  }
  const a = samples[lo], b = samples[lo + 1]
  if (!b || time <= a.t) return a
  const f = (time - a.t) / (b.t - a.t)
  const lerp = (p: number, q: number) => p + (q - p) * f
  const ego = lerp(a.ego_kph, b.ego_kph), lead = lerp(a.obstacle_kph, b.obstacle_kph)
  const gap = lerp(a.gap_m, b.gap_m)
  const ramp = r.scenario.pressure_rise_s > 0 && a.t >= (r.metrics.brake_onset_s ?? Infinity)
  const force = ramp ? lerp(a.brake_force_n, b.brake_force_n) : a.brake_force_n
  return {
    ...a, t: time, gap_m: gap, ego_kph: ego, obstacle_kph: lead,
    ego_x_m: lerp(a.ego_x_m, b.ego_x_m), obstacle_x_m: lerp(a.obstacle_x_m, b.obstacle_x_m),
    lateral_m: a.lateral_m === null || b.lateral_m === null ? null : lerp(a.lateral_m, b.lateral_m),
    ttc_s: a.target_in_path && ego > lead ? Math.min(99, gap * 3.6 / (ego - lead)) : 99,
    pressure: r.scenario.pressure_rise_s > 0 ? lerp(a.pressure, b.pressure) : a.pressure,
    brake_force_n: force, braking: force > 0,
    acceleration_mps2: ramp ? lerp(a.acceleration_mps2, b.acceleration_mps2) : a.acceleration_mps2,
  }
}

type ReplayProps = { r: SimResult; now: number; onSeek: (t: number) => void }

export function StoryTimeline({ r, now, onSeek }: ReplayProps) {
  const m = r.metrics
  const events: [string, number | null][] = [
    ['Detection', m.detection_s], ['Warning', m.warning_s], ['Partial request', m.partial_request_s],
    ['Emergency request', m.emergency_request_s], ['Brake force onset', m.brake_onset_s], [outcomeName[r.outcome], m.duration_s],
  ]
  return <div className="flex flex-wrap gap-2" aria-label="Replay events">
    {events.filter((e): e is [string, number] => e[1] !== null).sort((a, b) => a[1] - b[1]).map(([label, t]) =>
      <button key={label} onClick={() => onSeek(t)} className={'rounded-lg border px-2 py-1.5 text-left text-xs transition ' +
        (t <= now ? 'border-trace/30 bg-code-soft text-code' : 'border-rule bg-white text-graphite')}>
        {label}<strong translate="no" className="readout block">{fmt(t, 's', 3)}</strong>
      </button>)}
  </div>
}

const series: { name: string; unit: string; color: string; read: (s: SimSample) => number }[] = [
  { name: 'Ego speed', unit: 'km/h', color: '#2456D6', read: s => s.ego_kph },
  { name: 'Deceleration', unit: 'm/s²', color: '#C05621', read: s => -s.acceleration_mps2 },
  { name: 'Longitudinal gap', unit: 'm', color: '#087563', read: s => s.gap_m },
]

/** Aligned time axes, with the same replay cursor and recorded events on all plots. */
export function MotionPlots({ r, now, onSeek }: ReplayProps) {
  const end = r.metrics.duration_s
  if (!end) return <p className="text-sm text-graphite">The outcome was determined at the initial observation.</p>
  const left = 54, width = 526
  const x = (time: number) => left + width * time / end
  const points = r.samples
  const sample = replaySample(r, now)
  return <section className="space-y-2 rounded-xl border border-rule bg-white p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-display font-bold">Motion over time</h3>
      <div className="flex flex-wrap gap-3 text-xs text-graphite">
        {r.metrics.partial_request_s !== null && <span className="text-[#945900]">● Partial request</span>}
        {r.metrics.emergency_request_s !== null && <span className="text-fail">● Emergency request</span>}
        <strong translate="no" className="readout">{fmt(now, 's')}</strong>
      </div>
    </div>
    {series.map(({ name, unit, read, color }) => {
      const values = points.map(read)
      const hi = Math.max(1, ...values), lo = Math.min(0, ...values)
      const y = (value: number) => 81 - 66 * (value - lo) / (hi - lo)
      return <div key={name}>
        <div className="flex justify-between text-xs font-semibold" style={{color}}><span>{name}</span><span translate="no" className="readout">{fmt(read(sample), unit)}</span></div>
        <svg viewBox="0 0 600 105" className="w-full cursor-crosshair" role="img" aria-label={name + ' over time in ' + unit}
          onClick={e => {
            const box = e.currentTarget.getBoundingClientRect()
            onSeek(end * Math.max(0, Math.min(1, ((e.clientX - box.left) * 600 / box.width - left) / width)))
          }}>
          {[lo, (hi + lo) / 2, hi].map(n => <g key={n}>
            <line x1={left} x2={left + width} y1={y(n)} y2={y(n)} stroke="#DFE7F1" />
            <text x={left-6} y={y(n)+4} textAnchor="end" fontSize="11" fill="#55637A">{n.toFixed(1)}</text>
          </g>)}
          {[0, 1, 2, 3, 4].map(k => <text key={k} x={x(end*k/4)} y={99} fontSize="11" textAnchor="middle" fill="#55637A">{fmt(end*k/4, 's', end < 1 ? 2 : 1)}</text>)}
          <polyline points={points.map((p,i) => x(p.t).toFixed(2)+','+y(values[i]).toFixed(2)).join(' ')} stroke={color} strokeWidth={2} fill="none" />
          {[r.metrics.partial_request_s, r.metrics.emergency_request_s].map((t,i) => t === null ? null :
            <line key={i} x1={x(t)} x2={x(t)} y1={8} y2={81} stroke={i ? '#C83A2B' : '#D98714'} strokeDasharray="4 3" strokeWidth={2}/>)}
          <line x1={x(now)} x2={x(now)} y1={8} y2={81} stroke="#0F1B2E"/>
          <circle cx={x(sample.t)} cy={y(read(sample))} r={3.5} fill={color}/>
        </svg>
      </div>
    })}
    <p className="text-xs text-graphite">Select a point on a chart to seek. Deceleration is negative when the car accelerates.</p>
  </section>
}

export function DistanceBudget({ r }: { r: SimResult }) {
  const m = r.metrics
  const entries = [
    ['Initial speed', fmt(m.initial_speed_kph, 'km/h', 1) + ' · ' + fmt(m.initial_speed_mps, 'm/s')],
    ['TTC at detection', fmt(m.detection_ttc_s, 's')], ['First AEB request', fmt(r.brake_start_s, 's', 3)],
    ['Brake response', fmt(m.brake_response_s, 's', 3)], ['Peak deceleration', fmt(m.peak_decel_mps2, 'm/s²')],
    ['Peak / available force', fmt(m.peak_brake_force_n, '', 0) + ' / ' + fmt(m.available_brake_force_n, 'N', 0)],
    ['Distance travelled', fmt(m.distance_m, 'm')], ['Braking distance', fmt(m.braking_distance_m, 'm')],
    ['Distance to standstill', fmt(m.stopping_distance_m, 'm')], ['Time to standstill', fmt(m.stopping_time_s, 's')],
    ['Minimum gap', fmt(m.min_gap_m, 'm')], ['Final gap', fmt(m.remaining_gap_m, 'm')],
    ['Final ego speed', fmt(m.final_speed_kph, 'km/h')], ['Relative impact', fmt(r.collided ? r.impact_speed_kph : null, 'km/h')],
    ['Impact without AEB', fmt(m.baseline_collision ? m.baseline_impact_kph : null, 'km/h')],
    ['Impact reduction', fmt(m.effectiveness_pct, '%', 1)],
  ]
  const before = m.distance_m - m.braking_distance_m
  return <section className="rounded-xl border border-rule bg-white p-4">
    <h3 className="font-display font-bold">Distance and intervention</h3>
    <div className="mt-3 flex h-2 overflow-hidden rounded bg-mist">
      {m.distance_m > 0 && <><div className="bg-trace" style={{width: 100*before/m.distance_m+'%'}}/><div className="flex-1 bg-[#DC721D]"/></>}
    </div>
    <div translate="no" className="mt-1 flex justify-between text-xs font-semibold"><span className="text-trace">Before force · {fmt(before,'m')}</span><span className="text-[#945000]">Under braking · {fmt(m.braking_distance_m,'m')}</span></div>
    <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 xl:grid-cols-3">
      {entries.map(([label,value]) => <div key={label} className="border-t border-rule/60 pt-2">
        <dt className="text-xs text-graphite">{label}</dt><dd translate="no" className="readout text-sm font-bold">{value}</dd>
      </div>)}
    </dl>
    <p className="mt-3 text-xs text-graphite">Impact reduction compares relative speed at contact with unbraked cruise. A dash means the event did not occur or the quantity is undefined.</p>
  </section>
}
