import type { VideoFrame } from '../types'

const W = 600, H = 176, L = 38, R = 8, T = 10, B = 24

interface Props {
  frames: VideoFrame[]; duration: number; title: string; unit: string; yMax: number
  valueOf: (f: VideoFrame) => number | null; threshold?: number; now: number; onSeek: (t: number) => void
}

/** Courbe temporelle synchronisée avec la vidéo : zones ambre/rouge = alerte/freinage, trait vertical = position de lecture. */
export function VideoChart({ frames, duration, title, unit, yMax, valueOf, threshold, now, onSeek }: Props) {
  const x = (t: number) => L + (t / Math.max(duration, 0.1)) * (W - L - R)
  const y = (v: number) => H - B - (Math.min(v, yMax) / yMax) * (H - T - B)
  let d = '', pen = false
  frames.forEach((f, i) => {
    if (i > 0 && f.track_id !== frames[i - 1].track_id) pen = false
    const v = valueOf(f)
    if (v === null) { pen = false; return }
    d += `${pen ? 'L' : 'M'}${x(f.t).toFixed(1)},${y(v).toFixed(1)} `
    pen = true
  })
  const bands = frames.map((f, i) => ({ f, next: frames[i + 1]?.t ?? f.t + 0.1 })).filter((b) => b.f.state !== 'clear')
  return (
    <div>
      <p className="mb-1.5 text-sm font-semibold text-white">{title}</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full cursor-pointer rounded-lg border border-cockpit-line bg-cockpit-2" role="img" aria-label={title}
        onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); const px = ((e.clientX - r.left) / r.width) * W; onSeek(Math.max(0, Math.min(duration, ((px - L) / (W - L - R)) * duration))) }}>
        {bands.map(({ f, next }) => <rect key={f.t} x={x(f.t)} y={T} width={Math.max(1, x(next) - x(f.t))} height={H - T - B} fill={f.state === 'braking' ? '#FF5A47' : '#F2A516'} opacity={f.state === 'braking' ? 0.28 : 0.2} />)}
        {[0, 0.5, 1].map((k) => <line key={k} x1={L} x2={W - R} y1={y(yMax * k)} y2={y(yMax * k)} stroke="#22304F" />)}
        {[0, 0.5, 1].map((k) => <text key={k} x={L - 5} y={y(yMax * k) + 3} textAnchor="end" fontSize="10" fill="#7F8FAD">{Math.round(yMax * k)}</text>)}
        {threshold !== undefined && <><line x1={L} x2={W - R} y1={y(threshold)} y2={y(threshold)} stroke="#F2A516" strokeDasharray="5 3" /><text x={W - R - 2} y={y(threshold) - 4} textAnchor="end" fontSize="10" fill="#F2A516">threshold {threshold} {unit}</text></>}
        <path d={d} fill="none" stroke="#3BE0F0" strokeWidth="2.2" />
        <line x1={x(now)} x2={x(now)} y1={T} y2={H - B} stroke="#FFFFFF" strokeWidth="1.5" />
        <text x={L} y={H - 7} fontSize="10" fill="#7F8FAD">0 s</text>
        <text x={W - R} y={H - 7} textAnchor="end" fontSize="10" fill="#7F8FAD">{duration.toFixed(1)} s</text>
        <text x={L + 4} y={T + 9} fontSize="10" fill="#7F8FAD">{unit}</text>
      </svg>
    </div>
  )
}
