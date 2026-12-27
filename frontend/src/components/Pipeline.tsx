import { useEffect, useMemo, useRef, useState } from 'react'
import { AGENTS, ROLE, agentMeta, type AgentMeta } from '../lib/agents'
import type { MemoryItem, NodeExecution, RunEvent, RunStatus } from '../types'
import { Icon, IconGlyph } from './ui/Icon'

type St = 'done' | 'active' | 'attention' | 'error' | 'pending' | 'skipped' | 'idle'
type Loop = 'judge' | 'verifier' | 'human'

/** Use saved transitions for reopened runs. Transport retries are not new engineering drafts. */
function useStages(events: RunEvent[], status: RunStatus | null, auto: boolean, executions?: NodeExecution[]) {
  return useMemo(() => {
    const order = AGENTS.map((s) => s.id)
    const loops: Record<Loop, number> = { judge: 0, verifier: 0, human: 0 }
    if (executions?.length && status !== 'running') {
      const steps = executions.filter(e => e.node !== 'workflow')
      const agent = (e: NodeExecution) => e.node === 'load_dataset' ? 'memory' : e.agent
      const done = steps.filter(e => e.status === 'succeeded')
      const drafts = done.filter(e => e.node === 'draft_requirements').length
      for (const row of done) {
        if (row.next_node === 'draft_requirements' && row.node === 'validate') loops.judge++
        if (row.next_node === 'draft_requirements' && row.node === 'verify') loops.verifier++
        if (row.node === 'apply_decision' && row.next_node === 'retrieve_memory') loops.human++
      }
      const latest = steps[steps.length - 1]
      const states = order.map((id): St => {
        if (id === 'human' && status === 'waiting_review') return 'attention'
        if (id === 'judge' && status === 'invalid_model') return 'error'
        if (latest && id === agent(latest) && ['failed', 'running', 'interrupted'].includes(latest.status)) return 'error'
        if (done.some(e => agent(e) === id)) return 'done'
        return status === 'waiting_review' ? 'skipped' : 'pending'
      })
      return { states, drafts, loops }
    }
    const seen = events.filter((e) => e.agent && order.includes(e.agent))
    const last = seen.length ? order.indexOf(seen[seen.length - 1].agent!) : -1
    const drafts = events.filter((e) => e.type === 'agent_finished' && e.agent === 'requirements').length
    const stateOf = (i: number, id: string): St => {
      if (!status) return 'idle'
      if (status === 'completed') return id === 'human' && auto ? 'skipped' : 'done'
      if (status === 'invalid_model') return id === 'judge' ? 'error' : i < 1 ? 'done' : 'pending'
      if ((status === 'failed' || status === 'interrupted') && i === last) return 'error'
      if (i < last) return 'done'
      if (i === last) return status === 'waiting_review' && id === 'human' ? 'attention' : status === 'running' ? 'active' : 'done'
      return 'pending'
    }
    // Which critic sent the draft back? Look at the last checker before every new draft.
    let firstDraft = true
    events.forEach((e, k) => {
      if (e.type !== 'agent_finished' || e.agent !== 'requirements') return
      if (firstDraft) { firstDraft = false; return }
      for (let j = k - 1; j >= 0; j--) {
        const a = events[j].agent
        if (a === 'judge' || a === 'verifier' || a === 'human') { loops[a]++; break }
      }
    })
    return { states: AGENTS.map((a, i) => stateOf(i, a.id)), drafts, loops }
  }, [events, status, auto, executions])
}

/** The agent working right now (or the last one that spoke), with its latest message. */
export function currentStage(events: RunEvent[]): { agent: AgentMeta; message: string } | null {
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i]
    if (e.agent && AGENTS.some((a) => a.id === e.agent)) return { agent: agentMeta(e.agent), message: e.message }
  }
  return null
}

const W = 1180, H = 310, Y = 148, R = 27
const XS = [70, 200, 330, 470, 610, 740, 870, 1000], END = 1118
const STATE_RING: Record<St, string> = { done: '#3DD6A0', active: '#3BE0F0', attention: '#F2A516', error: '#FF6B5A', pending: '#22304F', skipped: '#22304F', idle: '' }

