export type RiskProfile = {
  id: number
  profile_name: string
  ip_reputation: number
  network_anonymity: number
  malicious_infrastructure: number
  geographic_risk: number
  transaction_behavior: number
  account_characteristics: number
  sensitivity: 'conservative' | 'balanced' | 'aggressive'
}

export type Analysis = {
  analysis_id:number
  transaction_id: string
  risk_score: number
  risk_level: string
  risk_profile: string
  factor_scores: {factor: string; raw_signal: string; risk_score: number; user_preference: number; weight: number; contribution: number; providers: string[]; evidence_strength:number; risk_coefficient:number}[]
  categories: {category:string;score:number|null;preference:number;weight:number;evidence_strength:number;risk_coefficient:number;contribution:number|null;evidence:{factor:string;score:number;providers:string[];values:unknown[]}[];dimension_name?:string;evidence_status?:string;evidence_coverage?:number;available_signal_types?:{signal_id:string;display_name:string}[];missing_signal_types?:{signal_id:string;display_name:string}[];valid_signal_count?:number;total_expected_signal_count?:number;risk_level?:string}[]
  provider_results: {provider: string; status:string; latency_ms:number|null;signal_count: number;signals:{category:string;factor:string;value:unknown;risk_score:number|null;confidence:number;provider:string;missing:boolean}[];raw_result:Record<string,unknown>|null;error:string|null;cached:boolean}[]
  provider_agreement: string[]
  missing_signals: string[]
  explanation: string[]
}

export type AnalysisSelection={
  result:Analysis
  transaction:{ip_address:string;amount:number;currency:string;user_country:string|null;transaction_country:string|null;transaction_velocity:number|null;account_age_days:number|null}
}

export type ProviderStatus={provider:string;status:string;latency_ms:number|null;error:string|null;last_checked:string|null;mode:string}

export type AIReport={id:number;analysis_id:number;model_name:string;report:{executive_summary:string;overall_interpretation:string;sections:Record<string,string>;multi_source_analysis:string;risk_contribution_analysis:string;user_preference_impact:string;positive_signals:string[];limitations:string[];recommended_actions:string[];key_risk_drivers:string[];confidence_explanation:string;risk_score:number;risk_level:string;evidence_strength:string;analysis_data?:Record<string,any>};created_at:string;updated_at:string}
export type ChatContextType='report'|'provider_evidence'
export type ChatReply={analysis_id:number;session_id:number;answer:string;created_at:string}
export type ChatMessage={role:'user'|'assistant';content:string;created_at:string}

// --- Corporate risk assessment (corporate_risk_v1) ---
export type DimensionScore = {
  dimension_id: string
  dimension_name: string
  score: number | null
  weight: number
  effective_weight: number | null
  weighted_contribution: number | null
  status: 'available' | 'unavailable'
}

