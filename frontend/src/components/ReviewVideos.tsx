import { useEffect, useState } from 'react'
import { api } from '../api'
import type { VideoRecord, VideoResult, VideoSelection } from '../types'
import { safeId } from '../lib/ids'
import { VideoEvidence } from './VideoEvidence'

export const selectionKey = (id: string, revision: number) => `adas.evidence.${id}.${revision}`

/** Keep only the four known fields, each reduced to a plain identifier or number. */
const plain = (s: VideoSelection): VideoSelection => ({
  video_id: s.video_id ? safeId(s.video_id) : '', event_id: s.event_id ? safeId(s.event_id) : '',
  ...(s.requirement_uid ? { requirement_uid: safeId(s.requirement_uid), requirement_version: Number(s.requirement_version) } : {}),
})

function restore(key: string): VideoSelection {
  const empty = { video_id: '', event_id: '' }
  try {
    const value = JSON.parse(sessionStorage.getItem(key) || 'null')
    if (value && /^[a-f0-9]{32}$/.test(value.video_id)) return plain(value)
  } catch { /* Discard unreadable tab state. */ }
  return empty
}

export function useReviewVideos(id: string, revision: number) {
  const key = selectionKey(id, revision)
  const [videos, setVideos] = useState<VideoRecord[]>([])
  const [origin, setOrigin] = useState<{ revision: number; event: string; id: string }>()
  const [selected, setSelected] = useState(() => restore(key))
  const [result, setResult] = useState<VideoResult>()
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const vid = selected.video_id
  const choose = (choice: VideoSelection) => {
    setSelected(choice)
    setError('')
    try {
      if (choice.video_id) sessionStorage.setItem(key, JSON.stringify(plain(choice)))
      else sessionStorage.removeItem(key)
    } catch { setError('Could not store the selection for reload. Check browser storage.') }
  }
  useEffect(() => {
    let active = true
    setError('')
    api.history(id).then(history => {
      if (!active) return
      setVideos(history.videos.filter(v => v.run_id === id && v.revision === revision && v.status === 'done'))
      const parent = history.revisions.find(r => r.revision === revision)?.provenance
      if (parent?.video && parent.input_revision) {
        setOrigin({ revision: parent.input_revision, event: parent.video.event_id, id: parent.video.video_id })
      }
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [id, revision, retry])
  useEffect(() => {
    if (!vid) return
    let active = true
    api.getVideo(vid).then(data => {
      if (data.id !== vid || data.status !== 'done' || !data.video_sha256 || data.processing.experimental_path_check ||
          data.revision_ref?.run_id !== id || data.revision_ref.revision !== revision)
        throw new Error('This analysis cannot be attached to the current revision.')
      if (active) setResult(data)
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [vid, id, revision, retry])
  const video = result?.id === vid ? result : undefined
  const event = video?.events.find(e => e.id === selected.event_id)
  const link = event?.requirements.find(q => q.uid === selected.requirement_uid && q.version === selected.requirement_version)
  const ready = !!video && !!event && (!event.requirements.length || !!link)
  const selection = ready ? { video_id: video.id, event_id: event.id, requirement_uid: link?.uid, requirement_version: link?.version } : undefined
  const note = video && link && event ? `Review evidence ${video.id}/${event.id}, track #${event.track_id} at ${event.anchor_s.toFixed(3)} s. ${event.evidence} ${link.reason} ${event.uncertainty}` : ''
  return { videos, video, vid, choose, event, link, selection, note, origin, error, retry: () => setRetry(n => n + 1),
    clear: () => { setError(''); setResult(undefined); choose({ video_id: '', event_id: '' }) },
    open: (id: string) => { setError(''); setResult(undefined); choose({ video_id: videos.find(v => v.id === id)?.id ?? '', event_id: '' }) } }
}

export function ReviewVideos({ evidence, revision, addNote, locked }: {
  evidence: ReturnType<typeof useReviewVideos>; revision: number; addNote?: () => void; locked: boolean
}) {
  const { videos, video, vid, event, link, choose, error, note } = evidence
  if (!videos.length && !vid && !error && !evidence.origin) return null
  return <fieldset disabled={locked} className="mb-4 min-w-0 space-y-3 rounded-xl border border-rule bg-white p-4 text-sm">
    {evidence.origin && <p className="break-words rounded-lg bg-code-soft p-3">
      This edit cites event {evidence.origin.event} from analysis {evidence.origin.id} on revision {evidence.origin.revision}.
      Inspect the original decision in Traceability. Run a new analysis to test this revision on video.
    </p>}
    <label className="block font-semibold">Video evidence for revision {revision}
      <select className="mt-2 block w-full" value={vid} onChange={e => evidence.open(e.target.value)}>
        <option value="">No video attached ({videos.length} analyses)</option>
        {videos.map(v => <option key={v.id} value={v.id}>{v.filename} · {v.id.slice(0, 8)}</option>)}
      </select>
    </label>
    {error && <p role="alert" className="text-fail">{error} <button className="btn-quiet" onClick={evidence.retry}>Retry evidence</button></p>}
    {vid && !video && !error && <p role="status">Checking saved evidence…</p>}
    {video && <>
      <div className="grid gap-3 md:grid-cols-2">
        <label>Risk event
          <select className="block w-full" value={event?.id ?? ''}
            onChange={e => choose({ video_id: video.id, event_id: video.events.find(r => r.id === e.target.value)?.id ?? '' })}>
            <option value="">Select an event</option>
            {video.events.map(e => <option key={e.id} value={e.id}>{e.id} · {e.kind.replace(/_/g, ' ')} · {e.anchor_s.toFixed(3)} s · #{e.track_id}</option>)}
          </select>
        </label>
        {event && (event.requirements.length ? <label>Associated requirement
          <select className="block w-full" value={link?.uid ?? ''} onChange={e => {
            const q = event.requirements.find(q => q.uid === e.target.value)
            choose({ video_id: video.id, event_id: event.id, requirement_uid: q?.uid, requirement_version: q?.version })
          }}>
            <option value="">Choose a linked requirement</option>
            {event.requirements.map(q => <option key={q.uid} value={q.uid}>{q.req_id} v{q.version}</option>)}
          </select>
        </label> : <p>No linked requirement. This event can only be attached as context.</p>)}
      </div>
      {link && <div className="space-y-2 rounded-lg bg-code-soft p-3">
        <strong>Proposed rationale for {link.req_id} v{link.version}</strong>
        <p className="break-words">{note}</p>
        <p>Document why this event needs review. No trigger or braking settings change. Check the draft before saving.</p>
        <button className="btn-primary" disabled={!addNote} onClick={addNote}>Add note to editable draft</button>
      </div>}
      <div className="cockpit p-4"><VideoEvidence result={video} /></div>
    </>}
    {vid && <button className="btn-quiet" onClick={evidence.clear}>Detach evidence</button>}
  </fieldset>
}
