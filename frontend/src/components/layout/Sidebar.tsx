import type { View } from '../../lib/nav'
import { Icon, type IconName } from '../ui/Icon'

export type StepState = 'idle' | 'active' | 'attention' | 'done' | 'error'
export interface Step { id: View; n: number | null; label: string; hint: string; state: StepState; icon: IconName }

function Indicator({ state }: { state: StepState }) {
  if (state === 'done') return <span className="grid h-5 w-5 place-items-center rounded-full bg-[#3DD6A0] text-cockpit" title="Done"><Icon name="check" className="h-3 w-3" /></span>
  if (state === 'active') return <span className="h-5 w-5 rounded-full border-2 border-white/20 border-t-radar motion-safe:animate-spin" title="Running" />
  if (state === 'attention') return <span className="relative h-3 w-3" title="Needs you"><span className="absolute inset-0 rounded-full bg-signal motion-safe:animate-ping2" /><span className="absolute inset-0 rounded-full bg-signal" /></span>
  if (state === 'error') return <span className="h-3 w-3 rounded-full bg-[#FF6B5A]" title="Problem" />
  return null
}

export function Logo({ className = 'h-9 w-9' }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden="true">
      <rect width="40" height="40" rx="10" fill="#16223D" />
      <path d="M9 27a13 13 0 0122 0" stroke="#3BE0F0" strokeWidth="2.6" fill="none" strokeLinecap="round" />
      <path d="M14 27a7.5 7.5 0 0112 0" stroke="#9B5DE5" strokeWidth="2.6" fill="none" strokeLinecap="round" />
      <circle cx="20" cy="27" r="2.6" fill="#F2A516" />
    </svg>
  )
}

interface Props { steps: Step[]; current: View; onSelect: (v: View) => void; llm: string; memory: string; online: boolean; onNewRun: () => void }

export function Sidebar({ steps, current, onSelect, llm, memory, online, onNewRun }: Props) {
  const item = (s: Step, rail = false, last = false) => {
    const active = current === s.id
    return (
      <li key={s.id} className="relative">
        {rail && !last && <span className={`absolute left-[31px] top-[42px] hidden h-[calc(100%-26px)] w-px lg:block ${s.state === 'done' ? 'bg-[#3DD6A0]/60' : 'bg-white/10'}`} aria-hidden />}
        <button onClick={() => onSelect(s.id)} aria-current={active ? 'page' : undefined}
          className={`relative flex w-full min-w-[150px] items-center gap-3 border-b-[3px] px-4 py-2.5 text-left transition-colors lg:min-w-0 lg:rounded-lg lg:border-b-0 ${active ? 'border-radar bg-white/[.09]' : 'border-transparent hover:bg-white/5'}`}>
          <span className={`relative z-10 grid h-8 w-8 shrink-0 place-items-center rounded-lg ${active ? 'bg-radar text-cockpit' : s.state === 'attention' ? 'bg-signal text-cockpit' : 'bg-cockpit-3 text-cockpit-text'}`}>
            <Icon name={s.icon} className="h-4 w-4" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="flex items-center gap-1.5 text-sm font-semibold">{s.n !== null && <span className="text-[11px] font-medium text-white/40">{s.n}</span>}{s.label}</span>
            <span className="hidden truncate text-xs text-white/50 lg:block">{s.hint}</span>
          </span>
          <Indicator state={s.state} />
        </button>
      </li>
    )
  }
  const start = steps.filter((s) => s.id === 'overview')
  const journey = steps.filter((s) => s.n !== null), extras = steps.filter((s) => s.n === null && s.id !== 'overview')
  const done = journey.filter((s) => s.state === 'done').length
  return (
    <aside className="bg-cockpit text-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-[272px] lg:shrink-0 lg:flex-col">
      <div className="flex items-center justify-between gap-3 px-4 py-4 lg:block lg:px-5 lg:py-5">
        <button className="flex items-center gap-3 text-left" onClick={() => onSelect('overview')} aria-label="ADAS-Forge overview">
          <Logo />
          <span>
            <span className="block font-display text-xl font-bold leading-none tracking-tight">ADAS-Forge</span>
            <span className="mt-1 hidden text-[11px] text-white/50 lg:block">Agentic requirements for driver assistance</span>
          </span>
        </button>
        <button onClick={onNewRun} className="btn border border-white/15 bg-white/5 !px-3 !py-1.5 text-white hover:bg-white/10 lg:mt-5 lg:w-full"><Icon name="plus" /> New run</button>
      </div>
      <nav aria-label="Workflow" className="lg:flex-1 lg:overflow-y-auto lg:px-2">
        <ol className="hidden lg:block">{start.map((s) => item(s))}</ol>
        <div className="hidden items-center justify-between px-3 pb-2 pt-4 lg:flex">
          <span className="eyebrow text-white/40">Workflow</span>
          <span className="text-[11px] text-white/50">{done}/{journey.length} done</span>
        </div>
        <div className="mx-3 mb-2 hidden h-1 overflow-hidden rounded-full bg-white/10 lg:block"><div className="h-full rounded-full bg-gradient-to-r from-radar to-[#3DD6A0] transition-all duration-500" style={{ width: `${(done / journey.length) * 100}%` }} /></div>
        <ol className="flex overflow-x-auto lg:hidden">{steps.map((s) => item(s))}</ol>
        <ol className="hidden lg:block">{journey.map((s, i) => item(s, true, i === journey.length - 1))}</ol>
        <p className="eyebrow hidden px-3 pb-2 pt-5 text-white/40 lg:block">Workspace</p>
        <ol className="hidden lg:block">{extras.map((s) => item(s))}</ol>
      </nav>
      <div className="hidden space-y-2.5 border-t border-white/10 px-5 py-4 text-xs text-white/70 lg:block">
        <p className="flex items-center gap-2"><span className={`h-2 w-2 rounded-full ${online ? 'bg-[#3DD6A0]' : 'bg-[#FF6B5A]'}`} /><span className="text-white/50">API</span><span className="ml-auto font-semibold text-white">{online ? 'online' : 'offline'}</span></p>
        <p className="flex items-center gap-2"><Icon name="sparkles" className="h-3.5 w-3.5 text-ai-glow" /><span className="text-white/50">Model</span><span className="ml-auto truncate pl-2 font-semibold text-white" title={llm}>{llm}</span></p>
        <p className="flex items-center gap-2"><Icon name="brain" className="h-3.5 w-3.5 text-mem-glow" /><span className="text-white/50">Memory</span><span className="ml-auto truncate pl-2 font-semibold text-white" title={memory}>{memory}</span></p>
      </div>
    </aside>
  )
}
