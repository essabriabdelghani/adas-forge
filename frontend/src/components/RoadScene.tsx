import { useEffect, useMemo, useRef, useState } from 'react'
import type { SimulationPreview } from '../types'
import { Icon } from './ui/Icon'
import { outcomeName, replaySample } from './SimExplainer'

/**
 * Animated replay of one simulator run. Nothing here is invented: positions, speeds, TTC and braking
 * come from `SimResult.samples` (the deterministic 1D AEB model of the judge), interpolated in time.
 */
const PHASE = {
  monitoring: { label: 'Monitoring', color: '#3BE0F0', help: 'Checking range and relative speed.' },
  warning: { label: 'Warning', color: '#F2A516', help: 'Predicted time to contact is below the warning threshold.' },
  partial: { label: 'Partial request', color: '#F2A516', help: 'The controller has requested partial pressure.' },
  emergency: { label: 'Emergency request', color: '#FF8174', help: 'Force follows the delayed pressure ramp.' },
  impact: { label: 'Collision', color: '#FF8174', help: 'Relative impact speed at first contact.' },
  resolved: { label: 'No contact', color: '#3DD6A0', help: 'The simulated conflict has ended.' },
  limit: { label: 'Inconclusive', color: '#F2A516', help: 'Check the time limit and calculation results.' },
}

const H = 230, X0 = 170, LANE = 152, CAR_L = 66, CAR_W = 30

function Car({ x, y, body, brake, ego }: { x: number; y: number; body: string; brake?: boolean; ego?: boolean }) {
  // Top-down car facing right; (x, y) = centre of its front bumper.
  const l = x - CAR_L
  return (
    <g>
      {brake && <ellipse cx={l - 4} cy={y} rx={26} ry={22} fill="#FF3B2F" opacity=".28" />}
      <rect x={l} y={y - CAR_W / 2} width={CAR_L} height={CAR_W} rx={9} fill={body} />
      <rect x={l + CAR_L - 24} y={y - CAR_W / 2 + 4} width={11} height={CAR_W - 8} rx={3} fill="#0B1222" opacity=".85" />
      <rect x={l + 9} y={y - CAR_W / 2 + 5} width={8} height={CAR_W - 10} rx={3} fill="#0B1222" opacity=".7" />
      <rect x={l + 20} y={y - CAR_W / 2 + 3} width={CAR_L - 46} height={CAR_W - 6} rx={4} fill="#000" opacity=".08" />
      <rect x={l - 1} y={y - CAR_W / 2 + 2} width={3} height={7} rx={1} fill={brake ? '#FF3B2F' : '#7A1E18'} />
      <rect x={l - 1} y={y + CAR_W / 2 - 9} width={3} height={7} rx={1} fill={brake ? '#FF3B2F' : '#7A1E18'} />
      {ego && <><rect x={x - 2} y={y - CAR_W / 2 + 2} width={3} height={6} rx={1} fill="#FFF4C2" /><rect x={x - 2} y={y + CAR_W / 2 - 8} width={3} height={6} rx={1} fill="#FFF4C2" /></>}
    </g>
  )
}