function Arc({ from, to, h, label, used, tone = '#8DB4FA', below = false, dashed = false }:
  { from: number; to: number; h: number; label: string; used: number; tone?: string; below?: boolean; dashed?: boolean }) {
  // Below the line, start under the node labels so the curve never crosses text.
  const y0 = below ? Y + R + 46 : Y - R - 4, yc = below ? y0 + h : Y - h
  const d = `M${from},${y0} C${from},${yc} ${to},${yc} ${to},${y0}`
  const on = used > 0
  const peak = y0 + 0.75 * (yc - y0)
  const mid = (from + to) / 2, ly = below ? peak + 16 : yc + 22
  const text = `${label}${on ? `  ×${used}` : ''}`
  return (
    <g opacity={on ? 1 : 0.75}>
      <path d={d} fill="none" stroke={on ? tone : '#3A4A6B'} strokeWidth={on ? 2.2 : 1.4} strokeDasharray={dashed || !on ? '5 5' : undefined}
        className={on ? 'edge-flow' : undefined} markerEnd={`url(#arrow-${on ? 'on' : 'off'})`} />
      {/* Dark backing pill keeps the label legible where another loop crosses it. */}
      <rect x={mid - text.length * 3.25 - 8} y={ly - 12.5} width={text.length * 6.5 + 16} height={18} rx={9} fill="#0A1121" opacity=".92" />
      <text x={mid} y={ly} textAnchor="middle" fontSize="11.5" fill={on ? tone : '#7F8FAD'} fontWeight={on ? 600 : 400}>{text}</text>
    </g>
  )
}

/**
 * The LangGraph pipeline as it really is: a straight line of agents, three critics that can send the draft
 * back to the writer, mandatory review, and a judge that can stop everything.
 */
