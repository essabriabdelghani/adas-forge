import type { Verification } from '../types'
import { Icon } from './ui/Icon'
import { Term } from './ui/Term'

const LABEL: Record<string, React.ReactNode> = {
  sensor_range_m: 'Modeled sensing range', ttc_threshold_s: <>Braking threshold (<Term k="TTC" />)</>, brake_decel_mps2: 'Deceleration', actuation_delay_s: 'Actuation delay', pressure_rise_s: 'Pressure buildup', sensor_latency_s: 'Sensing and decision latency',
}
const UNIT: Record<string, string> = { sensor_range_m: 'm', ttc_threshold_s: 's', brake_decel_mps2: 'm/s²', actuation_delay_s: 's', pressure_rise_s: 's', sensor_latency_s: 's' }
const VERDICT = {
  verified: { label: 'Timing test passed', cls: 'bg-passsoft text-pass border-pass/40', icon: 'check' as const },
  failed: { label: 'Timing test failed', cls: 'bg-failsoft text-fail border-fail/40', icon: 'x' as const },
  incomplete: { label: 'Timing test incomplete', cls: 'bg-signalsoft text-ink border-signal', icon: 'eye' as const },
  not_simulable: { label: 'Untested', cls: 'bg-mist text-graphite border-rule', icon: 'eye' as const },
}

function describeTest(row: Verification['links'][number]) {
  const seconds = (s?: number | null) => s == null ? 'missing' : s.toFixed(3) + ' s'
  if (row.test === 'aeb.warning-lead/v1') {
    return `Warning lead ${seconds(row.observed_s)} · minimum ${seconds(row.expected_s)}`
  }
  if (row.test === 'aeb.actuator/v1') {
    return `Onset ${seconds(row.observed_onset_s)} / limit ${seconds(row.onset_limit_s)}. ` +
      `${row.target_mps2} m/s² reached at ${seconds(row.observed_s)} / limit ${seconds(row.expected_s)}. ` +
      `Peak ${row.peak_mps2?.toFixed(2)} m/s².`
  }
  return `Brake request ${seconds(row.observed_s)} · expected ${seconds(row.expected_s)} ± ${seconds(row.tolerance_s)}`
}

function Donut({ ok, total }: { ok: number; total: number }) {
  const r = 34, c = 2 * Math.PI * r, frac = total ? ok / total : 0
  const color = ok === total ? '#16855F' : '#C83A2B'
  return (
    <svg viewBox="0 0 88 88" className="h-24 w-24 shrink-0" role="img" aria-label={`${ok} of ${total} scenarios pass`}>
      <circle cx="44" cy="44" r={r} fill="none" stroke="#E2E8F0" strokeWidth="10" />
      <circle cx="44" cy="44" r={r} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round" strokeDasharray={`${c * frac} ${c}`} transform="rotate(-90 44 44)" />
      <text x="44" y="49" textAnchor="middle" fontSize="20" fontWeight="800" fill={color} fontFamily="Bricolage Grotesque, system-ui">{ok}/{total}</text>
    </svg>
  )
}

