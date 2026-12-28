// Types for the Integration Workspace (gateway run records + C orchestrator review data).

export interface EntityEntry {
  c_entity_id: string
  a_entity_id: string
  company_name: string
  aliases: string[]
}

export type StepName = 'collect' | 'match' | 'detect' | 'verify' | 'ingest' | 'assess' | 'impact' | 'alert'
export type StepStatus = 'pending' | 'running' | 'success' | 'failed' | 'skipped'

export interface PipelineStep {
  name: StepName
  status: StepStatus
  duration_ms: number
  input_count: number
  output_count: number
  summary: Record<string, unknown>
  reason: string | null
  error: string | null
}

export interface DimensionScore {
  dimension_id: string
  dimension_name: string
  score: number | null
  weight: number
  effective_weight: number | null
  weighted_contribution: number | null
  status: string
}

export interface EvidenceConfidence {
  confidence_score: number
  confidence_level: string
  verified_count: number
  unverified_count: number
  contradictory_count: number
  missing_dimensions: string[]
  covered_dimensions: string[]
  coverage_ratio: number
  source_reliability_mean: number
  freshness_days_mean: number | null
  human_review_flags: string[]
}

export interface Assessment {
  entity_id: string
  assessment_id?: string | null
  risk_score: number | null
  risk_level: string
  dimension_scores: DimensionScore[]
  evidence_confidence: EvidenceConfidence
  completeness_status?: string
  missing_dimensions?: string[]
  weight_coverage?: number
  created_at?: string
  status?: string
}

export interface ImpactFinding {
  finding_id: string
  category: string
  title: string
  impact_level: string
  confidence: string
  time_horizon: string
  rationale: string
  data_gaps?: string[]
}

export interface RecommendedAction {
  category?: string
  title?: string
  description?: string
  priority?: string
  owner_role?: string
  suggested_deadline?: string
  [key: string]: unknown
}

export interface ImpactAssessment {
  impact_id: string
  entity_id: string
  overall_impact_level: string
  overall_confidence: string
  overall_time_horizon: string
  summary: string
  findings: ImpactFinding[]
  assumptions?: string[]
  evidence_gaps?: string[]
  recommended_actions?: RecommendedAction[]
  exposure_summary?: Record<string, unknown>
  created_at?: string
}

export interface AlertSummary {
  alert_id: string
  entity_id?: string
  entity_label?: string
  title: string
  severity?: string
  priority?: string
  priority_label?: string
  urgency?: string
  status?: string
  impact_level?: string
  created_at?: string
}

export interface RuleEvaluation {
  rule_id: string
  name: string
  rule_type: string
  fired: boolean
  note?: string | null
}

export interface AlertEvaluation {
  entity_id?: string
  entity_label?: string
  impact_id?: string
  created?: AlertSummary[]
  created_count?: number
  skipped_duplicates?: number
  rules_evaluated?: RuleEvaluation[]
  early_warning_signals?: unknown[]
  note?: string
}

export interface ManualReviewSignal {
  required: boolean
  status: string
  reason: string | null
  alert_ids: string[]
  source: string
}

export interface RunDocument {
  document_id: string
  title?: string
  source?: string
  source_type?: string
  url?: string
  published_at?: string
  entity_id?: string
  match_confidence?: number | null
  match_decision?: string | null
  needs_human_review?: boolean
  review_reason?: string | null
}

export interface RunMatch {
  match_id: string
  document_id: string
  target_entity_id: string
  decision: string
  match_confidence: number
  matched_entity_ids?: string[]
  needs_human_review?: boolean
  review_reason?: string | null
}

export interface RunEvent {
  event_id: string
  entity_id?: string
  event_type: string
  event_subtype?: string | null
  dimension_id?: string | null
  event_title?: string
  event_time?: string
  event_status?: string
  event_severity?: string
  description?: string
  document_ids?: string[]
  verification_status?: string
  needs_human_review?: boolean | null
  review_reasons?: string[]
  independent_sources?: number | null
}

export interface RunEvidence {
  evidence_id: string
  event_id: string
  source_url: string
  verification_status: string
  source_reliability: number
  published_at?: string
  verified_at?: string | null
  contradiction_group_id?: string | null
  verification_notes?: string | null
  source_name?: string | null
  supports_event?: boolean | null
}

export interface RunIngest {
  events: number
  evidence: number
  events_ingested?: number
  evidence_ingested?: number
  events_skipped_existing?: string[] | null
  evidence_skipped_existing?: string[] | null
}

export interface RunResult {
  task_id: string
  status: string
  entity_id: string
  company_name?: string | null
  documents: RunDocument[]
  matches: RunMatch[]
  events: RunEvent[]
  evidence: string[]
  evidence_items: RunEvidence[]
  ingest: RunIngest | null
  assessment: Assessment | null
  impact: ImpactAssessment | null
  alerts: AlertEvaluation | null
  manual_review: ManualReviewSignal | null
  steps: PipelineStep[]
  errors: string[]
  warnings: string[]
}

export interface RunRecord {
  run_id: string
  status: string
  entity_id: string
  company_name?: string | null
  started_at: string
  finished_at?: string | null
  steps: PipelineStep[]
  result?: RunResult | null
  errors?: string[]
  warnings?: string[]
}

export interface RunSummary {
  run_id: string
  status: string
  entity_id: string
  company_name?: string | null
  started_at: string
  finished_at?: string | null
  risk_score?: number | null
  risk_level?: string | null
  step_statuses?: Record<string, string>
}

export interface HumanReviewItem {
  review_id: string
  task_id?: string
  entity_id?: string
  review_type: string
  ref_id?: string
  title: string
  detail?: string
  status: string
  notes?: string | null
  created_at?: string
  resolved_at?: string | null
}

export interface OrchestratorTaskDetail {
  task_id: string
  entity_id?: string
  goal?: string
  status: string
  task_type?: string
  steps?: { action: string; agent?: string; status: string; output_summary?: Record<string, unknown> }[]
  reviews?: HumanReviewItem[]
  result?: Record<string, unknown> | null
}

export interface GatewayHealth {
  status: string
  gateway: string
  upstreams: Record<string, { ok: boolean; status: string; http_status?: number | null; latency_ms?: number }>
}

export interface CHealth {
  status: string
  service?: string
  orchestrator_agent_mode?: string
}
