import { useCallback, useEffect, useRef, useState } from 'react'
import { API, api } from '../api'
import { safeId } from './ids'
import { draftKey } from './reviewDraft'
import type { Decision, Policy, RunEvent, Snapshot } from '../types'

const REFRESH_ON = ['interrupt', 'run_completed', 'run_failed', 'resumed', 'interrupted', 'recovering']

/** Démarre un run, suit ses événements en SSE (timeline) et garde un instantané à jour (état du graphe). */
export function useRun() {
  const [runId, setRunId] = useState<string | null>(null)
  const [events, setEvents] = useState<RunEvent[]>([])
  const [snap, setSnap] = useState<Snapshot | null>(null)
  const [browsing, setBrowsing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [syncError, setSyncError] = useState<string | null>(null)
  const inFlight = useRef(new Set<string>())
  const [submitting, setSubmitting] = useState(false)
  const request = useRef(0)
  const active = useRef<string | null>(null)

  const refresh = useCallback(async (id: string) => {
    if (active.current !== id) return
    const ticket = ++request.current
    try {
      const s = await api.getRun(id)
      if (active.current !== id || ticket !== request.current) return
      setSnap(s)
      setSyncError(null)
    } catch (e) {
      if (active.current === id && ticket === request.current) setSyncError((e as Error).message)
    }
  }, [])

  useEffect(() => {
    if (!runId) return
    const es = new EventSource(`${API}/api/runs/${safeId(runId)}/events`)
    es.onopen = () => void refresh(runId)
    es.onmessage = (m) => {
      if (active.current !== runId) return
      const e: RunEvent = JSON.parse(m.data)
      setEvents(prev => {
        // The event bus starts numbering from one again after a server restart.
        if (e.seq === 1 && prev[0]?.ts !== e.ts) return [e]
        return prev.some(x => x.seq === e.seq) ? prev : [...prev, e]
      })
      if (REFRESH_ON.includes(e.type)) void refresh(runId)
    }
    return () => es.close()
  }, [runId, refresh])

  const open = useCallback(async (id: string, fromHistory = true) => {
    active.current = id
    setSubmitting(inFlight.current.has(id))
    setBrowsing(fromHistory)
    setError(null); setSyncError(null); setEvents([]); setSnap(null); setRunId(id)
    await refresh(id)
  }, [refresh])

  // Restore only a run ID. The server owns the current revision and gate.
  useEffect(() => {
    const id = sessionStorage.getItem('adas.review')
    if (id && /^[a-f0-9]{32}$/.test(id)) void open(id, false)
  }, [open])

  useEffect(() => {
    if (runId && snap && ['waiting_review', 'completed'].includes(snap.status)) {
      sessionStorage.setItem('adas.review', safeId(runId))
    }
  }, [runId, snap])

  const start = useCallback(async (source: string, title: string, policy: Policy) => {
    sessionStorage.removeItem('adas.review')
    active.current = null
    setRunId(null)
    setError(null); setSyncError(null); setEvents([]); setSnap(null)
    try { await open((await api.startRun(source, title, policy)).run_id, false) } catch (e) { setError((e as Error).message) }
  }, [open])

  const resume = useCallback(async (decision?: Decision, token?: string) => {
    if (!runId || inFlight.current.has(runId)) return
    inFlight.current.add(runId)
    setSubmitting(true)
    setError(null)
    try {
      if (decision) {
        await api.review(runId, decision, token)
        sessionStorage.removeItem(draftKey(runId, decision.gate_id))
      }
      else await api.recover(runId)
      if (active.current !== runId) return
      setBrowsing(false)
      setSnap(s => s && (decision ? s.pending_review?.gate_id === decision.gate_id : s.status === 'interrupted')
        ? { ...s, status: 'running', pending_review: null } : s)
      await refresh(runId)
    } catch (e) {
      if (active.current === runId) {
        setError((e as Error).message)
        await refresh(runId)
      }
    } finally {
      inFlight.current.delete(runId)
      if (active.current === runId) setSubmitting(false)
    }
  }, [runId, refresh])

  const review = useCallback((d: Decision, token?: string) => resume(d, token), [resume])
  const recover = useCallback(async () => {
    if (snap?.status === 'interrupted') await resume()
  }, [snap?.status, resume])

  // Reconcile even if the worker disappeared without sending a final event.
  useEffect(() => {
    if (!runId || (snap && snap.status !== 'running' && !syncError)) return
    let live = true
    let timer: number
    const poll = async () => {
      await refresh(runId)
      if (live) timer = window.setTimeout(poll, 3000)
    }
    timer = window.setTimeout(poll, 3000)
    return () => { live = false; window.clearTimeout(timer) }
  }, [runId, snap?.status, syncError, refresh])

  const reset = useCallback(() => {
    sessionStorage.removeItem('adas.review')
    active.current = null; setRunId(null); setEvents([]); setSnap(null); setError(null); setSyncError(null)
  }, [])

  const status = snap?.status ?? (runId ? 'running' : null)
  return { runId, events, snap, status, error: error ?? syncError, start, open, browsing, review, submitting, recover, reset }
}
