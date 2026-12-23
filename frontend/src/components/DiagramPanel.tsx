import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { KIND_COLOR, KIND_ICON, KIND_ROLE, layered } from '../lib/layout'
import type { Block, Example, Issue, Kind, Policy, SystemModel } from '../types'
import { Issues } from './Issues'
import { MermaidPreview } from './MermaidPreview'
import { Icon, type IconName } from './ui/Icon'
import { Card } from './ui/Card'
import { Term } from './ui/Term'

function BlockNode({ data }: NodeProps<Node<{ block: Block }>>) {
  const b = data.block, c = KIND_COLOR[b.kind]
  return (
    <div className="min-w-[170px] overflow-hidden rounded-xl border-2 bg-white shadow-card" style={{ borderColor: c, borderStyle: b.kind === 'other' ? 'dashed' : 'solid' }}>
      <Handle type="target" position={Position.Left} className="!h-2.5 !w-2.5 !border-2 !border-white" style={{ background: c }} />
      <div className="flex items-center gap-1.5 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-white" style={{ background: c }}>
        <Icon name={KIND_ICON[b.kind]} className="h-3 w-3" />{b.kind}<span className="ml-auto font-normal normal-case tracking-normal opacity-80">{KIND_ROLE[b.kind]}</span>
      </div>
      <div className="px-2.5 py-2 text-sm font-semibold leading-tight">{b.label}</div>
      <Handle type="source" position={Position.Right} className="!h-2.5 !w-2.5 !border-2 !border-white" style={{ background: c }} />
    </div>
  )
}
const nodeTypes = { block: BlockNode }
const KINDS: Kind[] = ['sensor', 'controller', 'actuator', 'hmi', 'actor']
/** What each example demonstrates, so a visitor knows which one to pick. */
const EXAMPLE_INFO: Record<string, { text: string; icon: IconName; tag?: string }> = {
  'aeb-fusion': { text: 'Radar + camera → fusion → emergency braking. The full demo.', icon: 'car', tag: 'Recommended' },
  lka: { text: 'Lane keeping with hands-on detection and steering.', icon: 'radar' },
  broken: { text: 'Disconnected blocks: watch the judge refuse to start.', icon: 'scale', tag: 'Judge demo' },
}

interface Props {
  source: string; setSource: (s: string) => void; policy: Policy; setPolicy: (p: Policy) => void
  onRun: (title: string) => void; busy: boolean
}

