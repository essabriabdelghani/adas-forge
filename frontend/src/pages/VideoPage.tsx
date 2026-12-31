import { useEffect, useMemo, useRef, useState } from 'react'
import { useVideo } from '../lib/useVideo'
import { api } from '../api'
import { safeId } from '../lib/ids'
import { VideoChart } from '../components/VideoChart'
import { VideoEvidence } from '../components/VideoEvidence'
import { AebReplay } from '../components/AebReplay'
import { DetectorPicker } from '../components/DetectorPicker'
import { Card, Stat } from '../components/ui/Card'
import { Icon } from '../components/ui/Icon'
import { Segmented } from '../components/ui/Segmented'
import { selectionKey } from '../components/ReviewVideos'
import type { Run, View } from '../lib/nav'
import type { Health, AebState, VideoFrame, VideoParams, VideoResult, DetectorName, VideoRecord, NexarClip } from '../types'

const DEFAULT_AEB = { sensor_range_m: 200, ttc_threshold_s: 1.6, sensor_latency_s: 0.1, actuation_delay_s: 0.15, pressure_rise_s: 0.2, brake_decel_mps2: 8 }
const COLOR: Record<AebState, string> = { clear: '#3DD6A0', warning: '#F2A516', braking: '#FF5A47' }
const LABEL: Record<AebState, string> = { clear: 'Replay · clear', warning: 'Replay · warning', braking: 'Replay · braking' }
const estimateTtc = (s: number) => s >= 30 ? '≥30 s' : `${s.toFixed(1)} s`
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

