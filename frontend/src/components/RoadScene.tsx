import { useEffect, useMemo, useRef, useState } from 'react'
import type { SimResult } from '../types'
import { Icon } from './ui/Icon'

/**
 * Animated replay of one simulator run. Nothing here is invented: positions, speeds, TTC and braking
 * come from `SimResult.samples` (the deterministic 1D AEB model of the judge), interpolated in time.
 */
type Phase = 'monitoring' | 'triggered' | 'braking' | 'impact' | 'safe'
const PHASE: Record<Phase, { label: string; color: string; help: string }> = {
  monitoring: { label: 'Monitoring', color: '#3BE0F0', help: 'Radar and camera track the vehicle ahead.' },
  triggered: { label: 'TTC below threshold', color: '#F2A516', help: 'Decision taken: latency and actuation delay before the brakes bite.' },
  braking: { label: 'AEB braking', color: '#FF5A47', help: 'Full emergency braking at the required deceleration.' },
  impact: { label: 'Collision', color: '#FF5A47', help: 'The braking started too late for the physics.' },
  safe: { label: 'Collision avoided', color: '#3DD6A0', help: 'The car stopped (or matched speed) before the target.' },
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
  { result: SimResult; autoPlay?: boolean; loop?: boolean; onTime?: (t: number) => void; compact?: boolean; seek?: { t: number; n: number } }) {
  const s = result.samples
  const tEnd = s.length ? s[s.length - 1].t : 0
  const thr = result.scenario.ttc_threshold_s
  const reduced = useMemo(() => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches, [])
  const [t, setT] = useState(0)
  const [playing, setPlaying] = useState(autoPlay && !reduced)
  const [speed, setSpeed] = useState(1)
  const tRef = useRef(0)

  // Distance travelled by the ego car, integrated from the samples (moves the road markings).
  const travelled = useMemo(() => {
    const out = [0]
    for (let i = 1; i < s.length; i++) out.push(out[i - 1] + ((s[i - 1].ego_kph + s[i].ego_kph) / 2 / 3.6) * (s[i].t - s[i - 1].t))
    return out
  }, [s])

  useEffect(() => { tRef.current = 0; setT(0); setPlaying(autoPlay && !reduced) }, [result, autoPlay, reduced])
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
  let i = 0
  { let lo = 0, hi = s.length - 1; while (lo <= hi) { const m = (lo + hi) >> 1; if (s[m].t <= tc) { i = m; lo = m + 1 } else hi = m - 1 } }
  const a = s[i], b = s[Math.min(i + 1, s.length - 1)]
  const f = b.t > a.t ? (tc - a.t) / (b.t - a.t) : 0
  const lerp = (p: number, q: number) => p + (q - p) * f
  const gap = lerp(a.gap_m, b.gap_m), ego = lerp(a.ego_kph, b.ego_kph), obsV = lerp(a.obstacle_kph, b.obstacle_kph)
  const ttc = a.ttc_s, dist = lerp(travelled[i], travelled[Math.min(i + 1, s.length - 1)])
  const atEnd = t >= tEnd - 1e-6
  const phase: Phase = atEnd ? (result.collided ? 'impact' : 'safe') : a.braking ? 'braking' : ttc < thr ? 'triggered' : 'monitoring'
  const P = PHASE[phase]

  const g0 = Math.max(s[0].gap_m, 12)
  const ppm = (W - 110 - X0) / g0
  const ox = X0 + gap * ppm + CAR_L
  const close = gap * ppm < 92
  const period = 9 * ppm, off = (dist * ppm) % period
  const dashes = Array.from({ length: Math.ceil(W / period) + 2 }, (_, k) => k * period - off)
  const posts = Array.from({ length: Math.ceil(W / (10 * ppm)) + 2 }, (_, k) => k * 10 * ppm - ((dist * ppm) % (10 * ppm)))
  const ttcShown = ttc >= 99 ? '∞' : ttc.toFixed(2)
  const ttcPct = Math.min(1, (ttc >= 99 ? 6 : ttc) / 6)

  return (
    <div className="cockpit">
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
          {phase !== 'impact' && <polygon points={`${X0 + 2},${LANE} ${ox - CAR_L},${LANE - 24} ${ox - CAR_L},${LANE + 24}`} fill="url(#cone)" />}

          {/* Speed streaks behind the ego car */}
          {ego > 1 && [-9, 0, 9].map((dy) => <line key={dy} x1={X0 - CAR_L - 8 - ego * 0.9} x2={X0 - CAR_L - 6} y1={LANE + dy} y2={LANE + dy} stroke="#8DB4FA" strokeOpacity=".35" strokeWidth="2" strokeLinecap="round" />)}

          <Car x={ox} y={LANE} body="#8D9AB2" />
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
          <text x={ox - CAR_L / 2} y={close ? LANE + 58 : LANE - 22} textAnchor="middle" fontSize="11" fontWeight="600" fill="#C9D5EA">Target · {obsV.toFixed(0)} km/h</text>

          {phase === 'impact' && (
            <g>
              <circle cx={X0} cy={LANE} r={46} fill="#FF3B2F" opacity=".22" />
              <circle cx={X0} cy={LANE} r={24} fill="#FF3B2F" opacity=".35" />
              <text x={X0} y={LANE - 44} textAnchor="middle" fontSize="15" fontWeight="800" fill="#FFB4AA">IMPACT {result.impact_speed_kph.toFixed(0)} km/h</text>
            </g>
          )}
        </svg>

        <div className="absolute left-3 top-3 flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold backdrop-blur" style={{ borderColor: P.color, color: P.color, background: 'rgba(10,17,33,.75)' }}>
          <span className="h-2 w-2 rounded-full" style={{ background: P.color }} />{P.label}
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

      <div className="flex items-center gap-3 border-t border-cockpit-line px-4 py-2.5">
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
      </div>
    </div>
  )
}
