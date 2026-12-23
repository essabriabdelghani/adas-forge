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
  const [error, setError] = useState<string | null>(null)
  const settling = useRef(0)

  const refresh = useCallback(async (id: string) => {
    try { setSnap(await api.getRun(id)) } catch (e) { setError((e as Error).message) }
  }, [])

  // Le statut « waiting_review » est posé juste après l'événement : on interroge jusqu'à stabilisation.
  const settle = useCallback(async (id: string) => {
    const ticket = ++settling.current
    for (let i = 0; i < 25 && ticket === settling.current; i++) {
      const s = await api.getRun(id).catch(() => null)
      if (s) setSnap(s)
      if (s && s.status !== 'running') return
      await sleep(300)
    }
  }, [])

  useEffect(() => {
    if (!runId) return
    const es = new EventSource(`${API}/api/runs/${runId}/events`)
    es.onmessage = (m) => {
      const e: RunEvent = JSON.parse(m.data)
      setEvents((prev) => (prev.some((x) => x.seq === e.seq) ? prev : [...prev, e]))
      if (SETTLE_ON.includes(e.type)) void settle(runId)
      else if (e.type === 'agent_finished') void refresh(runId)
    }
    return () => es.close()
  }, [runId, refresh, settle])

  const start = useCallback(async (source: string, title: string, policy: Policy) => {
    setError(null); setEvents([]); setSnap(null)
    try { setRunId((await api.startRun(source, title, policy)).run_id) } catch (e) { setError((e as Error).message) }
  }, [])

  const review = useCallback(async (d: Decision) => {
    if (!runId) return
    setError(null)
    try {
      await api.review(runId, d)
      setSnap((s) => (s ? { ...s, status: 'running', pending_review: null } : s))
      void settle(runId)
    } catch (e) { setError((e as Error).message) }
  }, [runId, settle])

  const reset = useCallback(() => { settling.current++; setRunId(null); setEvents([]); setSnap(null); setError(null) }, [])

  const status = snap?.status ?? (runId ? 'running' : null)
  return { runId, events, snap, status, error, start, review, reset }
}