export function DiagramPage({ source, setSource, policy, setPolicy, onRun, busy }: Props) {
  const [examples, setExamples] = useState<Example[]>([])
  const [exId, setExId] = useState('')
  const [parsed, setParsed] = useState<{ model: SystemModel; issues: Issue[] } | null>(null)
  const [view, setView] = useState<'model' | 'mermaid'>('model')
  const gutter = useRef<HTMLDivElement>(null)

  useEffect(() => {
    api.examples().then((ex) => {
      setExamples(ex)
      const hit = ex.find((e) => e.source === source)
      if (hit) setExId(hit.id)
      else if (!source && ex[0]) { setSource(ex[0].source); setExId(ex[0].id) }
    }).catch(() => {})
  }, [])
  useEffect(() => {
    const t = setTimeout(() => api.parse(source).then(setParsed).catch(() => setParsed(null)), 350)
    return () => clearTimeout(t)
  }, [source])

  const model = parsed?.model
  const { nodes, edges } = useMemo(() => {
    if (!model) return { nodes: [] as Node[], edges: [] as Edge[] }
    const pos = layered(model)
    return {
      nodes: model.blocks.map((b): Node => ({ id: b.id, type: 'block', position: { x: pos[b.id].x * 1.08, y: pos[b.id].y * 1.15 }, data: { block: b } })),
      edges: model.links.map((l, i): Edge => ({
        id: `${l.source}-${l.target}-${i}`, source: l.source, target: l.target, label: l.label || undefined, type: 'smoothstep', animated: true,
        markerEnd: { type: MarkerType.ArrowClosed, color: '#55637A' }, style: { stroke: '#55637A', strokeWidth: 1.6 },
        labelStyle: { fontSize: 11, fill: '#0F1B2E', fontWeight: 600 }, labelBgStyle: { fill: '#F8FAFC' }, labelBgPadding: [4, 2] as [number, number], labelBgBorderRadius: 4,
      })),
    }
  }, [model])

  const issues = parsed?.issues ?? []
  const errors = issues.filter((i) => i.severity === 'error').length
  const warnings = issues.length - errors
  const title = examples.find((e) => e.id === exId)?.title ?? 'Custom diagram'
  const lines = Math.max(1, source.split('\n').length)

  return (
    <div className="space-y-5">
      {/* Examples as cards: the choice is visible, and each card says what it demonstrates. */}
      {examples.length > 0 && (
        <div className="grid gap-3 md:grid-cols-3" role="radiogroup" aria-label="Example diagram">
          {examples.map((e) => {
            const info = EXAMPLE_INFO[e.id], on = e.id === exId
            return (
              <button key={e.id} role="radio" aria-checked={on} onClick={() => { setExId(e.id); setSource(e.source) }}
                className={`flex items-start gap-3 rounded-xl border-2 p-3.5 text-left transition ${on ? 'border-ink bg-white shadow-card' : 'border-transparent bg-white/70 hover:border-rule hover:bg-white'}`}>
                <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${on ? 'bg-ink text-white' : 'bg-mist text-graphite'}`}><Icon name={info?.icon ?? 'diagram'} /></span>
                <span className="min-w-0">
                  <span className="flex flex-wrap items-center gap-1.5 font-semibold">{e.title}{info?.tag && <span className={`pill !px-1.5 !py-0 text-[10px] ${e.id === 'broken' ? 'bg-failsoft text-fail' : 'bg-passsoft text-pass'}`}>{info.tag}</span>}</span>
                  {info && <span className="mt-0.5 block text-xs text-graphite">{info.text}</span>}
                </span>
              </button>
            )
          })}
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(340px,430px)_minmax(0,1fr)]">
        <Card title={<><Term k="Mermaid" /> source</>} icon="diagram" actions={!exId && <span className="pill bg-mist text-graphite">custom</span>}>
          <div className="space-y-3 p-4">
            <div className="flex overflow-hidden rounded-xl border border-cockpit-line bg-cockpit focus-within:ring-2 focus-within:ring-radar/40">
              <div ref={gutter} aria-hidden className="select-none overflow-hidden border-r border-cockpit-line py-1.5 pl-2 pr-2 text-right font-mono text-[11.5px] leading-[1.6] text-cockpit-dim" style={{ maxHeight: 372 }}>
                {Array.from({ length: lines }, (_, i) => <div key={i}>{i + 1}</div>)}
              </div>
              <textarea value={source} onChange={(e) => { setSource(e.target.value); setExId('') }} spellCheck={false} rows={16} wrap="off" aria-label="Mermaid source"
                onScroll={(e) => { if (gutter.current) gutter.current.scrollTop = e.currentTarget.scrollTop }}
                className="w-full resize-none overflow-auto whitespace-pre !rounded-none !border-0 !bg-transparent font-mono text-[11.5px] leading-[1.6] text-[#DCE6F7] !ring-0 [height:372px]" />
            </div>
            <div className={`rounded-xl border p-3 ${errors ? 'border-fail/40 bg-failsoft/60' : warnings ? 'border-signal/50 bg-signalsoft/60' : 'border-pass/30 bg-passsoft/60'}`}>
              <p className="mb-1.5 flex items-center gap-2 text-sm font-semibold">
                <Icon name="scale" className="h-4 w-4" /> Structure check by the judge
                <span className={`pill ml-auto !py-0.5 ${errors ? 'bg-fail text-white' : warnings ? 'bg-signal text-ink' : 'bg-pass text-white'}`}>{errors ? `${errors} error${errors > 1 ? 's' : ''}` : warnings ? `${warnings} warning${warnings > 1 ? 's' : ''}` : 'ready'}</span>
              </p>
              <Issues issues={issues} empty="Structure looks consistent: the agents can start." />
            </div>
          </div>
        </Card>

        <Card title="What the agents will read" icon="eye" actions={
          <div className="flex rounded-lg border border-rule bg-white p-0.5" role="tablist">
            {(['model', 'mermaid'] as const).map((v) => (
              <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)}
                className={`rounded-md px-3 py-1 text-sm ${view === v ? 'bg-ink font-semibold text-white' : 'text-graphite hover:bg-mist'}`}>{v === 'model' ? 'Block model' : 'Mermaid preview'}</button>
            ))}
          </div>}>
          <div className="h-[520px] bg-white">
            {view === 'model'
              ? <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.18 }} nodesConnectable={false} proOptions={{ hideAttribution: true }}>
                  <Background color="#CBD5E1" gap={20} /><Controls showInteractive={false} position="bottom-right" />
                </ReactFlow>
              : <MermaidPreview source={source} />}
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-rule/80 px-5 py-2.5 text-xs text-graphite">
            {KINDS.map((k) => <span key={k} className="flex items-center gap-1.5"><span className="grid h-4 w-4 place-items-center rounded text-white" style={{ background: KIND_COLOR[k] }}><Icon name={KIND_ICON[k]} className="h-2.5 w-2.5" /></span>{k}</span>)}
            <span className="ml-auto font-semibold text-ink">{model ? `${model.blocks.length} blocks · ${model.links.length} links` : ''}</span>
          </div>
        </Card>
      </div>

      <div className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-rule/80 bg-white/95 px-4 py-3 shadow-lift backdrop-blur sm:px-5 sm:py-3.5">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm font-semibold">When should the agents ask you?</span>
          <div role="radiogroup" aria-label="Review mode" className="flex rounded-lg border border-rule bg-white p-0.5">
            {([['conditional', 'Only when critical', 'ASIL C/D, warnings or failures'], ['always', 'Always ask me', 'Pause on every run']] as const).map(([v, label, hint]) => (
              <button key={v} type="button" role="radio" aria-checked={policy === v} onClick={() => setPolicy(v)}
                className={`rounded-md px-3 py-1 text-left ${policy === v ? 'bg-ink text-white' : 'text-graphite hover:bg-mist'}`}>
                <span className="block text-sm font-semibold">{label}</span><span className={`block text-[11px] ${policy === v ? 'text-white/70' : ''}`}>{hint}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-3">
          {errors > 0 && <span className="text-sm text-fail">Fix {errors} error{errors > 1 ? 's' : ''} first</span>}
          <button className="btn-primary !px-5 !py-3" disabled={busy || errors > 0 || !source.trim()} onClick={() => onRun(title)}>
            {busy ? 'Agents are working…' : <><Icon name="sparkles" /> Generate requirements <Icon name="arrow" /></>}
          </button>
        </div>
      </div>
    </div>
  )
}
