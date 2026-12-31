export type Kind = 'sensor' | 'controller' | 'actuator' | 'hmi' | 'actor' | 'other'
export type Asil = 'QM' | 'A' | 'B' | 'C' | 'D'
export interface Block { id: string; label: string; kind: Kind; description?: string }
export interface Link { source: string; target: string; label: string }
export interface SystemModel { title: string; blocks: Block[]; links: Link[] }
export interface Issue { code: string; severity: 'error' | 'warning' | 'info'; message: string; ref_ids: string[]; line?: number | null }
export interface Requirement {
  uid?: string; version?: number
  id: string; text: string; block_ids: string[]; asil: Asil
  verification: 'test' | 'simulation' | 'analysis' | 'inspection'; rationale: string; status: 'draft' | 'approved' | 'edited'
}
export interface RunEvent { seq: number; ts: number; type: string; agent: string | null; message: string; data: Record<string, any> }
export type RunStatus = 'running' | 'interrupted' | 'waiting_review' | 'completed' | 'invalid_model' | 'failed'
export interface PendingReview { gate_id: number; revision: number; blockers: string[]; kind: string; requirements: Requirement[]; issues: Issue[]; reasons: string[]; verification: Verification | null; adversary: WorstCase[] }
export interface ExecutionError { category: string; message: string; transient: boolean }
export interface NodeExecution {
  id: number; run_id: string; step: number; node: string; agent: string; attempt: number; revision: number
  started_at: number; finished_at: number | null; duration_ms: number | null; status: string
  input_valid: boolean | null; output_valid: boolean | null; validation: string | null
  next_node: string | null; error: ExecutionError | null
  data_refs: {
    dataset?: string | null; memory_ids?: string[]; evidence_ids?: Record<string, number>
    state_sha256?: string; model_call?: { provider: string; model: string; task: string }
  } | null
}
export interface ExecutionLog {
  run_id: string; status: RunStatus; durable: boolean; recoveries: number
  recovery_blocker: string | null; executions: NodeExecution[]
}
export interface DatasetContext {
  status: string; note: string; fingerprint: string | null; files: Record<string, string>; labels: number
  collision_ids: string[]; normal_ids: string[]
  evaluations: { file: string; anticipated_ids: string[]; missed_ids: string[]; normal_alarm_ids: string[]
    median_lead_s: number | null; collision_off_window: number }[]
}
export interface Snapshot {
  error?: ExecutionError | string; dataset?: DatasetContext; recoveries?: number
  revision: number; origin?: string; blockers: string[]; approval?: { reviewer: string; revision: number; time: number; review_id: number }
  id: string; title: string; status: RunStatus; model?: SystemModel; model_issues: Issue[]
  requirements: Requirement[]; validation_issues: Issue[]; trace: { source_id: string; target_id: string; relation: string }[]
  memories: MemoryItem[]; pending_review: PendingReview | null
  verification: Verification | null; adversary: WorstCase[]; gate_reasons: string[]; auto: boolean; policy: Policy | null
}
export interface Scenario {
  id: string; name: string; ego_speed_kph: number; obstacle_distance_m: number; obstacle_speed_kph: number
  sensor_latency_s: number; actuation_delay_s: number; brake_decel_mps2: number; ttc_threshold_s: number
  target: 'vehicle' | 'braking_vehicle' | 'pedestrian'
  lead_brake_s: number; lead_decel_mps2: number; crossing_start_s: number; crossing_width_m: number; pedestrian_speed_mps: number
  mass_kg: number; friction_mu: number; grade_pct: number; max_brake_force_n: number; sensor_range_m: number
  reaction_time_s: number; pressure_rise_s: number; warning_lead_s: number; partial_lead_s: number; partial_fraction: number
  step_s: number; horizon_s: number
}
export type Outcome = 'collision' | 'stopped' | 'speed_matched' | 'non_closing' | 'cleared' | 'horizon'
export interface SimSample {
  t: number; gap_m: number; ego_kph: number; obstacle_kph: number; ttc_s: number; braking: boolean
  ego_x_m: number; obstacle_x_m: number; target_in_path: boolean; lateral_m: number | null
  acceleration_mps2: number; pressure: number; brake_force_n: number; phase: 'monitoring' | 'warning' | 'partial' | 'emergency'
}
export interface SimMetrics {
  initial_speed_mps: number; initial_speed_kph: number; detection_s: number | null; detection_ttc_s: number | null
  warning_s: number | null; partial_request_s: number | null; emergency_request_s: number | null
  brake_onset_s: number | null; brake_response_s: number | null; peak_decel_mps2: number
  available_brake_force_n: number; peak_brake_force_n: number; min_gap_m: number; remaining_gap_m: number
  distance_m: number; braking_distance_m: number; stopping_distance_m: number | null; stopping_time_s: number | null
  duration_s: number; final_speed_kph: number; baseline_collision: boolean; baseline_impact_kph: number
  impact_reduction_kph: number | null; effectiveness_pct: number | null
}
export interface SimulationRecord { simulation_id: string; executed_at: number; simulator: string; outcome: Outcome }
export interface SimResult extends SimulationRecord {
  scenario: Scenario; collided: boolean; impact_speed_kph: number; min_ttc_s: number; brake_start_s: number | null
  passed: boolean; samples: SimSample[]; step_s: number; horizon_s: number; metrics: SimMetrics
  checks: { rule: string; passed: boolean }[]
}
export type SimulationPreview = Omit<SimResult, 'simulation_id'>
export type MemoryKind = 'semantic' | 'episodic' | 'procedural'
export interface MemoryItem { id: string; kind: MemoryKind; text: string; meta: Record<string, any>; created_at: number; score?: number }
export interface Example { id: string; title: string; source: string }
export interface Health {
  status: string; llm: string; embeddings: string; checkpoints: string
  hitl_policy?: Policy; review_token_required: boolean; video_max_seconds: number; video_max_mb: number
}
export interface VideoSelection { video_id: string; event_id: string; requirement_uid?: string; requirement_version?: number }
export interface Decision { gate_id: number; reviewer: string; revision: number; decision: 'approve' | 'edit' | 'reject' | 'request_changes'; requirements?: Requirement[]; feedback?: string; save_as_rule?: boolean; video?: VideoSelection }

