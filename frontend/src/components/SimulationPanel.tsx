import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { Scenario, SimResult } from '../types'
import { RoadScene } from './RoadScene'
import { DistanceBudget, fmt, MotionPlots, outcomeName, StoryTimeline } from './SimExplainer'
import { Icon } from './ui/Icon'

export const DEFAULT_SCENARIO: Partial<Scenario> = { id:'ccrs-50', name:'Stationary target, 50 km/h', ego_speed_kph: 50, obstacle_distance_m: 60, obstacle_speed_kph: 0, ttc_threshold_s: 1.6, brake_decel_mps2: 8 }
type Key = Exclude<keyof Scenario, 'id' | 'name' | 'target'>
type Field = [Key, string, string, number, number, number]
const systemKeys = ['sensor_range_m', 'ttc_threshold_s', 'brake_decel_mps2', 'sensor_latency_s', 'actuation_delay_s', 'pressure_rise_s'] as const

function fields(sc: Scenario): [string, Field[]][] {
  const traffic: Field[] = [
    ['ego_speed_kph','Ego speed','km/h',0,160,1], ['obstacle_distance_m','Initial gap','m',0,300,1],
  ]
  if (sc.target === 'pedestrian') {
    traffic.push(['crossing_start_s','Lane entry','s',0,20,0.1], ['crossing_width_m','Conflict width','m',0.5,10,0.1],
      ['pedestrian_speed_mps','Walking speed','m/s',0.1,6,0.1])
  } else {
    traffic.push(['obstacle_speed_kph','Lead speed','km/h',sc.target === 'braking_vehicle' ? 1 : 0,160,1])
    if (sc.target === 'braking_vehicle') traffic.push(['lead_brake_s','Lead brakes at','s',0,20,0.1], ['lead_decel_mps2','Lead deceleration','m/s²',0.5,12,0.1])
  }
  return [
    ['Traffic', traffic],
    ['Vehicle and road', [
      ['mass_kg','Vehicle mass','kg',300,12000,50], ['max_brake_force_n','Brake force limit','N',0,60000,250],
      ['friction_mu','Friction μ','',0,1.5,0.01], ['grade_pct','Grade · uphill +','%',-20,20,0.5],
      ['brake_decel_mps2','Requested deceleration','m/s²',1,12,0.1],
    ]],
    ['AEB stages', [
      ['ttc_threshold_s','Emergency TTC','s',0.3,4,0.1], ['warning_lead_s','Warning lead','s',0,5,0.1],
      ['partial_lead_s','Partial lead','s',0,sc.warning_lead_s || 5,0.1], ['partial_fraction','Partial pressure','',0.05,0.95,0.05],
    ]],
    ['Perception and response', [
      ['sensor_range_m','Detection range','m',1,500,1], ['sensor_latency_s','Sensor latency','s',0,1,0.01],
      ['reaction_time_s','Reaction time','s',0,3,0.01], ['actuation_delay_s','Brake delay','s',0,1,0.01],
      ['pressure_rise_s','Pressure rise','s',0,2,0.01],
    ]],
    ['Integration', [['step_s','Time step','s',0.001,0.1,0.001], ['horizon_s','Time limit','s',0.1,120,0.1]]],
  ]
}

function Comparison({ rows, onSelect }: { rows: SimResult[]; onSelect: (r: SimResult) => void }) {
  const impacts = rows.filter(r => r.collided).length
  return <section className="overflow-hidden rounded-xl border border-rule bg-white">
    <div className="flex flex-wrap items-baseline justify-between gap-2 p-4">
      <h3 className="font-display font-bold">Scenario comparison</h3>
      <span className="text-xs font-semibold text-graphite">{rows.length} cases · {impacts} collisions · {rows.filter(r => r.passed).length} resolved without contact</span>
    </div>
    <div className="overflow-x-auto">
      <table className="w-full whitespace-nowrap text-right text-xs">
        <thead className="bg-mist text-graphite"><tr>
          {['Scenario / replay','Outcome','Ego km/h','Mass kg','μ','Request s','Peak m/s²','Braking m','Min gap m','Impact km/h','Reduction'].map((h,i) =>
            <th key={h} className={'px-3 py-3 font-semibold ' + (i < 2 ? 'text-left' : '')}>{h}</th>)}
        </tr></thead>
        <tbody>{rows.map(r => {
          const m = r.metrics
          return <tr key={r.simulation_id} className="border-t border-rule/60 hover:bg-mist/50">
            <td className="px-3 py-2.5 text-left"><button className="font-semibold text-trace hover:underline" onClick={() => onSelect(r)}>{r.scenario.name}</button></td>
            <td className={'text-left font-semibold ' + (r.passed ? 'text-pass' : 'text-fail')}>{outcomeName[r.outcome]}</td>
            {[m.initial_speed_kph, r.scenario.mass_kg, fmt(r.scenario.friction_mu), fmt(r.brake_start_s), fmt(m.peak_decel_mps2),
              fmt(m.braking_distance_m),fmt(m.min_gap_m),fmt(r.collided ? r.impact_speed_kph : null),fmt(m.effectiveness_pct,'%',1)]
              .map((v,i) => <td translate="no" className="readout px-3 py-2.5" key={i}>{v}</td>)}
          </tr>
        })}</tbody>
      </table>
    </div>
    <p className="border-t border-rule p-3 text-xs text-graphite">These presets use their own inputs. The four acceptance scenarios in Verification use the current requirement revision.</p>
  </section>
}