export function OrchestrationGraph({ events, status, auto, executions }: {
  events: RunEvent[]; status: RunStatus | null; auto: boolean; executions?: NodeExecution[]
}) {
  const { states, drafts, loops } = useStages(events, status, auto, executions)
  const [hover, setHover] = useState<number | null>(null)
  const activeIdx = states.findIndex((s) => s === 'active' || s === 'attention')
  const focus = hover ?? (activeIdx >= 0 ? activeIdx : null)
  const done = status === 'completed'
  const stopped = status === 'invalid_model'

  return (
    <div className="cockpit">
      <div className="cockpit-grid overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="block w-full min-w-[860px]" role="img" aria-label="Agent orchestration graph">
          <defs>
            {(['on', 'off'] as const).map((k) => (
              <marker key={k} id={`arrow-${k}`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0,0 L10,5 L0,10 z" fill={k === 'on' ? '#C9D5EA' : '#3A4A6B'} />
              </marker>
            ))}
            <radialGradient id="node-glow"><stop offset="0%" stopColor="#3BE0F0" stopOpacity=".35" /><stop offset="100%" stopColor="#3BE0F0" stopOpacity="0" /></radialGradient>
          </defs>

          {/* Feedback loops: every critic can send the draft back to the generative writer. */}
          <Arc from={XS[1]} to={XS[3] - 6} h={88} label="judge finds errors → redraft" used={loops.judge} tone="#8DB4FA" />
          <Arc from={XS[4]} to={XS[3] + 6} h={88} label="physics fails → stricter value" used={loops.verifier} tone="#8DB4FA" />
          <Arc from={XS[7]} to={XS[3]} h={136} label="you send it back with a comment" used={loops.human} tone="#F8C45C" />

          {/* Main line */}
          {XS.map((x, i) => {
            const nx = i < XS.length - 1 ? XS[i + 1] : END
            const a = states[i], b = states[i + 1] ?? (done ? 'done' : 'pending')
            const flowing = a === 'done' && (b === 'active' || b === 'attention')
            const lit = a === 'done' && (b === 'done' || b === 'skipped' || flowing) || status === null
            if (i === XS.length - 1 && auto && done) return null
            return <line key={i} x1={x + R + 3} x2={nx - R - 6} y1={Y} y2={Y} stroke={flowing ? '#3BE0F0' : lit ? '#6E8BC4' : '#2A3858'} strokeWidth={flowing ? 2.6 : 2}
              className={flowing ? 'edge-flow' : undefined} markerEnd={`url(#arrow-${lit || flowing ? 'on' : 'off'})`} />
          })}

          {/* Gate bypass and judge stop */}

          <g opacity={stopped ? 1 : 0.5}>
            <line x1={XS[1]} x2={XS[1]} y1={Y + R + 46} y2={Y + 98} stroke={stopped ? '#FF6B5A' : '#3A4A6B'} strokeDasharray="5 5" strokeWidth={stopped ? 2.2 : 1.4} />
            <rect x={XS[1] - 82} y={Y + 98} width={164} height={28} rx={14} fill={stopped ? '#3B1512' : '#121C33'} stroke={stopped ? '#FF6B5A' : '#2A3858'} />
            <text x={XS[1]} y={Y + 116} textAnchor="middle" fontSize="11.5" fill={stopped ? '#FFB4AA' : '#7F8FAD'} fontWeight={600}>broken diagram → run stops</text>
          </g>

          {/* Agents */}
          {AGENTS.map((a, i) => {
            const st = states[i], role = ROLE[a.role], x = XS[i]
            const dim = st === 'pending' || st === 'skipped'
            const ring = st === 'idle' ? role.color : STATE_RING[st]
            return (
              <g key={a.id} transform={`translate(${x},${Y})`} opacity={dim ? 0.5 : 1} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} className="cursor-default">
                <title>{`${a.label} — ${a.long}`}</title>
                {(st === 'active' || st === 'attention') && <circle r={R + 22} fill="url(#node-glow)" />}
                {st === 'attention' && <circle r={R + 4} fill="none" stroke="#F2A516" strokeWidth="2" className="origin-center motion-safe:animate-ping2" />}
                <circle r={R + 4} fill="#0A1121" stroke={ring} strokeWidth={st === 'pending' ? 1.5 : 2.5} strokeDasharray={st === 'skipped' ? '4 4' : undefined} />
                {st === 'active' && <circle r={R + 4} fill="none" stroke="#3BE0F0" strokeWidth="3" strokeDasharray="22 160" className="origin-center motion-safe:animate-sweep" />}
                <circle r={R - 2} fill={role.color} fillOpacity={st === 'idle' || st === 'done' || st === 'active' || st === 'attention' ? 0.22 : 0.1} />
                <IconGlyph name={a.icon} x={0} y={0} size={22} color={role.glow} />
                {st === 'done' && <g transform={`translate(${R - 2},${-R + 2})`}><circle r={8} fill="#3DD6A0" /><path d="M-3.5 0l2.3 2.3L3.8-2.6" stroke="#0A1121" strokeWidth="2" fill="none" strokeLinecap="round" /></g>}
                {st === 'error' && <g transform={`translate(${R - 2},${-R + 2})`}><circle r={8} fill="#FF6B5A" /><text y={4} textAnchor="middle" fontSize="12" fontWeight="700" fill="#0A1121">!</text></g>}
                {a.id === 'requirements' && drafts > 1 && <g transform={`translate(${-R + 2},${-R + 2})`}><circle r={10} fill="#9B5DE5" /><text y={4} textAnchor="middle" fontSize="10.5" fontWeight="700" fill="#fff">×{drafts}</text></g>}
                <text y={R + 22} textAnchor="middle" fontSize="14" fontWeight="700" fill="#FFFFFF" fontFamily="Bricolage Grotesque, system-ui">{a.label}</text>
                <text y={R + 38} textAnchor="middle" fontSize="11" fill="#7F8FAD">{st === 'skipped' ? 'not needed' : a.desc}</text>
              </g>
            )
          })}

          {/* Outcome */}
          <g transform={`translate(${END},${Y})`} opacity={done ? 1 : 0.5}>
            <rect x={-34} y={-22} width={68} height={44} rx={10} fill={done ? '#0E3326' : '#121C33'} stroke={done ? '#3DD6A0' : '#2A3858'} strokeWidth="2" />
            <IconGlyph name={done ? 'check' : 'link'} x={0} y={0} size={20} color={done ? '#3DD6A0' : '#7F8FAD'} />
            <text y={40} textAnchor="middle" fontSize="12.5" fontWeight="700" fill="#fff">Traced</text>
            <text y={55} textAnchor="middle" fontSize="11" fill="#7F8FAD">SysML export</text>
          </g>
        </svg>
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-cockpit-line px-5 py-3 text-xs">
        {(Object.keys(ROLE) as (keyof typeof ROLE)[]).map((k) => (
          <span key={k} className="flex items-center gap-1.5 text-cockpit-dim"><span className="h-2.5 w-2.5 rounded-full" style={{ background: ROLE[k].color }} />{ROLE[k].label}</span>
        ))}
        <span className="ml-auto min-h-[1.25rem] text-cockpit-text">
          {focus !== null
            ? <><span className="font-semibold" style={{ color: ROLE[AGENTS[focus].role].glow }}>{AGENTS[focus].label}:</span> {AGENTS[focus].long}</>
            : <span className="text-cockpit-dim">Hover an agent to see what it does.</span>}
        </span>
      </div>
    </div>
  )
}

