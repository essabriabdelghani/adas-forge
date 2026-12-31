import { useEffect, useState } from 'react'
import { api } from '../api'
import type { RiskCell, RiskMap, Scenario } from '../types'
import { Icon } from './ui/Icon'
import { Segmented } from './ui/Segmented'

const DEFAULT_PARAMS = { ttc_threshold_s: 1.6, sensor_latency_s: 0.1, actuation_delay_s: 0.15, pressure_rise_s: 0.2, brake_decel_mps2: 8 }
const W = 680, H = 350, L = 52, R = 12, T = 16, B = 44
const GAP_MIN = 5, GAP_MAX = 155

/** Carte de risque de l'agent adversaire : où le système échoue-t-il ? Un clic sur une cellule ouvre le scénario dans le simulateur. */
export function RiskMapPanel({ params, onPick }: { params?: Record<string, number>; onPick: (s: Partial<Scenario>) => void }) {
  const [obs, setObs] = useState(0)
  const [map, setMap] = useState<RiskMap | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [hover, setHover] = useState<RiskCell | null>(null)
  const p = params && Object.keys(params).length ? params : DEFAULT_PARAMS

  useEffect(() => {
    let live = true
    setErr(null); setHover(null); setMap(null)
    const t = setTimeout(() => api.adversary(p, obs).then(data => { if (live) setMap(data) })
      .catch((e) => { if (live) setErr(e.message) }), 200)
    return () => { live = false; clearTimeout(t) }
  }, [JSON.stringify(p), obs])

  if (!map) return <div className="p-5">{err ? <p className="text-sm text-fail">{err}</p> : <div className="skeleton h-80" />}</div>
  const egos = [...new Set(map.cells.map((c) => c.ego_kph))].sort((a, b) => b - a)
  const plotW = W - L - R, plotH = H - T - B
  const x = (g: number) => L + ((g - GAP_MIN) / (GAP_MAX - GAP_MIN)) * plotW
  const rowH = plotH / egos.length, y = (ego: number) => T + egos.indexOf(ego) * rowH
  const unsafe = map.critical_gaps.filter((g) => g.min_safe_gap_m === null).map((g) => g.ego_kph)
  const crashes = map.cells.filter((c) => c.collided).length
  const pct = Math.round((crashes / Math.max(1, map.cells.length)) * 100)
  const pick = (ego: number, gap: number, extra: Partial<Scenario> = {}) =>
    onPick({ ...p, ego_speed_kph: ego, obstacle_distance_m: gap, obstacle_speed_kph: obs, ...extra })

  return (
    <div className="grid gap-5 p-4 sm:p-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,320px)]">
      <div className="min-w-0">
        <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
          <span className="font-semibold">Target vehicle speed</span>
          <Segmented<string> label="Target speed" value={String(obs)} onChange={(v) => setObs(Number(v))} options={[0, 20, 40].map((v) => ({ value: String(v), label: v ? `${v} km/h` : 'Stopped' }))} />
          <span className={`pill ml-auto ${crashes ? 'bg-failsoft text-fail' : 'bg-passsoft text-pass'}`}>{crashes} of {map.cells.length} situations crash ({pct} %)</span>
        </div>
        <div className="relative rounded-xl border border-rule/80 bg-white p-2">
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Risk map: ego speed against initial gap" onMouseLeave={() => setHover(null)}>
            {map.cells.map((c) => {
              const on = hover?.ego_kph === c.ego_kph && hover?.gap_m === c.gap_m
              return (
                <rect key={`${c.ego_kph}-${c.gap_m}`} x={x(c.gap_m - 5)} y={y(c.ego_kph)} width={x(c.gap_m + 5) - x(c.gap_m - 5)} height={rowH}
                  fill={c.outcome === 'horizon' ? '#D98714' : c.collided ? '#C83A2B' : '#16855F'} opacity={c.collided ? 0.28 + 0.72 * Math.min(c.impact_kph / 100, 1) : 0.14 + 0.12 * Math.min(c.min_ttc_s / 3, 1)}
                  stroke={on ? '#0F1B2E' : '#FFFFFF'} strokeWidth={on ? 2 : 1} className="cursor-pointer" onMouseEnter={() => setHover(c)} onClick={() => pick(c.ego_kph, c.gap_m, c.scenario)}>
                  <title>{`${c.ego_kph} km/h, gap ${c.gap_m} m: ${c.outcome === "horizon" ? "Time limit" : c.collided ? `collision at ${c.impact_kph.toFixed(0)} km/h` : c.outcome === "non_closing" ? "No closing" : `No contact (min TTC ${c.min_ttc_s.toFixed(2)} s)`}`}</title>
                </rect>
              )
            })}
            <polyline fill="none" stroke="#0F1B2E" strokeWidth="2.5" points={map.critical_gaps.filter((g) => g.min_safe_gap_m !== null)
              .map((g) => `${x(Math.min(g.min_safe_gap_m!, GAP_MAX))},${y(g.ego_kph) + rowH / 2}`).join(' ')} />
            <polyline fill="none" stroke="#0F1B2E" strokeWidth="1.6" strokeDasharray="5 4" points={map.critical_gaps
              .map((g) => `${x(Math.min(g.ideal_gap_m, GAP_MAX))},${y(g.ego_kph) + rowH / 2}`).join(' ')} />
            {egos.map((e) => <text key={e} x={L - 8} y={y(e) + rowH / 2 + 3.5} textAnchor="end" fontSize="10.5" fill="#55637A">{e}</text>)}
            {[10, 50, 100, 150].map((g) => <text key={g} x={x(g)} y={H - B + 16} textAnchor="middle" fontSize="10.5" fill="#55637A">{g} m</text>)}
            <text x={L + plotW / 2} y={H - 6} textAnchor="middle" fontSize="11" fontWeight="600" fill="#0F1B2E">Initial gap to the target →</text>
            <text transform={`translate(13 ${T + plotH / 2}) rotate(-90)`} textAnchor="middle" fontSize="11" fontWeight="600" fill="#0F1B2E">Your speed (km/h) →</text>
          </svg>
          <div className="pointer-events-none absolute right-4 top-4 min-w-[170px] rounded-lg bg-ink/90 px-3 py-2 text-xs text-white shadow-lift" aria-live="polite">
            {hover ? (
              <>
                <p className="readout font-semibold">{hover.ego_kph} km/h · gap {hover.gap_m} m</p>
                <p className={hover.collided ? 'text-[#FFB4AA]' : 'text-[#8FE5C6]'}>{hover.outcome === 'horizon' ? 'Inconclusive' : hover.outcome === 'non_closing' ? 'No closing motion' : hover.collided ? `Collision at ${hover.impact_kph.toFixed(0)} km/h` : `No contact · min TTC ${hover.min_ttc_s.toFixed(2)} s`}</p>
                <p className="mt-0.5 text-white/60">click to open in the simulator</p>
              </>
            ) : <p className="text-white/70">Hover a cell · click to simulate it</p>}
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-graphite">
          <span className="flex items-center gap-2">No contact <span className="h-2.5 w-20 rounded-full" style={{ background: 'linear-gradient(90deg, rgba(22,133,95,.18), rgba(22,133,95,.32))' }} /></span>
          <span className="flex items-center gap-2">Collision, harder impact → <span className="h-2.5 w-20 rounded-full" style={{ background: 'linear-gradient(90deg, rgba(200,58,43,.3), rgba(200,58,43,1))' }} /></span>
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-6 bg-ink" />Estimated gap for immediate intervention</span>
          <span className="flex items-center gap-1.5"><span className="w-6 border-t-2 border-dashed border-ink" />Physical limit with instant braking</span>
        </div>
        {unsafe.length > 0 && <p className="mt-3 flex gap-2.5 rounded-xl border border-signal/60 bg-signalsoft p-3 text-sm"><Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0 text-[#9A6500]" /><span>At {unsafe.join(', ')} km/h the model could not avoid contact within the TTC intervention window.</span></p>}
      </div>

      <div>
        <h3 className="mb-1 flex items-center gap-2 font-display font-bold"><Icon name="target" className="h-4 w-4 text-code" /> Worst scenarios found</h3>
        <p className="mb-3 text-sm text-graphite">The adversary agent searched this space for the hardest impacts.</p>
        {!map.worst.length && <p className="rounded-xl border border-pass/40 bg-passsoft p-3 text-sm text-pass">No failing scenario found in the sampled space.</p>}
        <ol className="space-y-2 text-sm">
          {map.worst.map((w, i) => (
            <li key={w.scenario.id} className="rounded-xl border border-rule/80 bg-white p-3">
              <div className="flex items-center gap-2">
                <span className="grid h-6 w-6 place-items-center rounded-full bg-failsoft text-xs font-bold text-fail">{i + 1}</span>
                <p className="font-semibold">Impact at <span className="readout text-fail">{w.impact_speed_kph.toFixed(0)} km/h</span></p>
              </div>
              <p className="mt-1 text-graphite">You {w.scenario.ego_speed_kph} km/h · target {w.scenario.obstacle_speed_kph} km/h · gap {w.scenario.obstacle_distance_m} m</p>
              <button className="btn-quiet mt-2 !px-2.5 !py-1 text-xs" onClick={() => pick(w.scenario.ego_speed_kph, w.scenario.obstacle_distance_m, w.scenario)}><Icon name="play" className="h-3 w-3" /> Watch it in the simulator</button>
            </li>
          ))}
        </ol>
      </div>
    </div>
  )
}
