import { useCallback, useEffect, useRef, useState } from 'react'
import { API, api } from '../api'
import type { Decision, Policy, RunEvent, Snapshot } from '../types'

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
const SETTLE_ON = ['interrupt', 'run_completed', 'run_failed', 'resumed']

/** Démarre un run, suit ses événements en SSE (timeline) et garde un instantané à jour (état du graphe). */
export function useRun() {
  const [runId, setRunId] = useState<string | null>(null)
  const [events, setEvents] = useState<RunEvent[]>([])
  const [snap, setSnap] = useState<Snapshot | null>(null)
  const [browsing, setBrowsing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const settling = useRef(0)
  const active = useRef<string | null>(null)

  const refresh = useCallback(async (id: string) => {
    try {
      const s = await api.getRun(id)
      if (active.current === id) setSnap(s)
    } catch (e) { if (active.current === id) setError((e as Error).message) }
  }, [])

  // Le statut « waiting_review » est posé juste après l'événement : on interroge jusqu'à stabilisation.
  const settle = useCallback(async (id: string) => {
    const ticket = ++settling.current
    for (let i = 0; i < 25 && ticket === settling.current; i++) {
      const s = await api.getRun(id).catch(() => null)
      if (active.current !== id || ticket !== settling.current) return
      if (s) setSnap(s)
      if (s && s.status !== 'running') return
      await sleep(300)
    }
  }, [])

  useEffect(() => {
    if (!runId) return
    const es = new EventSource(`${API}/api/runs/${runId}/events`)
    es.onmessage = (m) => {
      if (active.current !== runId) return
      const e: RunEvent = JSON.parse(m.data)
      setEvents((prev) => (prev.some((x) => x.seq === e.seq) ? prev : [...prev, e]))
      if (SETTLE_ON.includes(e.type)) void settle(runId)
      else if (e.type === 'agent_finished') void refresh(runId)
    }
    return () => es.close()
  }, [runId, refresh, settle])

  const open = useCallback(async (id: string, fromHistory = true) => {
    settling.current++
    active.current = id
    setBrowsing(fromHistory)
    setError(null); setEvents([]); setSnap(null); setRunId(id)
    await refresh(id)
  }, [refresh])

  const start = useCallback(async (source: string, title: string, policy: Policy) => {
    active.current = null
    setRunId(null)
    setError(null); setEvents([]); setSnap(null)
    try { await open((await api.startRun(source, title, policy)).run_id, false) } catch (e) { setError((e as Error).message) }
  }, [open])

  const review = useCallback(async (d: Decision) => {
    if (!runId) return
    setError(null)
    try {
      await api.review(runId, d)
      if (active.current !== runId) return
      setBrowsing(false)
      setSnap((s) => (s ? { ...s, status: 'running', pending_review: null } : s))
      void settle(runId)
    } catch (e) {
      if (active.current === runId) {
        setError((e as Error).message)
        await refresh(runId)
      }
    }
  }, [runId, settle, refresh])

  const reset = useCallback(() => { settling.current++; active.current = null; setRunId(null); setEvents([]); setSnap(null); setError(null) }, [])

  const status = snap?.status ?? (runId ? 'running' : null)
  return { runId, events, snap, status, error, start, open, browsing, review, reset }
}
