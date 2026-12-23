import { useState } from 'react'
import { RiskMapPanel } from '../components/RiskMapPanel'
import { DEFAULT_SCENARIO, SimulationPanel } from '../components/SimulationPanel'
import { VerificationPanel } from '../components/VerificationPanel'
import { EmptyState } from '../components/layout/EmptyState'
import { Card } from '../components/ui/Card'
import { Icon, type IconName } from '../components/ui/Icon'
import type { Run } from '../lib/nav'
import type { Scenario } from '../types'

type Tab = 'check' | 'sim' | 'risk'
const TABS: { id: Tab; label: string; hint: string; icon: IconName }[] = [
  { id: 'check', label: 'Verification', hint: 'Do the requirements survive the physics?', icon: 'gauge' },
  { id: 'sim', label: 'Simulator', hint: 'Drive any scenario yourself', icon: 'car' },
  { id: 'risk', label: 'Risk map', hint: 'Where does the system break?', icon: 'target' },
]

export function VerifyPage({ run, scenario, setScenario }: { run: Run; scenario: Partial<Scenario>; setScenario: (s: Partial<Scenario>) => void }) {
  const [tab, setTab] = useState<Tab>('check')
  const ver = run.snap?.verification
  return (
    <div className="space-y-5">
      <div className="grid gap-2 sm:grid-cols-3" role="tablist">
        {TABS.map((t) => {
          const on = tab === t.id
          return (
            <button key={t.id} role="tab" aria-selected={on} onClick={() => setTab(t.id)}
              className={`flex items-center gap-3 rounded-xl border px-4 py-3 text-left transition ${on ? 'border-ink bg-ink text-white shadow-lift' : 'border-rule/80 bg-white hover:border-graphite'}`}>
              <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${on ? 'bg-white/15' : 'bg-mist text-graphite'}`}><Icon name={t.icon} /></span>
              <span><span className="block font-display font-bold">{t.label}</span><span className={`text-xs ${on ? 'text-white/70' : 'text-graphite'}`}>{t.hint}</span></span>
            </button>
          )
        })}
      </div>
      {tab === 'check' && (ver
        ? <Card title={ver.all_passed ? 'All scenarios pass' : 'Some scenarios fail'} icon="gauge"><VerificationPanel v={ver} /></Card>
        : <EmptyState icon="gauge" title="No verification yet" text="Once the agents have drafted requirements, the simulator checks the weakest system they allow. Meanwhile, try the simulator or the risk map." action={<button className="btn-quiet" onClick={() => setTab('sim')}>Open the simulator</button>} />)}
      {tab === 'sim' && <Card title="Drive any scenario" icon="car" actions={<button className="btn-quiet !py-1" onClick={() => setScenario(DEFAULT_SCENARIO)}><Icon name="replay" /> Reset</button>}><SimulationPanel scenario={scenario} setScenario={setScenario} verified={ver?.params} /></Card>}
      {tab === 'risk' && (
        <Card title="Where does the system fail?" icon="target">
          {!ver && <p className="border-b border-rule bg-mist px-5 py-2 text-sm text-graphite">No run yet: the map uses default parameters.</p>}
          <RiskMapPanel params={ver?.params} onPick={(s) => { setScenario(s); setTab('sim') }} />
        </Card>
      )}
    </div>
  )
}
