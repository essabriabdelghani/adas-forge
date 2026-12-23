import type { Kind, SystemModel } from '../types'

/** Block kinds follow the signal: perceive (blue) → decide (indigo) → act (orange), plus the people around it. */
export const KIND_COLOR: Record<Kind, string> = {
  sensor: '#2E6BE6', controller: '#5B4BD1', actuator: '#D9731A', hmi: '#0E9F8E', actor: '#64748B', other: '#94A3B8',
}
export const KIND_ICON: Record<Kind, 'radar' | 'cpu' | 'zap' | 'eye' | 'user' | 'layers'> = {
  sensor: 'radar', controller: 'cpu', actuator: 'zap', hmi: 'eye', actor: 'user', other: 'layers',
}
export const KIND_ROLE: Record<Kind, string> = {
  sensor: 'perceives', controller: 'decides', actuator: 'acts', hmi: 'informs the driver', actor: 'person', other: 'other',
}

/** Placement en couches (longest-path) : gauche → droite, suffisant pour un diagramme de blocs lisible. */
export function layered(model: SystemModel): Record<string, { x: number; y: number }> {
  const layer: Record<string, number> = {}
  model.blocks.forEach((b) => (layer[b.id] = 0))
  for (let pass = 0; pass < model.blocks.length; pass++) {
    for (const l of model.links) {
      if (l.source !== l.target) layer[l.target] = Math.min(Math.max(layer[l.target], layer[l.source] + 1), model.blocks.length)
    }
  }
  const rows: Record<number, number> = {}
  const pos: Record<string, { x: number; y: number }> = {}
  for (const b of model.blocks) {
    const col = layer[b.id]
    rows[col] = (rows[col] ?? -1) + 1
    pos[b.id] = { x: col * 205, y: rows[col] * 88 }
  }
  return pos
}
