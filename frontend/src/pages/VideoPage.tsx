import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { VideoChart } from '../components/VideoChart'
import { Card, Stat } from '../components/ui/Card'
import { Icon } from '../components/ui/Icon'
import { Segmented } from '../components/ui/Segmented'
import type { Run } from '../lib/nav'
import type { AebState, VideoFrame, VideoParams, VideoResult } from '../types'

const DEFAULT_AEB = { ttc_threshold_s: 1.6, sensor_latency_s: 0.1, actuation_delay_s: 0.15, brake_decel_mps2: 8 }
const COLOR: Record<AebState, string> = { clear: '#3DD6A0', warning: '#F2A516', braking: '#FF5A47' }
const LABEL: Record<AebState, string> = { clear: 'AEB: clear', warning: 'AEB: warning', braking: 'AEB: BRAKING' }
const SOURCES = [
  { label: 'Point of view on a highway, cars ahead (page)', href: 'https://mixkit.co/free-stock-video/point-of-view-traveling-slowly-down-a-highway-21572/' },
  { label: 'Quick test: same clip, direct 360p MP4', href: 'https://assets.mixkit.co/videos/21572/21572-360.mp4' },
  { label: 'More highway clips', href: 'https://mixkit.co/free-stock-video/highway/' },
]

function StepTitle({ n, text }: { n: number; text: string }) {
  return <span className="flex items-center gap-2"><span className="grid h-6 w-6 place-items-center rounded-full bg-ink text-xs font-bold text-white">{n}</span>{text}</span>
}

function frameAt(frames: VideoFrame[], t: number): VideoFrame | null {
  let lo = 0, hi = frames.length - 1, ans = -1
  while (lo <= hi) { const mid = (lo + hi) >> 1; if (frames[mid].t <= t) { ans = mid; lo = mid + 1 } else hi = mid - 1 }
  return ans >= 0 ? frames[ans] : null
}

function Player({ id, result }: { id: string; result: VideoResult }) {
  const video = useRef<HTMLVideoElement>(null), canvas = useRef<HTMLCanvasElement>(null)
  const [now, setNow] = useState(0)

  useEffect(() => {
    let raf = 0, lastState = 0
    const draw = () => {
      const v = video.current, c = canvas.current
      if (v && c) {
        const dpr = window.devicePixelRatio || 1
        const w = v.clientWidth, h = v.clientHeight
        if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr) }
        const g = c.getContext('2d')!
        g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h)
        const f = frameAt(result.frames, v.currentTime)
        if (f) {
          f.detections.forEach((d, i) => {
            const lead = i === f.lead, col = lead ? COLOR[f.state] : 'rgba(255,255,255,.75)'
            g.lineWidth = lead ? 3 : 1.5; g.strokeStyle = col
            g.strokeRect(d.x * w, d.y * h, d.w * w, d.h * h)
            const text = lead && f.distance_m !== null ? `${d.label} ${f.distance_m.toFixed(0)} m${f.ttc_s !== null ? ` · TTC ${f.ttc_s.toFixed(1)} s` : ''}` : d.label
            g.font = '600 12px system-ui, sans-serif'
            const tw = g.measureText(text).width + 10
            g.fillStyle = lead ? col : 'rgba(0,0,0,.55)'; g.fillRect(d.x * w, Math.max(0, d.y * h - 18), tw, 18)
            g.fillStyle = lead ? '#0A1121' : '#fff'; g.fillText(text, d.x * w + 5, Math.max(12, d.y * h - 5))
          })
          g.font = '700 15px system-ui, sans-serif'
          const label = LABEL[f.state], lw = g.measureText(label).width + 22
          g.fillStyle = 'rgba(10,17,33,.85)'; g.fillRect(12, 12, lw, 30)
          g.fillStyle = COLOR[f.state]; g.beginPath(); g.arc(24, 27, 5, 0, 7); g.fill()
          g.fillStyle = '#fff'; g.fillText(label, 36, 33)
          if (f.state === 'braking') { g.strokeStyle = 'rgba(255,77,58,.9)'; g.lineWidth = 8; g.strokeRect(4, 4, w - 8, h - 8) }
        }
        const ts = performance.now()
        if (ts - lastState > 90) { lastState = ts; setNow(v.currentTime) }
      }
      raf = requestAnimationFrame(draw)
    }
    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [result])

  const seek = (t: number) => { if (video.current) { video.current.currentTime = t; setNow(t) } }
  const cur = frameAt(result.frames, now)
  const dur = Math.max(result.duration_s, result.frames[result.frames.length - 1]?.t ?? 1)
  return (
    <div className="space-y-4">
      <div className="relative overflow-hidden rounded-xl bg-black ring-1 ring-cockpit-line" style={{ aspectRatio: `${result.width} / ${result.height}` }}>
        <video ref={video} src={api.videoUrl(id)} controls playsInline preload="auto" className="h-full w-full" />
        <canvas ref={canvas} className="pointer-events-none absolute inset-0 h-full w-full" />
      </div>
      <p className="text-xs text-cockpit-dim">If the video stays black, your browser cannot decode this file: re-encode it as H.264 MP4 or WebM.</p>
      <div className="grid gap-4 lg:grid-cols-2">
        <VideoChart frames={result.frames} duration={dur} title="Time-to-collision" unit="s" yMax={6} threshold={result.params.ttc_threshold_s} valueOf={(f) => f.ttc_s} now={now} onSeek={seek} />
        <VideoChart frames={result.frames} duration={dur} title="Distance to the vehicle ahead" unit="m" yMax={60} valueOf={(f) => f.distance_m} now={now} onSeek={seek} />
      </div>
      {cur && <p className="readout rounded-lg bg-cockpit-2 px-3 py-2 text-sm text-cockpit-text">At {now.toFixed(1)} s: {cur.distance_m !== null ? `${cur.distance_m.toFixed(1)} m ahead` : 'no vehicle ahead'}{cur.ttc_s !== null ? `, time-to-collision ${cur.ttc_s.toFixed(1)} s` : ''}.</p>}
    </div>
  )
}

