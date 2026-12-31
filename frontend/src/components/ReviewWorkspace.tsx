import { useEffect, useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { draftKey, readDraft } from '../lib/reviewDraft'
import { ASIL_COLOR } from '../lib/agents'
import type { VideoSelection, Asil, Decision, Issue, ReqVerdict, Requirement, SystemModel, WorstCase } from '../types'
import { Issues } from './Issues'
import { ReviewVideos, useReviewVideos } from './ReviewVideos'
import { Icon } from './ui/Icon'
import { Segmented } from './ui/Segmented'
import { Term } from './ui/Term'

const ASILS: Asil[] = ['QM', 'A', 'B', 'C', 'D']
const VERDICT = {
  verified: { cls: 'bg-passsoft text-pass border-pass/40', label: 'Timing test passed', bar: '#16855F', icon: 'check' as const },
  failed: { cls: 'bg-failsoft text-fail border-fail/40', label: 'Timing test failed', bar: '#C83A2B', icon: 'x' as const },
  incomplete: { cls: 'bg-signalsoft text-ink border-signal', label: 'Timing test incomplete', bar: '#D99312', icon: 'eye' as const },
  not_simulable: { cls: 'bg-mist text-graphite border-rule', label: 'Untested', bar: '#CBD5E1', icon: 'eye' as const },
}

interface Props {
  runId: string
  gateId: number; revision: number; blockers: string[]
  model?: SystemModel; requirements: Requirement[]; issues: Issue[]; reasons: string[]; verdicts: ReqVerdict[]
  adversary: WorstCase[]; onDecide: (d: Decision, token?: string) => void
  submitting: boolean; error: string | null; tokenRequired?: boolean
}

/** Espace de relecture : les exigences à gauche, la décision toujours visible à droite. */
export function ReviewWorkspace({ runId, gateId, revision, blockers, model, requirements, issues, reasons, verdicts, adversary, onDecide, submitting, error, tokenRequired }: Props) {
  const evidence = useReviewVideos(runId, revision)
  const key = draftKey(runId, gateId)
  const [saved] = useState(() => readDraft(key))
  const [citation, setCitation] = useState<VideoSelection | undefined>(saved?.citation)
  const [editing, setEditing] = useState(saved?.editing ?? false)
  const [token, setToken] = useState('')
  const firstText = useRef<HTMLTextAreaElement>(null)
  const [draft, setDraft] = useState<Requirement[]>(saved?.draft ?? requirements)
  const [reviewer, setReviewer] = useState('')
  const [feedback, setFeedback] = useState(saved?.feedback ?? '')
  const [asRule, setAsRule] = useState(saved?.asRule ?? false)
  const [storageError, setStorageError] = useState(false)
  useEffect(() => {
    try {
      // False positive of S8475. The draft keeps the reviewer's own text across a reload, in this tab only.
      // readDraft checks its shape, and the page shows it as plain text, never as HTML.
      if (editing || feedback || asRule) sessionStorage.setItem(key, JSON.stringify({ draft, editing, feedback, asRule, citation })) // NOSONAR
      else sessionStorage.removeItem(key)
      setStorageError(false)
    } catch { setStorageError(true) }
  }, [key, draft, editing, feedback, asRule, citation])
  const changed = useMemo(() => JSON.stringify(draft) !== JSON.stringify(requirements), [draft, requirements])
  const keyOf = (r: Requirement) => r.uid ?? r.id
  const patch = (id: string, p: Partial<Requirement>) => setDraft((d) => d.map((r) => (keyOf(r) === id ? { ...r, ...p } : r)))
  const toggleBlock = (r: Requirement, bid: string) => patch(keyOf(r), { block_ids: r.block_ids.includes(bid) ? r.block_ids.filter((b) => b !== bid) : [...r.block_ids, bid] })
  const addReq = () => setDraft((d) => [...d, { id: `REQ-${String(Math.max(0, ...[...requirements, ...d].map((q) => Number(q.id.match(/^REQ-(\d+)$/)?.[1] ?? 0))) + 1).padStart(3, '0')}`, text: 'The system shall ', block_ids: [], asil: 'QM', verification: 'test', rationale: '', status: 'draft' }])
  const missing = draft.find(r => !r.text.trim() || r.text.trim() === 'The system shall')
  const bound = citation && draft.find(r => r.uid === citation.requirement_uid)
  const linked = citation && evidence.selection &&
    citation.video_id === evidence.selection.video_id && citation.event_id === evidence.selection.event_id &&
    citation.requirement_uid === evidence.selection.requirement_uid &&
    citation.requirement_version === evidence.selection.requirement_version
  const problem = citation && !linked ? 'Restore the evidence used by this draft or cancel edits.'
    : citation && !bound?.rationale.includes(`Review evidence ${citation.video_id}/${citation.event_id}`) ? 'Restore the citation or release the note before saving.'
    : !draft.length ? 'Keep at least one requirement.'
    : missing ? `Complete the text of ${missing.id}.`
    : evidence.link && !draft.some(r => r.uid === evidence.link?.uid) ? 'Detach evidence before removing its requirement.'
    : !changed ? 'Change at least one requirement to save an improvement.' : ''
  const incomplete = !!evidence.vid && !evidence.selection
  const invalid = incomplete || submitting || !reviewer.trim() || (tokenRequired && !token) || (asRule && !feedback.trim())
  const submit = (decision: Decision) => onDecide(decision, token || undefined)
  const review = { reviewer: reviewer.trim(), gate_id: gateId, revision, feedback: feedback.trim() || undefined, save_as_rule: asRule, video: evidence.selection }
  const target = evidence.link && draft.find(r => r.uid === evidence.link?.uid)
  const addNote = !citation && target?.uid && !target.rationale.includes(evidence.note) ? () => {
    setCitation(evidence.selection)
    patch(keyOf(target), { rationale: [target.rationale, evidence.note].filter(Boolean).join('\n') })
    setEditing(true)
  } : undefined

  // At-a-glance summary (presentation only).
  const asilCount = ASILS.map((a) => ({ a, n: draft.filter((r) => r.asil === a).length }))
  const vCount = { verified: 0, failed: 0, incomplete: 0, not_simulable: 0 }
  draft.forEach((r) => { const v = changed ? undefined : verdicts.find((x) => x.requirement_uid === r.uid && x.version === r.version); if (v) vCount[v.status]++ })
  const original = (id: string) => requirements.find((r) => keyOf(r) === id)
  const edits = draft.filter((r) => JSON.stringify(r) !== JSON.stringify(original(keyOf(r)))).length + requirements.filter((r) => !draft.some((d) => keyOf(d) === keyOf(r))).length

  return (
    <>
    {storageError ? <p role="alert" className="mb-3 text-fail">Local draft storage failed. Keep this page open until you submit.</p>
      : (editing || feedback) && <p className="mb-3 rounded-lg bg-signalsoft p-3 text-sm">
        {saved ? 'Restored local draft. ' : ''}Unsubmitted changes stay in this tab for this review gate. They have no approval status.
      </p>}
    {citation && <div className="mb-3 break-words rounded-lg bg-code-soft p-3 text-sm">
      <p>This draft cites {citation.video_id}/{citation.event_id} for {bound?.id}. Keep the same evidence until you save or remove the note.</p>
      {!linked && <button className="btn-quiet" disabled={submitting} onClick={() => evidence.choose(citation)}>Restore cited evidence</button>}
      <button className="btn-quiet" disabled={submitting || bound?.rationale.includes('Review evidence ' + citation.video_id + '/' + citation.event_id)}
        onClick={() => setCitation(undefined)}>Release after deleting the citation</button>
    </div>}
    <ReviewVideos evidence={evidence} revision={revision} addNote={addNote} locked={submitting || !!linked} />
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_390px]">
      <div className="space-y-4">
        <div className="grid gap-3 rounded-xl border border-rule/80 bg-white p-4 shadow-card md:grid-cols-[auto_minmax(0,1fr)_auto]">
          <div className="pr-4 md:border-r md:border-rule/80">
            <p className="text-xs text-graphite">Revision {revision}</p>
            <p className="font-display text-3xl font-bold leading-none">{draft.length}<span className="ml-1 text-base font-semibold text-graphite">requirements</span></p>
          </div>
          <div className="min-w-0">
            <p className="mb-1.5 text-xs text-graphite">Risk profile (<Term k="ASIL" />)</p>
            <div className="flex h-3 overflow-hidden rounded-full bg-mist">
              {asilCount.filter((x) => x.n).map((x) => <span key={x.a} title={`ASIL ${x.a}: ${x.n}`} style={{ width: `${(x.n / Math.max(1, draft.length)) * 100}%`, background: ASIL_COLOR[x.a].bg }} />)}
            </div>
            <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-graphite">
              {asilCount.map((x) => <span key={x.a} className="flex items-center gap-1"><span className="h-2 w-2 rounded-sm" style={{ background: ASIL_COLOR[x.a].bg }} />{x.a} <strong className="text-ink">{x.n}</strong></span>)}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 md:flex-col md:items-end">
            {changed || !verdicts.length
              ? <span className="pill bg-signalsoft">Checks required</span>
              : <span className="pill bg-passsoft text-pass">{vCount.verified} individual tests passed</span>}
            {vCount.failed > 0 && <span className="pill bg-failsoft text-fail"><Icon name="x" className="h-3 w-3" />{vCount.failed} failing</span>}
            <span className="pill bg-mist text-graphite"><Icon name="eye" className="h-3 w-3" />{vCount.not_simulable} untested · {vCount.incomplete} incomplete</span>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold">Requirements {edits > 0 && <span className="pill bg-code-soft text-code">{edits} edited by you</span>}</h2>
          {editing ? <div className="flex flex-wrap gap-2">
            <button className="btn-quiet !py-1.5" disabled={submitting} onClick={addReq}><Icon name="plus" /> Add a requirement</button>
            <button className="btn-quiet !py-1.5" disabled={submitting} onClick={() => { setDraft(requirements); setCitation(undefined); setEditing(false) }}>Cancel edits</button>
          </div> : <button className="btn-primary" disabled={submitting} onClick={() => { flushSync(() => setEditing(true)); firstText.current?.focus() }}>Improve manually</button>}
        </div>
        {editing && <p className="rounded-lg bg-code-soft p-3 text-sm">Edit the cards below. Enter your name and save improvements in Your decision to run the checks again.</p>}
        <fieldset className="min-w-0" disabled={!editing || submitting}>
        <ul className="space-y-3">
          {draft.map((r) => {
            const v = changed ? undefined : verdicts.find((x) => x.requirement_uid === r.uid && x.version === r.version)
            const vs = v ? VERDICT[v.status] : null
            const o = original(keyOf(r))
            const edited = !o || JSON.stringify(o) !== JSON.stringify(r)
            return (
              <li key={keyOf(r)} className="relative overflow-hidden rounded-xl border border-rule/80 bg-white shadow-card transition hover:shadow-lift">
                <span className="absolute inset-y-0 left-0 w-1.5" style={{ background: vs?.bar ?? '#CBD5E1' }} aria-hidden />
                <div className="space-y-3 py-4 pl-6 pr-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span title={r.uid} className="font-mono text-sm font-semibold">{r.id}{r.version ? ' · v' + r.version : ''}</span>
                    {vs && <span className={`pill border ${vs.cls}`} title={v!.detail}><Icon name={vs.icon} className="h-3 w-3" />{vs.label}</span>}
                    {edited && <span className="pill bg-code-soft text-code">{o ? 'edited' : 'new'}</span>}
                    <span className="ml-auto flex items-center gap-3">
                      <span className="flex items-center gap-1.5 text-xs text-graphite"><Term k="ASIL" />
                        <Segmented<Asil> small label={`${r.id} ASIL`} value={r.asil} onChange={(a) => patch(keyOf(r), { asil: a })} colorOf={(a) => ASIL_COLOR[a]}
                          options={ASILS.map((a) => ({ value: a, label: a, title: ASIL_COLOR[a].label }))} />
                      </span>
                      {editing && <button className="rounded-md p-1 text-graphite hover:bg-failsoft hover:text-fail" disabled={!!r.uid && (r.uid === citation?.requirement_uid || r.uid === evidence.link?.uid)} aria-label={`Remove ${r.id}`} onClick={() => setDraft((d) => d.filter((x) => keyOf(x) !== keyOf(r)))}><Icon name="x" /></button>}
                    </span>
                  </div>
                  {editing ? <textarea ref={r === draft[0] ? firstText : undefined} aria-label={`${r.id} text`} value={r.text} rows={2} className="w-full text-[15px] leading-snug" onChange={(e) => patch(keyOf(r), { text: e.target.value })} />
                    : <p className="whitespace-pre-wrap text-[15px]">{r.text}</p>}
                  {editing && <label className="block text-sm">Rationale
                    <textarea aria-label={`${r.id} rationale`} className="mt-1 w-full" value={r.rationale}
                      onChange={e => patch(keyOf(r), { rationale: e.target.value })} />
                  </label>}
                  <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={`${r.id} satisfied by`}>
                    <span className="mr-1 flex items-center gap-1 text-xs text-graphite"><Icon name="link" className="h-3 w-3" />Satisfied by</span>
                    {model?.blocks.map((b) => {
                      const on = r.block_ids.includes(b.id)
                      return (
                        <button key={b.id} aria-pressed={on} onClick={() => toggleBlock(r, b.id)}
                          className={`rounded-md border px-1.5 py-0.5 text-xs transition-colors ${on ? 'border-trace bg-trace font-semibold text-white' : 'border-dashed border-rule text-graphite/80 hover:border-graphite hover:text-ink'}`}>{on ? '' : '+ '}{b.label}</button>
                      )
                    })}
                    <label className="ml-auto flex items-center gap-1.5 text-xs text-graphite">Planned method
                      <select value={r.verification} onChange={(e) => patch(keyOf(r), { verification: e.target.value as Requirement['verification'] })} className="!py-0.5 text-xs">
                        {['test', 'simulation', 'analysis', 'inspection'].map((x) => <option key={x}>{x}</option>)}
                      </select>
                    </label>
                  </div>
                  {(r.rationale || v?.detail) && (
                    <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-graphite">
                      {!editing && r.rationale && <p><span className="font-semibold text-ink">Why:</span> {r.rationale}</p>}
                      {v?.detail && <p><span className="font-semibold text-ink">Simulation:</span> {v.detail}</p>}
                    </div>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
        </fieldset>
      </div>

      <aside className="space-y-4 xl:sticky xl:top-[68px] xl:max-h-[calc(100vh-84px)] xl:overflow-y-auto" aria-label="Your decision">
        <div className="overflow-hidden rounded-xl border-2 border-signal bg-sheet shadow-lift">
          <h2 className="flex items-center gap-2.5 border-b border-signal bg-signalsoft px-5 py-3 font-display text-[15px] font-bold">
            <span className="relative h-2.5 w-2.5"><span className="absolute inset-0 rounded-full bg-signal motion-safe:animate-ping2" /><span className="absolute inset-0 rounded-full bg-signal" /></span>
            Your decision <span className="ml-auto text-xs font-normal text-graphite">the run is paused</span>
          </h2>
          <fieldset disabled={submitting} className="min-w-0 space-y-4 p-5">
            {incomplete ? <p className="text-fail">Complete the event selection or detach the video before deciding.</p>
              : evidence.selection ? <p className="rounded-lg bg-code-soft p-2 text-sm">
                Attaching {evidence.video?.filename} · {evidence.vid.slice(0, 8)} · {evidence.event?.id} at {evidence.event?.anchor_s.toFixed(3)} s · {evidence.link?.req_id ?? 'Context only'}
              </p> : <p className="text-xs text-graphite">No video attached to this decision.</p>}
            <label className="block text-sm font-semibold">Reviewer name
              <input className="mt-1 w-full" value={reviewer} required maxLength={128} autoComplete="name" onChange={(e) => setReviewer(e.target.value)} />
            </label>
            {tokenRequired && <label className="block text-sm font-semibold">Reviewer access token
              <input className="mt-1 w-full" type="password" required autoComplete="off" value={token} onChange={e => setToken(e.target.value)} />
            </label>}
            {blockers.length > 0 && <div role="alert" className="space-y-1 rounded-lg bg-failsoft p-3 text-sm text-fail">
              <strong>Approval blocked for revision {revision}</strong>
              {blockers.map((b, i) => <p key={i}>{b}</p>)}
            </div>}
            {reasons.length > 0 && (
              <div className="text-sm">
                <p className="eyebrow mb-1 text-graphite">Why the gate asks you</p>
                <ul className="space-y-1">{reasons.map((r, i) => <li key={i} className="flex gap-2"><Icon name="gate" className="mt-0.5 h-4 w-4 shrink-0 text-code" />{r}</li>)}</ul>
              </div>
            )}
            <div className="text-sm">
              <p className="eyebrow mb-1 text-graphite">What the judge found</p>
              <Issues issues={issues} empty="No problem found." />
            </div>
            {!changed && adversary.length > 0 && (
              <div className="rounded-lg border border-rule/80 bg-white p-2.5 text-sm">
                <p className="flex items-center gap-1.5 font-semibold"><Icon name="target" className="h-4 w-4 text-code" />Adversary's worst case</p>
                <p className="text-graphite">{adversary[0].scenario.name}: impact at <span className="readout font-semibold text-fail">{adversary[0].impact_speed_kph.toFixed(0)} km/h</span>.</p>
              </div>
            )}
            <label className="block text-sm">
              <span className="mb-1 block font-semibold">Review comment</span>
              <textarea value={feedback} onChange={(e) => setFeedback(e.target.value)} rows={3} className="w-full"
                placeholder="e.g. Add a requirement about unwanted braking of the AEB controller" />
            </label>
            <label className="flex items-start gap-2 rounded-lg border border-rule/80 bg-white p-2.5 text-sm">
              <input type="checkbox" checked={asRule} onChange={(e) => setAsRule(e.target.checked)} className="mt-0.5 h-4 w-4" />
              <span className="font-semibold"><Icon name="brain" className="mr-1 inline h-3.5 w-3.5 align-[-2px] text-mem" />Remember as a rule<span className="block text-xs font-normal text-graphite">Relevant future drafts may recall this rule.</span></span>
            </label>
            <div className="space-y-2 border-t border-rule pt-4">
              {error && <p role="alert" className="text-sm text-fail">{error}</p>}
              {submitting && <p role="status">Submitting decision…</p>}
              {editing && problem && <p role="status" className="text-sm text-graphite">{problem}</p>}
              {!reviewer.trim() && <p className="text-xs text-graphite">Enter a reviewer name to submit a decision.</p>}
              {tokenRequired && !token && <p className="text-xs text-graphite">Enter your reviewer access token to submit.</p>}
              {asRule && !feedback.trim() && <p className="text-sm text-fail">Write a comment to save as a rule.</p>}
              {editing ? <button className="btn-primary w-full !py-3" disabled={invalid || !!problem}
                onClick={() => submit({ ...review, decision: 'edit', requirements: draft })}>
                <Icon name="check" /> Save improvements and rerun checks
              </button> : <>
              <button className="btn-primary w-full !py-3" disabled={invalid || blockers.length > 0}
                onClick={() => submit({ ...review, decision: 'approve' })}>
                <Icon name="check" /> Approve revision {revision}
              </button>
              <button className="btn-quiet w-full" disabled={invalid || !feedback.trim()} onClick={() => submit({ ...review, decision: 'request_changes' })}>
                Request changes
              </button>
              <button className="btn-signal w-full" disabled={invalid || !feedback.trim()} onClick={() => submit({ ...review, decision: 'reject' })}>
                <Icon name="back" /> Reject and send back to the agent
              </button>
              <p className="text-xs text-graphite">Request changes to hold this draft for editing. Reject to have the agent write another draft. Both actions need a comment.</p>
              </>}
              <p className="text-xs text-graphite">Approval covers wording only. Vehicle safety remains unverified.</p>
            </div>
          </fieldset>
        </div>
      </aside>
    </div>
    </>
  )
}
