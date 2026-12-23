import { Icon, type IconName } from '../ui/Icon'

export function EmptyState({ title, text, action, icon = 'info' }: { title: string; text: string; action?: React.ReactNode; icon?: IconName }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed border-rule bg-white/70 px-6 py-14 text-center motion-safe:animate-rise">
      <span className="grid h-12 w-12 place-items-center rounded-full bg-mist text-graphite"><Icon name={icon} className="h-6 w-6" /></span>
      <p className="font-display text-lg font-bold">{title}</p>
      <p className="max-w-md text-sm text-graphite">{text}</p>
      {action}
    </div>
  )
}