export function RoadScene({ result, autoPlay = true, loop = false, onTime, compact = false, seek }:
  { result: SimulationPreview; autoPlay?: boolean; loop?: boolean; onTime?: (t: number) => void; compact?: boolean; seek?: { t: number; n: number } }) {
  const s = result.samples
  const tEnd = s.length ? s[s.length - 1].t : 0
  const thr = result.scenario.ttc_threshold_s
  const reduced = useMemo(() => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches, [])
  const [t, setT] = useState(0)
  const [playing, setPlaying] = useState(tEnd > 0 && autoPlay && !reduced)
  const [speed, setSpeed] = useState(1)
  const tRef = useRef(0)

  useEffect(() => { tRef.current = 0; setT(0); setPlaying(tEnd > 0 && autoPlay && !reduced) }, [result, tEnd, autoPlay, reduced])
  // External jump (e.g. a click on a moment of the story timeline): go there and pause.
  useEffect(() => { if (seek) { tRef.current = seek.t; setT(seek.t); setPlaying(false) } }, [seek])
  useEffect(() => { onTime?.(Math.min(t, tEnd)) }, [t, tEnd, onTime])
  useEffect(() => {
    if (!playing || !s.length) return
    let raf = 0, last = performance.now()
    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000); last = now
      let next = tRef.current + dt * speed
      if (next > tEnd + 1.6) {
        if (loop) next = 0
        else { tRef.current = tEnd; setT(tEnd); setPlaying(false); return }
      }
      tRef.current = next; setT(next)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing, speed, loop, tEnd, s.length])

  if (!s.length) return null
  const W = compact ? 640 : 900 // compact = narrower world, so the cars stay readable in a half-width column
  const tc = Math.min(t, tEnd)
  const a = replaySample(result, tc)
  const { gap_m: gap, ego_kph: ego, obstacle_kph: obsV, ttc_s: ttc, ego_x_m: dist } = a
  const crossing = result.scenario.target === 'pedestrian'
  const lateral = a.lateral_m ?? 0
  const atEnd = t >= tEnd - 1e-6
  const phase = atEnd ? (result.collided ? 'impact' : result.passed ? 'resolved' : 'limit') : a.phase
  const P = PHASE[phase]

  const g0 = Math.max(12, ...s.map(sample => sample.gap_m))
  const ppm = (W - 110 - X0) / g0
  const ox = X0 + gap * ppm + CAR_L
  const close = gap * ppm < 92
  const period = 9 * ppm, off = (dist * ppm) % period
  const dashes = Array.from({ length: Math.ceil(W / period) + 2 }, (_, k) => k * period - off)
  const posts = Array.from({ length: Math.ceil(W / (10 * ppm)) + 2 }, (_, k) => k * 10 * ppm - ((dist * ppm) % (10 * ppm)))
  const ttcShown = !a.target_in_path || ego <= obsV ? '—' : ttc >= 99 ? '≥99' : ttc.toFixed(2)
  const ttcPct = Math.min(1, (ttc >= 99 ? 6 : ttc) / 6)

  return (
    <div className="cockpit" translate="no">
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="block w-full" role="img" aria-label={`Simulation replay: ${P.label}`}>
          <defs>
            <linearGradient id="cone" x1="0" x2="1"><stop offset="0" stopColor={P.color} stopOpacity=".55" /><stop offset="1" stopColor={P.color} stopOpacity=".05" /></linearGradient>
            <linearGradient id="road" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#151F38" /><stop offset="1" stopColor="#101830" /></linearGradient>
            <pattern id="grass" width="10" height="10" patternUnits="userSpaceOnUse"><rect width="10" height="10" fill="#0A1121" /><circle cx="2" cy="3" r=".7" fill="#1A2A45" /></pattern>
          </defs>
          <rect width={W} height={H} fill="url(#grass)" />
          <rect x={0} y={46} width={W} height={150} fill="url(#road)" />
          <line x1={0} x2={W} y1={48} y2={48} stroke="#C9D5EA" strokeOpacity=".5" strokeWidth="2" />
          <line x1={0} x2={W} y1={194} y2={194} stroke="#C9D5EA" strokeOpacity=".5" strokeWidth="2" />
          {dashes.map((x, k) => <rect key={k} x={x} y={112} width={period * 0.45} height={3} fill="#C9D5EA" opacity=".35" />)}
          {posts.map((x, k) => <rect key={k} x={x} y={30} width={3} height={10} rx={1} fill="#3A4A6B" />)}
          <text x={14} y={22} fontSize="11" fill="#7F8FAD">posts every 10 m</text>

          {/* Radar / camera field towards the target */}
          {phase !== 'impact' && a.target_in_path && gap <= result.scenario.sensor_range_m &&
            <polygon points={`${X0 + 2},${LANE} ${ox - CAR_L},${LANE - 24} ${ox - CAR_L},${LANE + 24}`} fill="url(#cone)" />}

          {/* Speed streaks behind the ego car */}
          {ego > 1 && [-9, 0, 9].map((dy) => <line key={dy} x1={X0 - CAR_L - 8 - ego * 0.9} x2={X0 - CAR_L - 6} y1={LANE + dy} y2={LANE + dy} stroke="#8DB4FA" strokeOpacity=".35" strokeWidth="2" strokeLinecap="round" />)}

          {crossing ? <g>
            <line x1={ox-CAR_L} x2={ox-CAR_L} y1={50} y2={194} stroke="white" strokeWidth={18} strokeDasharray="5 6" opacity=".3"/>
            <g transform={`translate(${ox-CAR_L},${LANE + Math.max(-90, Math.min(61, lateral * 70 / result.scenario.crossing_width_m))})`}>
              <ellipse rx={11} ry={6} fill="#F2A516"/><circle r={5} fill="#FFDFC3" stroke="#0F1B2E" />
            </g>
          </g> : <Car x={ox} y={LANE} body="#8D9AB2" brake={obsV > 0 && result.scenario.target === 'braking_vehicle' && tc >= result.scenario.lead_brake_s} />}
          <Car x={X0} y={LANE} body="#EAF1FF" brake={a.braking} ego />

          {/* Gap dimension line */}
          {gap > 0.5 && !close && (
            <g>
              <line x1={X0 + 3} x2={ox - CAR_L - 3} y1={LANE + 34} y2={LANE + 34} stroke="#C9D5EA" strokeOpacity=".7" />
              <line x1={X0 + 3} x2={X0 + 3} y1={LANE + 29} y2={LANE + 39} stroke="#C9D5EA" strokeOpacity=".7" />
              <line x1={ox - CAR_L - 3} x2={ox - CAR_L - 3} y1={LANE + 29} y2={LANE + 39} stroke="#C9D5EA" strokeOpacity=".7" />
              <rect x={(X0 + ox - CAR_L) / 2 - 30} y={LANE + 26} width={60} height={16} rx={8} fill="#0A1121" />
              <text x={(X0 + ox - CAR_L) / 2} y={LANE + 38} textAnchor="middle" fontSize="11.5" fontWeight="600" fill="#FFFFFF" fontFamily="JetBrains Mono, monospace">{gap.toFixed(1)} m</text>
            </g>
          )}
          {phase !== 'impact' && <text x={X0 - CAR_L / 2} y={LANE - 22} textAnchor="middle" fontSize="11" fontWeight="600" fill="#C9D5EA">Your car</text>}
          {/* When the cars are close, the target's label moves below the road so the two labels never overlap. */}
          <text x={ox - CAR_L / 2} y={crossing ? 88 : close ? LANE + 58 : LANE - 22} textAnchor="middle" fontSize="11" fontWeight="600" fill="#C9D5EA">
            {crossing ? 'Pedestrian · ' + result.scenario.pedestrian_speed_mps + ' m/s' : 'Lead · ' + obsV.toFixed(0) + ' km/h'}
          </text>

          {phase === 'impact' && (
            <g>
              <circle cx={X0} cy={LANE} r={46} fill="#FF3B2F" opacity=".22" />
              <circle cx={X0} cy={LANE} r={24} fill="#FF3B2F" opacity=".35" />
              <text x={X0} y={LANE - 44} textAnchor="middle" fontSize="15" fontWeight="800" fill="#FFB4AA">IMPACT {result.impact_speed_kph.toFixed(0)} km/h</text>
            </g>
          )}
        </svg>

        <div className="absolute left-3 top-3 flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold backdrop-blur" style={{ borderColor: P.color, color: P.color, background: 'rgba(10,17,33,.75)' }}>
          <span className="h-2 w-2 rounded-full" style={{ background: P.color }} />{atEnd ? outcomeName[result.outcome] : P.label}
        </div>
        {!compact && <p className="absolute right-3 top-3.5 hidden max-w-[300px] text-right text-xs text-cockpit-dim md:block">{P.help}</p>}
        {compact && <p className="absolute bottom-2 right-3 text-[11px] text-cockpit-dim">{P.help}</p>}
      </div>

      <div className={`grid grid-cols-2 gap-px border-t border-cockpit-line bg-cockpit-line ${compact ? 'sm:grid-cols-4' : 'sm:grid-cols-4'}`}>
        {[
          { k: 'Time', v: `${tc.toFixed(2)} s` },
          { k: 'Your speed', v: `${ego.toFixed(0)} km/h` },
          { k: 'Gap', v: `${gap.toFixed(1)} m` },
        ].map((r) => (
          <div key={r.k} className="bg-cockpit px-4 py-2.5">
            <p className="text-[11px] uppercase tracking-wider text-cockpit-dim">{r.k}</p>
            <p className="readout text-lg font-semibold text-white">{r.v}</p>
          </div>
        ))}
        <div className="bg-cockpit px-4 py-2.5">
          <p className="flex justify-between gap-2 whitespace-nowrap text-[11px] uppercase tracking-wider text-cockpit-dim"><span>TTC</span><span className="normal-case">brakes &lt; {thr} s</span></p>
          <p className="readout text-lg font-semibold" style={{ color: ttc < thr ? '#F2A516' : '#FFFFFF' }}>{ttcShown} s</p>
          <div className="relative mt-1 h-1.5 rounded-full bg-cockpit-3">
            <div className="h-full rounded-full transition-[width] duration-75" style={{ width: `${ttcPct * 100}%`, background: ttc < thr ? '#F2A516' : '#3BE0F0' }} />
            <span className="absolute -top-1 h-3.5 w-0.5 bg-white" style={{ left: `${(thr / 6) * 100}%` }} title="Braking threshold" />
          </div>
        </div>
      </div>

      {!compact && <div className="readout flex flex-wrap gap-x-4 gap-y-1 border-t border-cockpit-line px-4 py-2 text-xs text-cockpit-text">
        <span>Ego x {dist.toFixed(1)} m</span><span>Target x {a.obstacle_x_m.toFixed(1)} m</span>
        <span>Pressure {(100*a.pressure).toFixed(0)}%</span><span>{a.brake_force_n.toFixed(0)} N</span>
      </div>}
      {tEnd > 0 && <div className="flex items-center gap-3 border-t border-cockpit-line px-4 py-2.5">
        <button className="btn-ghost-dark !px-2.5 !py-1.5" aria-label={playing ? 'Pause' : 'Play'} onClick={() => { if (!playing && t >= tEnd) { tRef.current = 0; setT(0) } setPlaying((p) => !p) }}>
          <Icon name={playing ? 'pause' : 'play'} />
        </button>
        <button className="btn-ghost-dark !px-2.5 !py-1.5" aria-label="Replay from the start" onClick={() => { tRef.current = 0; setT(0); setPlaying(true) }}><Icon name="replay" /></button>
        <input type="range" aria-label="Replay position" min={0} max={tEnd} step={0.01} value={tc} className="flex-1 !bg-cockpit-3 [accent-color:#3BE0F0]"
          onChange={(e) => { const v = Number(e.target.value); tRef.current = v; setT(v); setPlaying(false) }} />
        <div role="radiogroup" aria-label="Playback speed" className="flex rounded-md border border-cockpit-line p-0.5 text-xs">
          {[0.5, 1].map((v) => (
            <button key={v} role="radio" aria-checked={speed === v} onClick={() => setSpeed(v)} className={`rounded px-2 py-0.5 font-semibold ${speed === v ? 'bg-white/15 text-white' : 'text-cockpit-dim'}`}>{v === 0.5 ? 'slow-mo' : '1×'}</button>
          ))}
        </div>
      </div>}
    </div>
  )
}