function Player({ id, result, review }: { id: string; result: VideoResult; review?: (event: string) => void }) {
  const video = useRef<HTMLVideoElement>(null), canvas = useRef<HTMLCanvasElement>(null)
  const [now, setNow] = useState(0)
  const output = result.processing.output
  const [mode, setMode] = useState<'original' | 'processed' | 'live'>(output ? 'processed' : 'live')
  const [playbackError, setPlaybackError] = useState(false)
  const processed = mode === 'processed' && output

  useEffect(() => {
    let raf = 0, lastState = 0
    const draw = () => {
      const v = video.current, c = canvas.current
      if (v && c && mode === 'live') {
        const dpr = window.devicePixelRatio || 1
        const w = v.clientWidth, h = v.clientHeight
        if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr) }
        const g = c.getContext('2d')!
        g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h)
        const f = v.currentTime < result.duration_s ? frameAt(result.frames, v.currentTime) : null
        if (f) {
          const labels: { x: number; y: number; width: number }[] = []
          // Place the selected track first so neighbouring labels cannot obscure its estimates.
          const indices = f.detections.map((_, i) => i).filter(i => i !== f.lead)
          if (f.lead !== null) indices.unshift(f.lead)
          indices.forEach(i => {
            const d = f.detections[i]
            const lead = i === f.lead, col = lead ? COLOR[f.state] : 'rgba(255,255,255,.75)'
            g.lineWidth = lead ? 3 : 1.5; g.strokeStyle = col
            g.strokeRect(d.x * w, d.y * h, d.w * w, d.h * h)
            const name = `${d.label}${d.track_id ? ' #' + d.track_id : ''} · ${Math.round(d.score * 100)}%`
            const text = lead && f.distance_m !== null ? `${name} ≈${f.distance_m.toFixed(0)} m${f.ttc_s !== null ? ` · TTC ${estimateTtc(f.ttc_s)}` : ''}` : name
            g.font = '600 12px system-ui, sans-serif'
            const tw = g.measureText(text).width + 10
            const left = Math.max(0, Math.min(d.x * w, w - tw))
            let top = Math.max(0, d.y * h - 18)
            const overlaps = () => labels.some(l => left < l.x + l.width && left + tw > l.x && Math.abs(top - l.y) < 18)
            while (top >= 18 && overlaps()) top -= 18
            if (overlaps()) {
              top = (d.y + d.h) * h
              while (top + 18 <= h && overlaps()) top += 18
            }
            if (top + 18 > h) return // Keep the box even if there is no free label space.
            labels.push({ x: left, y: top, width: tw })
            g.fillStyle = lead ? col : 'rgba(0,0,0,.7)'; g.fillRect(left, top, tw, 18)
            g.fillStyle = lead ? '#0A1121' : '#fff'; g.fillText(text, left + 5, top + 13)
          })
          g.font = '700 15px system-ui, sans-serif'
          const label = LABEL[f.state], lw = g.measureText(label).width + 34
          g.fillStyle = 'rgba(10,17,33,.85)'; g.fillRect(12, 12, lw, 30)
          g.fillStyle = COLOR[f.state]; g.beginPath(); g.arc(24, 27, 5, 0, 7); g.fill()
          g.fillStyle = '#fff'; g.fillText(label, 36, 33)
          if (f.state === 'braking') { g.strokeStyle = 'rgba(255,77,58,.9)'; g.lineWidth = 8; g.strokeRect(4, 4, w - 8, h - 8) }
        }
      }
      if (v) {
        const ts = performance.now()
        if (ts - lastState > 90) { lastState = ts; setNow(v.currentTime) }
      }
      raf = requestAnimationFrame(draw)
    }
    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [result, mode])

  const seek = (t: number) => { if (video.current) { video.current.currentTime = t; setNow(t) } }
  const cur = now < result.duration_s ? frameAt(result.frames, now) : null
  const dur = Math.max(result.duration_s, result.frames[result.frames.length - 1]?.t ?? 1)
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        {(['original', 'live', 'processed'] as const).map(m => (m !== 'processed' || output) &&
          <button key={m} aria-pressed={mode === m} className={mode === m ? 'btn-glow' : 'btn-ghost-dark'}
            onClick={() => { if (mode !== m) { setPlaybackError(false); setMode(m); setNow(0) } }}>
            {m === 'original' ? 'Original video' : m === 'live' ? 'Interactive overlay' : 'Processed video'}
          </button>)}
        {output && <a className="ml-auto font-semibold text-radar underline" href={api.processedUrl(id, true)} download>
          Download processed MP4
        </a>}
      </div>
      <div className="relative overflow-hidden rounded-xl bg-black ring-1 ring-cockpit-line"
        style={{ aspectRatio: processed ? `${processed.width} / ${processed.height}` : `${result.width} / ${result.height}` }}>
        <video key={mode} aria-label={mode + ' video'} ref={video} src={processed ? api.processedUrl(id) : api.videoUrl(id)}
          onError={() => setPlaybackError(true)} controls playsInline preload="auto" className="h-full w-full" />
        {mode === 'live' && <canvas ref={canvas} className="pointer-events-none absolute inset-0 h-full w-full" />}
      </div>
      {playbackError && <p role="alert" className="text-white">Playback failed. Check that the saved file is available and your browser supports its codec.</p>}
      <p className="text-xs text-cockpit-dim">{processed
        ? `Silent MP4 · ${processed.frames} analyzed samples at source timestamps. Each image holds until the next sample.`
        : mode === 'live' ? 'The overlay holds the latest observation between detector samples.' : 'Original source without annotations.'}</p>
      <div className="grid gap-4 lg:grid-cols-2">
        <VideoChart frames={result.frames} duration={dur} title="Estimated TTC" unit="s" yMax={6} threshold={result.params.ttc_threshold_s} valueOf={(f) => f.ttc_s} now={now} onSeek={seek} />
        <VideoChart frames={result.frames} duration={dur} title="Estimated target distance" unit="m" yMax={60} valueOf={(f) => f.distance_m} now={now} onSeek={seek} />
      </div>
      {cur && <p className="readout rounded-lg bg-cockpit-2 px-3 py-2 text-sm text-cockpit-text">Sample at {cur.t.toFixed(2)} s · {cur.track_id != null ? `track #${cur.track_id}` : 'no lead track'} · {cur.distance_m !== null ? `estimated gap ${cur.distance_m.toFixed(1)} m` : 'gap unavailable'} · {cur.ttc_s !== null ? `estimated TTC ${estimateTtc(cur.ttc_s)}` : 'TTC unavailable'}</p>}
      <VideoEvidence result={result} onSeek={seek} onReview={review} />
    </div>
  )
}