export function VideoPage({ run }: { run: Run }) {
  const verified = run.snap?.verification?.params
  const [useVerified, setUseVerified] = useState(true)
  const [file, setFile] = useState<File | null>(null)
  const [ego, setEgo] = useState(50), [fov, setFov] = useState(90), [offset, setOffset] = useState(0)
  const [lane, setLane] = useState<'ego' | 'any'>('ego'), [quality, setQuality] = useState<'fast' | 'accurate'>('fast')
  const [videoId, setVideoId] = useState<string | null>(null)
  const [result, setResult] = useState<VideoResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [drag, setDrag] = useState(false)
  const aeb = useMemo(() => (verified && useVerified ? { ...DEFAULT_AEB, ...verified } : DEFAULT_AEB), [verified, useVerified])
  const busy = !!videoId && (!result || result.status === 'queued' || result.status === 'running')

  useEffect(() => {
    if (!videoId) return
    let stop = false
    const tick = async () => {
      try {
        const r = await api.getVideo(videoId)
        if (stop) return
        setResult(r)
        if (r.status === 'failed') setError(r.error ?? 'The analysis failed.')
        if (r.status === 'queued' || r.status === 'running') setTimeout(tick, 700)
      } catch (e) { if (!stop) setError((e as Error).message) }
    }
    void tick()
    return () => { stop = true }
  }, [videoId])

  const start = async () => {
    if (!file) return
    setError(null); setResult(null); setVideoId(null)
    const p: VideoParams = { ego_speed_kph: ego, fov_deg: fov, lane_mode: lane, quality, closing_offset_kph: offset, ...aeb }
    try { setVideoId((await api.uploadVideo(file, p)).video_id) } catch (e) { setError((e as Error).message) }
  }
  const done = result?.status === 'done' && videoId
  const s = result?.summary

  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <Card title={<StepTitle n={1} text="Get some footage" />} icon="film">
          <div className="space-y-3 p-5 text-sm">
            <p>Use a clip filmed <strong>through the windscreen</strong>, where a vehicle drives ahead of the camera. A view of the dashboard or the cabin shows no road, so nothing can be detected. Free-to-use examples (Mixkit licence, check its terms):</p>
            <div className="flex flex-wrap gap-2">
              {SOURCES.map((x) => <a key={x.href} href={x.href} target="_blank" rel="noreferrer" className="btn-quiet !py-1.5">{x.label} <Icon name="arrow" /></a>)}
            </div>
            <p className="text-graphite">On the clip page, use the download button (HD is better than 360p). Your own dashcam or phone video works too: MP4 (H.264) or WebM, up to 60 seconds are analysed.</p>
          </div>
        </Card>

        <Card title={<StepTitle n={2} text="Set the scenario" />} icon="car">
          <div className="space-y-4 p-5">
            <label onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) setFile(f) }}
              className={`flex cursor-pointer flex-col items-center gap-1.5 rounded-xl border-2 border-dashed px-4 py-7 text-center transition-colors ${drag ? 'border-trace bg-code-soft' : file ? 'border-pass/50 bg-passsoft/50' : 'border-rule bg-white/60 hover:border-graphite'}`}>
              <input type="file" accept="video/*,.mp4,.webm,.mov" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              <span className={`grid h-10 w-10 place-items-center rounded-full ${file ? 'bg-pass text-white' : 'bg-mist text-graphite'}`}><Icon name={file ? 'check' : 'download'} /></span>
              <span className="font-display font-bold">{file ? file.name : 'Drop a video here or click to choose'}</span>
              <span className="text-xs text-graphite">{file ? `${(file.size / 1048576).toFixed(1)} MB` : 'MP4 (H.264) or WebM'}</span>
            </label>
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="text-sm"><span className="mb-1 block font-semibold">Ego speed (km/h)</span><input type="number" min={5} max={160} value={ego} onChange={(e) => setEgo(Number(e.target.value))} className="w-full" /></label>
              <label className="text-sm"><span className="mb-1 block font-semibold">Camera field of view (°)</span><input type="number" min={40} max={160} value={fov} onChange={(e) => setFov(Number(e.target.value))} className="w-full" /></label>
              <label className="text-sm"><span className="mb-1 block font-semibold">What-if: extra speed (km/h)</span><input type="number" min={0} max={80} value={offset} onChange={(e) => setOffset(Number(e.target.value))} className="w-full" /></label>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="text-sm"><span className="mb-1 block font-semibold">Which vehicle to follow</span>
                <Segmented<'ego' | 'any'> label="Lane" value={lane} onChange={setLane} options={[{ value: 'ego', label: 'My lane only' }, { value: 'any', label: 'Nearest ahead' }]} /></div>
              <div className="text-sm"><span className="mb-1 block font-semibold">Detection quality</span>
                <Segmented<'fast' | 'accurate'> label="Quality" value={quality} onChange={setQuality} options={[{ value: 'fast', label: 'Fast' }, { value: 'accurate', label: 'Accurate (slower)' }]} /></div>
            </div>
            <p className="text-xs text-graphite">Nothing found? Choose “Nearest ahead” and “Accurate”: they help with clips where cars are small, far, or in the next lane.</p>
            <p className="text-xs text-graphite">“What-if” adds speed relative to the vehicle ahead, to answer: <em>what would the AEB have done if we were driving that much faster?</em> Leave it at 0 for the footage as it is.</p>
            <div className="border-t border-rule pt-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold">AEB parameters</span>
                {verified ? <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={useVerified} onChange={(e) => setUseVerified(e.target.checked)} className="h-4 w-4" />Use the values verified from your requirements</label>
                  : <span className="chip">defaults: run the agents to use your verified values</span>}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <span className="chip">TTC threshold {aeb.ttc_threshold_s} s</span><span className="chip">latency {aeb.sensor_latency_s} s</span>
                <span className="chip">actuation {aeb.actuation_delay_s} s</span><span className="chip">decel {aeb.brake_decel_mps2} m/s²</span>
              </div>
            </div>
            <button className="btn-primary w-full" disabled={!file || busy} onClick={start}>{busy ? 'Analysing…' : <>Analyse the video <Icon name="play" /></>}</button>
            {busy && (
              <div role="progressbar" aria-valuenow={Math.round((result?.progress ?? 0) * 100)} className="h-2 overflow-hidden rounded-full bg-mist">
                <div className="h-full rounded-full bg-gradient-to-r from-code to-radar transition-all" style={{ width: `${Math.max(4, Math.round((result?.progress ?? 0) * 100))}%` }} />
              </div>
            )}
            {error && <p role="alert" className="rounded-xl border border-fail/40 bg-failsoft p-3 text-sm text-fail">{error}</p>}
          </div>
        </Card>
      </div>

      {done && result && s && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat icon="eye" label="Vehicle ahead seen" value={`${Math.round((s.frames_with_target / Math.max(s.frames_analyzed, 1)) * 100)}%`} hint={`${s.frames_with_target} of ${s.frames_analyzed} frames${Object.keys(s.labels).length ? ` · detected: ${Object.entries(s.labels).map(([k, n]) => `${k} ×${n}`).join(', ')}` : ' · nothing detected'}`} />
            <Stat icon="clock" label="Minimum time-to-collision" value={s.min_ttc_s !== null ? `${s.min_ttc_s.toFixed(1)} s` : '–'} tone={s.min_ttc_s !== null && s.min_ttc_s < result.params.ttc_threshold_s ? 'fail' : 'ink'} />
            <Stat icon="zap" label="First braking request" value={s.first_brake_s !== null ? `${s.first_brake_s.toFixed(1)} s` : 'None'} tone={s.first_brake_s !== null ? 'signal' : 'pass'}
              hint={s.first_brake_s === null ? 'The AEB never had to act' : s.distance_at_brake_m !== null ? `at ${s.distance_at_brake_m.toFixed(0)} m, TTC ${s.ttc_at_brake_s?.toFixed(1)} s` : 'Braking was requested'} />
            <Stat icon="gauge" label="Physics check" value={s.what_if ? (s.what_if.collided ? `Impact ${s.what_if.impact_speed_kph.toFixed(0)} km/h` : 'No collision') : '–'} tone={s.what_if ? (s.what_if.collided ? 'fail' : 'pass') : 'ink'}
              hint={s.what_if ? `from ${s.what_if.initial_gap_m} m, ego ${s.what_if.ego_kph} km/h, vehicle ${s.what_if.obstacle_kph} km/h` : 'Needs a closing vehicle'} />
          </div>
          {s.what_if && (
            <Card title="What the AEB changes in this situation" icon="car">
              <div className="grid gap-4 p-5 sm:grid-cols-[1fr_auto_1fr] sm:items-center">
                <div className={`rounded-xl border-2 p-4 ${s.what_if.without_aeb.collided ? 'border-fail/50 bg-failsoft' : 'border-pass/50 bg-passsoft'}`}>
                  <p className="text-sm text-graphite">Without AEB</p>
                  <p className={`font-display text-2xl font-bold ${s.what_if.without_aeb.collided ? 'text-fail' : 'text-pass'}`}>{s.what_if.without_aeb.collided ? `Collision at ${s.what_if.without_aeb.impact_speed_kph.toFixed(0)} km/h` : 'No collision'}</p>
                </div>
                <Icon name="arrow" className="mx-auto hidden h-6 w-6 text-graphite sm:block" />
                <div className={`rounded-xl border-2 p-4 ${s.what_if.collided ? 'border-fail/50 bg-failsoft' : 'border-pass/50 bg-passsoft'}`}>
                  <p className="text-sm text-graphite">With the AEB (your verified parameters)</p>
                  <p className={`font-display text-2xl font-bold ${s.what_if.collided ? 'text-fail' : 'text-pass'}`}>{s.what_if.collided ? `Collision at ${s.what_if.impact_speed_kph.toFixed(0)} km/h` : 'No collision'}</p>
                </div>
              </div>
              <p className="border-t border-rule px-5 py-3 text-sm text-graphite">
                {s.what_if.without_aeb.collided && !s.what_if.collided ? 'The AEB avoids the collision that would otherwise happen.'
                  : s.what_if.without_aeb.collided ? `The AEB lowers the impact speed by ${(s.what_if.without_aeb.impact_speed_kph - s.what_if.impact_speed_kph).toFixed(0)} km/h but does not avoid the collision: increase the braking threshold or the deceleration in your requirements.`
                  : 'There is no collision either way: the vehicle ahead is not a threat in this footage. Raise the what-if speed to stress the system.'}
                {' '}Situation: gap {s.what_if.initial_gap_m} m, ego {s.what_if.ego_kph} km/h, vehicle ahead {s.what_if.obstacle_kph} km/h.
              </p>
            </Card>
          )}
          {s.notes.map((n) => <p key={n} className="flex gap-2 rounded-xl border border-signal/60 bg-signalsoft p-3 text-sm"><Icon name="info" className="mt-0.5 h-4 w-4 shrink-0 text-[#9A6500]" />{n}</p>)}
          <section className="cockpit"><p className="flex items-center gap-2 border-b border-cockpit-line px-5 py-3 font-display text-[15px] font-bold text-white"><Icon name="film" className="h-4 w-4 text-radar" />Replay with the AEB overlay<span className="ml-auto flex gap-3 font-sans text-xs font-normal text-cockpit-dim"><span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#3DD6A0]" />clear</span><span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-signal" />warning</span><span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#FF5A47]" />braking</span></span></p><div className="p-5"><Player id={videoId} result={result} /></div></section>
          <p className="text-xs text-graphite">Distances come from a single camera and a typical vehicle width: they can be off by 20 to 30 %. The ego speed is the value you entered. This is a demonstration of the logic, not a calibrated measurement.</p>
        </>
      )}
    </div>
  )
}