export type Policy = 'always' | 'conditional'
export interface ReqVerdict { req_id: string; requirement_uid: string; version: number; status: 'verified' | 'failed' | 'incomplete' | 'not_simulable'; detail: string; scenario_ids: string[] }
export interface ScenarioOutcome { scenario_id: string; name: string; passed: boolean; impact_speed_kph: number; min_ttc_s: number; outcome?: Outcome; metrics?: SimMetrics }
export interface Verification {
  params: Record<string, number>; sources: Record<string, string[]>; assumed: string[]; outcomes: ScenarioOutcome[]
  verdicts: ReqVerdict[]; links: { scenario_id: string; req_id: string; requirement_uid: string; version: number; passed: boolean; test: string; onset_limit_s?: number; observed_onset_s?: number | null; target_mps2?: number; peak_mps2?: number; expected_s: number; observed_s: number | null; tolerance_s: number }[]; all_passed: boolean
  suggestion: string | null; suggested_ttc_s: number | null
}
export interface WorstCase { scenario: Scenario; impact_speed_kph: number }
export interface RiskCell { scenario: Scenario; ego_kph: number; gap_m: number; collided: boolean; impact_kph: number; min_ttc_s: number; outcome: Outcome; horizon_s: number }
export interface RiskMap {
  obstacle_speed_kph: number; params: Record<string, number>; cells: RiskCell[]; worst: WorstCase[]
  critical_gaps: { ego_kph: number; min_safe_gap_m: number | null; ideal_gap_m: number }[]
}

