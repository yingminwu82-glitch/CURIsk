import type {
  A6Alert, A6AlertClusterDetail, A6AlertEvent, A6AlertListResponse, A6AlertRule, A6Case, A6CaseClustersResponse, A6ClusterBackfillResult,
  A6ClusterDryRunResult, A6ClusterEscalationHistory, A6ClusterEscalationResult, A6ClusterEscalationStatus,
  A6ClusterEvaluationResult, A6ClusterListResponse, A6ClusterRule, A6ClusterRulesResponse, A6Dashboard, A6EntityOverview,
  A6EntityRelationship, A6EntityRelationshipGraph, A6EntityRelationshipListResponse, A6EvaluateResult, A6ExposureContext,
  A6ExposureNetwork, A6Facility, A6HypotheticalSeedResult, A6Impact, A6ListResponse, A6RiskContribution, A6Scenario,
  A6ScenarioCompareResponse, A6ScenarioComparisonRow, A6ScenarioRunListResponse, A6SensitivityAnalysisResponse,
  A6SimilarAlertsResponse, A6StressTestResponse, A6Transaction,
} from '../types/agent6'

const request = async <T,>(path: string, init?: RequestInit): Promise<T> => {
  const response = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })
  if (!response.ok) {
    let detail: any = undefined
    try { detail = (await response.json()).detail } catch { /* ignore */ }
    const msg = typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map((d: any) => `${(d.loc ?? []).join('.')}: ${d.msg}`).join('; ') : detail?.message ?? `Request failed (${response.status})`
    throw new Error(msg)
  }
  return response.json()
}

const enc = encodeURIComponent
const json = (body: unknown) => JSON.stringify(body ?? {})

export interface A6ScenarioListResponse {
  items?: A6Scenario[]
  total: number
  comparison: A6ScenarioComparisonRow[]
  note?: string
}

export interface A6AlertQuery { entity_id?: string; status?: string; severity?: string; priority?: string; q?: string; limit?: number }
export interface A6CaseQuery { entity_id?: string; status?: string; assigned_to?: string; overdue?: boolean; alert_id?: string }
export interface A6ClusterQuery {
  entity_id?: string
  status?: string
  rule_id?: string
  severity?: string
  q?: string
  from_date?: string
  to_date?: string
  sort?: string
  limit?: number
  offset?: number
}