export type EvidenceConfidence = {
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

export type CorporateEvent = {
  event_id: string
  entity_id: string
  event_type: string
  event_time: string
  description: string | null
  event_cluster_id: string | null
  evidence_ids: string[]
  structured_attributes: Record<string, unknown>
  dimension_id: string | null
}

export type CorporateReport = {
  executive_summary: string
  key_risk_drivers: { dimension_id: string; dimension_name: string; weighted_contribution: number }[]
  dimension_explanations: Record<string, unknown>[]
  missing_information: string[]
  recommended_attention: string[]
  status: string
}

export type CorporateAssessment = {
  schema_version: string
  task_id: string | null
  status: string
  created_at: string
  errors: string[]
  entity_id: string
  model_version: string
  assessment_id: string | null
  risk_score: number | null
  risk_level: string
  dimension_scores: DimensionScore[]
  evidence_confidence: EvidenceConfidence
  completeness_status: string
  missing_dimensions: string[]
  weight_coverage: number
  events: CorporateEvent[]
  report: CorporateReport
}

export type AssessmentSnapshot = {
  snapshot_id: string
  entity_id: string
  risk_score: number | null
  risk_level: string
  weights_snapshot: Record<string, number>
  dimension_scores_snapshot: Record<string, number | null>
  evidence_confidence_snapshot: Record<string, unknown> | null
  model_version: string
  schema_version: string
  task_id: string | null
  snapshot_reason: string | null
  created_at: string
  errors: string[]
}

// --- Phase 13A — Risk Change Intelligence (Agent 5) ---
export type ChangeEntity = { entity_id: string; label: string; data_nature: 'REAL' | 'MOCK' | 'HYPOTHETICAL' | string; snapshot_count: number; has_comparison: boolean; latest_snapshot_id: string; latest_risk_score: number | null; latest_risk_level: string; latest_created_at: string | null }
export type ChangeSnapshotMeta = {
  index?: number; snapshot_id: string; entity_id?: string; risk_score: number | null; risk_level: string; created_at: string | null
  completeness_status?: string; available_dimensions?: string[]; missing_dimensions?: string[]; weight_coverage?: number | null
  weights?: Record<string, number>; dimension_scores?: Record<string, number | null>; label?: string | null
}
export type ChangePair = { previous_snapshot_id: string; current_snapshot_id: string; previous_index?: number; current_index?: number; previous_score: number | null; current_score: number | null; absolute_change: number | null; change_direction: string; weights_changed: boolean; previous_created_at?: string | null; current_created_at?: string | null }
export type RiskChangePairs = { entity_id: string; label: string; data_nature: string; snapshots: ChangeSnapshotMeta[]; pairs: ChangePair[]; has_comparison: boolean }
export type ChangeDimSide = { score: number | null; available: boolean; weight: number | null; effective_weight: number | null; weighted_contribution: number | null }
export type ChangeDimension = {
  dimension_id: string; dimension_name: string; previous: ChangeDimSide; current: ChangeDimSide
  score_change: number | null; weight_change: number | null; effective_weight_change: number | null
  contribution_change: number | null; score_effect: number | null; weight_effect: number | null; availability_effect: number | null
  effect_type: string; direction: string; availability_status: string; previous_status_text: string; current_status_text: string
}
export type ChangeDriver = {
  rank?: number; driver_id?: string; driver_name: string; driver_type: string; driver_subtype?: string | null
  related_dimension: string | null; related_event_ids: string[]; related_evidence_ids: string[]
  first_observed_at: string | null; latest_observed_at: string | null; previous_status: string | null; current_status: string | null
  impact_direction: string; impact_value: number | null; impact_unit?: string; attribution_explanation: string
  source_reference: string[]; observation_tier: string; attribution_tier: string; evidence_tier: string
}
export type ChangeEventItem = { event_id: string; event_type: string | null; dimension_id: string | null; event_time?: string | null; description?: string | null; event_cluster_id?: string | null; evidence_ids?: string[]; previous_status?: string | null; current_status?: string | null; basis?: string; status?: string }
export type EvidenceChangeItem = {
  evidence_id: string; event_id: string | null; event_type?: string | null; dimension_id?: string | null; change_type: string
  previous_status: string | null; current_status: string | null; status_basis?: string; explanation?: string
  source?: string | null; source_url?: string | null; source_reliability?: number | null; published_at?: string | null; collected_at?: string | null; previous_source_url?: string | null
}
export type RiskChangeComparison = {
  status: string; insufficient_history: boolean; entity_id: string; label?: string; data_nature: string
  message?: string; snapshot_count?: number; snapshots?: ChangeSnapshotMeta[]; requirements?: string; limitations?: string[]
  change_schema_version?: string; previous_snapshot?: ChangeSnapshotMeta; current_snapshot?: ChangeSnapshotMeta
  overall?: { previous_score: number | null; current_score: number | null; absolute_change: number | null; change_direction: string; previous_risk_level?: string; current_risk_level?: string; previous_created_at?: string | null; current_created_at?: string | null; weights_changed: boolean; comparable: boolean }
  decomposition?: {
    method?: string; method_note?: string; comparable?: boolean; exact_consistency?: boolean
    previous_score_engine?: number | null; current_score_engine?: number | null; previous_score_recomputed?: number | null; current_score_recomputed?: number | null
    counterfactual_current_data_previous_weights?: number | null; counterfactual_previous_data_current_weights?: number | null
    total_change?: number | null; engine_delta?: number | null; decomposition_vs_engine_delta?: number | null
    data_only?: number | null; weight_only?: number | null; interaction?: number | null; data_attributed?: number | null; weight_attributed?: number | null
    data_effect_present?: boolean; weight_effect_present?: boolean
    weights_changed?: { dimension_id: string; dimension_name: string; previous_weight: number | null; current_weight: number | null; change: number | null }[]
    weights_identical?: boolean; availability_changed?: string[]; limitations?: string[]
  }
  dimensions?: ChangeDimension[]
  waterfall?: { start_score: number | null; end_score: number | null; steps: { dimension_id: string; dimension_name: string; from_contribution: number | null; to_contribution: number | null; contribution_change: number | null; direction: string; effect_type: string; availability_status: string }[]; sum_of_step_changes: number | null; total_change: number | null; rounding_residual: number | null; engine_delta_vs_sum_of_steps?: number | null; note?: string }
  missing_information?: { previous_missing_dimensions: string[]; current_missing_dimensions: string[]; newly_available_dimensions: string[]; newly_missing_dimensions: string[]; previous_completeness: string; current_completeness: string; completeness_changed: boolean }
  evidence_confidence?: { previous: Record<string, unknown> | null; current: Record<string, unknown> | null; confidence_score_change: number | null; note: string }
  events?: { previous_basis: string; current_basis: string; previous_count: number; current_count: number; added: ChangeEventItem[]; removed: ChangeEventItem[]; status_changed: ChangeEventItem[]; uncertain_matches: { previous_event_id: string; current_event_id: string; event_type?: string | null; basis: string; status: string; note: string }[]; unchanged_count: number; status_basis?: string }
  evidence?: {
    status_comparison_available: boolean; status_basis?: string; historical_evidence_note: string | null
    newly_added: EvidenceChangeItem[]; status_upgraded: EvidenceChangeItem[]; status_downgraded: EvidenceChangeItem[]
    newly_contradicted: EvidenceChangeItem[]; contradiction_resolved: EvidenceChangeItem[]; source_changed: EvidenceChangeItem[]
    no_longer_referenced: EvidenceChangeItem[]; unchanged: { evidence_id: string; event_id: string | null; status: string; source?: string | null }[]
    unchanged_count: number | null; previous_presence_count?: number; current_presence_count?: number; newly_added_basis?: string
  }
  drivers?: ChangeDriver[]
}
export type ChangeExplanationFields = {
  executive_summary: string; what_changed: string[]; why_it_changed: string[]; key_risk_drivers: string[]
  evidence_supporting_change: string[]; positive_developments: string[]; data_quality_and_limitations: string[]; recommended_investigation: string[]
}
export type RiskChangeExplanationResponse = {
  entity_id: string; data_nature: string; status: string; previous_snapshot_id: string | null; current_snapshot_id: string | null
  analysis: RiskChangeComparison | null; generation_mode: string; explanation: ChangeExplanationFields
  citations: { snapshot_ids: string[]; event_ids: string[]; evidence_ids: string[] }
  grounding: { valid: boolean; checked_ids: string[]; invalid_citations: string[] }
  fallback_reason?: string; rejected_citations?: string[]
}

// --- Phase 13B — Evidence-to-Risk Intelligence (Agent 5) ---
export type EvidenceGraphNode = { id: string; kind: string; data_id: string; label: string; sub?: string; data: Record<string, any> }
export type EvidenceGraphEdge = { id: string; source: string; target: string; relation: string; label?: string; data: Record<string, any> }
export type EvidenceGraphClaim = { claim_id: string; claim_text: string; claim_type: string; verification_status: string; verification_status_label: string; related_dimension: string | null; related_event_ids: string[]; related_event_id?: string; supporting_evidence_ids: string[]; contradicting_evidence_ids: string[]; pending_evidence_ids: string[]; supporting_count: number; contradicting_count: number; pending_count: number }
export type EvidenceGraph = {
  entity_id: string; label: string; data_nature: string; assessment: ChangeSnapshotMeta & { created_at: string | null; risk_level?: string; model_version?: string }
  context_status: string; evidence_state_basis: string; events_basis: string
  nodes: EvidenceGraphNode[]; edges: EvidenceGraphEdge[]; claims: EvidenceGraphClaim[]
  applied_filters: Record<string, string | null>; counts: { nodes: number; edges: number; by_kind: Record<string, number> }
  edge_relations: string[]; limitations: string[]
}
export type ClaimEvidenceBreakdown = { evidence_id: string; role: string; verification_status: string | null; source_name: string | null; independent_sources: string[] | null; is_reprint: boolean | null }
export type RiskClaim = {
  claim_id: string; entity_id?: string; assessment_id: string; claim_text: string; claim_type: string
  related_dimension: string | null; related_event_ids: string[]
  related_event?: { event_id: string; event_type: string | null; event_time: string | null; description: string | null }
  supporting_evidence_ids: string[]; contradicting_evidence_ids: string[]; pending_evidence_ids: string[]
  evidence_breakdown?: ClaimEvidenceBreakdown[]
  verification_status: string; verification_status_label: string; verification_explanation: string
  verification_method?: string; rules_applied: string[]
  independence: { status: string; verified_sources: string[]; supporting_sources: string[]; verified_evidence_independence_unknown?: boolean; supporting_evidence_independence_unknown?: boolean; basis?: string }
  first_observed_time: string | null; last_updated_time: string | null
  attribution_tier?: string; claim_generation?: string; limitations: string[]
  evidence_state_basis: string; context_status: string; data_nature: string
  evidence?: EvidenceView[]; sources?: string[]; source_details?: { source_id: string; source_name: string | null; source_url: string | null; source_type?: string }[]
  assessment?: ChangeSnapshotMeta
}
export type ClaimsResponse = { entity_id: string; label: string; data_nature: string; assessment: ChangeSnapshotMeta; context_status: string; evidence_state_basis: string; events_basis: string; claims: RiskClaim[]; summary: { total: number; by_status: Record<string, number> }; methodology?: Record<string, any> }
export type EvidenceView = {
  evidence_id: string; event_id: string | null; event_type?: string | null; dimension_id?: string | null
  verification_status: string | null; role?: string; status_basis?: string
  source_name: string | null; source_url: string | null; source_id?: string | null; source_type?: string; source_type_basis?: string
  source_reliability?: number | null; source_reliability_display?: number | string; source_reliability_basis?: string
  independent_sources: string[] | null; independent_sources_known?: boolean; is_reprint: boolean | null
  contradiction_group_id?: string | null; published_at: string | null; collected_at?: string | null; verified_at?: string | null
  verification_notes?: string | null; claim_id?: string | null
}
export type EvidenceQualityItem = {
  evidence_id: string; event_id: string | null; dimension_id: string | null; claim_id: string | null
  verification_status: string | null; role: string; status_basis: string
  traceability: { has_source_url: boolean; has_source_name: boolean; has_published_at: boolean; has_collected_at: boolean; status: string; source_url: string | null; source_name: string | null; basis: string }
  independence: { independent_sources: string[] | null; independent_sources_known: boolean; is_reprint: boolean | null; status: string; basis: string }
  support: { verification_status: string | null; role: string; note: string }
  temporal: { published_at: string | null; collected_at: string | null; event_time: string | null; age_days_at_reference: number | null; event_age_days_at_reference: number | null; older_than_window_system_rule: boolean | null; missing_fields: string[]; flags: string[]; reference_time: string | null; reference_time_basis: string }
  source_reliability: { value: number | null; display: number | string; basis: string }
  conflict: { is_contradicted: boolean; contradiction_group_id: string | null; claim_has_support_and_contradiction: boolean }
  quality_index?: { value: number; scale: string; label: string; components: Record<string, { score: number; weight: number; basis: string }>; note: string }
}
export type EvidenceQualityClaim = { claim_id: string; claim_text: string; verification_status: string; verification_status_label: string; related_dimension: string | null; supporting_evidence_ids: string[]; contradicting_evidence_ids: string[]; pending_evidence_ids: string[]; has_conflict: boolean; duplicate_source_corroboration_risk: boolean; supporting_evidence_count: number; distinct_supporting_independent_sources: string[]; reprint_detected: boolean; independence_status: string }
export type EvidenceQualityResponse = {
  entity_id: string; label: string; data_nature: string; assessment: ChangeSnapshotMeta; context_status: string; evidence_state_basis: string
  reference_time: string | null; reference_time_basis: string
  summary: { evidence_count: number; traceability: Record<string, number>; support: Record<string, number>; independence: Record<string, number>; temporal: Record<string, number>; conflicts: Record<string, number>; quality_index?: { system_index: boolean; label: string; weights: Record<string, number>; mean: number | null; note: string } }
  evidence: EvidenceQualityItem[]; claims: EvidenceQualityClaim[]
  conflicts: { type: string; claim_id?: string; dimension_id?: string | null; evidence_ids?: string[]; supporting_evidence_ids?: string[]; contradicting_evidence_ids?: string[]; contradiction_group_id?: string; explanation: string }[]
  temporal_rule: { window_days: number; label: string; note: string }; methodology_notes: string[]
}
export type EvidenceGap = { gap_id: string; gap_type: string; related_dimension: string | null; related_event_ids: string[]; related_claim_ids: string[]; related_evidence_ids: string[]; related_snapshot_ids: string[]; severity: string; detection_reason: string; missing_information: string; recommended_verification_action: string; rank: number }
export type EvidenceGapsResponse = { entity_id: string; label: string; data_nature: string; assessment: ChangeSnapshotMeta; context_status: string; evidence_state_basis: string; gaps: EvidenceGap[]; by_dimension: Record<string, string[]>; unassigned_gap_ids: string[]; summary: { total: number; by_severity: Record<string, number>; by_type: string[]; dimensions_with_gaps: string[] }; severity_note: string; methodology_notes: string[] }
export type AuditTrailListItem = { index: number; snapshot_id: string; risk_score: number | null; risk_level: string; created_at: string | null; completeness_status: string; context_status: string; events_recorded: number | null; evidence_recorded: number | null }
export type AuditTrailsResponse = { entity_id: string; label: string; trails: AuditTrailListItem[]; recorded_count: number; legacy_count: number }
export type AuditTrail = {
  entity_id: string; label: string; data_nature: string; assessment: ChangeSnapshotMeta
  context_status: string; context_status_label: string; evidence_state_basis: string; events_basis: string
  events_included: { event_id: string; event_type: string | null; dimension_id: string | null; event_time: string | null; description: string | null; presence_basis: string; dimension_relation_tier: string; claim_id: string | null }[]
  evidence_included: { evidence_id: string; event_id: string | null; status_at_assessment: string | null; role_at_assessment: string | null; status_basis: string; presence_basis: string; source_name: string | null; source_url: string | null; published_at: string | null; collected_at: string | null; current_recorded_status: string | null; note: string }[]
  supporting_evidence_ids: string[] | null; contradicting_evidence_ids: string[] | null; pending_evidence_ids: string[] | null
  events_not_included: { event_id: string; event_type: string; dimension_id: string | null; created_at: string | null; reason: string }[]
  evidence_not_included: { evidence_id: string; reason: string; collected_at: string | null }[]
  derived_relations: { relation: string; tier: string; basis: string; items: Record<string, any>[] }[]
  unavailable_information: string[]; summary: Record<string, number | null>; limitations: string[]
}
export type EvidenceExplanationFields = { claim_summary: string; chain_of_evidence: string[]; evidence_interpretation: string[]; source_independence: string[]; evidence_gaps_summary: string[]; open_verification_questions: string[] }
export type EvidenceExplanationResponse = {
  entity_id: string; label: string; data_nature: string; assessment_id: string; claim_id: string | null
  context_status: string; evidence_state_basis: string; scope: { assessment_id: string; claim_id: string | null }
  generation_mode: string; explanation: EvidenceExplanationFields
  citations: { assessment_ids: string[]; claim_ids: string[]; event_ids: string[]; evidence_ids: string[]; source_ids: string[] }
  grounding: { valid: boolean; checks: { name: string; passed: boolean; detail: string }[]; checked_ids: string[]; invalid_citations: string[]; out_of_scope_ids: string[]; unknown_ids?: string[]; numbers_checked: number; ungrounded_numbers: string[] }
  fallback_reason?: string; rejected_citations?: string[]; rejected_numbers?: string[]
}

// --- Phase 11 — Autonomous Monitoring (Agents 1,2,3,4,6) ---
export type MonitorTarget = { entity_id: string; company_name: string; aliases: string[]; keywords: string[]; industry: string | null; created_at: string }
export type MonitorFeed = { name: string; url: string; enabled: boolean; last_status: string | null; last_fetched_at: string | null; last_error: string | null; last_item_count: number }
export type MonitorDocument = { document_id: string; source_name: string; title: string; url: string; published_at: string | null; fetched_at: string; entity_id: string | null; match_status: string; match_confidence: number; matched_on: string | null; excerpt: string }
export type MonitorEvent = { event_id: string; entity_id: string; event_type: string; dimension_id: string | null; event_time: string; description: string | null; event_cluster_id: string | null; evidence_ids: string[]; structured_attributes: Record<string, unknown>; verification_status: string; source_url: string | null }
export type MonitorEvidence = { evidence_id: string; event_id: string; event_type: string | null; dimension_id: string | null; source_url: string; verification_status: string; source_reliability: number; published_at: string; verified_at: string | null; contradiction_group_id: string | null; verification_notes: string | null; independent_sources?: string[] | null; is_reprint?: boolean | null; provenance: { source_name: string | null; document_title: string | null; document_url: string | null; reported_at: string | null; collected_at: string | null; original_url: string | null } }
export type MonitorAlert = { alert_id: string; entity_id: string; rule_id: string | null; priority: string; title: string; message: string; impact_analysis: string; recommended_actions: string[]; status: string; related_event_ids: string[]; related_evidence_ids: string[]; created_at: string }
export type MonitorRule = { rule_id: string; name: string; rule_type: string; threshold: number | null; enabled: boolean }
export type MonitorRunEvent = { event_id: string; event_type: string; dimension_id: string | null; event_time: string; title?: string; source_name?: string; document_id?: string; match_status?: string; match_confidence?: number; matched_on?: string | null; is_duplicate_report?: boolean; cluster_id?: string; matched_keywords?: string[] }
export type MonitorRunEvidence = { evidence_id: string; event_id: string; verification_status: string; source_name?: string; source_reliability?: number; independent_sources?: string[]; is_reprint?: boolean }
export type MonitorRunSummary = { run_id: string; entity_id: string; status: string; sources: { source: string; status: string; items?: number; error?: string }[]; documents_fetched: number; documents_matched: number; events_created: number; evidence_created: number; events: MonitorRunEvent[]; evidence: MonitorRunEvidence[]; previous_score: number | null; risk_score: number | null; risk_level: string; completeness: string; dimension_scores: { dimension_id: string; dimension_name: string; score: number | null; weighted_contribution: number | null }[]; alerts_created: { alert_id: string; priority: string; title: string }[] }
export type MonitorRun = { run_id: string; entity_id: string; started_at: string | null; finished_at: string | null; status: string; summary: MonitorRunSummary | null }
export type MonitorStatus = { targets: number; documents: number; documents_matched: number; events: number; evidence: number; alerts_unread: number; feeds: MonitorFeed[]; last_run: { run_id: string; entity_id: string; status: string; finished_at: string | null } | null }

// --- Phase 12 — Autonomous Orchestrator & Human-in-the-Loop ---
export type PlanStep = { step: number; agent: string; action: string; reason: string }
export type ExecutionStep = {
  task_id?: string; step_index: number; agent: string; action: string; reason: string
  input_summary: Record<string, unknown>; output_summary: Record<string, unknown>
  status: string; duration_ms: number; data_sources: string[]
  triggered_next: boolean; needs_human: boolean; created_at: string
}
export type HumanReview = {
  review_id: string; task_id: string | null; entity_id: string | null; review_type: string; ref_id: string | null
  title: string; detail: string; status: string; notes: string | null; created_at: string; resolved_at: string | null
}
export type OrchestratorReport = {
  executive_summary: string; key_findings: string[]; evidence_basis: string[]
  risk_assessment: {
    risk_score: number | null; risk_level: string; completeness: string; previous_score: number | null
    dimension_scores: { dimension_id: string; dimension_name: string; score: number | null; weighted_contribution: number | null }[]
    evidence_confidence: Record<string, unknown> | null
  }
  alerts: { alert_id: string; priority: string; title: string; status?: string; related_event_ids?: string[]; related_evidence_ids?: string[] }[]
  case_ids: string[]; recommended_actions: string[]; limitations: string[]
  sources_consulted: { source: string; status: string; items?: number; error?: string }[]
}
export type OrchestratorResult = {
  task_id: string; entity_id: string; company_name: string; task_type: string; status: string
  rounds: number; budget_used: number; steps: number
  sources: { source: string; status: string; items?: number; error?: string }[]
  documents_fetched: number; documents_matched: number
  events: { event_id: string; event_type: string; dimension_id: string; verification_status?: string; source_name?: string; title?: string }[]
  evidence: { evidence_id: string; event_id: string; verification_status: string; source_name: string }[]
  assessment: {
    risk_score: number | null; risk_level: string; completeness: string; previous_score: number | null
    dimension_scores: { dimension_id: string; dimension_name: string; score: number | null; weighted_contribution: number | null }[]
    evidence_confidence: Record<string, unknown>
  } | null
  alerts: { alert_id: string; priority: string; title: string; status?: string }[]
  case_ids: string[]; report: OrchestratorReport
}
export type OrchestratorTaskSummary = {
  task_id: string; entity_id: string; goal: string; task_type: string; task_type_label: string
  status: string; plan: PlanStep[]; rounds: number; budget: number; created_at: string; updated_at: string
  summary?: { risk_score: number | null; risk_level: string; events: number; evidence: number; alerts: number; case_ids: string[]; rounds: number; budget_used: number }
}
export type OrchestratorTask = OrchestratorTaskSummary & { result?: OrchestratorResult | null; steps?: ExecutionStep[]; reviews?: HumanReview[] }
export type RiskCase = {
  case_id: string; entity_id: string; title: string; risk_category: string | null; priority: string; status: string
  owner: string | null; triggering_event_ids: string[]; evidence_ids: string[]; alert_ids: string[]
  assessment_id: string | null; notes: { text: string; at: string }[]; resolution: string | null
  created_at: string; updated_at: string
}
export type OrchestratorOverview = {
  active_investigations: number; tasks_total: number; tasks_completed: number; tasks_failed: number; tasks_waiting_review: number
  pending_reviews: number; reviews_total: number; open_cases: number; cases_total: number; success_rate: number | null
  recent_alerts: MonitorAlert[]; recent_tasks: OrchestratorTaskSummary[]
  agent_status: { agent: string; last_action: string; last_status: string; last_run_at: string | null; duration_ms: number }[]
}

// --- Phase 13C — Persistent Claim & Temporal Risk Intelligence (Agent 5) ---
export type ClaimEvidenceChange = { new: string[]; removed: string[]; status_changed: { evidence_id: string; from: string | null; to: string | null }[]; contradiction_added: string[]; contradiction_removed: string[]; conflict_resolved: string[] }
export type ClaimObservationEvidence = { observation_id: string; evidence_id: string; event_id: string | null; source_id: string | null; source_name: string | null; source_url: string | null; evidence_status_at_observation: string | null; evidence_relationship: string; source_independence: string[] | null; independence_status: string | null; provenance_reference: Record<string, any>; observed_at: string | null }
export type ClaimObservation = {
  observation_id: string; persistent_claim_id: string; entity_id: string; assessment_id: string; assessment_index: number; observed_at: string | null
  observation_result: string; verification_status: string | null; lifecycle_status_before: string | null; lifecycle_status_after: string
  lifecycle_transition: string; change_types: string[]; evidence_changes: ClaimEvidenceChange
  evidence_status_summary: { supporting: string[]; contradicting: string[]; pending: string[]; counts: Record<string, number> } | null
  event_ids: string[]; evidence_ids: string[]; claim_id: string | null; claim_text: string | null
  match_result: string; match_certainty: number | null; match_basis: Record<string, any> | null; coverage_status: string
  observation_basis: string; resolution_applied: boolean; rules_applied: string[]; limitations: string[]; change_explanation: string
  created_at: string | null; evidence_snapshot?: ClaimObservationEvidence[]
}
export type PersistentClaimSummary = {
  persistent_claim_id: string; entity_id: string; data_nature: string; canonical_proposition: string; claim_type: string
  risk_dimension: string | null; event_type: string | null; anchor_event_ids: string[]; anchor_evidence_ids: string[]
  first_observed_at: string | null; last_observed_at: string | null; first_assessment_id: string | null; last_assessment_id: string | null
  current_lifecycle_status: string; latest_verification_status: string | null; latest_claim_id: string | null
  identity_confidence: number; match_certainty: number; match_basis: Record<string, any> | null; observation_count: number
  created_at: string | null; updated_at: string | null
  latest_observation?: ClaimObservation | null; change_types_latest?: string[]; change_type_latest?: string | null
  assessment_observation?: ClaimObservation
  canonical_persistent_claim_id?: string | null; linked_persistent_claim_ids?: string[]
}
export type ClaimTimelineEvent = {
  event_id: string; at: string | null; assessment_id: string; assessment_index: number; observation_id: string
  type: string; title: string; detail: string; observation_basis: string; tier: string
  evidence_id?: string; from_status?: string | null; to_status?: string | null; claim_id?: string | null
  coverage_status?: string; match_result?: string
}
export type EvidenceEvolutionItem = {
  evidence_id: string; event_id: string | null; source_id: string | null; source_name: string | null; source_url: string | null
  first_observed_assessment: string; first_status: string | null
  observations: { observation_id: string; assessment_id: string; assessment_index: number; observed_at: string | null; status: string | null; relationship: string; source_independence: string[] | null; independence_status: string | null; observation_basis: string }[]
  status_changes: { from: string | null; to: string | null; at_assessment_id: string }[]
  no_longer_associated_at: string | null; provenance_reference: Record<string, any>; observation_basis: string
  current_status: string | null; last_observed_assessment_id: string | null
}
export type EvidenceEvolutionResponse = {
  persistent_claim_id: string; entity_id: string; canonical_proposition: string; evidence_timeline: EvidenceEvolutionItem[]
  summary: { evidence_count: number; status_changed_evidence: string[]; newly_added_evidence: string[]; no_longer_associated_evidence: string[]; ever_contradicted_evidence: string[]; ever_verified_evidence: string[] }
  notes: string[]
}
export type PersistentClaimDetail = PersistentClaimSummary & {
  observations: ClaimObservation[]; latest_observation: ClaimObservation | null; evidence_evolution: EvidenceEvolutionItem[]
  timeline: ClaimTimelineEvent[]; resolution_records: ClaimResolutionRecordView[]
  canonical?: ClaimCanonicalInfo
  limitations: string[]
}
export type PersistentClaimListResponse = { items: PersistentClaimSummary[]; total: number; limit: number; offset: number; rules_version: string }
export type ClaimCompareChange = {
  persistent_claim_id: string; claim: string; claim_type: string; dimension: string | null; event_type: string | null
  previous_status: string | null; current_status: string | null; previous_lifecycle: string | null; current_lifecycle: string | null
  change_type: string; change_types: string[]; evidence_changes: ClaimEvidenceChange; new_evidence_ids: string[]; removed_evidence_ids: string[]
  match_result: string; match_certainty: number | null; match_basis: Record<string, any> | null
  coverage_status: string; previous_coverage_status: string | null; first_observed_at: string | null; last_observed_at: string | null
  change_explanation: string; rules_applied: string[]; limitations: string[]
}
export type ClaimCompareResponse = {
  entity_id: string; label: string; data_nature: string
  previous_assessment: ChangeSnapshotMeta & { context_status?: string }; current_assessment: ChangeSnapshotMeta & { context_status?: string }
  risk_change: { previous_score: number | null; current_score: number | null; absolute_change: number | null; change_direction: string; weights_changed: boolean; risk_score_changed: boolean; basis: string }
  claims_summary: Record<string, number>; changes: ClaimCompareChange[]
  new_claims: string[]; continuing_claims: string[]; not_observed_claim_ids: string[]; uncertain_match_claim_ids: string[]
  evidence_summary: { new: (string | { evidence_id: string; from: string | null; to: string | null })[]; removed: string[]; status_changed: { evidence_id: string; from: string | null; to: string | null }[]; contradiction_added: string[]; contradiction_removed: string[]; conflict_resolved: string[] }
  coverage: { previous: { context_status: string; evidence_state_basis: string }; current: { context_status: string; evidence_state_basis: string }; differences: string[] }
  substantive_intelligence_change: boolean; risk_score_unchanged_but_claims_changed: boolean
  independence_note: string; rules_version: string; limitations: string[]
  no_previous_assessment?: boolean; message?: string; assessment?: ChangeSnapshotMeta
}
export type LifecycleOverviewResponse = {
  entity_id: string; label: string; data_nature: string; assessment: ChangeSnapshotMeta & { context_status?: string }
  previous_assessment_id: string | null; has_comparison: boolean
  summary: {
    total_persistent_claims: number; observed_now: number; not_observed_now: number; new_claims: number; continuing_claims: number
    status_changes: number; newly_supported: number; newly_contradicted: number; resolved: number; inactive: number
    uncertain_or_insufficient_coverage: number; conflict_resolved: number; contradiction_added: number; uncertain_matches: number
    evidence_changed_claims: number; by_lifecycle: Record<string, number>; by_verification: Record<string, number>
  }
  empty: boolean; independence_note: string; rules_version: string
}
export type ClaimLongitudinalResponse = {
  entity_id: string; label: string; data_nature: string; persistent_claim_id: string | null
  persistent_claims: PersistentClaimSummary[]
  assessments: { index: number; assessment_id: string; risk_score: number | null; risk_level: string; created_at: string | null; context_status: string; observations: ClaimObservation[]; observation_count: number }[]
}
export type ClaimEvolutionExplanationFields = { summary: string; claim_changes: string[]; evidence_evolution: string[]; risk_score_independence: string[]; unresolved_or_uncertain: string[]; open_questions: string[] }
export type ClaimEvolutionExplanationResponse = {
  entity_id: string; label: string; data_nature: string
  scope: { type: string; persistent_claim_id?: string; previous_assessment_id?: string; current_assessment_id?: string }
  generation_mode: string; explanation: ClaimEvolutionExplanationFields
  citations: { persistent_claim_ids: string[]; claim_ids: string[]; assessment_ids: string[]; event_ids: string[]; evidence_ids: string[]; observation_ids: string[]; source_ids: string[] }
  grounding: { valid: boolean; checks: { name: string; passed: boolean; detail: string }[]; checked_ids: string[]; unknown_ids: string[]; out_of_scope_ids: string[]; numbers_checked: number; ungrounded_numbers: string[]; invalid_statuses: string[] }
  fallback_reason?: string; rejected_citations?: string[]; rejected_numbers?: string[]; rejected_statuses?: string[]
}

// --- Phase 13D — Claim Lifecycle Operations & Management (Agent 5) ---
export type ClaimSyncTask = { task_id: string; entity_id: string; assessment_id: string; trigger: string; status: string; started_at: string | null; completed_at: string | null; last_error: string | null; retry_count: number; observation_count: number; created_at: string | null; updated_at: string | null }
export type ClaimSyncTaskListResponse = { items: ClaimSyncTask[]; total: number; limit: number; offset: number }
export type ClaimSyncStatusResponse = { entity_id: string | null; summary: { PENDING: number; PROCESSING: number; COMPLETED: number; FAILED: number; total: number }; last_success: ClaimSyncTask | null; pending_tasks: ClaimSyncTask[]; failed_tasks: ClaimSyncTask[]; recent_tasks: ClaimSyncTask[]; auto_retry_limit: number; note: string }
export type ResolutionEvidenceRef = { evidence_id: string; exists: boolean; verification_status: string | null; source_url: string | null }
export type ClaimResolutionRecordView = {
  record_id: string; persistent_claim_id: string; entity_id: string; resolution_type: string; resolution_reason: string
  resolution_description: string; resolution_note: string; verification_notes: string | null; resolution_date: string | null
  basis: string; evidence_ids: string[]; status: string; effective_from_assessment_id: string | null
  effective_assessment_id: string | null; lifecycle_result: string; future_effective: boolean; assessment_id: string
  recorded_by: string | null; recorded_at: string | null
  supporting_evidence?: ResolutionEvidenceRef[]; claim?: string | null; entity_label?: string; current_claim_lifecycle?: string | null; data_nature?: string
}
export type ClaimResolutionListResponse = { persistent_claim_id: string; entity_id: string; current_lifecycle_status: string; resolutions: ClaimResolutionRecordView[]; total: number; note?: string }
export type ResolutionCreateBody = { assessment_id?: string | null; resolution_type: string; resolution_reason: string; resolution_description?: string; verification_notes?: string; resolution_date?: string; evidence_ids?: string[]; recorded_by?: string }
export type CanonicalLinkInfo = { link_id: string; canonical_persistent_claim_id: string; linked_persistent_claim_id: string; review_id: string; created_at: string | null; created_by?: string | null }
export type ClaimCanonicalLinkRow = { persistent_claim_id: string; canonical_proposition: string | null; current_lifecycle_status: string | null; link_id?: string; review_id?: string }
export type ClaimCanonicalInfo = { canonical_persistent_claim_id: string | null; linked_persistent_claim_ids: string[]; linked_claims: ClaimCanonicalLinkRow[]; note: string }
export type ClaimMatchBasisFeature = { persistent_claim_id: string; score: number; proposition_similarity: number; event_type_match: boolean; dimension_match: boolean; evidence_overlap: number; event_time_match: boolean }
export type ClaimMatchReviewRecord = {
  review_id: string; entity_id: string; entity_label: string; data_nature: string
  candidate_persistent_claim_id: string; target_persistent_claim_id: string; candidate_persistent_claim_ids: string[]
  observation_id: string; match_result: string; match_certainty: number | null; proposition_similarity: number | null
  match_basis: Record<string, any>; candidate_claim: string | null; target_claim: string | null
  risk_dimension: string | null; event_type: string | null; candidate_event_ids: string[]; candidate_evidence_ids: string[]
  candidate_lifecycle: string | null; target_lifecycle: string | null; related_evidence: string[]
  status: string; decision_reason: string | null; reviewed_by: string | null; reviewed_at: string | null; created_at: string | null
  canonical_link: CanonicalLinkInfo | null
}
export type ClaimMatchReviewComparison = {
  candidate: PersistentClaimDetail | null; target: PersistentClaimDetail | null
  features: {
    proposition_similarity: number | null; event_type_match: boolean; dimension_match: boolean; evidence_overlap: number
    time_consistency: { candidate_event_times: string[]; target_event_times: string[]; same_event_time: boolean; within_2_days: boolean; note: string }
    stable_event_id_match: boolean; rules: string[]; note: string | null; feature_rows: ClaimMatchBasisFeature[]
  }
  decision_options: string[]; note: string
}
export type ClaimMatchReviewDetail = ClaimMatchReviewRecord & { comparison: ClaimMatchReviewComparison }
export type ClaimMatchReviewListResponse = { items: ClaimMatchReviewRecord[]; total: number; limit: number; offset: number }
export type ClaimMatchReviewDecisionBody = { decision: 'CONFIRM_MATCH' | 'KEEP_SEPARATE'; reason: string; target_persistent_claim_id?: string; reviewed_by?: string }
export type OperationsKpis = { pending_verification: number; partially_supported: number; possible_match_reviews: number; uncertain_matches: number; pending_match_reviews: number; pending_resolutions: number; effective_resolutions: number; manual_verification_resolutions: number; inactive_claims: number; failed_sync_tasks: number; pending_sync_tasks: number; completed_sync_tasks: number; persistent_claims_total: number }
export type RecentLifecycleChange = { observation_id: string; persistent_claim_id: string; claim: string | null; entity_id: string; entity_label: string; assessment_id: string; observed_at: string | null; verification_status: string | null; lifecycle_status_before: string | null; lifecycle_status_after: string; observation_result: string; lifecycle_transition: string | null; change_types: string[]; change_explanation: string | null }
export type OperationsOverviewResponse = { entity_id: string | null; kpis: OperationsKpis; last_successful_sync: ClaimSyncTask | null; recent_lifecycle_changes: RecentLifecycleChange[]; empty: boolean; rules_version: string; note: string }
export type PendingVerificationItem = { persistent_claim_id: string; claim: string | null; entity_id: string; entity_label: string; data_nature: string; risk_dimension: string | null; event_type: string | null; verification_status: string; lifecycle_status: string; latest_assessment_id: string; latest_observation_id: string; pending_evidence_ids: string[]; evidence_ids: string[]; last_observed_at: string | null; observation_basis: string; match_result: string }
export type PendingVerificationResponse = { items: PendingVerificationItem[]; total: number; limit: number; offset: number; note: string }
export type PendingResolutionResponse = { pending: ClaimResolutionRecordView[]; effective: ClaimResolutionRecordView[]; manual_verification: ClaimResolutionRecordView[]; summary: { pending: number; effective: number; manual_verification: number }; note: string }
export type InactiveClaimItem = { persistent_claim_id: string; claim: string | null; entity_id: string; entity_label: string; data_nature: string; risk_dimension: string | null; event_type: string | null; current_lifecycle_status: string; last_observed_at: string | null; last_observed_assessment_id: string | null; last_observed_verification_status: string | null; consecutive_covered_not_observed: number; coverage_status: string | null; last_observation_assessment_id: string | null; inactive_since_assessment_id: string | null; rule: string; inactive_rule: string; historical_evidence: any[]; note: string }
export type InactiveClaimsResponse = { items: InactiveClaimItem[]; total: number; limit: number; offset: number; note: string }
export type HypotheticalOperationsSeedResponse = { entities: { entity_id: string; label: string; data_nature: string; snapshots: { index: number; snapshot_id: string; risk_score: number | null }[]; purpose: string }[]; note: string }