function Evidence({ r }: { r: SimResult }) {
  const download = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(r, null, 2)], {type:'application/json'}))
    Object.assign(document.createElement('a'), {href:url, download:'simulation-'+r.simulation_id+'.json'}).click()
    URL.revokeObjectURL(url)
  }
  return <section className="space-y-3 rounded-xl border border-rule bg-white p-4 text-xs text-graphite">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-display text-base font-bold text-ink">Execution record</h3>
      <button className="btn-quiet" onClick={download}><Icon name="download" /> Evidence JSON</button>
    </div>
    <p>{r.simulator} · {fmt(r.step_s*1000,'ms',0)} steps · {new Date(r.executed_at*1000).toLocaleString()}</p>
    <code translate="no" className="break-all">{r.simulation_id}</code>
    <div className="flex flex-wrap gap-2">{r.checks.map(c =>
      <span key={c.rule} className={'pill ' + (c.passed ? 'bg-passsoft text-pass' : 'bg-failsoft text-fail')}>
        <Icon name={c.passed ? 'check' : 'x'} className="h-3 w-3"/>{c.rule.replace(/_/g,' ')}
      </span>)}</div>
    <p>These checks cover calculation consistency. Collision outcome is reported separately.</p>
  </section>
}

export function SimulationPanel({ scenario, setScenario, verified }:
  { scenario: Partial<Scenario>; setScenario: (s: Partial<Scenario>) => void; verified?: Record<string, number> }) {
  const [presets,setPresets] = useState<Scenario[]>([])
  const [recent,setRecent] = useState<Awaited<ReturnType<typeof api.simulations>>>([])
  const [catalogError,setCatalogError] = useState('')
  const [result,setResult] = useState<SimResult>()
  const [rows,setRows] = useState<SimResult[]>([])
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [suiteError,setSuiteError] = useState('')
  const [historyError,setHistoryError] = useState('')
  const [now,setNow] = useState(0)
  const [seek,setSeek] = useState<{t: number; n: number}>()
  const replay = useRef<SimResult>()
  const ticket = useRef(0)

  useEffect(() => {
    api.scenarios().then(setPresets).catch(e => setCatalogError(e.message))
  }, [])
  useEffect(() => {
    let live = true
    api.simulations().then(items => { if (live) { setRecent(items); setHistoryError('') } })
      .catch(e => { if (live) setHistoryError(e.message) })
    return () => { live = false }
  }, [result, rows])
  useEffect(() => {
    const id = ++ticket.current
    setNow(0); setSeek(undefined); setError('')
    if (replay.current?.scenario === scenario) { setResult(replay.current); return }
    replay.current = undefined
    setResult(undefined)
    const timer = setTimeout(() => api.simulate(scenario).then(r => {
      if (id === ticket.current) setResult(r)
    }).catch(e => { if (id === ticket.current) setError(e.message) }), 240)
    return () => { clearTimeout(timer); ticket.current++ }
  }, [scenario])
  const open = (r: SimResult) => {
    replay.current = r
    setScenario(r.scenario)
  }
  const restore = async (sid: string) => {
    const id = ticket.current
    try {
      const saved = await api.savedSimulation(sid)
      if (ticket.current === id) open(saved)
    } catch (e) { setHistoryError((e as Error).message) }
  }
  const compare = async () => {
    setBusy(true); setSuiteError('')
    try { setRows((await api.suite()).results) }
    catch (e) { setSuiteError((e as Error).message) }
    finally { setBusy(false) }
  }
  const sc = { ...presets.find(p => p.id === 'ccrs-50'), id:'custom', name:'Custom', ...scenario } as Scenario
  const patch = (changes: Partial<Scenario>) => setScenario({ ...sc, ...changes, id:'custom', name:'Custom' })
  const onSeek = (t: number) => setSeek(s => ({t,n:(s?.n ?? 0)+1}))
  const r = result

  return <div className="space-y-5 p-4 sm:p-5">
    <div className="flex flex-wrap items-end gap-3">
      <label className="min-w-0 flex-1 text-xs font-semibold text-graphite">Scenario
        <select className="mt-1 block w-full min-w-40 text-sm" value={presets.some(p => p.id === sc.id) ? sc.id : ''}
          onChange={e => {const p = presets.find(p => p.id === e.target.value); if (p) setScenario({...p})}}>
          <option value="" disabled>Custom inputs</option>
          {presets.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </label>
      <label className="min-w-0 flex-1 text-xs font-semibold text-graphite">Saved executions
        <select translate="no" className="mt-1 block w-full min-w-40 text-sm" value="" onChange={e => void restore(e.target.value)}>
          <option value="" disabled>Replay a saved run</option>
          {recent.map(p => <option key={p.simulation_id} value={p.simulation_id}>{new Date(p.executed_at*1000).toLocaleTimeString()} · {p.scenario_id} · {p.simulation_id.slice(0,6)}</option>)}
        </select>
      </label>
      <button className="btn-primary" disabled={busy} onClick={compare}><Icon name="play"/>{busy ? 'Running…' : 'Compare all presets'}</button>
    </div>
    {[error,catalogError,historyError,suiteError].map((e,i) => e && <p role="alert" className="break-words text-sm text-fail" key={i}>{e}</p>)}
    {rows.length > 0 && <Comparison rows={rows} onSelect={open}/>}
    <div className="grid gap-5 lg:grid-cols-[minmax(0,275px)_minmax(0,1fr)]">
      <aside className="space-y-3">
        {verified && <button className="btn-quiet w-full" onClick={() => patch(Object.fromEntries(systemKeys
          .filter(k => verified[k] !== undefined).map(k => [k,verified[k]])))}><Icon name="link"/> Load revision parameters</button>}
        {presets.length > 0 && fields(sc).map(([title,controls], index) =>
          <details key={title} open={index < 2} className="rounded-xl border border-rule bg-white p-3.5">
            <summary className="cursor-pointer font-display text-sm font-bold">{title}</summary>
            <div className="mt-4 space-y-3.5">
              {index === 0 && <label className="block text-xs font-semibold">Target motion
                <select className="mt-1 w-full" value={sc.target} onChange={e => {
                  const target = e.target.value as Scenario['target']
                  patch({target, obstacle_speed_kph:target === 'pedestrian' ? 0 : target === 'braking_vehicle' ? sc.obstacle_speed_kph || 50 : sc.obstacle_speed_kph})
                }}>
                  <option value="vehicle">Constant speed</option><option value="braking_vehicle">Sudden braking</option>
                  <option value="pedestrian">Pedestrian crossing</option>
                </select>
              </label>}
              {controls.map(([key,label,unit,min,max,step]) =>
                <label key={key} className="block text-xs">
                  <span className="flex justify-between gap-1"><span className="font-medium">{label}</span>
                    <span translate="no" className="readout font-semibold text-trace">{sc[key]} {unit}</span></span>
                  <input type="range" aria-label={label} aria-valuetext={`${sc[key]} ${unit}`} min={min} max={max} value={sc[key]} step={step} className="mt-1 w-full" onChange={e => {
                    const value = Number(e.target.value)
                    patch(key === 'warning_lead_s' && value > 0 && sc.partial_lead_s > value
                      ? {warning_lead_s:value,partial_lead_s:value} : {[key]:value})
                  }}/>
                </label>)}
              {index === 2 && <p className="text-xs text-graphite">Lead times add to the emergency threshold. Zero disables that stage.</p>}
            </div>
          </details>)}
        <p className="text-xs text-graphite">Changes run the model and save a new execution. Replaying a saved result uses the original samples.</p>
      </aside>
      <div className="min-w-0 space-y-4" key={r?.simulation_id}>
        {r ? <>
          <div role="status" className={'rounded-xl border p-4 ' + (r.passed ? 'border-pass/40 bg-passsoft text-pass' : r.collided ? 'border-fail/40 bg-failsoft text-fail' : 'border-signal bg-signalsoft')}>
            <h3 className="font-display text-xl font-bold">{outcomeName[r.outcome]}{r.collided && ' · '+fmt(r.impact_speed_kph,'km/h',1)+' relative'}</h3>
            <p translate="no" className="mt-1 text-sm text-graphite">{fmt(r.metrics.duration_s,'s')} elapsed · {fmt(r.metrics.min_gap_m,'m')} minimum gap · {fmt(r.metrics.peak_decel_mps2,'m/s²')} peak deceleration</p>
          </div>
          <RoadScene result={r} onTime={setNow} seek={seek}/>
          <StoryTimeline r={r} now={now} onSeek={onSeek}/>
          <MotionPlots r={r} now={now} onSeek={onSeek}/>
          <DistanceBudget r={r}/>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <strong>Try one change</strong>
            {sc.ttc_threshold_s < 4 && <button className="btn-quiet" onClick={() => patch({ttc_threshold_s:Math.min(4,Number((sc.ttc_threshold_s+0.3).toFixed(3)))})}>Earlier request</button>}
            {sc.ego_speed_kph > 10 && <button className="btn-quiet" onClick={() => patch({ego_speed_kph:sc.ego_speed_kph-10})}>10 km/h slower</button>}
            {sc.brake_decel_mps2 < 12 && <button className="btn-quiet" onClick={() => patch({brake_decel_mps2:Math.min(12,sc.brake_decel_mps2+1)})}>Stronger brakes</button>}
            {sc.sensor_latency_s > 0 && <button className="btn-quiet" onClick={() => patch({sensor_latency_s:sc.sensor_latency_s/2})}>Halve latency</button>}
          </div>
          <Evidence r={r}/>
        </> : !error && <div role="status" className="skeleton h-64 p-4">Running simulation…</div>}
      </div>
    </div>
  </div>
}
