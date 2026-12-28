// Agent 6 — Impact & Alert frontend types (independent Agent 6 API under /api/agent6).

export type A6Level = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'UNKNOWN'
export type A6Priority = 'P1' | 'P2' | 'P3' | 'P4'
export type A6Severity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW'
export type A6Urgency = 'IMMEDIATE' | 'URGENT' | 'SOON' | 'ROUTINE'
export type A6AlertStatus = 'NEW' | 'ACKNOWLEDGED' | 'INVESTIGATION_IN_PROGRESS' | 'ACTION_REQUIRED' | 'RESOLVED' | 'CLOSED'

export interface A6Ref {
  ref_type: string
  ref_id: string
  tier: string
  note?: string | null
}

export interface A6Agent5Ref {
  snapshot_id: string
  entity_id?: string
  risk_score: number | null
  risk_level: string | null
  dimension_scores: Record<string, number | null>
  evidence_confidence: Record<string, any> | null
  evidence_confidence_score?: number | null
  created_at?: string | null
  evidence_state_basis?: string
  authority_note?: string
}

export interface A6Finding {
  finding_id: string
  category: string
  category_label?: string
  title: string
  impact_level: A6Level
  confidence: string
  time_horizon: string
  finding_tier: string
  rationale: string
  linked_evidence: A6Ref[]
  assumptions: string[]
  data_gaps: string[]
}

export interface A6Action {
  action_id: string
  category: string
  title: string
  description: string
  rationale: string
  priority: string
  owner_role: string
  suggested_deadline_days: number
  suggested_deadline: string
  linked_finding_ids: string[]
  linked_evidence: A6Ref[]
  advisory_only: boolean
  autonomy_note: string
}

export interface A6Impact {
  impact_id: string
  entity_id: string
  assessment_snapshot_id: string
  data_nature: string
  agent5_reference: A6Agent5Ref
  inputs_basis: Record<string, any>
  overall_impact_level: A6Level
  overall_confidence: string
  overall_time_horizon: string
  summary: string
  findings: A6Finding[]
  assumptions: string[]
  evidence_gaps: string[]
  recommended_actions: A6Action[]
  exposure_summary: Record<string, any>
  methodology_version: string
  created_by?: string | null
  created_at: string
  finding_categories?: string[]
  independence_note: string
}