/** Résultat de l'agent de vérification : le système « pire cas » autorisé par les exigences, simulé sur la suite de scénarios. */
export function VerificationPanel({ v }: { v: Verification }) {
  const passed = v.outcomes.filter((o) => o.passed).length
  const reqs = [...new Set(v.links.map((l) => l.req_id))]
  const scen = v.outcomes
  const maxImpact = Math.max(1, ...v.outcomes.map((o) => o.impact_speed_kph))

  return (
    <div className="space-y-6 p-5">
      <div className="flex flex-wrap items-center gap-5 rounded-xl border border-rule/80 bg-white p-4">
        <Donut ok={passed} total={v.outcomes.length} />
        <div className="min-w-[220px] flex-1">
          <p className={`font-display text-xl font-bold ${v.all_passed ? 'text-pass' : 'text-fail'}`}>{v.all_passed ? 'No collision in the scenario suite' : 'Scenario suite did not pass'}</p>
          <p className="mt-1 text-sm text-graphite">These results describe the 1D model with the parameters below. Individual requirement tests are reported separately.</p>
        </div>
        <div className="flex gap-2">
          <span className={`pill ${v.assumed.length ? 'bg-signalsoft text-[#8A5A00]' : 'bg-passsoft text-pass'}`}>{v.assumed.length ? `${v.assumed.length} value${v.assumed.length > 1 ? 's' : ''} assumed` : 'All listed inputs traced'}</span>
        </div>
      </div>

      {v.suggestion && (
        <p className="flex gap-2.5 rounded-xl border border-signal/60 bg-signalsoft p-3.5 text-sm"><Icon name="sparkles" className="mt-0.5 h-4 w-4 shrink-0 text-[#9A6500]" /><span><strong>Suggested fix: </strong>{v.suggestion}</span></p>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        <section>
          <h3 className="mb-1 font-display font-bold">Simulated parameters</h3>
          <p className="mb-3 text-sm text-graphite">These inputs come from requirements or marked defaults. Pressure buildup is the slowest one the actuator requirement allows, and never faster than 0.2 s. Warning policy and road conditions come from the scenario model.</p>
          <ul className="grid gap-2 sm:grid-cols-2">
            {Object.entries(v.params).map(([k, val]) => {
              const assumed = v.assumed.includes(k)
              return (
                <li key={k} className={`rounded-xl border bg-white p-3 ${assumed ? 'border-signal/70' : 'border-rule/80'}`}>
                  <p className="text-xs text-graphite">{LABEL[k] ?? k}</p>
                  <p className="readout mt-0.5 text-xl font-semibold">{val} <span className="text-sm text-graphite">{UNIT[k]}</span></p>
                  <p className="mt-1 text-xs">{assumed ? <span className="pill !px-2 !py-0.5 bg-signalsoft text-[#8A5A00]">assumed default</span> : <span className="text-trace">from {v.sources[k]?.join(', ')}</span>}</p>
                </li>
              )
            })}
          </ul>
        </section>
        <section>
          <h3 className="mb-1 font-display font-bold">Scenarios driven</h3>
          <p className="mb-3 text-sm text-graphite">Rear-end situations inspired by <Term k="NCAP">Euro NCAP</Term>. The bar shows the impact speed when it fails.</p>
          <ul className="space-y-2">
            {v.outcomes.map((o) => (
              <li key={o.scenario_id} className="flex items-center gap-3 rounded-xl border border-rule/80 bg-white px-3 py-2.5 text-sm">
                <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-white ${o.passed ? 'bg-pass' : 'bg-fail'}`}><Icon name={o.passed ? 'check' : 'x'} className="h-3.5 w-3.5" /></span>
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{o.name}</span>
                  {o.outcome === 'horizon' ? <span className="text-xs text-graphite">Time limit · inconclusive</span> : o.passed
                    ? <span className="text-xs text-graphite">No collision · min TTC {o.min_ttc_s.toFixed(2)} s</span>
                    : <span className="mt-1 flex items-center gap-2"><span className="h-1.5 flex-1 rounded-full bg-failsoft"><span className="block h-full rounded-full bg-fail" style={{ width: `${(o.impact_speed_kph / maxImpact) * 100}%` }} /></span><span className="readout text-xs text-fail">{o.impact_speed_kph.toFixed(0)} km/h</span></span>}
                </span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {reqs.length > 0 && scen.length > 0 && (
        <section>
          <h3 className="mb-1 font-display font-bold">Verification matrix</h3>
          <p className="mb-3 text-sm text-graphite">Expand a test to compare model timing with its limit. Actuator deadlines start at the emergency request. A timely request can still lead to a collision.</p>
          <div className="overflow-x-auto rounded-xl border border-rule/80 bg-white">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-rule/80 bg-mist/60 text-left text-xs text-graphite">
                  <th className="px-3 py-2 font-semibold">Requirement</th>
                  {scen.map((o) => <th key={o.scenario_id} className="px-2 py-2 text-center font-semibold">{o.name}</th>)}
                </tr>
              </thead>
              <tbody>
                {reqs.map((r) => (
                  <tr key={r} className="border-b border-rule/50 last:border-0">
                    <td className="px-3 py-2 font-semibold">{r}</td>
                    {scen.map((o) => {
                      const l = v.links.find((x) => x.req_id === r && x.scenario_id === o.scenario_id)
                      return (
                        <td key={o.scenario_id} className="px-2 py-2 text-center">
                          {l ? <details className="min-w-28 text-xs">
                            <summary className={`cursor-pointer rounded-md p-1 font-semibold ${l.passed ? 'bg-passsoft text-pass' : 'bg-failsoft text-fail'}`}>
                              {l.passed ? 'Passed' : 'Failed'}
                            </summary>
                            <p className="mt-1 text-left">{describeTest(l)}</p>
                          </details> : <span className="text-xs text-graphite">Not tested</span>}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {v.verdicts.length > 0 && (
        <section>
          <h3 className="mb-1 font-display font-bold">Verdict per requirement</h3>
          <p className="mb-3 text-sm text-graphite">A scenario input alone does not establish that a requirement passed.</p>
          <ul className="grid gap-2 md:grid-cols-2">
            {v.verdicts.map((d) => {
              const s = VERDICT[d.status]
              return (
                <li key={d.req_id} className={`flex gap-3 rounded-xl border p-3 text-sm ${s.cls}`}>
                  <Icon name={s.icon} className="mt-0.5 h-4 w-4 shrink-0" />
                  <span className="min-w-0"><span className="font-semibold">{d.req_id} · {s.label}</span><span className="block text-xs text-ink/70">{d.detail}</span></span>
                </li>
              )
            })}
          </ul>
        </section>
      )}
    </div>
  )
}
