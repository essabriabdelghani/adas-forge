import type { Issue } from '../types'
import { Icon } from './ui/Icon'

export function Issues({ issues, empty }: { issues: Issue[]; empty?: string }) {
  if (!issues.length) return empty ? <p className="flex items-center gap-1.5 text-sm text-pass"><Icon name="check" className="h-4 w-4" />{empty}</p> : null
  return (
    <ul className="space-y-1.5 text-sm">
      {issues.map((i, k) => (
        <li key={k} className="flex gap-2">
          <span className={`mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded-full text-[10px] font-bold text-white ${i.severity === 'error' ? 'bg-fail' : i.severity === 'warning' ? 'bg-signal' : 'bg-graphite'}`} aria-hidden>!</span>
          <span>
            <span className="sr-only">{i.severity}: </span>
            {i.message} <span className="text-xs text-graphite">({i.code}{i.line ? `, line ${i.line}` : ''})</span>
          </span>
        </li>
      ))}
    </ul>
  )
}
