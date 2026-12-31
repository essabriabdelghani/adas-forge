import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { AebVideo, VideoResult } from '../types'
import { Card } from './ui/Card'
import { Icon } from './ui/Icon'

const ORIGIN = {
  reviewer: 'time you set',
  dataset: 'dataset annotation',
  camera_jolt: 'estimated from the strongest camera shake, check it by eye',
}
const LEAD_IN_S = 4
const at = (t: number | null) => t === null ? 'none' : `${t.toFixed(2)} s`

/** Original clip beside a modeled version of it in which the car brakes. */
export function AebReplay({ result, auto, onAuto }: { result: VideoResult; auto: boolean; onAuto: () => void }) {
  const { id } = result
  const annotated = result.dataset?.event_s ?? null
  const [state, setState] = useState<AebVideo | null>(null)
  const [error, setError] = useState('')
  const [contact, setContact] = useState(annotated === null ? '' : String(annotated))
  const original = useRef<HTMLVideoElement>(null), modeled = useRef<HTMLVideoElement>(null)
  const requested = useRef(false)

  const build = useCallback(async (time: string) => {
    setError('')
    // Without a time the server uses the dataset annotation, then looks for a clear jolt.
    const chosen = time.trim() === '' || Number(time) === annotated ? null : Number(time)
    try { setState(await api.buildAebVideo(id, chosen)) }
    catch (e) { setError((e as Error).message) }
  }, [id, annotated])

  useEffect(() => {
    let active = true
    api.aebVideo(id).then(async s => {
      if (!active) return
      setState(s)
      if (auto && !requested.current) {
        requested.current = true
        onAuto()
        if (s.status === 'none') await build(contact)
      }
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  const running = state?.status === 'running'
  useEffect(() => {
    if (!running) return
    let timer: number, active = true, failures = 0
    const tick = async () => {
      try {
        const s = await api.aebVideo(id)
        if (!active) return
        failures = 0
        setError('')
        setState(s)
      } catch (e) {
        if (!active) return
        failures++
        setError(`Cannot refresh the progress. ${(e as Error).message}`)
      }
      timer = window.setTimeout(tick, Math.min(8000, 1000 * 2 ** failures))
    }
    timer = window.setTimeout(tick, 800)
    return () => { active = false; window.clearTimeout(timer) }
  }, [running, id])

  const r = state?.result ?? null
  const time = Number(contact)
  const invalid = contact.trim() !== '' && !(time > 0 && time <= result.duration_s)
  const see = (t: number) => {
    setContact(String(t))
    if (original.current) { original.current.pause(); original.current.currentTime = t }
  }
  const playBoth = () => {
    if (!r) return
    [original.current, modeled.current].forEach(v => {
      if (v) { v.currentTime = Math.max(0, r.contact_s - LEAD_IN_S); v.play().catch(() => undefined) }
    })
  }
  const kept = r && (r.outcome === 'stopped' ? 'The car stops' : 'The car matches the speed ahead')

  return (
    <Card title="The same video with AEB applied" icon="car">
      <div className="space-y-4 p-5 text-sm">
        <p>For a video that shows a collision. The app brakes the car in the physics model with this analysis’s AEB settings and replays the original images at the modeled pace. It is a simulation. It does not show what a real vehicle would have done.</p>

        <div className={r ? 'grid gap-4 lg:grid-cols-2' : 'max-w-2xl'}>
          <figure>
            <figcaption className="mb-1 font-semibold">Original{r ? ` · impact at ${r.contact_s.toFixed(2)} s` : ''}</figcaption>
            <video ref={original} aria-label="Original for comparison" src={api.videoUrl(id)} muted controls playsInline preload="metadata" className="w-full rounded-lg bg-black" />
          </figure>
          {r && <figure>
            <figcaption className="mb-1 font-semibold">With AEB · simulated</figcaption>
            <video key={r.output.sha256} ref={modeled} aria-label="Video with AEB applied" src={api.aebVideoUrl(id, r.output.sha256)} muted controls playsInline preload="metadata" className="w-full rounded-lg bg-black" />
          </figure>}
        </div>

        {r && <>
          <div className="flex flex-wrap items-center gap-3">
            <button className="btn-primary" onClick={playBoth}><Icon name="play" /> Play both from {LEAD_IN_S} s before the impact</button>
            <a className="font-semibold text-code underline" href={api.aebVideoUrl(id, r.output.sha256, true)} download>Download the AEB video</a>
          </div>
          <div className={`rounded-xl border-2 p-4 ${r.collided ? 'border-fail/50 bg-failsoft' : 'border-pass/50 bg-passsoft'}`}>
            <p role="status" className={`font-display text-xl font-bold ${r.collided ? 'text-fail' : 'text-pass'}`}>
              {r.collided ? `Collision not avoided. Modeled impact falls from ${r.unbraked_impact_kph.toFixed(0)} to ${r.impact_speed_kph.toFixed(0)} km/h.`
                : `Collision avoided in the model. ${kept} with ${r.remaining_gap_m.toFixed(1)} m left.`}
            </p>
            <p className="mt-1">Warning {at(r.warning_s)} · brake request {at(r.request_s)} · braking starts {at(r.brake_onset_s)} · original impact {at(r.contact_s)} ({ORIGIN[r.contact_source]})</p>
          </div>
          <ul className="list-disc space-y-1 pl-5 text-graphite">
            <li>{r.closing_basis === 'tracked_vehicle'
              ? `The closing speed of ${(r.closing_mps * 3.6).toFixed(0)} km/h comes from the vehicle tracked before the impact, capped at the assumed ${r.scenario.ego_speed_kph} km/h.`
              : `No tracked vehicle explains this impact. The model assumes a stationary obstacle and ${r.scenario.ego_speed_kph} km/h.`}</li>
            <li>The obstacle is assumed to be detected on time. {r.camera_request_s !== null
              ? `The camera replay itself requested braking at ${r.camera_request_s.toFixed(2)} s.`
              : 'The camera replay itself did not request braking in the 5 s before this impact.'}</li>
            <li>No image is generated. Other traffic slows down with the picture, and the last image holds when the modeled gap stops shrinking.</li>
          </ul>
        </>}

        <div className="flex flex-wrap items-end gap-3 border-t border-rule pt-4">
          <label className="font-semibold">Impact time (s)
            <input className="mt-1 block w-40" type="number" min={0} max={result.duration_s} step="any" placeholder="find it for me"
              value={contact} disabled={running} onChange={e => setContact(e.target.value)} />
          </label>
          <button className="btn-quiet" disabled={running} onClick={() => { if (original.current) setContact(original.current.currentTime.toFixed(2)) }}>Use the time of the original player</button>
          <button className={r ? 'btn-quiet' : 'btn-primary'} disabled={(!state && !error) || running || invalid} onClick={() => void build(contact)}>
            {running ? `Building… ${Math.round((state?.progress ?? 0) * 100)}%` : r ? 'Build again' : 'Build the video with AEB'}
          </button>
        </div>
        <p className="text-xs text-graphite">{annotated === null ? 'Leave the time empty and the app looks for the strongest camera shake.' : 'The dataset annotation is filled in.'} Pause the original player at the impact to set it yourself.</p>
        {invalid && <p role="alert" className="text-fail">Enter a time inside the {result.duration_s.toFixed(2)} s of analyzed footage.</p>}
        {running && <div role="progressbar" aria-label="AEB video progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((state?.progress ?? 0) * 100)} className="h-2 overflow-hidden rounded-full bg-mist">
          <div className="h-full rounded-full bg-gradient-to-r from-code to-radar transition-all" style={{ width: `${Math.max(4, (state?.progress ?? 0) * 100)}%` }} />
        </div>}
        {state?.status === 'failed' && <div role="alert" className="space-y-2 rounded-xl border border-signal/60 bg-signalsoft p-3">
          <p>{state.error}</p>
          {!!state.candidates.length && <p className="flex flex-wrap items-center gap-2">Strongest shakes, check them in the original player:
            {state.candidates.map(t => <button key={t} className="btn-quiet !py-1" onClick={() => see(t)}>{t.toFixed(2)} s</button>)}</p>}
        </div>}
        {error && <p role="alert" className="text-fail">{error}</p>}
      </div>
    </Card>
  )
}
