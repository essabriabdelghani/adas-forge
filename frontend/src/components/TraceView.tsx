import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useMemo, useState } from 'react'
import { KIND_COLOR, KIND_ICON } from '../lib/layout'
import type { Kind, Snapshot } from '../types'
import { Icon, type IconName } from './ui/Icon'

const ROW = 80, COL = 400, TOP = 60
type TNode = { kind: 'scenario' | 'requirement' | 'block' | 'header'; title: string; sub?: string; color: string; icon?: IconName; dim?: boolean }

function TraceNode({ data }: NodeProps<Node<TNode>>) {
  if (data.kind === 'header') return <div className="w-[280px] text-center"><p className="eyebrow text-graphite">{data.sub}</p><p className="font-display text-base font-bold">{data.title}</p></div>
  return (
    <div className={`w-[280px] rounded-xl border-2 bg-white px-3 py-2 shadow-card transition-opacity ${data.dim ? 'opacity-25' : ''}`} style={{ borderColor: data.color }}>
      <Handle type="target" position={Position.Left} className="!h-2 !w-2 !border-0" style={{ background: data.color }} />
      <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider" style={{ color: data.color }}>{data.icon && <Icon name={data.icon} className="h-3 w-3" />}{data.sub}</p>
      <p className="line-clamp-2 text-[12.5px] font-medium leading-snug">{data.title}</p>
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !border-0" style={{ background: data.color }} />
    </div>
  )
}
const nodeTypes = { trace: TraceNode }

