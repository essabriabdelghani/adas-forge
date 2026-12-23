import { Icon, type IconName } from '../ui/Icon'

/** Page header: where am I in the journey (eyebrow), what is this page (title), how do I read it (guide, folded by default after the first look). */
export function PageHeader({ eyebrow, icon, title, subtitle, guide, actions }:
  { eyebrow?: string; icon?: IconName; title: string; subtitle?: React.ReactNode; guide?: React.ReactNode[]; actions?: React.ReactNode }) {
  return (
    <header className="mb-6 motion-safe:animate-rise">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          {eyebrow && <p className="eyebrow mb-1.5 flex items-center gap-1.5 text-graphite">{icon && <Icon name={icon} className="h-3.5 w-3.5" />}{eyebrow}</p>}
          <h1 className="font-display text-[30px] font-bold leading-tight tracking-tight">{title}</h1>
          {subtitle && <p className="mt-1.5 text-[15px] leading-relaxed text-graphite">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {guide && guide.length > 0 && (
        <details className="group mt-3 max-w-3xl rounded-lg border border-rule/80 bg-white/70 text-sm open:bg-white">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 font-semibold text-inksoft [&::-webkit-details-marker]:hidden">
            <Icon name="info" className="h-4 w-4 text-trace" /> How to read this page
            <span className="ml-auto text-xs font-normal text-graphite group-open:hidden">show</span>
            <span className="ml-auto hidden text-xs font-normal text-graphite group-open:inline">hide</span>
          </summary>
          <ol className="space-y-1.5 border-t border-rule/70 px-3 py-2.5 text-graphite">
            {guide.map((g, i) => (
              <li key={i} className="flex gap-2.5"><span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-mist text-[11px] font-semibold text-ink">{i + 1}</span><span>{g}</span></li>
            ))}
          </ol>
        </details>
      )}
    </header>
  )
}