function ReplayDecision({ result }: { result: VideoResult }) {
  const { summary, validation, params, frames } = result
  const onsets = validation.braking_onsets_s ?? frames.filter((f, i) =>
    f.state === 'braking' && frames[i - 1]?.state !== 'braking').map(f => f.t)
  const requests = validation.requests ?? (summary?.first_brake_s != null ? [{ at_s: summary.first_brake_s, track_id: null }] : [])
  const warning = frames.find(f => f.state === 'warning')
  const minimum = summary?.min_ttc_s
  let reason: string
  if (onsets.length) reason = 'The replay reached simulated braking after the configured confirmation and actuation delays.'
  else if (requests.length) reason = 'The controller requested braking. No sampled frame reached the braking state before the replay ended.'
  else if (validation.deferred_requests?.length) reason = 'The experimental path check deferred the request. See the evidence below.'
  else if (minimum == null) reason = 'No usable TTC estimate. The controller could not assess an approaching target.'
  else if (minimum >= params.ttc_threshold_s) reason = `No TTC fell below the ${params.ttc_threshold_s} s request threshold.`
  else {
    // Only count the consecutive readings available on each actual decision tick.
    let cursor = 0, streak = 0, longest = 0
    for (const tick of frames) {
      while (cursor < frames.length && frames[cursor].t <= tick.t - params.sensor_latency_s + 1e-9) {
        const row = frames[cursor]
        if (row.track_id !== frames[cursor - 1]?.track_id) streak = 0
        streak = row.ttc_s != null && row.ttc_s < params.ttc_threshold_s ? streak + 1 : 0
        cursor++
      }
      longest = Math.max(longest, streak)
    }
    reason = `No request. At decision time the longest sequence below ${params.ttc_threshold_s} s on one track was ${longest} of ${params.confirm_frames} required readings after ${params.sensor_latency_s} s of sensor delay. A missing reading or a track change resets confirmation.`
  }
  return <section className="space-y-2 rounded-xl border border-rule bg-white p-4 text-sm">
    <h3 className="font-display text-base font-bold">Replay decision</h3>
    <p>{reason}</p>
    <p>First warning {warning ? warning.t.toFixed(3) + ' s' : 'none'} · Requests {requests.map(q => q.at_s.toFixed(3) + ' s' + (q.track_id == null ? '' : ' (#' + q.track_id + ')')).join(', ') || 'none'}
      {' · '}Simulated braking onsets {onsets.map(t => t.toFixed(3) + ' s').join(', ') || 'none'}</p>
    {!summary?.what_if && <p>No eligible constant-speed simulation. See event notes for the available evidence.</p>}
    {!!params.closing_offset_kph && <p>Replay includes an extra {params.closing_offset_kph} km/h of assumed closure.</p>}
  </section>
}