export interface A6Relationship {
  entity_id: string
  relationship_manager?: string | null
  segment?: string | null
  industry?: string | null
  monitoring_objective?: string | null
  business_context?: string | null
  relationship_since?: string | null
  related_parties: string[]
  notes?: string | null
  data_source?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface A6Facility {
  facility_id: string
  entity_id: string
  facility_type: string
  limit_amount: number | null
  outstanding_amount: number | null
  undrawn_amount: number | null
  currency: string
  maturity_date: string | null
  maturity_days?: number | null
  next_payment_date: string | null
  next_payment_amount: number | null
  repayment_frequency?: string | null
  collateral_value: number | null
  collateral_description?: string | null
  guarantee_value: number | null
  guarantor?: string | null
  status: string
  notes?: string | null
  data_source?: string | null
}

export interface A6Transaction {
  relationship_id: string
  entity_id: string
  relationship_type: string
  description?: string | null
  criticality: string
  monthly_volume: number | null
  currency?: string | null
  notes?: string | null
  data_source?: string | null
}

export interface A6CompletenessCheck {
  key: string
  label: string
  status: 'RECORDED' | 'PARTIAL' | 'NOT_RECORDED'
  detail: string
}

export interface A6Exposure {
  basis: string
  currencies: string[]
  multi_currency: boolean
  actual_outstanding_exposure: number | null
  total_credit_limit: number | null
  total_undrawn: number | null
  total_collateral_value: number | null
  total_guarantee_value: number | null
  collateral_guarantee_coverage_ratio: number | null
  unsecured_outstanding_estimate: number | null
  coverage_basis?: string
  unsecured_basis?: string
  by_currency?: Record<string, any>
  by_facility_type?: Record<string, any>
  nearest_maturity_date: string | null
  nearest_maturity_days: number | null
  next_payment: { facility_id: string; date: string; days_until: number | null; amount: number | null; currency: string } | null
  upcoming_maturities?: { facility_id: string; maturity_date: string; days_until: number | null; outstanding_amount: number | null; currency: string; facility_type: string }[]
  notes?: string[]
}

export interface A6ExposureContext {
  entity_id: string
  entity_label: string
  data_nature: string
  relationship: A6Relationship | null
  facilities: A6Facility[]
  transaction_relationships: A6Transaction[]
  exposure: A6Exposure
  completeness: { checks: A6CompletenessCheck[]; recorded: number; partial: number; not_recorded: number; score: number }
  data_gaps: string[]
  notes?: string[]
}

export interface A6ScenarioMapping {
  facility_id: string
  facility_type: string
  currency: string
  status: string
  outstanding_amount: number | null
  limit_amount: number | null
  collateral_value: number | null
  guarantee_value: number | null
  mapped_dimensions: string[]
  dimension_scores: Record<string, number | null>
  max_dimension_score: number | null
  affected: boolean | null
  affected_exposure: number | null
  basis: string
  tier: string
}

export interface A6Scenario {
  scenario_id: string
  entity_id: string
  impact_id?: string | null
  name: string
  description?: string | null
  scenario_type: string
  parameters: Record<string, any>
  data_nature: string
  created_by?: string | null
  created_at: string
  entity_label?: string
  snapshot_id?: string | null
  methodology_version?: string
  dimension_scores_used?: Record<string, number | null>
  dimension_score_shock?: number | null
  currency?: string | null
  currencies?: string[]
  multi_currency?: boolean
  exposure_mapping?: A6ScenarioMapping[]
  actual_outstanding_exposure: number | null
  actual_outstanding_basis?: string
  potentially_affected_exposure: number | null
  potentially_affected_partial?: boolean
  potentially_affected_basis?: string
  estimated_loss: number | null
  estimated_loss_calculated?: boolean
  estimated_loss_basis?: string
  loss_rate_supplied?: number | null
  by_currency?: Record<string, any>
  by_facility_type?: Record<string, any>
  concentration?: { top_facility_id?: string | null; top_facility_share: number | null; hhi: number | null; facilities_with_affected_exposure?: number; basis?: string } | null
  sensitivity?: { dimension_threshold: number; affected_facilities: number; potentially_affected_exposure: number | null; estimated_loss: number | null; partial?: boolean }[]
  score_shock_comparison?: Record<string, any> | null
  data_gaps?: string[]
  labels?: Record<string, string>
  // Wave 2C — scenario builder / network simulation additive fields
  network_enabled?: boolean
  network?: A6ScenarioNetwork | Record<string, any>
  adjusted_potentially_affected_exposure?: number | null
  adjusted_estimated_loss?: number | null
  duration_months?: number
  duration_scaled_estimated_loss?: number | null
  exposure_change_pct?: number | null
  user_assumptions?: string[]
  assumption_notes?: string[]
  scenario_builder?: Record<string, any>
  builder_labels?: Record<string, string>
  scenario_separation_note?: string
  causation_note?: string
  latest_run?: A6ScenarioRun
  event_contribution?: A6EventContribution
}

export interface A6EventContributionFilter {
  event_types: string[]
  event_window_days: number | null
  window_applied: boolean
  time_basis: string
  reference_time: string | null
  window_start: string | null
  window_end: string | null
  timezone: string
  boundary_policy: string
  scoped_entity_ids: string[]
  entities_missing_snapshot: string[]
  events_total_before_filter: number
  events_excluded_by_type: number
  events_excluded_by_time_window: number
  events_excluded_missing_time: number
  events_included: number
  scope_note?: string
}

export interface A6EventContribution {
  rows: Record<string, any>[]
  filter: A6EventContributionFilter
  gaps?: string[]
  scoped_entity_ids?: string[]
  basis?: string
}

export interface A6DimensionDecomposition {
  mode: string
  has_recorded_exposure: boolean
  has_exposure_weighted_contribution: boolean
  is_expected_loss: boolean
  is_actual_economic_loss: boolean
  rows: Record<string, any>[]
  basis: string
  note: string
}

/** Raw result returned by compute_full_scenario (stress previews / run results); saved metadata is optional. */
export interface A6ScenarioResult {
  entity_id: string
  entity_label?: string
  data_nature: string
  scenario_type: string
  scenario_id?: string
  name?: string
  description?: string | null
  impact_id?: string | null
  methodology_version: string
  parameters: Record<string, any>
  actual_outstanding_exposure: number | null
  potentially_affected_exposure: number | null
  estimated_loss: number | null
  adjusted_potentially_affected_exposure?: number | null
  adjusted_estimated_loss?: number | null
  duration_months?: number
  duration_scaled_estimated_loss?: number | null
  assumption_notes?: string[]
  user_assumptions?: string[]
  scenario_builder?: Record<string, any>
  builder_labels?: Record<string, string>
  scenario_separation_note?: string
  causation_note?: string
  network?: A6ScenarioNetwork | Record<string, any>
  event_contribution?: A6EventContribution
  created_at?: string
  created_by?: string | null
  latest_run?: A6ScenarioRun
  [key: string]: any
}

export interface A6ScenarioNetwork {
  enabled: boolean
  depth: number
  note?: string
  filters?: Record<string, any>
  truncated?: boolean
  affected_entities?: string[]
  excluded_entities?: string[]
  confidence_scale?: number
  exposure_change_pct?: number | null
  duration_months?: number
  loss_rate_supplied?: number | null
  origin?: Record<string, any>
  entities?: Record<string, any>[]
  included_entity_count?: number
  by_currency?: Record<string, any>[]
  top_entities_by_currency?: { currency: string; top: Record<string, any>[] }[]
  risk_contribution_summary?: A6RiskContributionSummary
  gaps?: string[]
  causation_note?: string
  basis?: string
}

export interface A6RiskContributionSummary {
  methodology_version: string
  concepts: Record<string, string>
  currencies: string[]
  by_currency: {
    currency: string
    totals: Record<string, any>
    by_dimension: Record<string, any>[]
    dimension_mode?: string
    by_relationship_type: Record<string, any>[]
    direct_indirect: Record<string, any>
    top_risk_weighted: Record<string, any>[]
  }[]
  by_event: Record<string, any>[]
  gaps: string[]
  basis: string
}

export interface A6ScenarioRun {
  run_id: string
  scenario_id: string
  entity_id: string
  run_number: number
  parameters: Record<string, any>
  result: Record<string, any>
  data_nature: string
  methodology_version: string
  created_by?: string | null
  created_at: string
}

export interface A6ScenarioRunListResponse {
  scenario_id: string
  items: A6ScenarioRun[]
  total: number
  latest_run_id: string | null
  basis: string
}

export interface A6StressCase {
  case_id: string
  label: string
  case_type: string
  parameters: Record<string, any>
  summary: Record<string, any>
  assumption_notes: string[]
  result: A6ScenarioResult
}

export interface A6StressTestResponse {
  entity_id: string
  entity_label: string
  data_nature: string
  methodology_version: string
  base_parameters: Record<string, any>
  cases: A6StressCase[]
  case_count: number
  read_only: boolean
  causation_note: string
  notes: string[]
  basis: string
}

export interface A6SensitivityRow {
  parameter: string
  value: number | null
  parameters: Record<string, any>
  result_summary: Record<string, any>
  potentially_affected_exposure: number | null
  adjusted_potentially_affected_exposure: number | null
  estimated_loss: number | null
  adjusted_estimated_loss: number | null
  duration_scaled_estimated_loss: number | null
  network_by_currency: Record<string, any>[]
  top_entity_by_currency: Record<string, any>[]
  assumption_notes: string[]
  data_gaps: string[]
}

export interface A6SensitivityAnalysisResponse {
  entity_id: string
  entity_label: string
  data_nature: string
  methodology_version: string
  parameter: string
  parameter_label: string
  base_parameters: Record<string, any>
  values: (number | null)[]
  rows: A6SensitivityRow[]
  row_count: number
  network_depth_used: number
  read_only: boolean
  notes: string[]
  causation_note: string
}

export interface A6ScenarioCompareResponse {
  entity_id: string
  entity_label: string
  data_nature: string
  methodology_version: string
  scenario_ids: string[]
  baseline_scenario_id: string
  scenarios: {
    scenario_id: string
    name: string
    description?: string | null
    scenario_type: string
    parameters: Record<string, any>
    summary: Record<string, any>
    deltas_vs_baseline: Record<string, number | null>
    network_deltas_vs_baseline: Record<string, any>[]
    risk_contribution: Record<string, any>[]
  }[]
  parameter_diff: { parameter: string; label: string; values: Record<string, any>; differs: boolean; baseline_value: any }[]
  entity_comparison: { entity_id: string; entity_label: string; scenarios: Record<string, Record<string, any>> }[]
  notes: string[]
  causation_note: string
  basis: string
}

export interface A6ScenarioComparisonRow {
  scenario_id: string
  name: string
  scenario_type: string
  created_at: string
  actual_outstanding_exposure: number | null
  potentially_affected_exposure: number | null
  estimated_loss: number | null
  estimated_loss_calculated?: boolean
  currency?: string | null
  multi_currency?: boolean
  [key: string]: any
}

export interface A6AlertRule {
  rule_id: string
  name: string
  rule_type: string
  description: string
  threshold: number | null
  enabled: boolean
  params: Record<string, any>
  updated_at?: string | null
}

export interface A6EarlyWarningSignal {
  signal: string
  dimension?: string | null
  detail: string
  value?: number | null
  threshold?: number | null
  tier?: string
  [key: string]: any
}

export interface A6PriorityComponent {
  key: string
  label: string
  points: number | null
  weight_base: number
  weight_effective: number
  basis: string
}

export interface A6PriorityBreakdown {
  priority: A6Priority
  priority_label?: string
  priority_score: number
  severity: A6Severity
  urgency: A6Urgency
  components: A6PriorityComponent[]
  severity_modifiers?: { rule: string; detail: string }[] | string[]
  rules_version?: string
  independence_note?: string
}

export interface A6Alert {
  alert_id: string
  entity_id: string
  entity_label: string
  data_nature: string
  title: string
  summary: string
  severity: A6Severity
  priority: A6Priority
  priority_label: string
  urgency: A6Urgency
  status: A6AlertStatus
  impact_id: string
  assessment_snapshot_id: string | null
  agent5_snapshot_id: string | null
  agent5_risk_score: number | null
  impact_level: A6Level
  confidence: string
  time_horizon: string
  exposure_at_risk: number | null
  exposure_currency: string | null
  exposure_basis: string | null
  evidence_confidence_score: number | null
  trigger_rules: { rule_id: string; rule_name?: string; rule_type: string; detail?: string; threshold?: number | null; [key: string]: any }[]
  trigger_subject: string | null
  early_warning_signals: A6EarlyWarningSignal[]
  priority_breakdown: A6PriorityBreakdown
  linked_event_ids: string[]
  linked_evidence_ids: string[]
  linked_facility_ids: string[]
  recommended_action_ids: string[]
  recommended_actions: (A6Action | string)[]
  dedup_key: string
  correlation_group_id: string | null
  related_alert_ids: string[]
  escalation_level: number
  escalation_reason: string | null
  escalated_at: string | null
  escalation_required: boolean
  escalation_reasons: { rule: string; detail: string }[]
  reopened_count: number
  created_by?: string | null
  created_at: string
  updated_at: string
  acknowledged_at: string | null
  resolved_at: string | null
  closed_at: string | null
  resolution_summary: string | null
  resolution_outcome: string | null
  resolved_by: string | null
  closed_by: string | null
  age_hours?: number | null
  acknowledgement_hours?: number | null
  resolution_hours?: number | null
  linked_case_ids?: string[]
  case_count?: number
  overdue_case_count?: number
  status_labels?: Record<string, string>
  // detail-only
  history?: A6AlertEvent[]
  related_alerts?: A6Alert[]
  impact_overview?: A6Impact | null
  cases?: A6AlertCaseSummary[]
}

/** Case summary embedded in the alert detail payload (subset of fields returned by the Agent 6 API). */
export interface A6AlertCaseSummary {
  case_id: string
  status: string
  assigned_to: string | null
  due_date: string | null
  is_overdue: boolean
  title?: string | null
  priority?: string | null
  severity?: string | null
  sla_status?: string | null
  outcome?: string | null
}

export interface A6AlertEvent {
  event_id: string
  alert_id: string
  entity_id: string
  entity_label?: string
  event_type: string
  from_status: string | null
  to_status: string | null
  note: string | null
  actor: string | null
  created_at: string
}

export interface A6EvaluateResult {
  entity_id: string
  entity_label: string
  impact_id: string
  snapshot_id: string
  exposure_at_risk: number | null
  exposure_currency: string | null
  exposure_basis: string
  scenario_id: string | null
  rules_evaluated: { rule_id: string; name: string; rule_type: string; fired: boolean; note?: string | null }[]
  created: { alert_id: string; title: string; severity: string; priority: string; status: string; [key: string]: any }[]
  created_count: number
  skipped_duplicates: { rule_id: string; rule_name?: string; dedup_key: string; existing_alert_id: string; reason: string }[]
  early_warning_signals: A6EarlyWarningSignal[]
  rules_version: string
  note?: string
}

export interface A6ChecklistItem {
  item_id: string
  label: string
  done: boolean
  done_at: string | null
  done_by: string | null
  note: string | null
}

export interface A6CaseNote {
  note_id: string
  kind: string
  text: string
  author: string | null
  at?: string | null
  created_at?: string | null
}

export interface A6CaseEvidence {
  collection_id: string
  ref_type: string
  ref_id: string
  note?: string | null
  added_by?: string | null
  added_at: string
  tier: string
}

export interface A6Case {
  case_id: string
  alert_id: string
  entity_id: string
  entity_label?: string
  impact_id: string
  assessment_snapshot_id: string | null
  title: string
  status: 'OPEN' | 'IN_PROGRESS' | 'PENDING_REVIEW' | 'ESCALATED' | 'COMPLETED' | 'CANCELLED'
  priority: A6Priority
  severity: A6Severity
  assigned_to: string | null
  assigned_by: string | null
  due_date: string | null
  sla_days: number
  checklist: A6ChecklistItem[]
  checklist_progress: { done: number; total: number }
  notes: A6CaseNote[]
  evidence_collected: A6CaseEvidence[]
  outcome: string | null
  outcome_notes: string | null
  escalation_level: number
  escalation_reason: string | null
  escalated_at: string | null
  created_at: string
  updated_at: string
  completed_at: string | null
  created_by?: string | null
  completed_by?: string | null
  is_overdue: boolean
  sla_status: 'CLOSED' | 'OVERDUE' | 'DUE_SOON' | 'ON_TRACK'
  days_until_due: number | null
  age_hours?: number | null
  completion_hours?: number | null
  alert?: { alert_id: string; title: string; severity: string; priority: string; status: string; [key: string]: any } | null
  traceability: {
    entity_id: string
    alert_id: string
    impact_id: string
    assessment_snapshot_id: string | null
    linked_event_ids: string[]
    linked_evidence_ids: string[]
    linked_facility_ids: string[]
  }
  overdue_rule?: string
}

export interface A6EntityOverview {
  entity_id: string
  entity_label: string
  data_nature: string
  latest_agent5: { snapshot_id: string; risk_score: number | null; risk_level: string | null; created_at: string | null } | null
  has_relationship_profile: boolean
  facilities: number
  transaction_relationships: number
  actual_outstanding_exposure: number | null
  exposure_currency: string | null
  exposure_completeness_score: number | null
  latest_impact: { impact_id: string; overall_impact_level: string; overall_confidence: string; overall_time_horizon: string; created_at: string } | null
  alerts_total: number
  alerts_open: number
  open_by_severity: Record<string, number>
  cases_open: number
  cases_overdue: number
  cases_total: number
}

export interface A6Dashboard {
  entity_id: string | null
  empty: boolean
  alerts: {
    total: number
    open: number
    by_status: Record<string, number>
    open_by_severity: Record<string, number>
    open_by_priority: Record<string, number>
    escalation_required: number
    avg_acknowledgement_hours: number | null
    avg_resolution_hours: number | null
    acknowledged_count: number
    resolved_count: number
    response_time_basis: string
    resolution_records: {
      alert_id: string
      entity_id: string
      entity_label: string
      title: string
      severity: string
      priority: string
      status: string
      resolution_summary: string | null
      resolution_outcome: string | null
      resolved_by: string | null
      resolved_at: string | null
      closed_by: string | null
      closed_at: string | null
      resolution_hours: number | null
      reopened_count: number
    }[]
  }
  exposure: {
    by_priority: {
      priority: string
      priority_label: string
      open_alerts: number
      alerts_with_exposure: number
      alerts_without_exposure: number
      currency: string | null
      customers_assigned: number
      exposure_at_risk: number | null
      basis: string
    }[]
    by_customer: {
      entity_id: string
      customer_name: string
      data_nature: string
      industry: string | null
      industry_basis: string
      currency: string | null
      open_alerts: number
      exposure_at_risk: number | null
      alerts_with_exposure: number
      alerts_without_exposure: number
      actual_outstanding_exposure: number | null
      exposure_recorded: boolean
      exposure_completeness_score: number | null
      basis: string
    }[]
    by_industry: {
      industry: string
      industry_basis: string
      currency: string | null
      customers: number
      open_alerts: number
      actual_outstanding_exposure: number | null
      exposure_at_risk: number | null
    }[]
    basis: string
  }
  investigations: {
    total_cases: number
    open_cases: number
    completed_cases: number
    status_counts: Record<string, number>
    overdue_cases: number
    overdue_tasks: {
      case_id: string
      alert_id: string
      entity_id: string
      entity_label: string
      title: string
      status: string
      priority: string
      assigned_to: string | null
      due_date: string | null
      days_overdue: number | null
    }[]
    avg_completion_hours: number | null
    completion_time_basis: string
  }
  impact: {
    impact_assessments: number
    latest_by_level: Record<string, number>
    entities_with_impact: number
    scenarios: number
  }
  recent_events: A6AlertEvent[]
  rules_total: number
  generated_at: string
  data_basis: string
  operations?: A6Operations
}


// ---------------------------------------------------------------------------------------------
// A6-01 Alert Operations Intelligence (Module 07)
// ---------------------------------------------------------------------------------------------
export interface A6OpsPeriodComparison {
  start: string
  end: string
  start_date: string
  end_date: string
  policy: string
}

export interface A6OpsPeriod {
  key: string
  start: string | null
  end: string
  start_date: string | null
  end_date: string
  timezone: string
  hours: number | null
  rolling: boolean
  comparison: A6OpsPeriodComparison | null
}

export interface A6OpsMetric {
  key: string
  value: number | null
  unit: 'hours' | 'percent' | 'count' | string
  status: 'OK' | 'INSUFFICIENT_DATA' | 'NOT_AVAILABLE' | string
  numerator: number | null
  denominator: number | null
  valid_count: number
  invalid_count: number
  missing_count: number
  eligible_count: number
  coverage_pct: number | null
  period: A6OpsPeriod
  calculated_at: string
  basis: string
  data_source: string
  [key: string]: any
}

export interface A6OpsDailyBucket {
  date: string
  total: number
  by_severity: Record<string, number>
}

export interface A6OpsDistributionBucket {
  key: string
  min_hours: number
  max_hours: number | null
  count: number
}

export interface A6OpsDistribution {
  buckets: A6OpsDistributionBucket[]
  total_valid: number
  unit: string
  bucket_basis: string
}

export interface A6OpsGroupRow {
  key: string
  alerts: number
  mttd_hours: number | null
  mttd_valid_count: number
  acknowledgement_hours: number | null
  acknowledgement_valid_count: number
  resolution_hours: number | null
  resolution_valid_count: number
}

export interface A6OpsInsight {
  code: string
  kind: 'OBSERVATION' | 'DATA_QUALITY' | string
  source: string
  ai_generated: boolean
  params: Record<string, any>
  basis: string
}

export interface A6OpsDataQualityMetric {
  key: string
  status: string
  unit: string
  valid_count: number
  invalid_count: number
  missing_count: number
  eligible_count: number
  coverage_pct: number | null
  numerator: number | null
  denominator: number | null
}

export interface A6Operations {
  period: A6OpsPeriod
  calculated_at: string
  alerts_in_period: number
  alerts_in_scope: number
  alerts_in_previous_period: number | null
  excluded: { future_dated: number; invalid_created_at: number; duplicate_alert_ids: number }
  empty: boolean
  metrics: {
    mttd_hours: A6OpsMetric
    mttr_hours: A6OpsMetric
    avg_acknowledgement_hours: A6OpsMetric
    false_positive_rate_proxy: A6OpsMetric
    escalation_rate: A6OpsMetric
    alerts_last_24h: A6OpsMetric
  }
  alerts_last_24h: { count: number; window_start: string; window_end: string }
  lifecycle: { by_status: Record<string, number>; percentages: Record<string, number | null>; total: number; open: number; statuses: string[]; basis: string }
  trigger_rule_distribution: { items: { rule_type: string; count: number; share_pct: number | null }[]; total: number; basis: string }
  daily_volume: { buckets: A6OpsDailyBucket[]; total: number; start_date: string | null; end_date: string; timezone: string; truncated: boolean; days: number; max_buckets?: number; basis: string }
  performance: {
    acknowledgement_distribution: A6OpsDistribution
    resolution_distribution: A6OpsDistribution
    by_severity: A6OpsGroupRow[]
    by_trigger_rule: A6OpsGroupRow[]
    basis: string
  }
  heatmap: { matrix: number[][]; weekday_order: string[]; hours: number[]; max_count: number; total: number; timezone: string; sufficient_data: boolean; period: A6OpsPeriod; basis: string }
  insights: A6OpsInsight[]
  insights_meta: { source: string; ai_generated: boolean; llm_used: boolean; note: string; thresholds: Record<string, number> }
  data_quality: { metrics: A6OpsDataQualityMetric[]; low_coverage_threshold_pct: number; notes: string[]; timezone: string }
  basis: string
}

export interface A6HypotheticalSeedResult {
  entities: { entity_id: string; entity_label: string; data_nature: string; assessment_snapshot_id: string; risk_score: number | null; facilities: string[]; note: string }[]
  note: string
  next_steps?: string[]
}

export interface A6ListResponse<T> { items: T[]; total: number; note?: string }
export interface A6AlertListResponse extends A6ListResponse<A6Alert> { statuses: string[]; severities: string[]; priorities: string[] }

// ---------------------------------------------------------------------------------------------
// A6-02 Similar Alert Detection & Relationship Intelligence (Module 04)
// ---------------------------------------------------------------------------------------------
export interface A6SimilarityReference { ref_type: string; ref_id: string }

export interface A6CorrelationReason {
  signal: string
  classification: 'DIRECT' | 'CONTEXTUAL' | string
  references: A6SimilarityReference[]
  reference_count: number
  message: string
}

export interface A6SimilarSharedReferences {
  event_ids: string[]
  evidence_ids: string[]
  facility_ids: string[]
  impact_ids: string[]
  assessment_snapshot_ids: string[]
  trigger_rule_ids: string[]
}

export interface A6SimilarAlert {
  alert_id: string
  alert_reference: string
  entity_id: string
  enterprise_id: string
  title: string
  severity: string
  priority: string
  priority_label: string
  urgency: string
  status: string
  impact_level: string
  created_at: string | null
  matching_signals: string[]
  correlation_reasons: A6CorrelationReason[]
  shared_reference_count: number
  direct_signal_count: number
  matching_signal_count: number
  match_classification: 'STRONG' | 'MODERATE' | 'CONTEXTUAL' | string
  direct_match: boolean
  contextual_only: boolean
  shared_references: A6SimilarSharedReferences
}

export interface A6SimilarSourceAlert {
  alert_id: string
  alert_reference: string
  entity_id: string
  enterprise_id: string
  entity_label: string
  title: string
  severity: string
  priority: string
  priority_label: string
  urgency: string
  status: string
  impact_level: string
  created_at: string | null
  data_nature: string
}

export interface A6RelationshipGraphNode {
  id: string
  node_type: 'ALERT' | string
  alert_id: string
  role: 'SOURCE' | 'RELATED' | string
  title: string
  severity: string
  status: string
  priority: string
  priority_label: string
  impact_level: string
  created_at: string | null
  entity_id: string
  match_classification?: string
  matching_signals?: string[]
  shared_reference_count?: number
}

export interface A6RelationshipGraphEdge {
  id: string
  source: string
  target: string
  source_alert_id: string
  target_alert_id: string
  signal: string
  classification: 'DIRECT' | 'CONTEXTUAL' | string
  is_contextual: boolean
  references: A6SimilarityReference[]
  reference_count: number
}

export interface A6RelationshipGraph {
  nodes: A6RelationshipGraphNode[]
  edges: A6RelationshipGraphEdge[]
  node_count: number
  edge_count: number
  signal_edge_counts: Record<string, number>
  basis?: string
}

export interface A6SimilarAlertsResponse {
  source_alert_id: string
  source_alert: A6SimilarSourceAlert
  entity_id: string
  entity_label: string
  generated_at: string
  limit: number
  include_contextual_matches: boolean
  total: number
  returned: number
  truncated: boolean
  related_alerts: A6SimilarAlert[]
  graph: A6RelationshipGraph
  signal_counts: Record<string, number>
  classification_counts: Record<string, number>
  cache: { used: boolean; strategy: string; note?: string }
  basis: string
}

// ---------------------------------------------------------------------------------------------
// A6-03 Alert Clustering & Cluster-to-Case Escalation (Module 04 + Module 06)
// ---------------------------------------------------------------------------------------------
export type A6ClusterStatus = 'OPEN' | 'ACTIVE' | 'ESCALATED' | 'CLOSED'

export interface A6ClusterRule {
  rule_id: string
  name: string
  description: string
  enabled: boolean
  priority: number
  group_by: string[]
  match_criteria: {
    severities?: string[]
    priorities?: string[]
    impact_levels?: string[]
    statuses?: string[]
    trigger_rule_ids?: string[]
  }
  severity_filter: string[]
  time_window_hours: number
  rule_fingerprint?: string
  created_by?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface A6ClusterRulesResponse extends A6ListResponse<A6ClusterRule> {
  group_by_fields: string[]
  group_by_labels: Record<string, string>
  match_criteria_keys: string[]
  time_window_hours_range: { min: number; max: number }
}

export interface A6ClusterSeverityDistribution { [severity: string]: number }

export interface A6ClusterPrioritySummary {
  counts: Record<string, number>
  highest_priority: string | null
}

export interface A6AlertClusterSummary {
  cluster_id: string
  entity_id: string
  entity_label: string
  title: string
  status: A6ClusterStatus | string
  rule_id: string
  rule_name: string
  rule_fingerprint?: string | null
  group_by: string[]
  group_key: string
  group_values: Record<string, string[]>
  dedupe_key: string
  time_window_hours: number
  time_bucket_start: string | null
  time_bucket_end: string | null
  previous_cluster_id: string | null
  member_count: number
  alerts_present_count: number
  severity_distribution: A6ClusterSeverityDistribution
  priority_summary: A6ClusterPrioritySummary
  first_alert_at: string | null
  latest_alert_at: string | null
  escalated_at: string | null
  associated_case_id: string | null
  associated_case_status: string | null
  closed_at?: string | null
  closed_by?: string | null
  close_reason?: string | null
  created_by?: string | null
  created_at: string | null
  updated_at: string | null
}

export interface A6AlertClusterMember {
  alert_id: string
  alert_missing: boolean
  alert_reference?: string
  entity_id: string
  entity_label: string
  title?: string
  summary?: string
  severity?: string
  priority?: string
  priority_label?: string
  urgency?: string
  status?: string
  impact_level?: string
  created_at?: string | null
  updated_at?: string | null
  impact_id?: string | null
  assessment_snapshot_id?: string | null
  trigger_rules?: { rule_id?: string; rule_type?: string; [key: string]: any }[]
  linked_event_ids?: string[]
  linked_evidence_ids?: string[]
  linked_facility_ids?: string[]
  membership_id: string
  joined_at: string | null
  alert_created_at: string | null
  rule_id: string
  matched_fields: Record<string, string[]>
  reason: Record<string, any>
  source?: string
}

export interface A6ClusterTimeWindow {
  hours: number
  start: string | null
  end: string | null
  timezone: string
  boundary_policy: string
}

export interface A6ClusterExplainabilityMembership {
  alert_id: string
  alert_present: boolean
  alert_created_at: string | null
  joined_at: string | null
  rule_id: string
  rule_fingerprint?: string | null
  rule_version_matches_cluster?: boolean | null
  matched_fields: Record<string, string[]>
  reason: Record<string, any>
  why: string
}

export interface A6ClusterExplainability {
  cluster_id: string
  entity_id: string
  entity_label: string
  matched_rule: {
    rule_id: string
    rule_name: string
    rule_snapshot: Record<string, any>
    rule_fingerprint?: string | null
    rule_changed_since_creation?: boolean
    current_rule_fingerprint?: string | null
    current_rule_name?: string | null
    current_rule_updated_at?: string | null
    group_by: string[]
    match_criteria: Record<string, any>
    severity_filter: string[]
  }
  group_by: string[]
  shared_fields: Record<string, { field: string; values: string[]; display: string }>
  matching_values: Record<string, string[]>
  time_window: A6ClusterTimeWindow
  dedupe_key: string
  group_key: string
  memberships: A6ClusterExplainabilityMembership[]
  causal_inference: boolean
  llm_used: boolean
  basis: string
}

export interface A6ClusterTimelineEvent {
  event_type: string
  at: string
  cluster_id?: string
  rule_id?: string
  rule_name?: string
  actor?: string | null
  note?: string
  alert_id?: string
  title?: string | null
  matched_fields?: Record<string, string[]>
  case_id?: string
  escalation_id?: string
  reason?: string | null
  selected_alert_ids?: string[]
  [key: string]: any
}

export interface A6ClusterMemberSnapshot {
  alert_id: string
  title?: string | null
  severity?: string | null
  priority?: string | null
  status?: string | null
  created_at?: string | null
  joined_at?: string | null
  matched_fields?: Record<string, string[]>
  membership_id?: string
}

export interface A6ClusterEscalationAttempt {
  attempt_id: string
  cluster_id: string
  entity_id?: string | null
  idempotency_key: string | null
  case_id: string | null
  selected_alert_ids: string[]
  selected_alert_count?: number
  reason: string | null
  actor: string | null
  outcome: 'COMPLETED' | 'FAILED' | string
  failure_reason: string | null
  failure_code?: string | null
  details: Record<string, any>
  created_at: string | null
}

export interface A6ClusterCaseAssociation {
  escalated: boolean
  case_id: string | null
  case_status: string | null
  case_title?: string | null
  case_priority?: string | null
  case_severity?: string | null
  case_assigned_to?: string | null
  case_due_date?: string | null
  case_outcome?: string | null
  case_completed_at?: string | null
  escalated_at: string | null
  escalation_id?: string | null
  reason: string | null
  actor: string | null
  idempotency_key: string | null
  rule_id?: string | null
  selected_alert_ids: string[]
  selected_alert_count: number
  cluster_member_snapshot: A6ClusterMemberSnapshot[]
  source_evidence_refs: Record<string, any>
  latest_attempt?: A6ClusterEscalationAttempt | null
  case_missing?: boolean
}

export interface A6AlertClusterDetail {
  cluster: A6AlertClusterSummary
  cluster_id: string
  entity_id: string
  entity_label: string
  status: A6ClusterStatus | string
  rule: {
    rule_id: string
    rule_name: string
    rule_snapshot: Record<string, any>
    rule_fingerprint?: string | null
    rule_changed_since_creation?: boolean
    current_rule?: { rule_id: string; rule_name: string; rule_fingerprint: string; updated_at?: string | null } | null
  }
  member_count: number
  severity_distribution: A6ClusterSeverityDistribution
  priority_summary: A6ClusterPrioritySummary
  shared_attributes: Record<string, { field: string; values: string[]; display: string }>
  matching_values: Record<string, string[]>
  time_window: A6ClusterTimeWindow
  dedupe_key: string
  group_key: string
  group_by: string[]
  previous_cluster_id: string | null
  members: A6AlertClusterMember[]
  explainability: A6ClusterExplainability
  graph: A6RelationshipGraph & { anchor_alert_id?: string; rule_id?: string; group_by?: string[]; group_values?: Record<string, string[]> }
  timeline: A6ClusterTimelineEvent[]
  case_association: A6ClusterCaseAssociation
  basis: string
}

export interface A6ClusterSkippedItem { rule_id?: string; alert_id: string; reason: string; cluster_id?: string }
export interface A6ClusterActionItem {
  action: 'CREATED' | 'JOINED' | string
  alert_id: string
  cluster_id: string
  membership_id: string
  matched_fields: Record<string, string[]>
  dedupe_key: string
  time_bucket_start: string | null
  time_bucket_end: string | null
}

export interface A6ClusterRuleEvaluation {
  rule_id: string
  rule_name: string
  enabled: boolean
  priority: number
  group_by: string[]
  time_window_hours: number
  alerts_evaluated: number
  matched_alerts: number
  clusters_created: number
  joined_memberships: number
  skipped: A6ClusterSkippedItem[]
  actions: A6ClusterActionItem[]
}

export interface A6ClusterEvaluationResult {
  entity_id: string
  entity_label: string
  evaluated_at: string
  rules_evaluated: A6ClusterRuleEvaluation[]
  clusters_created: number
  memberships_added: number
  clusters_updated: number
  skipped: A6ClusterSkippedItem[]
  created_cluster_ids: string[]
  membership_ids: string[]
  actor?: string | null
  basis: string
}

export interface A6ClusterListResponse {
  items: A6AlertClusterSummary[]
  total: number
  limit: number
  offset: number
  returned: number
  has_more: boolean
  statuses: string[]
  status_counts: Record<string, number>
  filters: Record<string, any>
  basis: string
}

export interface A6ClusterDryRunGroup {
  dedupe_key: string
  group_key: string
  group_values: Record<string, string[]>
  time_bucket_start: string | null
  time_bucket_end: string | null
  alert_ids: string[]
  would_create_cluster: boolean
  existing_open_cluster_id: string | null
}

export interface A6ClusterDryRunResult {
  rule_id: string
  rule_name: string
  rule_enabled: boolean
  entity_id: string
  entity_label: string
  dry_run_at: string
  limit: number
  total_matched: number
  returned_count: number
  truncated: boolean
  matched_alert_ids: string[]
  groups: A6ClusterDryRunGroup[]
  total_groups?: number
  would_create_clusters: number
  already_clustered_alert_ids: string[]
  already_clustered_count?: number
  skipped: A6ClusterSkippedItem[]
  skipped_count?: number
  read_only: boolean
  basis: string
}

export interface A6ClusterBackfillResult {
  rule_id: string
  rule_name: string
  entity_id: string
  entity_label: string
  evaluated_at: string
  attached: number
  memberships_added: number
  clusters_created: number
  skipped_already_in_cluster: number
  skipped: A6ClusterSkippedItem[]
  actions: A6ClusterActionItem[]
  actor?: string | null
  basis: string
}

export interface A6ClusterEscalationResult {
  cluster_id: string
  cluster_status: string
  entity_id?: string
  escalated: boolean
  escalation_status: string
  idempotent_replay: boolean
  already_escalated: boolean
  idempotency_key: string
  escalation: A6ClusterCaseAssociation
  case: A6Case | null
  case_id: string | null
  selected_alert_ids: string[]
  selected_alert_count: number
  cluster_member_snapshot: A6ClusterMemberSnapshot[]
  source_evidence_refs: Record<string, any>
  audit_attempt: A6ClusterEscalationAttempt | null
  basis: string
}

export interface A6ClusterEscalationStatus {
  cluster_id: string
  entity_id: string
  cluster_status: string
  escalation_status: 'ESCALATED' | 'FAILED' | 'NOT_ESCALATED' | string
  escalated: boolean
  escalation: A6ClusterCaseAssociation
  case: A6Case | null
  latest_attempt: A6ClusterEscalationAttempt | null
  last_failure: A6ClusterEscalationAttempt | null
  attempt_count: number
  basis: string
}

export interface A6ClusterEscalationHistory {
  cluster_id: string
  entity_id: string
  escalation: A6ClusterCaseAssociation | null
  items: A6ClusterEscalationAttempt[]
  total: number
  basis: string
}

export interface A6CaseClusterItem {
  cluster: A6AlertClusterSummary
  cluster_id: string
  entity_id: string
  entity_label: string
  escalation_id: string
  escalated_at: string | null
  reason: string
  actor: string | null
  idempotency_key: string
  rule_id: string | null
  selected_alert_ids: string[]
  selected_alert_count: number
  cluster_member_snapshot: A6ClusterMemberSnapshot[]
  selected_members: A6ClusterMemberSnapshot[]
  current_members: A6AlertClusterMember[]
  source_evidence_refs: Record<string, any>
  latest_attempt: A6ClusterEscalationAttempt | null
  attempt_history: A6ClusterEscalationAttempt[]
  association: A6ClusterCaseAssociation
}

export interface A6CaseClustersResponse {
  case_id: string
  entity_id: string
  items: A6CaseClusterItem[]
  total: number
  basis: string
}

// ---------------------------------------------------------------------------------------------
// Wave 2A/2B/2C — Modules 01–03 optimization (relationship network, risk contribution, scenario studio)
// ---------------------------------------------------------------------------------------------
export interface A6EntityRelationship {
  relationship_id: string
  source_entity_id: string
  target_entity_id: string
  relationship_type: string
  direction: string
  relation_basis: string
  confidence: string
  confidence_weight?: number
  basis_weight?: number
  source_reference?: string | null
  evidence_refs: string[]
  valid_from?: string | null
  valid_until?: string | null
  status?: string
  effective_status?: string
  notes?: string | null
  data_nature?: string
  created_by?: string | null
  created_at?: string | null
  updated_at?: string | null
  counterparty_entity_id?: string
  connection_direction?: string
}

export interface A6EntityRelationshipListResponse {
  entity_id: string
  items: A6EntityRelationship[]
  total: number
  relationship_types: string[]
  directions: string[]
  relation_bases: string[]
  confidences: string[]
  confidence_weights: Record<string, number>
  basis_weights: Record<string, number>
  as_of: string
  basis: string
}

export interface A6RecordedExposureSummary {
  basis: string
  currencies: string[]
  multi_currency: boolean
  actual_outstanding_exposure: number | null
  total_credit_limit: number | null
  total_undrawn: number | null
  by_currency: Record<string, { currency: string; facilities: number; outstanding: number | null; credit_limit: number | null; undrawn: number | null; outstanding_partial: boolean; credit_limit_partial: boolean }>
  outstanding_partial: boolean
  has_recorded_exposure: boolean
  missing: string[]
}

export interface A6EntityRiskSummary {
  available: boolean
  snapshot_id: string | null
  risk_score: number | null
  risk_level: string | null
  dimension_scores: Record<string, number | null>
  created_at: string | null
  note: string
}

export interface A6EntityPathStep {
  from_entity_id: string
  to_entity_id: string
  relationship_id: string
  relationship_type: string
  relation_basis: string
  confidence: string
  direction: string
  traversal_direction: string
}

export interface A6EntityGraphPath {
  entity_ids: string[]
  edge_ids: string[]
  steps: A6EntityPathStep[]
  relationship_types: string[]
  relation_bases: string[]
  confidences: string[]
  min_confidence: string | null
  min_relation_basis: string | null
  path_weight: number | null
}

export interface A6EntityGraphNode {
  entity_id: string
  entity_label: string
  depth: number
  role: 'ORIGIN' | 'DIRECT' | 'INDIRECT' | string
  data_nature: string
  recorded_exposure: A6RecordedExposureSummary
  agent5_risk: A6EntityRiskSummary
  path: A6EntityGraphPath
}

export interface A6EntityGraphEdge {
  edge_id: string
  relationship_id: string
  source_entity_id: string
  target_entity_id: string
  relationship_type: string
  direction: string
  relation_basis: string
  confidence: string
  confidence_weight: number
  basis_weight: number
  source_reference?: string | null
  evidence_refs: string[]
  valid_from?: string | null
  valid_until?: string | null
  status?: string
  effective_status?: string
  depth: number
  in_bfs_tree: boolean
  traversal_direction: string
  notes?: string | null
}

export interface A6EntityRelationshipGraph {
  entity_id: string
  as_of: string
  methodology_version: string
  depth: number
  max_nodes: number
  truncated: boolean
  node_count: number
  edge_count: number
  nodes: A6EntityGraphNode[]
  edges: A6EntityGraphEdge[]
  filters: Record<string, any>
  relationship_types: string[]
  directions: string[]
  relation_bases: string[]
  confidences: string[]
  confidence_weights: Record<string, number>
  basis_weights: Record<string, number>
  causation_note: string
  basis: string
}

export interface A6ExposureNetworkRow {
  entity_id: string
  entity_label: string
  depth: number
  role: string
  data_nature: string
  path: A6EntityGraphPath
  relationship_types_on_path: string[]
  relation_bases_on_path: string[]
  confidences_on_path: string[]
  min_confidence_on_path: string | null
  min_relation_basis_on_path: string | null
  path_weight: number | null
  exposure_source: string
  exposures_by_currency: { currency: string; outstanding: number | null; credit_limit: number | null; undrawn: number | null; outstanding_partial: boolean; credit_limit_partial: boolean }[]
  currencies: string[]
  multi_currency: boolean
  actual_outstanding_exposure: number | null
  total_credit_limit: number | null
  total_undrawn: number | null
  agent5_risk_available: boolean
  agent5_snapshot_id: string | null
  agent5_risk_score: number | null
  agent5_risk_level: string | null
  agent5_risk_created_at: string | null
  missing: string[]
}

export interface A6ExposureNetwork {
  entity_id: string
  entity_label: string
  as_of: string
  methodology_version: string
  filters: Record<string, any>
  depth: number
  max_nodes: number
  truncated: boolean
  node_count: number
  edge_count: number
  origin: A6ExposureNetworkRow
  direct_exposure: A6ExposureNetworkRow[]
  indirect_exposure: A6ExposureNetworkRow[]
  nodes: A6ExposureNetworkRow[]
  exposure_paths: Record<string, any>[]
  risk_nodes: Record<string, any>[]
  concentration: { currency: string; total_recorded_outstanding: number; nodes_with_recorded_outstanding: number; nodes_missing_outstanding: number; top_nodes: { entity_id: string; outstanding: number; share: number; depth: number }[]; hhi: number; basis: string }[]
  direct_indirect: { currency: string; direct_recorded_outstanding: number | null; indirect_recorded_outstanding: number | null; direct_share: number | null; indirect_share: number | null; direct_nodes: number; indirect_nodes: number; basis: string }[]
  confirmed_edge_count: number
  inferred_edge_count: number
  edges: A6EntityGraphEdge[]
  gaps: string[]
  causation_note: string
  basis: string
}

export interface A6RiskContribution {
  entity_id: string
  entity_label: string
  data_nature: string
  generated_at: string
  methodology_version: string
  concepts: Record<string, string>
  graph: Record<string, any>
  currencies: string[]
  entity_contributions: Record<string, any>[]
  by_currency: {
    currency: string
    totals: Record<string, any>
    exposure_contribution: Record<string, any>[]
    risk_weighted_contribution: Record<string, any>[]
    by_dimension: { mode: string; has_exposure_weighted_contribution?: boolean; is_expected_loss?: boolean; is_actual_economic_loss?: boolean; rows: Record<string, any>[]; basis: string; note: string }
    by_relationship_type: Record<string, any>[]
    by_relationship: Record<string, any>[]
    direct_indirect: Record<string, any>
    relationship_concentration: Record<string, any>
  }[]
  has_recorded_exposure?: boolean
  has_exposure_weighted_contribution?: boolean
  dimension_decomposition?: A6DimensionDecomposition
  by_event: { rows: Record<string, any>[]; basis: string; filter?: Record<string, any> }
  gaps: string[]
  causation_note: string
  basis: string
}