export const agent6Api = {
  // overview & entities
  overview: (entityId?: string, opts?: { range?: string; startDate?: string; endDate?: string }) => {
    const q = new URLSearchParams()
    if (entityId) q.set('entity_id', entityId)
    if (opts?.range) q.set('range', opts.range)
    if (opts?.startDate) q.set('start_date', opts.startDate)
    if (opts?.endDate) q.set('end_date', opts.endDate)
    const qs = q.toString()
    return request<A6Dashboard>(`/api/agent6/overview${qs ? `?${qs}` : ''}`)
  },
  entities: () => request<A6ListResponse<A6EntityOverview>>('/api/agent6/entities'),

  // Module 1 — relationship & exposure
  relationship: (entityId: string) => request<A6ExposureContext>(`/api/agent6/entities/${enc(entityId)}/relationship`),
  saveRelationship: (entityId: string, body: Record<string, unknown>) => request<A6ExposureContext>(`/api/agent6/entities/${enc(entityId)}/relationship`, { method: 'PUT', body: json(body) }),
  addFacility: (entityId: string, body: Record<string, unknown>) => request<A6Facility>(`/api/agent6/entities/${enc(entityId)}/facilities`, { method: 'POST', body: json(body) }),
  updateFacility: (facilityId: string, body: Record<string, unknown>) => request<A6Facility>(`/api/agent6/facilities/${enc(facilityId)}`, { method: 'PATCH', body: json(body) }),
  deleteFacility: (facilityId: string) => request<{ deleted: string }>(`/api/agent6/facilities/${enc(facilityId)}`, { method: 'DELETE' }),
  addTransaction: (entityId: string, body: Record<string, unknown>) => request<A6Transaction>(`/api/agent6/entities/${enc(entityId)}/transactions`, { method: 'POST', body: json(body) }),
  deleteTransaction: (relationshipId: string) => request<{ deleted: string }>(`/api/agent6/transactions/${enc(relationshipId)}`, { method: 'DELETE' }),

  // Module 1 — Wave 2A related-entity relationship network
  entityRelationships: (entityId: string, asOf?: string) => request<A6EntityRelationshipListResponse>(`/api/agent6/entities/${enc(entityId)}/relationships${asOf ? `?as_of=${enc(asOf)}` : ''}`),
  addEntityRelationship: (entityId: string, body: Record<string, unknown>) => request<A6EntityRelationship>(`/api/agent6/entities/${enc(entityId)}/relationships`, { method: 'POST', body: json(body) }),
  updateEntityRelationship: (relationshipId: string, body: Record<string, unknown>) => request<A6EntityRelationship>(`/api/agent6/relationships/${enc(relationshipId)}`, { method: 'PATCH', body: json(body) }),
  deleteEntityRelationship: (relationshipId: string) => request<{ deleted: string }>(`/api/agent6/relationships/${enc(relationshipId)}`, { method: 'DELETE' }),
  relationshipGraph: (entityId: string, opts: { depth?: number; types?: string; basis?: string; minConfidence?: string; asOf?: string } = {}) => {
    const q = new URLSearchParams()
    if (opts.depth !== undefined) q.set('depth', String(opts.depth))
    if (opts.types) q.set('types', opts.types)
    if (opts.basis) q.set('basis', opts.basis)
    if (opts.minConfidence) q.set('min_confidence', opts.minConfidence)
    if (opts.asOf) q.set('as_of', opts.asOf)
    const qs = q.toString()
    return request<A6EntityRelationshipGraph>(`/api/agent6/entities/${enc(entityId)}/relationship-graph${qs ? `?${qs}` : ''}`)
  },
  exposureNetwork: (entityId: string, opts: { depth?: number; types?: string; basis?: string; minConfidence?: string; asOf?: string } = {}) => {
    const q = new URLSearchParams()
    if (opts.depth !== undefined) q.set('depth', String(opts.depth))
    if (opts.types) q.set('types', opts.types)
    if (opts.basis) q.set('basis', opts.basis)
    if (opts.minConfidence) q.set('min_confidence', opts.minConfidence)
    if (opts.asOf) q.set('as_of', opts.asOf)
    const qs = q.toString()
    return request<A6ExposureNetwork>(`/api/agent6/entities/${enc(entityId)}/exposure-network${qs ? `?${qs}` : ''}`)
  },

  // Module 2 — impact assessment
  generateImpact: (entityId: string, body: { assessment_snapshot_id?: string | null; actor?: string | null } = {}) => request<A6Impact>(`/api/agent6/entities/${enc(entityId)}/impact-assessments`, { method: 'POST', body: json(body) }),
  impactAssessments: (entityId?: string) => request<A6ListResponse<A6Impact>>(`/api/agent6/impact-assessments${entityId ? `?entity_id=${enc(entityId)}` : ''}`),
  impactAssessment: (impactId: string) => request<A6Impact>(`/api/agent6/impact-assessments/${enc(impactId)}`),
  riskContribution: (entityId: string, opts: { depth?: number; types?: string; basis?: string; minConfidence?: string; asOf?: string; eventTypes?: string; eventWindowDays?: number } = {}) => {
    const q = new URLSearchParams()
    if (opts.depth !== undefined) q.set('depth', String(opts.depth))
    if (opts.types) q.set('types', opts.types)
    if (opts.basis) q.set('basis', opts.basis)
    if (opts.minConfidence) q.set('min_confidence', opts.minConfidence)
    if (opts.asOf) q.set('as_of', opts.asOf)
    if (opts.eventTypes) q.set('event_types', opts.eventTypes)
    if (opts.eventWindowDays !== undefined) q.set('event_window_days', String(opts.eventWindowDays))
    const qs = q.toString()
    return request<A6RiskContribution>(`/api/agent6/entities/${enc(entityId)}/risk-contribution${qs ? `?${qs}` : ''}`)
  },

  // Module 3 — scenarios
  scenarios: (entityId: string) => request<A6ScenarioListResponse>(`/api/agent6/entities/${enc(entityId)}/scenarios`),
  createScenario: (entityId: string, body: Record<string, unknown>) => request<A6Scenario>(`/api/agent6/entities/${enc(entityId)}/scenarios`, { method: 'POST', body: json(body) }),
  scenario: (scenarioId: string) => request<A6Scenario>(`/api/agent6/scenarios/${enc(scenarioId)}`),
  deleteScenario: (scenarioId: string) => request<{ deleted: string }>(`/api/agent6/scenarios/${enc(scenarioId)}`, { method: 'DELETE' }),
  updateScenario: (scenarioId: string, body: Record<string, unknown>) => request<A6Scenario>(`/api/agent6/scenarios/${enc(scenarioId)}`, { method: 'PATCH', body: json(body) }),
  duplicateScenario: (scenarioId: string, body: { name?: string | null; actor?: string | null } = {}) => request<A6Scenario>(`/api/agent6/scenarios/${enc(scenarioId)}/duplicate`, { method: 'POST', body: json(body) }),
  runScenario: (scenarioId: string, body: Record<string, unknown> = {}) => request<{ scenario: A6Scenario; run: any }>(`/api/agent6/scenarios/${enc(scenarioId)}/run`, { method: 'POST', body: json(body) }),
  scenarioRuns: (scenarioId: string) => request<A6ScenarioRunListResponse>(`/api/agent6/scenarios/${enc(scenarioId)}/runs`),
  scenarioSensitivity: (entityId: string, body: Record<string, unknown>) => request<Record<string, any>>(`/api/agent6/entities/${enc(entityId)}/scenarios/sensitivity`, { method: 'POST', body: json(body) }),
  stressTestScenarios: (entityId: string, body: Record<string, unknown> = {}) => request<A6StressTestResponse>(`/api/agent6/entities/${enc(entityId)}/scenarios/stress-test`, { method: 'POST', body: json(body) }),
  sensitivityAnalysis: (entityId: string, body: Record<string, unknown> = {}) => request<A6SensitivityAnalysisResponse>(`/api/agent6/entities/${enc(entityId)}/scenarios/sensitivity-analysis`, { method: 'POST', body: json(body) }),
  compareScenarios: (entityId: string, scenarioIds: string[]) => request<A6ScenarioCompareResponse>(`/api/agent6/entities/${enc(entityId)}/scenarios/compare`, { method: 'POST', body: json({ scenario_ids: scenarioIds }) }),

  // Module 4 — prioritisation & alerts
  alertRules: () => request<A6ListResponse<A6AlertRule>>('/api/agent6/alert-rules'),
  updateAlertRule: (ruleId: string, body: Record<string, unknown>) => request<A6AlertRule>(`/api/agent6/alert-rules/${enc(ruleId)}`, { method: 'PATCH', body: json(body) }),
  evaluateAlerts: (entityId: string, body: { impact_id?: string | null; scenario_id?: string | null; actor?: string | null } = {}) => request<A6EvaluateResult>(`/api/agent6/entities/${enc(entityId)}/alerts/evaluate`, { method: 'POST', body: json(body) }),
  alerts: (query: A6AlertQuery = {}) => {
    const q = new URLSearchParams()
    if (query.entity_id) q.set('entity_id', query.entity_id)
    if (query.status) q.set('status', query.status)
    if (query.severity) q.set('severity', query.severity)
    if (query.priority) q.set('priority', query.priority)
    if (query.q) q.set('q', query.q)
    if (query.limit !== undefined) q.set('limit', String(query.limit))
    const qs = q.toString()
    return request<A6AlertListResponse>(`/api/agent6/alerts${qs ? `?${qs}` : ''}`)
  },
  alert: (alertId: string) => request<A6Alert>(`/api/agent6/alerts/${enc(alertId)}`),
  alertHistory: (alertId: string) => request<{ alert_id: string; events: A6AlertEvent[]; resolution?: Record<string, any> }>(`/api/agent6/alerts/${enc(alertId)}/history`),
  similarAlerts: (alertId: string, opts?: { limit?: number; includeContextual?: boolean }) => {
    const q = new URLSearchParams()
    if (opts?.limit !== undefined) q.set('limit', String(opts.limit))
    if (opts?.includeContextual !== undefined) q.set('include_contextual_matches', String(opts.includeContextual))
    const qs = q.toString()
    return request<A6SimilarAlertsResponse>(`/api/agent6/alerts/${enc(alertId)}/similar${qs ? `?${qs}` : ''}`)
  },
  transitionAlert: (alertId: string, body: { action: string; note?: string | null; actor?: string | null; resolution_summary?: string | null; resolution_outcome?: string | null }) => request<A6Alert>(`/api/agent6/alerts/${enc(alertId)}/transitions`, { method: 'POST', body: json(body) }),
  escalateAlert: (alertId: string, body: { reason: string; actor?: string | null }) => request<A6Alert>(`/api/agent6/alerts/${enc(alertId)}/escalate`, { method: 'POST', body: json(body) }),

  // Module 6 — investigation cases
  createCase: (alertId: string, body: Record<string, unknown>) => request<A6Case>(`/api/agent6/alerts/${enc(alertId)}/cases`, { method: 'POST', body: json(body) }),
  cases: (query: A6CaseQuery = {}) => {
    const q = new URLSearchParams()
    if (query.entity_id) q.set('entity_id', query.entity_id)
    if (query.status) q.set('status', query.status)
    if (query.assigned_to) q.set('assigned_to', query.assigned_to)
    if (query.overdue !== undefined) q.set('overdue', String(query.overdue))
    if (query.alert_id) q.set('alert_id', query.alert_id)
    const qs = q.toString()
    return request<A6ListResponse<A6Case>>(`/api/agent6/cases${qs ? `?${qs}` : ''}`)
  },
  caseDetail: (caseId: string) => request<A6Case>(`/api/agent6/cases/${enc(caseId)}`),
  updateCase: (caseId: string, body: Record<string, unknown>) => request<A6Case>(`/api/agent6/cases/${enc(caseId)}`, { method: 'PATCH', body: json(body) }),
  updateChecklistItem: (caseId: string, itemId: string, body: Record<string, unknown>) => request<A6Case>(`/api/agent6/cases/${enc(caseId)}/checklist/${enc(itemId)}`, { method: 'POST', body: json(body) }),
  addCaseNote: (caseId: string, body: { text: string; author?: string | null }) => request<A6Case>(`/api/agent6/cases/${enc(caseId)}/notes`, { method: 'POST', body: json(body) }),
  addCaseEvidence: (caseId: string, body: Record<string, unknown>) => request<A6Case>(`/api/agent6/cases/${enc(caseId)}/evidence`, { method: 'POST', body: json(body) }),
  escalateCase: (caseId: string, body: { reason: string; actor?: string | null }) => request<A6Case>(`/api/agent6/cases/${enc(caseId)}/escalate`, { method: 'POST', body: json(body) }),
  recordCaseOutcome: (caseId: string, body: Record<string, unknown>) => request<A6Case>(`/api/agent6/cases/${enc(caseId)}/outcome`, { method: 'POST', body: json(body) }),

  // Module 4 — alert clustering (A6-03)
  clusterRules: () => request<A6ClusterRulesResponse>('/api/agent6/cluster-rules'),
  createClusterRule: (body: Record<string, unknown>) => request<A6ClusterRule>('/api/agent6/cluster-rules', { method: 'POST', body: json(body) }),
  updateClusterRule: (ruleId: string, body: Record<string, unknown>) => request<A6ClusterRule>(`/api/agent6/cluster-rules/${enc(ruleId)}`, { method: 'PATCH', body: json(body) }),
  dryRunClusterRule: (ruleId: string, body: { entity_id: string; limit?: number }) => request<A6ClusterDryRunResult>(`/api/agent6/cluster-rules/${enc(ruleId)}/dry-run`, { method: 'POST', body: json(body) }),
  backfillClusterRule: (ruleId: string, body: { entity_id: string; actor?: string | null }) => request<A6ClusterBackfillResult>(`/api/agent6/cluster-rules/${enc(ruleId)}/backfill`, { method: 'POST', body: json(body) }),
  evaluateClusters: (entityId: string, body: { actor?: string | null; rule_ids?: string[]; alert_ids?: string[] } = {}) => request<A6ClusterEvaluationResult>(`/api/agent6/entities/${enc(entityId)}/clusters/evaluate`, { method: 'POST', body: json(body) }),
  clusters: (query: A6ClusterQuery = {}) => {
    const q = new URLSearchParams()
    if (query.entity_id) q.set('entity_id', query.entity_id)
    if (query.status) q.set('status', query.status)
    if (query.rule_id) q.set('rule_id', query.rule_id)
    if (query.severity) q.set('severity', query.severity)
    if (query.q) q.set('q', query.q)
    if (query.from_date) q.set('from_date', query.from_date)
    if (query.to_date) q.set('to_date', query.to_date)
    if (query.sort) q.set('sort', query.sort)
    if (query.limit !== undefined) q.set('limit', String(query.limit))
    if (query.offset !== undefined) q.set('offset', String(query.offset))
    const qs = q.toString()
    return request<A6ClusterListResponse>(`/api/agent6/clusters${qs ? `?${qs}` : ''}`)
  },
  clusterDetail: (clusterId: string) => request<A6AlertClusterDetail>(`/api/agent6/clusters/${enc(clusterId)}`),
  clusterMembers: (clusterId: string) => request<{ cluster_id: string; entity_id: string; entity_label: string; items: any[]; total: number; basis: string }>(`/api/agent6/clusters/${enc(clusterId)}/members`),
  clusterGraph: (clusterId: string) => request<{ cluster_id: string; entity_id: string; graph: Record<string, any> }>(`/api/agent6/clusters/${enc(clusterId)}/graph`),
  clusterExplainability: (clusterId: string) => request<Record<string, any>>(`/api/agent6/clusters/${enc(clusterId)}/explainability`),
  closeCluster: (clusterId: string, body: { reason?: string | null; actor?: string | null } = {}) => request<A6AlertClusterDetail>(`/api/agent6/clusters/${enc(clusterId)}/close`, { method: 'POST', body: json(body) }),

  // Module 6 — cluster-to-case escalation (A6-03)
  escalateCluster: (clusterId: string, body: Record<string, unknown>) => request<A6ClusterEscalationResult>(`/api/agent6/clusters/${enc(clusterId)}/escalate`, { method: 'POST', body: json(body) }),
  clusterEscalation: (clusterId: string) => request<A6ClusterEscalationStatus>(`/api/agent6/clusters/${enc(clusterId)}/escalation`),
  clusterEscalationHistory: (clusterId: string) => request<A6ClusterEscalationHistory>(`/api/agent6/clusters/${enc(clusterId)}/escalations`),
  clusterCase: (clusterId: string) => request<{ cluster_id: string; entity_id: string; case: A6Case; association: Record<string, any> }>(`/api/agent6/clusters/${enc(clusterId)}/case`),
  caseClusters: (caseId: string) => request<A6CaseClustersResponse>(`/api/agent6/cases/${enc(caseId)}/clusters`),

  // demo (clearly HYPOTHETICAL)
  seedHypotheticalDemo: () => request<A6HypotheticalSeedResult>('/api/agent6/demo/hypothetical', { method: 'POST' }),
}
