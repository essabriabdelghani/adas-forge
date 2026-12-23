interface Opt<T extends string> { value: T; label: React.ReactNode; title?: string }

/** Choix exclusif compact (radiogroup accessible) : ASIL, mode de relecture… */
export function Segmented<T extends string>({ value, onChange, options, label, small = false, colorOf }:
  { value: T; onChange: (v: T) => void; options: Opt<T>[]; label: string; small?: boolean; colorOf?: (v: T) => { bg: string; fg: string } }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg border border-rule bg-white p-0.5">
      {options.map((o) => {
        const on = value === o.value, c = on && colorOf ? colorOf(o.value) : null
        return (
          <button key={o.value} type="button" role="radio" aria-checked={on} title={o.title} onClick={() => onChange(o.value)}
            style={c ? { background: c.bg, color: c.fg } : undefined}
            className={`rounded-md font-semibold transition-colors ${small ? 'min-w-[26px] px-2 py-0.5 text-xs' : 'px-3 py-1.5 text-sm'} ${on ? (c ? '' : 'bg-ink text-white') : 'text-graphite hover:bg-mist'}`}>
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