const time = (ts: number) => new Date(ts * 1000).toLocaleTimeString([], { hour12: false })
const ROW_TONE: Record<string, string> = { interrupt: 'bg-signalsoft', run_failed: 'bg-failsoft', run_completed: 'bg-passsoft' }

/** Live event log, one avatar per agent (colour = role) so the hand-offs between agents read like a conversation. */
export function AgentTimeline({ events }: { events: RunEvent[] }) {
  const end = useRef<HTMLLIElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [events.length])
  if (!events.length) return <p className="p-6 text-sm text-graphite">Nothing yet. Each agent step appears here as it happens.</p>
  return (
    <ul className="max-h-[560px] overflow-auto py-2" aria-live="polite">
      {events.map((e, idx) => {
        const report = e.type === 'verification' ? (e.data.report as { outcomes: { scenario_id: string; name: string; passed: boolean }[] } | undefined) : undefined
        const m = agentMeta(e.agent), role = ROLE[m.role]
        const started = e.type === 'agent_started'
        return (
          <li key={e.seq} className={`relative flex gap-3 px-5 py-2 text-sm motion-safe:animate-rise ${ROW_TONE[e.type] ?? ''}`}>
            {idx < events.length - 1 && <span className="absolute bottom-0 left-[33px] top-9 w-px bg-rule" aria-hidden />}
            <span className="relative grid h-7 w-7 shrink-0 place-items-center rounded-full" style={{ background: started ? '#fff' : role.soft, color: role.color, boxShadow: `inset 0 0 0 1.5px ${role.color}` }}>
              <Icon name={m.icon} className="h-3.5 w-3.5" />
            </span>
            <span className="min-w-0 flex-1 pt-0.5">
              <span className="flex flex-wrap items-baseline gap-x-2">
                <span className="font-semibold">{m.label}</span>
                <span className={started ? 'text-graphite' : 'text-ink'}>{e.message}</span>
                <span className="ml-auto text-[11px] tabular-nums text-graphite">{time(e.ts)}</span>
              </span>
              {report && (
                <span className="mt-1.5 flex flex-wrap gap-1.5">
                  {report.outcomes.map((o) => <span key={o.scenario_id} className={`chip ${o.passed ? '!border-pass/40 !bg-passsoft text-pass' : '!border-fail/40 !bg-failsoft text-fail'}`}><Icon name={o.passed ? 'check' : 'x'} className="h-3 w-3" />{o.name}</span>)}
                </span>
              )}
              {e.type === 'gate' && Array.isArray(e.data.reasons) && e.data.reasons.length > 0 && (
                <ul className="mt-1 list-disc pl-5 text-xs text-graphite">{(e.data.reasons as string[]).map((r, i) => <li key={i}>{r}</li>)}</ul>
              )}
              {e.type === 'memory' && Array.isArray(e.data.hits) && e.data.hits.length > 0 && (
                <details className="mt-1 text-xs text-graphite">
                  <summary className="cursor-pointer font-medium text-mem">Show what was recalled</summary>
                  <ul className="mt-1 space-y-1">
                    {(e.data.hits as MemoryItem[]).map((h) => <li key={h.id}><span className="chip mr-1">{h.kind}</span>{h.text.slice(0, 140)}{h.text.length > 140 ? '…' : ''}</li>)}
                  </ul>
                </details>
              )}
            </span>
          </li>
        )
      })}
      <li ref={end} />
    </ul>
  )
}