export interface VideoDetection { label: string; score: number; x: number; y: number; w: number; h: number; track_id: number | null }
export type AebState = 'clear' | 'warning' | 'braking'
export interface VideoFrame { t: number; frame: number | null; track_id: number | null; detections: VideoDetection[]; lead: number | null; distance_m: number | null; closing_mps: number | null; ttc_s: number | null; state: AebState }
export interface VideoParams {
  sensor_range_m?: number; pressure_rise_s?: number; calibration_width_px?: number; focal_length_px?: number
  ego_speed_kph: number; fov_deg: number; lane_mode: 'ego' | 'any'; quality: 'fast' | 'accurate'
  detector: DetectorName; closing_offset_kph: number; ttc_threshold_s: number; sensor_latency_s: number
  actuation_delay_s: number; brake_decel_mps2: number; sample_fps?: number; confidence?: number
  confirm_frames?: number; run_id?: string; revision?: number
}
export interface NexarClip { clip_id: string; label: number; alert_s: number | null; event_s: number | null }
export interface VideoRecord {
  id: string; status: 'queued' | 'running' | 'done' | 'failed' | 'interrupted'
  filename: string; created_at: number; revision: number | null; run_id: string | null
}
export interface RoadEvent {
  id: string; kind: string; track_id: number; label: string; start_s: number; end_s: number
  anchor_s: number; anchor_frame: number; scenario_id: string | null; confidence: string
  match_state?: 'confirmed' | 'candidate' | 'uncertain' | 'no_match' | null
  proposed_id?: string | null; geometry?: string | null; frames: number[]
  evidence: string; uncertainty: string; match: string; simulation_note: string
  assessments: Record<string, { status: string; reason: string }>
  requirements: {req_id: string; uid: string; version: number; outcome: string; reason: string}[]
  simulation: {
    simulation: { simulator: string; outcome: Outcome; scenario: Scenario; metrics: SimMetrics }
    initial_gap_m: number; obstacle_kph: number; predicted_braking_s: number | null
    replay_braking_s: number | null; difference_s: number | null; impact_speed_kph: number
  } | null
}
export interface VideoSummary {
  frames_analyzed: number; frames_with_target: number; frames_with_detections: number; labels: Record<string, number>; min_ttc_s: number | null; first_brake_s: number | null
  distance_at_brake_m: number | null; ttc_at_brake_s: number | null; notes: string[]
  what_if: { simulation?: { outcome: Outcome; passed: boolean }; initial_gap_m: number; ego_kph: number; obstacle_kph: number; collided: boolean; impact_speed_kph: number; min_ttc_s: number; without_aeb: { collided: boolean; impact_speed_kph: number } } | null
}
export interface VideoResult {
  id: string; status: VideoRecord['status']; progress: number; error: string | null; filename: string
  video_sha256: string | null; dataset: NexarClip | null; model_info: { id?: string; confidence?: number }
  processing: {
    camera?: { source: string; focal_length_px: number; width_px: number; range_scales: Record<string, number> }
    nominal_sample_fps?: number; truncated?: boolean; experimental_path_check?: boolean; phase?: string
    timestamp_source?: string; uneven_pts?: boolean; decoded_frames?: number; stride?: number
    output?: { codec: string; frames: number; width: number; height: number; bytes: number; sha256: string }
  }
  revision_ref: { run_id: string; revision: number; status_at_start: string; requirements: Requirement[] } | null
  events: RoadEvent[]
  validation: {
    braking_onsets_s?: number[]; requests?: { at_s: number; track_id: number; source_frame: number }[]
    detections?: number; tracks?: number; internal_missing_samples?: number; excluded?: string
    deferred_requests?: { at_s: number; source_s: number; frames: number[]; track_id: number; reason: string }[]
    nexar?: { anticipated: boolean; false_alarms: number; lead_time_s: number | null } | null
  }
  fps: number; duration_s: number; width: number; height: number; params: VideoParams; frames: VideoFrame[]; summary: VideoSummary | null
}

export interface AebVideoResult {
  contact_s: number; contact_source: 'reviewer' | 'dataset' | 'camera_jolt'
  closing_basis: 'tracked_vehicle' | 'stationary_obstacle'; closing_mps: number; scenario: Scenario
  warning_s: number | null; request_s: number | null; brake_onset_s: number | null; camera_request_s: number | null
  outcome: 'stopped' | 'speed_matched' | 'collision'; collided: boolean
  impact_speed_kph: number; unbraked_impact_kph: number; remaining_gap_m: number
  output: { sha256: string; duration_s: number }
}
export interface AebVideo {
  status: 'none' | 'running' | 'done' | 'failed'; progress: number; error: string | null
  candidates: number[]; result: AebVideoResult | null
}

export interface RunSummary { id: string; title: string; status: RunStatus; revision: number; created_at: number }
interface Artifact { name: string; url: string; sha256: string | null }
interface Artifacts { source: Artifact; analysis: Artifact; processed: Artifact | null }
interface FrozenVideo {
  video_id: string; revision: number; artifacts: Artifacts; model: VideoResult['model_info']
  event: RoadEvent; requirement: RoadEvent['requirements'][number] | null; observations: VideoFrame[]
}
export interface EngineeringHistory {
  videos: VideoRecord[]
  video_manifest?: { entries: {video_id: string; revision: number; artifacts: Artifacts}[] }
  id: string; source: string; snapshot: Snapshot
  revisions: {
    revision: number; created_at: number; origin: string; requirements: Requirement[]
    provenance: { model?: string; reviewer?: string; review_id?: number; input_revision?: number; video?: VideoSelection }
    changes: { uid: string; id: string; version: number; action: string; fields: Record<string, { before: unknown; after: unknown }> }[]
    evidence: { id: number; stage: string; payload: { checks?: { rule: string; passed: boolean }[]; outcomes?: ScenarioOutcome[] } }[]
    reviews: { id: number; reviewer: string; decision: string; outcome: string; created_at: number; finished_at: number | null
      resulting_revision: number | null; reviewed_evidence: Record<string, number>; final_evidence: Record<string, number> | null
      video_evidence?: FrozenVideo | null; request: { feedback?: string; video?: VideoSelection | null } }[]
  }[]
}

export type DetectorName = 'yolox_nano' | 'yolox_tiny' | 'yolox_s' | 'yolox_m'
export interface DetectorInfo { name: DetectorName; label: string; local: boolean; size_mb: number; map_coco: number; ms_per_image: number | null; map50: number | null; recall: number | null; precision: number | null }
export interface Detectors { models: DetectorInfo[]; allow_download: boolean; benchmark: { dataset: string; images: number; instances: number; cpu_cores: number } | null }
