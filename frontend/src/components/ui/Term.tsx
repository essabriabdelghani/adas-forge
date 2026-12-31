import { useId } from 'react'

/** Glossary: every acronym a visitor may not know gets a one-line, plain-language explanation on hover or focus. */
export const GLOSSARY = {
  ADAS: { name: 'Advanced Driver Assistance Systems', text: 'Functions that help the driver: emergency braking, lane keeping, adaptive cruise…' },
  AEB: { name: 'Autonomous Emergency Braking', text: 'Brakes on its own when a collision with the vehicle ahead becomes imminent.' },
  TTC: { name: 'Time-to-collision', text: 'Seconds left before impact if nobody brakes: gap ÷ closing speed. AEB brakes when it drops below a threshold.' },
  ASIL: { name: 'Automotive Safety Integrity Level (ISO 26262)', text: 'Risk class of a requirement, from QM (no safety goal) through A, B, C to D (most critical).' },
  SysML: { name: 'Systems Modeling Language', text: 'The standard modelling language of systems engineering (MBSE). v2 has a textual notation.' },
  Mermaid: { name: 'Mermaid', text: 'A text syntax for diagrams. Here: a block diagram of sensors, controllers and actuators.' },
  HITL: { name: 'Human in the loop', text: 'The run really pauses and waits for a person before anything is approved.' },
  LangGraph: { name: 'LangGraph', text: 'The orchestration framework: agents are nodes of a state machine, with loops, checkpoints and pauses.' },
  NCAP: { name: 'Euro NCAP-style scenarios', text: 'Standard rear-end test families: stationary target (CCRs), slower moving target (CCRm)…' },
  SOTIF: { name: 'Safety of the intended functionality (ISO 21448)', text: 'Hazards that come from limits of the function itself, even when nothing is broken.' },
  MBSE: { name: 'Model-based systems engineering', text: 'Engineering where models, not documents, are the source of truth.' },
} as const
export type TermKey = keyof typeof GLOSSARY

export function Term({ k, children, dark = false }: { k: TermKey; children?: React.ReactNode; dark?: boolean }) {
  const g = GLOSSARY[k], id = useId()
  return (
    <span className="group/term relative inline-block">
      <button type="button" className={`cursor-help border-b border-dotted ${dark ? 'border-white/50' : 'border-graphite/70'} focus:outline-none`} aria-describedby={id}>
        {children ?? k}
      </button>
      <span role="tooltip" id={id} className="pointer-events-none invisible absolute bottom-full left-1/2 z-50 mb-2 w-64 -translate-x-1/2 rounded-lg bg-ink px-3 py-2 text-left text-xs font-normal normal-case leading-snug tracking-normal text-white opacity-0 shadow-lift transition group-focus-within/term:visible group-focus-within/term:opacity-100 group-hover/term:visible group-hover/term:opacity-100">
        <span className="block font-semibold text-radar">{g.name}</span>
        {g.text}
      </span>
    </span>
  )
}
