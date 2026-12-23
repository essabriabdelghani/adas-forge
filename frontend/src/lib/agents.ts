import type { IconName } from '../components/ui/Icon'

/**
 * Who does what in the pipeline. The role, not the agent, decides the colour:
 * a visitor sees at a glance that a single step is generative and everything else checks it.
 */
export type Role = 'ai' | 'code' | 'memory' | 'human'

export const ROLE: Record<Role, { label: string; short: string; color: string; soft: string; glow: string; text: string }> = {
  ai: { label: 'Generative AI', short: 'LLM', color: '#9B5DE5', soft: '#F1E8FC', glow: '#C4A2F5', text: 'text-ai' },
  code: { label: 'Deterministic code', short: 'Code', color: '#3B7BF0', soft: '#E3ECFD', glow: '#8DB4FA', text: 'text-code' },
  memory: { label: 'Long-term memory', short: 'Memory', color: '#0EA5BF', soft: '#DDF5F9', glow: '#67D8EA', text: 'text-mem' },
  human: { label: 'Human in the loop', short: 'You', color: '#F2A516', soft: '#FFF3D6', glow: '#F8C45C', text: 'text-[#9A6500]' },
}

export interface AgentMeta { id: string; label: string; role: Role; icon: IconName; desc: string; long: string }

/** Same order as the LangGraph pipeline (parser → … → human). */
export const AGENTS: AgentMeta[] = [
  { id: 'parser', label: 'Parser', role: 'code', icon: 'scan', desc: 'Reads the diagram', long: 'Turns the Mermaid flowchart into a typed block model: sensors, controllers, actuators, HMI, actors.' },
  { id: 'judge', label: 'Judge', role: 'code', icon: 'scale', desc: 'Checks the rules', long: 'Plain-code checks of the model structure, then of every drafted requirement. It stops the run when the diagram is broken.' },
  { id: 'memory', label: 'Memory', role: 'memory', icon: 'brain', desc: 'Recalls what you taught it', long: 'Searches your rules, your past reviews and the standards notes. Your rules always rank first.' },
  { id: 'requirements', label: 'Writer', role: 'ai', icon: 'sparkles', desc: 'Drafts requirements', long: 'The only generative step: an LLM drafts requirements with an ASIL, a verification method and a rationale.' },
  { id: 'verifier', label: 'Verifier', role: 'code', icon: 'gauge', desc: 'Simulates the physics', long: 'Builds the weakest car the requirements still allow and drives it through the braking scenarios.' },
  { id: 'adversary', label: 'Adversary', role: 'code', icon: 'target', desc: 'Hunts for failures', long: 'Searches thousands of speed and distance combinations for the ones that break the system.' },
  { id: 'gate', label: 'Gate', role: 'code', icon: 'gate', desc: 'Decides if you are needed', long: 'Asks you only when something is critical: ASIL C or D, judge warnings or failing scenarios.' },
  { id: 'human', label: 'You', role: 'human', icon: 'user', desc: 'Final decision', long: 'Approve, edit, or send the draft back. A comment can become a rule the agents keep forever.' },
]

const SYSTEM: AgentMeta = { id: 'system', label: 'System', role: 'code', icon: 'cpu', desc: 'Orchestrator', long: 'The LangGraph orchestrator.' }
export const agentMeta = (id: string | null | undefined): AgentMeta => AGENTS.find((a) => a.id === id) ?? { ...SYSTEM, label: id ?? 'System' }

/** ASIL is a risk ladder (QM → D): a single warm ramp so higher means hotter. */
export const ASIL_COLOR: Record<string, { bg: string; fg: string; label: string }> = {
  QM: { bg: '#E2E8F0', fg: '#334155', label: 'Quality managed, no safety goal' },
  A: { bg: '#FDE7C8', fg: '#7A4A06', label: 'Lowest safety integrity' },
  B: { bg: '#FBC58A', fg: '#6B3A00', label: 'Low-medium safety integrity' },
  C: { bg: '#F2864E', fg: '#FFFFFF', label: 'High safety integrity' },
  D: { bg: '#C8342A', fg: '#FFFFFF', label: 'Highest safety integrity' },
}
