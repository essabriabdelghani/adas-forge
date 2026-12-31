import type { Requirement, VideoSelection } from '../types'

export type Draft = { citation?: VideoSelection; draft: Requirement[]; editing: boolean; feedback: string; asRule: boolean }
export const draftKey = (id: string, gate: number) => `adas.draft.${id}.${gate}`

// Store only local work for this gate. Credentials and reviewer identity stay in memory.
export function readDraft(key: string): Draft | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(key) ?? 'null')
    if (value && (!value.citation || (typeof value.citation.video_id === 'string' &&
        typeof value.citation.event_id === 'string' && typeof value.citation.requirement_uid === 'string' &&
        Number.isInteger(value.citation.requirement_version))) && typeof value.editing === 'boolean' && typeof value.feedback === 'string' &&
        typeof value.asRule === 'boolean' && Array.isArray(value.draft) &&
        value.draft.every((r: Requirement) => typeof r?.text === 'string' && typeof r.id === 'string' &&
          typeof r.rationale === 'string' && Array.isArray(r.block_ids))) return value
  } catch { /* A missing or invalid draft cannot override a published revision. */ }
  return null
}
