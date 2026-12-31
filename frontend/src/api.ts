import type { ExecutionLog, SimulationPreview, SimulationRecord, EngineeringHistory, RunSummary, Decision, Example, Health, Issue, MemoryItem, Policy, RiskMap, Scenario, SimResult, Snapshot, SystemModel, VideoParams, VideoResult, Detectors } from './types'

import type { AebVideo, NexarClip, VideoRecord } from './types'

import { safeId } from './lib/ids'

export const API = import.meta.env.VITE_API_URL ?? ''

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}/api${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail
    const message = Array.isArray(detail) ? detail.map(item => item.msg).join(' · ')
      : typeof detail === 'string' ? detail : detail?.message
    throw new Error(message || `${res.status} ${res.statusText}`)
  }
  return res.json()
}
const post = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) })

export const api = {
  health: () => call<Health>('/health'),
  examples: () => call<Example[]>('/examples'),
  parse: (source: string) => call<{ model: SystemModel; issues: Issue[] }>('/diagram/parse', post({ source })),
  startRun: (source: string, title: string, policy: Policy) => call<{ run_id: string }>('/runs', post({ source, title, policy })),
  recentRuns: () => call<RunSummary[]>('/runs'),
  executions: (id: string) => call<ExecutionLog>(`/runs/${safeId(id)}/executions`),
  recover: (id: string) => call<{run_id: string}>(`/runs/${safeId(id)}/recover`, post({})),
  history: (id: string) => call<EngineeringHistory>(`/runs/${safeId(id)}/history`),
  getRun: (id: string) => call<Snapshot>(`/runs/${safeId(id)}`),
  review: (id: string, d: Decision, token?: string) => call<{ ok: boolean }>(`/runs/${safeId(id)}/review`, {
    ...post(d), headers: token ? { Authorization: `Bearer ${token}` } : {},
  }),
  simulate: (s: Partial<Scenario>) => call<SimResult>('/simulate', post(s)),
  preview: (s: Partial<Scenario>) => call<SimulationPreview>('/simulate/preview', post(s)),
  scenarios: () => call<Scenario[]>('/simulate/scenarios'),
  suite: () => call<{ results: SimResult[] }>('/simulate/suite', post({})),
  savedSimulation: (id: string) => call<SimResult>(`/simulations/${safeId(id)}`),
  simulations: () => call<(SimulationRecord & {scenario_id: string})[]>('/simulations'),
  adversary: (params: Record<string, number>, obstacle_speed_kph: number) => call<RiskMap>('/adversary', post({ ...params, obstacle_speed_kph })),
  exportText: async (id: string, kind: 'sysml' | 'trace') => {
    const res = await fetch(`${API}/api/runs/${safeId(id)}/export/${kind}`)
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
    return res.text()
  },
  uploadVideo: async (file: File, p: VideoParams) => {
    const fd = new FormData()
    fd.append('file', file)
    Object.entries(p).forEach(([k, v]) => { if (v != null) fd.append(k, String(v)) })
    const res = await fetch(`${API}/api/video`, { method: 'POST', body: fd })
    if (!res.ok) {
      const detail = (await res.json().catch(() => null))?.detail
      throw new Error(Array.isArray(detail) ? detail.map(item => item.msg).join(' · ') : detail || res.statusText)
    }
    return (await res.json()) as { video_id: string }
  },
  detectors: () => call<Detectors>('/detectors'),
  recentVideos: () => call<VideoRecord[]>('/video'),
  nexarClips: () => call<NexarClip[]>('/video/nexar'),
  analyzeNexar: (id: string, p: VideoParams) => call<{ video_id: string }>(`/video/nexar/${safeId(id)}`, post(p)),
  interruptVideo: (id: string) => call<{ ok: boolean }>(`/video/${safeId(id)}/interrupt`, post({})),
  videoEvidence: (id: string, stored: boolean) => `${API}/api/video/${safeId(id)}${stored ? '/evidence' : ''}`,
  getVideo: (id: string, signal?: AbortSignal) => call<VideoResult>(`/video/${safeId(id)}`, { signal }),
  processedUrl: (id: string, download = false) => `${API}/api/video/${safeId(id)}/processed${download ? '?download=true' : ''}`,
  aebVideo: (id: string) => call<AebVideo>(`/video/${safeId(id)}/aeb`),
  buildAebVideo: (id: string, contact_s: number | null) => call<AebVideo>(`/video/${safeId(id)}/aeb`, post({ contact_s })),
  aebVideoUrl: (id: string, version: string, download = false) =>
    `${API}/api/video/${safeId(id)}/aeb/file?v=${version.slice(0, 12)}${download ? '&download=true' : ''}`,
  videoUrl: (id: string) => `${API}/api/video/${safeId(id)}/file`,
  memory: (kind?: string) => call<MemoryItem[]>(`/memory${kind ? `?kind=${kind}` : ''}`),
  addMemory: (kind: string, text: string) => call<MemoryItem>('/memory', post({ kind, text })),
  deleteMemory: (id: string) => call<{ ok: boolean }>(`/memory/${safeId(id)}`, { method: 'DELETE' }),
}
