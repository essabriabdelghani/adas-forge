export type Kind = 'sensor' | 'controller' | 'actuator' | 'hmi' | 'actor' | 'other'
export type Asil = 'QM' | 'A' | 'B' | 'C' | 'D'
export interface Block { id: string; label: string; kind: Kind; description?: string }
export interface Link { source: string; target: string; label: string }
export interface SystemModel { title: string; blocks: Block[]; links: Link[] }
export interface Issue { code: string; severity: 'error' | 'warning' | 'info'; message: string; ref_ids: string[]; line?: number | null }
export interface Requirement {
  id: string; text: string; block_ids: string[]; asil: Asil
  verification: 'test' | 'simulation' | 'analysis' | 'inspection'; rationale: string; status: 'draft' | 'approved' | 'edited'
}
export interface RunEvent { seq: number; ts: number; type: string; agent: string | null; message: string; data: Record<string, any> }
export type RunStatus = 'running' | 'waiting_review' | 'completed' | 'invalid_model' | 'failed'
export interface PendingReview { kind: string; requirements: Requirement[]; issues: Issue[]; reasons: string[]; verification: Verification | null; adversary: WorstCase[] }
export interface Snapshot {
  id: string; title: string; status: RunStatus; model?: SystemModel; model_issues: Issue[]
  requirements: Requirement[]; validation_issues: Issue[]; trace: { source_id: string; target_id: string; relation: string }[]
  memories: MemoryItem[]; pending_review: PendingReview | null
  verification: Verification | null; adversary: WorstCase[]; gate_reasons: string[]; auto: boolean; policy: Policy | null
}
export interface Scenario {
  id: string; name: string; ego_speed_kph: number; obstacle_distance_m: number; obstacle_speed_kph: number
  sensor_latency_s: number; actuation_delay_s: number; brake_decel_mps2: number; ttc_threshold_s: number
}
export interface SimSample { t: number; gap_m: number; ego_kph: number; obstacle_kph: number; ttc_s: number; braking: boolean }
export interface SimResult { scenario: Scenario; collided: boolean; impact_speed_kph: number; min_ttc_s: number; brake_start_s: number | null; passed: boolean; samples: SimSample[] }
export type MemoryKind = 'semantic' | 'episodic' | 'procedural'
export interface MemoryItem { id: string; kind: MemoryKind; text: string; meta: Record<string, any>; created_at: number; score?: number }
export interface Example { id: string; title: string; source: string }
export interface Health { status: string; llm: string; embeddings: string; checkpoints: string }
export interface Decision { decision: 'approve' | 'edit' | 'reject'; requirements?: Requirement[]; feedback?: string; save_as_rule?: boolean }

export type Policy = 'always' | 'conditional'
export interface ReqVerdict { req_id: string; status: 'verified' | 'failed' | 'not_simulable'; detail: string; scenario_ids: string[] }
export interface ScenarioOutcome { scenario_id: string; name: string; passed: boolean; impact_speed_kph: number; min_ttc_s: number }
export interface Verification {
  params: Record<string, number>; sources: Record<string, string[]>; assumed: string[]; outcomes: ScenarioOutcome[]
  verdicts: ReqVerdict[]; links: { scenario_id: string; req_id: string; passed: boolean }[]; all_passed: boolean
  suggestion: string | null; suggested_ttc_s: number | null
}
export interface WorstCase { scenario: Scenario; impact_speed_kph: number }
export interface RiskCell { ego_kph: number; gap_m: number; collided: boolean; impact_kph: number; min_ttc_s: number }
export interface RiskMap {
  obstacle_speed_kph: number; params: Record<string, number>; cells: RiskCell[]; worst: WorstCase[]
  critical_gaps: { ego_kph: number; min_safe_gap_m: number | null; ideal_gap_m: number }[]
}

export interface VideoDetection { label: string; score: number; x: number; y: number; w: number; h: number }
export type AebState = 'clear' | 'warning' | 'braking'
export interface VideoFrame { t: number; detections: VideoDetection[]; lead: number | null; distance_m: number | null; closing_mps: number | null; ttc_s: number | null; state: AebState }
export interface VideoParams { ego_speed_kph: number; fov_deg: number; lane_mode: 'ego' | 'any'; quality: 'fast' | 'accurate'; closing_offset_kph: number; ttc_threshold_s: number; sensor_latency_s: number; actuation_delay_s: number; brake_decel_mps2: number }
export interface VideoSummary {
  frames_analyzed: number; frames_with_target: number; frames_with_detections: number; labels: Record<string, number>; min_ttc_s: number | null; first_brake_s: number | null
  distance_at_brake_m: number | null; ttc_at_brake_s: number | null; notes: string[]
  what_if: { initial_gap_m: number; ego_kph: number; obstacle_kph: number; collided: boolean; impact_speed_kph: number; min_ttc_s: number; without_aeb: { collided: boolean; impact_speed_kph: number } } | null
}
export interface VideoResult {
  id: string; status: 'queued' | 'running' | 'done' | 'failed'; progress: number; error: string | null; filename: string
  fps: number; duration_s: number; width: number; height: number; params: VideoParams; frames: VideoFrame[]; summary: VideoSummary | null
}