export function VideoPage({ run, health, go }: { run: Run; health: Health | null; go: (view: View) => void }) {
  const snap = run.snap
  const verified = snap && ['waiting_review', 'completed'].includes(snap.status) ? snap.verification?.params : null
  const [useVerified, setUseVerified] = useState(true)
  const [file, setFile] = useState<File | null>(null)
  const [ego, setEgo] = useState(50), [fov, setFov] = useState(90), [offset, setOffset] = useState(0)
  const [intrinsics, setIntrinsics] = useState(false)
  const [width, setWidth] = useState('')
  const [fx, setFx] = useState('')
  const angle = intrinsics ? Math.atan(Number(width) / (2 * Number(fx))) * 360 / Math.PI : fov
  const badGeometry = !(angle >= 40 && angle <= 160) || (intrinsics &&
    (!(Number(fx) > 0) || !Number.isInteger(Number(width)) || +width < 16 || +width > 16384))
  const [lane, setLane] = useState<'ego' | 'any'>('ego'), [detector, setDetector] = useState<DetectorName>('yolox_tiny')
  const { videoId, current, result, selectVideo, pending, pollError, failure } = useVideo()
  const [error, setError] = useState<string | null>(null)
  const [drag, setDrag] = useState(false)
  const [clip, setClip] = useState('')
  const [clips, setClips] = useState<NexarClip[]>([])
  const [history, setHistory] = useState<VideoRecord[]>([])
  const [fps, setFps] = useState(5), [confidence, setConfidence] = useState(.35), [confirm, setConfirm] = useState(3)
  const [submitting, setSubmitting] = useState(false)
  const [collision, setCollision] = useState(false)
  const [aebFor, setAebFor] = useState<string | null>(null)  // analysis that continues with an AEB video
  const aeb = useMemo(() => (verified && useVerified ? { ...DEFAULT_AEB, ...verified } : DEFAULT_AEB), [verified, useVerified])
  const busy = submitting || pending
  const progress = submitting ? 0 : Math.round((current?.progress ?? 0) * 100)

  useEffect(() => {
    api.nexarClips().then(setClips).catch(e => setError(e.message))
  }, [])

  useEffect(() => {
    let active = true
    api.recentVideos().then(rows => { if (active) setHistory(rows) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [result?.status, result?.id])

  const start = async () => {
    if ((!file && !clip) || busy || badGeometry) return
    if (file && health && file.size > health.video_max_mb * 1048576) {
      setError(`Video too large. Limit ${health.video_max_mb} MB.`)
      return
    }
    setSubmitting(true)
    setError(null)
    const p: VideoParams = { ego_speed_kph: ego, fov_deg: angle, lane_mode: lane, quality: 'fast', detector,
      ...(intrinsics ? { calibration_width_px: +width, focal_length_px: +fx } : {}),
      closing_offset_kph: offset, sample_fps: fps, confidence, confirm_frames: confirm, ...aeb,
      ...(snap && verified && useVerified ? { run_id: snap.id, revision: snap.revision } : {}) }
    try {
      const { video_id } = await (clip ? api.analyzeNexar(clip, p) : api.uploadVideo(file!, p))
      setAebFor(collision ? video_id : null)
      selectVideo(video_id)
    }
    catch (e) { setError((e as Error).message) }
    finally { setSubmitting(false) }
  }
  const done = result?.status === 'done'
  const s = result?.summary
  const review = result && snap?.pending_review && result.revision_ref?.run_id === snap.id &&
    result.revision_ref.revision === snap.revision && !result.processing.experimental_path_check
    ? (event_id: string) => {
      sessionStorage.setItem(selectionKey(snap.id, snap.revision), JSON.stringify({ video_id: safeId(result.id), event_id: safeId(event_id) }))
      go('review')
    } : undefined

  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <Card title={<StepTitle n={1} text="Get some footage" />} icon="film">
          <div className="space-y-3 p-5 text-sm">
            {!!history.length && <label className="block font-semibold">Saved analyses
              <select className="mt-1 w-full" disabled={busy} value={videoId ?? ''} onChange={e => {
                setError(null); selectVideo(e.target.value || null)
              }}>
                <option value="">Open a previous result</option>
                {history.map(h => <option key={h.id} value={h.id}>{h.filename} · {h.status} · {new Date(h.created_at * 1000).toLocaleString()}{h.revision ? ` · r${h.revision}` : ''}</option>)}
              </select>
            </label>}
            {!!clips.length && <label className="block font-semibold">Local Nexar selection
              <select className="mt-1 w-full" value={clip} onChange={e => {
                setClip(e.target.value); setFile(null)
                if (e.target.value) { setFov(120); setFps(5); setOffset(0) }
                setCollision(clips.find(c => c.clip_id === e.target.value)?.label === 1)
              }}>
                <option value="">Use an upload</option>
                {clips.map(c => <option key={c.clip_id} value={c.clip_id}>{c.clip_id} · {c.label ? 'collision or near collision' : 'normal'}</option>)}
              </select>
            </label>}
            <p>Choose forward-facing footage with a visible road. For an example, check the Mixkit licence before use.</p>
            <div className="flex flex-wrap gap-2">
              {SOURCES.map((x) => <a key={x.href} href={x.href} target="_blank" rel="noreferrer" className="btn-quiet !py-1.5">{x.label} <Icon name="arrow" /></a>)}
            </div>
            <p className="text-graphite">On the clip page, use the download button (HD is better than 360p). Your own dashcam or phone video works too: MP4 (H.264) or WebM, {health ? `up to ${health.video_max_seconds} seconds are analyzed (maximum ${health.video_max_mb} MB).` : 'the server limits upload size and analysis duration.'}</p>
          </div>
        </Card>

        <Card title={<StepTitle n={2} text="Set the scenario" />} icon="car">
          <div className="space-y-4 p-5">
            {clip ? <p className="rounded-lg bg-mist px-3 py-2 text-sm">Nexar {clip} · The field of view and speed are assumptions. The original file stays in the archive.</p> :
            <label onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) setFile(f) }}
              className={`flex cursor-pointer flex-col items-center gap-1.5 rounded-xl border-2 border-dashed px-4 py-7 text-center transition-colors ${drag ? 'border-trace bg-code-soft' : file ? 'border-pass/50 bg-passsoft/50' : 'border-rule bg-white/60 hover:border-graphite'}`}>
              <input type="file" accept="video/*,.mp4,.webm,.mov" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              <span className={`grid h-10 w-10 place-items-center rounded-full ${file ? 'bg-pass text-white' : 'bg-mist text-graphite'}`}><Icon name={file ? 'check' : 'download'} /></span>
              <span className="font-display font-bold">{file ? file.name : 'Drop a video here or click to choose'}</span>
              <span className="text-xs text-graphite">{file ? `${(file.size / 1048576).toFixed(1)} MB` : 'MP4 (H.264) or WebM'}</span>
            </label>}
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="text-sm"><span className="mb-1 block font-semibold">Ego speed (km/h)</span><input type="number" min={5} max={160} value={ego} onChange={(e) => setEgo(Number(e.target.value))} className="w-full" /></label>
              <label className="text-sm"><span className="mb-1 block font-semibold">Camera field of view (°)</span><input type="number" min={40} max={160} step="any" disabled={intrinsics} value={intrinsics ? (badGeometry ? '' : +angle.toFixed(3)) : fov} onChange={(e) => setFov(Number(e.target.value))} className="w-full" /></label>
              <label className="text-sm"><span className="mb-1 block font-semibold">What-if: extra speed (km/h)</span><input type="number" min={0} max={80} value={offset} onChange={(e) => setOffset(Number(e.target.value))} className="w-full" /></label>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="text-sm"><span className="mb-1 block font-semibold">Which vehicle to follow</span>
                <Segmented<'ego' | 'any'> label="Lane" value={lane} onChange={setLane} options={[{ value: 'ego', label: 'My lane only' }, { value: 'any', label: 'Nearest ahead' }]} /></div>
            </div>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={intrinsics}
              onChange={e => setIntrinsics(e.target.checked)} />Supply camera intrinsics for this video</label>
            {intrinsics && <div className="grid gap-2 text-sm sm:grid-cols-2">
              <label>Image width (px)<input className="w-full" type="number" min={16} value={width} onChange={e => setWidth(e.target.value)} /></label>
              <label>Horizontal focal length (px)<input className="w-full" type="number" min={0} step="any" value={fx} onChange={e => setFx(e.target.value)} /></label>
            </div>}
            <p className="text-xs text-graphite">{intrinsics ? 'Use the same lens, resolution and crop as the decoded video. Width is checked on decode.' : 'Field of view is assumed. A wider angle reduces the estimated distance for the same image box.'} Object width and ego speed remain assumptions.</p>
            {badGeometry && <p role="alert">Check the camera inputs. Horizontal field of view must be between 40° and 160°.</p>}
            <DetectorPicker value={detector} onChange={setDetector} />
            <div className="grid gap-3 text-sm sm:grid-cols-3">
              <label>Samples/s<input className="mt-1 w-full" type="number" min={1} max={30} value={fps} onChange={e => setFps(+e.target.value)} /></label>
              <label>Confidence threshold<input className="mt-1 w-full" type="number" min={.05} max={.95} step={.05} value={confidence} onChange={e => setConfidence(+e.target.value)} /></label>
              <label>Confirmations<input className="mt-1 w-full" type="number" min={1} max={10} value={confirm} onChange={e => setConfirm(+e.target.value)} /></label>
            </div>
            <p className="text-xs text-graphite">Extra speed changes the replay controller only. Scoring requires the full clip and zero offset.</p>
            <div className="border-t border-rule pt-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold">AEB parameters</span>
                {verified ? <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={useVerified} onChange={(e) => setUseVerified(e.target.checked)} className="h-4 w-4" />Use this revision’s simulation parameters</label>
                  : <span className="chip">defaults: run the agents to load simulation parameters</span>}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <span className="chip">TTC threshold {aeb.ttc_threshold_s} s</span><span className="chip">latency {aeb.sensor_latency_s} s</span>
                <span className="chip">solver range {aeb.sensor_range_m} m</span>
                <span className="chip">actuation {aeb.actuation_delay_s} s</span><span className="chip">decel {aeb.brake_decel_mps2} m/s²</span>
              </div>
            </div>
            <label className="flex items-start gap-2 rounded-lg bg-mist px-3 py-2 text-sm"><input type="checkbox" className="mt-0.5 h-4 w-4" checked={collision}
              onChange={e => setCollision(e.target.checked)} /><span><strong>This video shows a collision.</strong> After the analysis, also build the version with AEB applied.</span></label>
            <button className="btn-primary w-full" disabled={(!file && !clip) || busy || badGeometry} onClick={start}>{busy ? 'Analysing…' : <>Analyse the video <Icon name="play" /></>}</button>
            {busy && <p role="status" className="text-sm">
              {submitting ? (file ? 'Uploading and checking video…' : 'Opening clip…') :
                current?.processing.phase === 'render' ? 'Encoding processed MP4…' : 'Analyzing video…'}
              {' '}{!submitting && videoId && progress + '%'}
            </p>}
            {pending && current && videoId && <button className="btn-quiet" onClick={() => api.interruptVideo(videoId).catch(e => setError(e.message))}>Stop analysis</button>}
            {busy && (
              <div role="progressbar" aria-valuenow={progress} className="h-2 overflow-hidden rounded-full bg-mist">
                <div className="h-full rounded-full bg-gradient-to-r from-code to-radar transition-all" style={{ width: `${Math.max(4, progress)}%` }} />
              </div>
            )}
            {pollError && <div role="alert" className="break-words rounded-xl bg-signalsoft p-3 text-sm">
              {pollError} <button className="btn-quiet" disabled={submitting} onClick={() => selectVideo(videoId)}>Retry status</button>
            </div>}
            {failure && <p role="alert" className="text-sm text-fail">{failure}</p>}
            {error && <p role="alert" className="rounded-xl border border-fail/40 bg-failsoft p-3 text-sm text-fail">{error}</p>}
          </div>
        </Card>
      </div>

      {done && result && s && (
        <>
          <p className="rounded-xl border border-signal/60 bg-signalsoft p-3 text-sm">
            <strong role="status">{current ? 'Analysis complete' : 'Previous completed analysis'} · {result.filename} · {result.id.slice(0, 8)}. </strong>
            {result.processing.truncated && `Partial clip through ${result.duration_s.toFixed(2)} s. `}Distances and TTC use assumed object widths and camera geometry.
            Brake requests are replay predictions. The first eligible simulation uses an estimated gap and assumed ego speed.
            Video evidence cannot approve requirements.
          </p>
          <AebReplay key={'aeb-' + result.id} result={result} auto={aebFor === result.id} onAuto={() => setAebFor(null)} />
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat icon="eye" label="Samples with a target" value={`${Math.round((s.frames_with_target / Math.max(s.frames_analyzed, 1)) * 100)}%`} hint={`${s.frames_with_target} of ${s.frames_analyzed} frames${Object.keys(s.labels).length ? ` · ${Object.entries(s.labels).map(([k, n]) => `${k} ×${n}`).join(', ')}` : ' · nothing detected'}`} />
            <Stat icon="clock" label="Minimum estimated TTC" value={s.min_ttc_s !== null ? estimateTtc(s.min_ttc_s) : '–'} tone={s.min_ttc_s !== null && s.min_ttc_s < result.params.ttc_threshold_s ? 'fail' : 'ink'} />
            <Stat icon="zap" label="First replay brake request" value={s.first_brake_s !== null ? `${s.first_brake_s.toFixed(1)} s` : 'None'} tone={s.first_brake_s !== null ? 'signal' : 'ink'}
              hint={s.first_brake_s === null ? 'No request in this replay' : s.distance_at_brake_m !== null ? `trigger sample ≈${s.distance_at_brake_m.toFixed(0)} m, TTC ${s.ttc_at_brake_s?.toFixed(1)} s` : 'Replay requested braking'} />
            <Stat icon="gauge" label="First simulated case" value={s.what_if?.simulation?.outcome === 'horizon' ? 'Inconclusive' : s.what_if ? (s.what_if.collided ? `Impact ${s.what_if.impact_speed_kph.toFixed(0)} km/h` : 'No collision') : '–'} tone={s.what_if?.simulation?.outcome === 'horizon' ? 'signal' : s.what_if?.collided ? 'fail' : 'ink'}
              hint={s.what_if ? `from ${s.what_if.initial_gap_m} m, ego ${s.what_if.ego_kph} km/h, vehicle ${s.what_if.obstacle_kph} km/h` : 'Needs a closing vehicle'} />
          </div>
          <ReplayDecision result={result} />
          {s.what_if && s.what_if.simulation?.outcome !== 'horizon' && (
            <Card title="First longitudinal simulation · constant target speed" icon="car">
              <div className="grid gap-4 p-5 sm:grid-cols-[1fr_auto_1fr] sm:items-center">
                <div className={`rounded-xl border-2 p-4 ${s.what_if.without_aeb.collided ? 'border-fail/50 bg-failsoft' : 'border-pass/50 bg-passsoft'}`}>
                  <p className="text-sm text-graphite">Without AEB</p>
                  <p className={`font-display text-2xl font-bold ${s.what_if.without_aeb.collided ? 'text-fail' : 'text-pass'}`}>{s.what_if.without_aeb.collided ? `Collision at ${s.what_if.without_aeb.impact_speed_kph.toFixed(0)} km/h` : 'No contact within the model window'}</p>
                </div>
                <Icon name="arrow" className="mx-auto hidden h-6 w-6 text-graphite sm:block" />
                <div className={`rounded-xl border-2 p-4 ${s.what_if.collided ? 'border-fail/50 bg-failsoft' : 'border-pass/50 bg-passsoft'}`}>
                  <p className="text-sm text-graphite">With simulated AEB</p>
                  <p className={`font-display text-2xl font-bold ${s.what_if.collided ? 'text-fail' : 'text-pass'}`}>{s.what_if.collided ? `Collision at ${s.what_if.impact_speed_kph.toFixed(0)} km/h` : 'No contact within the model window'}</p>
                </div>
              </div>
              <p className="border-t border-rule px-5 py-3 text-sm text-graphite">
                {s.what_if.without_aeb.collided && !s.what_if.collided ? 'Only the simulated unbraked trajectory reaches contact.'
                  : s.what_if.without_aeb.collided ? `Both trajectories reach contact. Modeled impact speed reduction is ${(s.what_if.without_aeb.impact_speed_kph - s.what_if.impact_speed_kph).toFixed(1)} km/h.`
                  : 'The unbraked trajectory has no contact in this model window.'}
                {' '}Situation: gap {s.what_if.initial_gap_m} m, ego {s.what_if.ego_kph} km/h, vehicle ahead {s.what_if.obstacle_kph} km/h.
              </p>
            </Card>
          )}
          {s.notes.map((n) => <p key={n} className="flex gap-2 rounded-xl border border-signal/60 bg-signalsoft p-3 text-sm"><Icon name="info" className="mt-0.5 h-4 w-4 shrink-0 text-[#9A6500]" />{n}</p>)}
          <section className="cockpit"><p className="flex items-center gap-2 border-b border-cockpit-line px-5 py-3 font-display text-[15px] font-bold text-white"><Icon name="film" className="h-4 w-4 text-radar" />Video evidence<span className="ml-auto flex gap-3 font-sans text-xs font-normal text-cockpit-dim"><span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#3DD6A0]" />clear</span><span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-signal" />warning</span><span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#FF5A47]" />braking</span></span></p><div className="p-5"><Player key={result.id} id={result.id} result={result} review={review} /></div></section>
        </>
      )}
    </div>
  )
}
