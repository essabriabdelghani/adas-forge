import { useEffect, useState } from 'react'
import { api } from '../api'
import { safeId } from './ids'
import type { VideoResult } from '../types'

export const VIDEO_KEY = 'adas.video'

export function useVideo() {
  const [videoId, setId] = useState(() => {
    const saved = sessionStorage.getItem(VIDEO_KEY)
    return saved && /^(?:[a-f0-9]{8}|[a-f0-9]{32})$/.test(saved) ? saved : null
  })
  const [result, setResult] = useState<VideoResult | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [pollError, setPollError] = useState('')
  const [paused, setPaused] = useState(false)
  const selectVideo = (id: string | null) => {
    setPaused(false); setPollError(''); setId(id)
    if (id) sessionStorage.setItem(VIDEO_KEY, safeId(id))
    else { sessionStorage.removeItem(VIDEO_KEY); setResult(null) }
    setAttempt(n => n + 1)
  }
  useEffect(() => {
    if (!videoId) return
    let stopped = false, failures = 0
    let timer: number, controller: AbortController
    const tick = async () => {
      controller = new AbortController()
      const timeout = window.setTimeout(() => controller.abort(), 20000)
      try {
        const r = await api.getVideo(videoId, controller.signal)
        if (stopped) return
        if (r.id !== videoId) throw new Error('Unexpected video ID.')
        failures = 0
        setPollError('')
        setResult(r)
        if (r.status === 'queued' || r.status === 'running') timer = window.setTimeout(tick, 700)
      } catch (e) {
        if (stopped) return
        failures++
        const again = failures <= 3
        setPaused(!again)
        setPollError(`Cannot refresh ${videoId}. ${(e as Error).message} ${again ? 'Retrying…' : 'Polling paused. The job may still be running.'}`)
        if (again) timer = window.setTimeout(tick, 1000 * 2 ** (failures - 1))
      } finally { window.clearTimeout(timeout) }
    }
    void tick()
    return () => { stopped = true; controller.abort(); window.clearTimeout(timer) }
  }, [videoId, attempt])

  const current = result?.id === videoId ? result : null
  const pending = !paused && !!videoId && (!current || current.status === 'queued' || current.status === 'running')
  const failure = current?.status === 'failed' || current?.status === 'interrupted'
    ? current.error || 'The analysis stopped.' : ''
  return { videoId, current, result, selectVideo, pending, failure, pollError }
}