/** Traçabilité en trois colonnes : scénarios (verifies) → exigences (satisfies) → blocs. Survoler un nœud surligne sa chaîne. */
export function TraceView({ snap }: { snap: Snapshot | null }) {
  const [hover, setHover] = useState<string | null>(null)
  const graph = useMemo(() => {
    const nodes: Node<TNode>[] = [], edges: Edge[] = []
    if (!snap?.model || !snap.requirements.length) return { nodes, edges, stats: null }
    const ver = snap.verification
    const used = new Set(snap.requirements.flatMap((r) => r.block_ids))
    const scen = (ver?.outcomes ?? []).filter((o) => ver!.links.some((l) => l.scenario_id === o.scenario_id))
    const base = { type: 'trace', sourcePosition: Position.Right, targetPosition: Position.Left, draggable: true }
    ;([['Scenarios', 'test'], ['Requirements', 'are satisfied by'], ['Blocks', 'of your diagram']] as const).forEach(([t, s], i) =>
      nodes.push({ id: `h-${i}`, position: { x: i * COL, y: 0 }, data: { kind: 'header', title: t, sub: s, color: '' }, type: 'trace', selectable: false, draggable: false }))
    scen.forEach((o, i) => nodes.push({ id: `s-${o.scenario_id}`, position: { x: 0, y: TOP + i * ROW * 1.5 }, data: { kind: 'scenario', title: o.name, sub: o.passed ? 'scenario · passes' : `scenario · fails at ${o.impact_speed_kph.toFixed(0)} km/h`, color: o.passed ? '#16855F' : '#C83A2B', icon: o.passed ? 'check' : 'x' }, ...base }))
    snap.requirements.forEach((r, i) => {
      const v = ver?.verdicts.find((x) => x.requirement_uid === r.uid && x.version === r.version)
      const color = v?.status === 'failed' ? '#C83A2B' : v?.status === 'verified' ? '#16855F' : '#94A3B8'
      nodes.push({ id: `r-${r.uid}`, position: { x: COL, y: TOP + i * ROW }, data: { kind: 'requirement', title: r.text.length > 78 ? r.text.slice(0, 78) + '…' : r.text, sub: `${r.id} v${r.version} · ASIL ${r.asil}${v ? ` · ${v.status === 'verified' ? 'verified' : v.status === 'failed' ? 'fails' : v.status === 'incomplete' ? 'incomplete' : 'untested'}` : ''}`, color, icon: 'layers' }, ...base })
    })
    snap.model.blocks.filter((b) => used.has(b.id)).forEach((b, i) => nodes.push({ id: `b-${b.id}`, position: { x: COL * 2, y: TOP + i * ROW * 1.1 }, data: { kind: 'block', title: b.label, sub: b.kind, color: KIND_COLOR[b.kind as Kind], icon: KIND_ICON[b.kind as Kind] }, ...base }))
    ver?.links.forEach((l, i) => edges.push({ id: `v${i}`, source: `s-${l.scenario_id}`, target: `r-${l.requirement_uid}`, style: { stroke: l.passed ? '#16855F' : '#C83A2B', strokeWidth: 1.4 }, markerEnd: { type: MarkerType.ArrowClosed, color: l.passed ? '#16855F' : '#C83A2B' } }))
    snap.requirements.forEach((r) => r.block_ids.forEach((b) => edges.push({ id: `a-${r.uid}-${b}`, source: `r-${r.uid}`, target: `b-${b}`, style: { stroke: '#2456D6', strokeWidth: 1.6 }, markerEnd: { type: MarkerType.ArrowClosed, color: '#2456D6' } })))
    const verified = ver?.verdicts.filter((v) => v.status === 'verified').length ?? 0
    return { nodes, edges, stats: { scen: scen.length, reqs: snap.requirements.length, blocks: used.size, total: snap.model.blocks.length, verified } }
  }, [snap])

  // Highlight the chain of the hovered node: its direct neighbours, and the neighbours of a hovered requirement's ends.
  const { nodes, edges } = useMemo(() => {
    if (!hover) return graph
    const keep = new Set([hover])
    graph.edges.forEach((e) => { if (e.source === hover) keep.add(e.target); if (e.target === hover) keep.add(e.source) })
    if (!hover.startsWith('r-')) {
      const reqs = [...keep].filter((k) => k.startsWith('r-'))
      graph.edges.forEach((e) => { if (reqs.includes(e.source)) keep.add(e.target); if (reqs.includes(e.target)) keep.add(e.source) })
    }
    return {
      nodes: graph.nodes.map((n) => (n.data.kind === 'header' ? n : { ...n, data: { ...n.data, dim: !keep.has(n.id) } })),
      edges: graph.edges.map((e) => { const on = keep.has(e.source) && keep.has(e.target); return { ...e, animated: on, style: { ...e.style, opacity: on ? 1 : 0.08, strokeWidth: on ? 2.4 : 1 } } }),
    }
  }, [graph, hover])

  if (!graph.stats) return <p className="p-4 text-sm text-graphite">Run the pipeline: scenarios, requirements and blocks will be linked here.</p>
  const s = graph.stats
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        {[
          { k: 'Scenarios linked', v: s.scen, icon: 'gauge' as const },
          { k: 'Requirements', v: s.reqs, icon: 'layers' as const },
          { k: 'Individual timing tests passed', v: `${s.verified}/${s.reqs}`, icon: 'check' as const },
          { k: 'Blocks covered', v: `${s.blocks}/${s.total}`, icon: 'diagram' as const },
        ].map((x) => (
          <div key={x.k} className="stat flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-lg bg-mist text-graphite"><Icon name={x.icon} /></span>
            <span><span className="block text-xs text-graphite">{x.k}</span><span className="font-display text-2xl font-bold">{x.v}</span></span>
          </div>
        ))}
      </div>
      <section className="sheet overflow-hidden">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 border-b border-rule/80 px-5 py-3 text-xs text-graphite">
          <span className="font-semibold text-ink">Hover any box to follow its chain.</span>
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 bg-pass" />timing test passed</span>
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 bg-fail" />timing test failed</span>
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 bg-trace" />satisfied by</span>
          <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded border-2 border-[#94A3B8]" />untested or incomplete</span>
        </div>
        <div className="h-[600px] bg-white">
          <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.08 }} nodesConnectable={false} proOptions={{ hideAttribution: true }}
            onNodeMouseEnter={(_, n) => n.data.kind !== 'header' && setHover(n.id)} onNodeMouseLeave={() => setHover(null)}>
            <Background color="#CBD5E1" gap={20} /><Controls showInteractive={false} position="bottom-right" />
          </ReactFlow>
        </div>
      </section>
    </div>
  )
}
