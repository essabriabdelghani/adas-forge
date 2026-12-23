import type { useRun } from './useRun'

export type View = 'overview' | 'diagram' | 'agents' | 'review' | 'verify' | 'video' | 'trace' | 'export' | 'memory'
export type Run = ReturnType<typeof useRun>
