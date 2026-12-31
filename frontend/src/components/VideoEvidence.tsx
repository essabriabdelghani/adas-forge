import { api } from '../api'
import type { VideoResult } from '../types'

const time = (s: number | null) => s === null ? 'unavailable' : `${s.toFixed(2)} s`
const readable = (label: string) => label.replace(/_/g, ' ')

export function VideoEvidence({ result, onSeek, onReview }: {
  result: VideoResult; onSeek?: (t: number) => void; onReview?: (event: string) => void
}) {
  const { revision_ref: ref, dataset, validation, model_info, processing, events, params } = result
  const score = validation.nexar
  if (!result.video_sha256) return <p className="text-sm text-cockpit-dim">Legacy analysis. No stored source hash or event provenance.</p>
  return (
    <section className="space-y-3 border-t border-cockpit-line pt-4 text-sm text-cockpit-text">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-display text-base font-bold text-white">Event review · {result.filename}</h3>
        <a className="text-radar underline" href={api.videoEvidence(result.id, !!processing.output)} download={`analysis-${result.id}.json`}>Download evidence</a>
      </div>
      <p>{validation.detections} detections · {validation.tracks} tracks · {validation.internal_missing_samples} missed samples within tracks · {events.filter(e => e.scenario_id).length} candidate matches</p>
      {processing.experimental_path_check && <p className="font-semibold text-white">Experimental path check · simulated requests may be deferred. Requires engineering review.</p>}
      <p>{ref ? `Run ${ref.run_id.slice(0, 8)} · revision ${ref.revision} · ${readable(ref.status_at_start)} at analysis start` : 'Unlinked analysis'} · Review only. The approval status is unchanged.</p>
      {dataset && <p>Nexar {dataset.clip_id} · {dataset.label ? `annotated event at ${time(dataset.event_s)}` : 'normal clip'}
        {score && <> · {dataset.label ? (score.anticipated ? `replay lead ${time(score.lead_time_s)}` : 'no timely onset') : 'no annotated event'} · {score.false_alarms} off-window onsets</>}
        {validation.excluded && <> · Unscored ({validation.excluded})</>}
      </p>}
      <details className="break-all rounded-lg bg-cockpit-2 p-3 text-xs text-cockpit-dim">
        <summary className="cursor-pointer font-semibold text-white">Source and assumptions</summary>
        <p className="mt-2">Video SHA-256 · {result.video_sha256}</p>
        <p>Analysis · {result.id} · {processing.timestamp_source ?? 'Clock unavailable'}</p>
        {processing.uneven_pts && <p>Uneven presentation intervals. Sampling stride is {processing.stride} frames. Time between samples varies.</p>}
        <p>Detector · {model_info.id} · threshold {model_info.confidence} · {processing.nominal_sample_fps?.toFixed(2)} nominal samples/s</p>
        <p>Assumed ego {params.ego_speed_kph} km/h · field of view {params.fov_deg}° · replay offset {params.closing_offset_kph} km/h · {params.confirm_frames} confirmations</p>
        {processing.camera && <p>Camera geometry · {processing.camera.source} · horizontal focal length {processing.camera.focal_length_px.toFixed(2)} px at {processing.camera.width_px} px width.
          Holding box and object width fixed, the range would scale by {Object.entries(processing.camera.range_scales).map(([deg, scale]) => scale.toFixed(3) + '× at ' + deg + '°').join(' and ')}.
          This sensitivity estimate does not rerun the controller or establish physical distance.</p>}
        {params.sensor_range_m != null && <p>Longitudinal model sensing range · {params.sensor_range_m} m. Camera detections are independent.</p>}
        <p>Trigger below {params.ttc_threshold_s} s · latency {params.sensor_latency_s} s · actuation delay {params.actuation_delay_s} s{params.pressure_rise_s != null && ` · pressure buildup ${params.pressure_rise_s} s`} · deceleration {params.brake_decel_mps2} m/s²</p>
        {ref && <p>Run · {ref.run_id} · revision {ref.revision}</p>}
      </details>
      {validation.deferred_requests?.map(d => <div key={d.at_s} className="rounded-lg bg-cockpit-2 p-3">
        <p>Request deferred at {time(d.at_s)} · track #{d.track_id} · {d.reason}</p>
        {onSeek ? <button type="button" onClick={() => onSeek(d.source_s)} className="text-radar underline">
          Inspect source at {time(d.source_s)} · frames {d.frames.join(', ')}
        </button> : <p>Source at {time(d.source_s)} · frames {d.frames.join(', ')}</p>}
      </div>)}
      {!events.length && <p>No qualifying event or matching scenario. Road safety remains unassessed.</p>}
      {events.map(e => {
        const sim = e.simulation
        return (
          <details className="rounded-lg border border-cockpit-line p-3" key={e.id}>
            <summary className="cursor-pointer text-white">
              {e.id} · {time(e.start_s)}–{time(e.end_s)} · {readable(e.kind)} · {e.label} #{e.track_id} · <span className="text-radar">
                {e.match_state ? readable(e.match_state) : e.scenario_id ? 'legacy candidate' : 'legacy unmatched'}
                {(e.scenario_id || e.proposed_id) && <> · {e.scenario_id ?? e.proposed_id}</>}
              </span>
            </summary>
            <div className="mt-3 space-y-2">
              {onSeek ? <button type="button" onClick={() => onSeek(e.anchor_s)} className="text-radar underline">Seek to frame {e.anchor_frame} at {time(e.anchor_s)}</button>
                : <p>Anchor frame {e.anchor_frame} at {time(e.anchor_s)}</p>}
              <p>{e.evidence}</p>
              {onReview && <button type="button" className="btn-glow" onClick={() => onReview(e.id)}>
                Review event {e.id}
              </button>}
              <p>{e.match}</p>
              {!e.proposed_id && e.geometry && <p>{e.geometry}</p>}
              <p className="text-xs text-cockpit-dim break-words">Supporting frames · {e.frames.join(', ')}</p>
              <p className="text-cockpit-dim">{e.confidence} confidence · {e.uncertainty}</p>
              <details>
                <summary className="cursor-pointer">Scenario comparisons ({Object.keys(e.assessments).length})</summary>
                <ul className="my-2 space-y-1 text-xs">{Object.entries(e.assessments).map(([id, a]) =>
                  <li key={id}><strong>{id}</strong> · {readable(a.status)} · {a.reason}</li>)}</ul>
              </details>
              <p>{e.simulation_note}</p>
              {sim && <div className="space-y-1 rounded-lg bg-cockpit-2 p-3">
                <p>{sim.simulation.simulator} · {readable(sim.simulation.outcome)}
                  {sim.simulation.outcome === 'collision' && ` · modeled relative impact ${sim.impact_speed_kph.toFixed(1)} km/h`}</p>
                <p>Estimated gap {sim.initial_gap_m.toFixed(1)} m · inferred target speed {sim.obstacle_kph.toFixed(1)} km/h</p>
                {sim.simulation.metrics && <p>Modeled ego speed {sim.simulation.metrics.initial_speed_kph.toFixed(1)} → {sim.simulation.metrics.final_speed_kph.toFixed(1)} km/h
                  {' · '}peak deceleration {sim.simulation.metrics.peak_decel_mps2.toFixed(2)} m/s²
                  {' · '}final gap {sim.simulation.metrics.remaining_gap_m.toFixed(2)} m</p>}
                <p>Simulated brake onset {time(sim.predicted_braking_s)} · replay onset {time(sim.replay_braking_s)} · difference {time(sim.difference_s)}</p>
                <p className="text-xs text-cockpit-dim">Times use the clip clock. No measured brake signal is available.</p>
              </div>}
              {e.requirements.length === 0 && <p>No applicable requirement link.</p>}
              {e.requirements.map(q => <div key={q.uid} className="border-t border-cockpit-line pt-2 text-xs">
                <p className="font-semibold text-white">{q.req_id} v{q.version} · {readable(q.outcome)}</p>
                <p className="break-all text-cockpit-dim">UID · {q.uid}</p>
                <p>{ref?.requirements.find(r => r.uid === q.uid && r.version === q.version)?.text}</p>
                <p className="text-cockpit-dim">{q.reason}</p>
              </div>)}
            </div>
          </details>
        )
      })}
    </section>
  )
}
