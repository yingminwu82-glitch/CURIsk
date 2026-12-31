import type { AIReport, Analysis, ClaimMatchReviewDecisionBody, ClaimMatchReviewDetail, ClaimMatchReviewListResponse, ClaimResolutionListResponse, ClaimResolutionRecordView, ClaimSyncStatusResponse, ClaimSyncTask, ClaimSyncTaskListResponse, HypotheticalOperationsSeedResponse, InactiveClaimsResponse, OperationsOverviewResponse, PendingResolutionResponse, PendingVerificationResponse, ResolutionCreateBody, AssessmentSnapshot, AuditTrail, AuditTrailsResponse, ChangeEntity, ChatContextType, ChatMessage, ChatReply, ClaimCompareResponse, ClaimEvolutionExplanationResponse, ClaimsResponse, CorporateAssessment, EvidenceEvolutionResponse, EvidenceExplanationResponse, EvidenceGapsResponse, EvidenceGraph, EvidenceQualityResponse, ExecutionStep, LifecycleOverviewResponse, MonitorAlert, MonitorDocument, MonitorEvent, MonitorEvidence, MonitorFeed, MonitorRule, MonitorRunSummary, MonitorStatus, MonitorTarget, OrchestratorOverview, OrchestratorTask, OrchestratorTaskSummary, HumanReview, PersistentClaimDetail, PersistentClaimListResponse, ProviderStatus, RiskCase, RiskChangeComparison, RiskChangeExplanationResponse, RiskChangePairs, RiskClaim, RiskProfile, ClaimLongitudinalResponse, ClaimTimelineEvent } from '../types'

const request = async <T,>(path: string, init?: RequestInit): Promise<T> => {
  const response = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })
  if (!response.ok) { const body=await response.json(); const detail=body.detail; throw new Error(typeof detail==='string'?detail:detail?.message??`Request failed (${response.status})`) }
  return response.json()
}

export const api = {
  health: () => request<{status: string; service: string}>('/api/health'),
  profiles: () => request<RiskProfile[]>('/api/risk-profiles'),
  updateProfile: (profile: RiskProfile) => request<RiskProfile>(`/api/risk-profiles/${profile.id}`, {method:'PUT', body:JSON.stringify(profile)}),
  analyze: (body: Record<string, unknown>) => request<Analysis>('/api/analyze', {method:'POST', body:JSON.stringify(body)}),
  transactions: () => request<Record<string, unknown>[]>('/api/transactions'),
  providerStatus: () => request<ProviderStatus[]>('/api/providers/status'),
  aiReport: (id:number) => request<AIReport>(`/api/ai/report/${id}`),
  generateAIReport: (id:number,regenerate=false) => request<AIReport>(`/api/ai/report/${id}`,{method:'POST',body:JSON.stringify({regenerate})}),
  chat: (id:number,question:string,session_id:number|null,context_type:ChatContextType='report') => request<ChatReply>(`/api/ai/chat/${id}`,{method:'POST',body:JSON.stringify({question,session_id,context_type})}),
  chatHistory: (id:number,sessionId:number) => request<{analysis_id:number;session_id:number;messages:ChatMessage[]}>(`/api/ai/chat/${id}/${sessionId}`),
  clearChat: (id:number,sessionId:number) => request<{status:string}>(`/api/ai/chat/${id}/${sessionId}`,{method:'DELETE'}),
  demoAssessment: () => request<CorporateAssessment>('/api/corporate/demo', {method:'POST'}),
  latestCorporate: (entityId:string) => request<CorporateAssessment>(`/api/corporate/entities/${encodeURIComponent(entityId)}/latest`),
  assessCorporate: (entityId:string, body:{weights:Record<string,number>; dimension_scores:Record<string, number|null>}) => request<CorporateAssessment>(`/api/corporate/entities/${entityId}/assess`, {method:'POST', body:JSON.stringify(body)}),
  corporateHistory: (entityId:string) => request<AssessmentSnapshot[]>(`/api/corporate/entities/${entityId}/history`),
  corporateEntities: () => request<ChangeEntity[]>('/api/corporate/entities'),
  corporateRiskChanges: (entityId:string) => request<RiskChangePairs>(`/api/corporate/entities/${encodeURIComponent(entityId)}/risk-changes`),
  corporateRiskChangeCompare: (entityId:string, previousSnapshotId?:string|null, currentSnapshotId?:string|null) => {
    const q = new URLSearchParams()
    if (previousSnapshotId) q.set('previous_snapshot_id', previousSnapshotId)
    if (currentSnapshotId) q.set('current_snapshot_id', currentSnapshotId)
    const qs = q.toString()
    return request<RiskChangeComparison>(`/api/corporate/entities/${encodeURIComponent(entityId)}/risk-changes/compare${qs?`?${qs}`:''}`)
  },
  explainRiskChange: (entityId:string, body:{previous_snapshot_id?:string|null; current_snapshot_id?:string|null}) => request<RiskChangeExplanationResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/risk-changes/explain`, {method:'POST', body:JSON.stringify(body)}),
  seedHypotheticalChange: () => request<{entity_id:string; data_nature:string; snapshots:{snapshot_id:string; label:string; risk_score:number|null}[]; scenarios:{key:string; title:string; previous_snapshot_id:string; current_snapshot_id:string}[]; note:string}>('/api/corporate/demo/hypothetical-change', {method:'POST'}),
  evidenceGraph: (entityId:string, params?:{assessment_id?:string; dimension?:string; evidence_status?:string; claim_id?:string}) => {
    const q = new URLSearchParams()
    if (params?.assessment_id) q.set('assessment_id', params.assessment_id)
    if (params?.dimension) q.set('dimension', params.dimension)
    if (params?.evidence_status) q.set('evidence_status', params.evidence_status)
    if (params?.claim_id) q.set('claim_id', params.claim_id)
    const qs = q.toString()
    return request<EvidenceGraph>(`/api/corporate/entities/${encodeURIComponent(entityId)}/evidence-graph${qs?`?${qs}`:''}`)
  },
  corporateClaims: (entityId:string, assessmentId?:string|null) => request<ClaimsResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/claims${assessmentId?`?assessment_id=${encodeURIComponent(assessmentId)}`:''}`),
  corporateClaimDetail: (entityId:string, claimId:string, assessmentId?:string|null) => request<RiskClaim>(`/api/corporate/entities/${encodeURIComponent(entityId)}/claims/${encodeURIComponent(claimId)}${assessmentId?`?assessment_id=${encodeURIComponent(assessmentId)}`:''}`),
  evidenceQuality: (entityId:string, assessmentId?:string|null) => request<EvidenceQualityResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/evidence-quality${assessmentId?`?assessment_id=${encodeURIComponent(assessmentId)}`:''}`),
  evidenceGaps: (entityId:string, assessmentId?:string|null) => request<EvidenceGapsResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/evidence-gaps${assessmentId?`?assessment_id=${encodeURIComponent(assessmentId)}`:''}`),
  auditTrails: (entityId:string) => request<AuditTrailsResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/audit-trails`),
  auditTrail: (entityId:string, snapshotId:string) => request<AuditTrail>(`/api/corporate/entities/${encodeURIComponent(entityId)}/audit-trail/${encodeURIComponent(snapshotId)}`),
  explainEvidence: (entityId:string, body:{assessment_id?:string|null; claim_id?:string|null}) => request<EvidenceExplanationResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/evidence-explain`, {method:'POST', body:JSON.stringify(body)}),
  claimSync: (entityId:string) => request<{entity_id:string; assessments_total:number; processed_now:string[]; already_processed:number}>('/api/corporate/claims/persistent/sync', {method:'POST', body:JSON.stringify({entity_id: entityId})}),
  persistentClaims: (params?:{entity_id?:string; lifecycle_status?:string; dimension?:string; change_type?:string; assessment_id?:string; limit?:number; offset?:number}) => {
    const q = new URLSearchParams()
    if (params?.entity_id) q.set('entity_id', params.entity_id)
    if (params?.lifecycle_status) q.set('lifecycle_status', params.lifecycle_status)
    if (params?.dimension) q.set('dimension', params.dimension)
    if (params?.change_type) q.set('change_type', params.change_type)
    if (params?.assessment_id) q.set('assessment_id', params.assessment_id)
    if (params?.limit !== undefined) q.set('limit', String(params.limit))
    if (params?.offset !== undefined) q.set('offset', String(params.offset))
    const qs = q.toString()
    return request<PersistentClaimListResponse>(`/api/corporate/claims/persistent${qs?`?${qs}`:''}`)
  },
  persistentClaimDetail: (claimId:string) => request<PersistentClaimDetail>(`/api/corporate/claims/persistent/${encodeURIComponent(claimId)}`),
  persistentClaimObservations: (claimId:string) => request<{persistent_claim_id:string; entity_id:string; observations: import('../types').ClaimObservation[]}>(`/api/corporate/claims/persistent/${encodeURIComponent(claimId)}/observations`),
  persistentClaimTimeline: (claimId:string) => request<{persistent_claim_id:string; entity_id:string; canonical_proposition:string; current_lifecycle_status:string; events: ClaimTimelineEvent[]; note: string}>(`/api/corporate/claims/persistent/${encodeURIComponent(claimId)}/timeline`),
  persistentClaimEvidenceEvolution: (claimId:string) => request<EvidenceEvolutionResponse>(`/api/corporate/claims/persistent/${encodeURIComponent(claimId)}/evidence-evolution`),
  recordClaimResolution: (claimId:string, body:ResolutionCreateBody) => request<ClaimResolutionRecordView>(`/api/corporate/claims/persistent/${encodeURIComponent(claimId)}/resolutions`, {method:'POST', body:JSON.stringify(body)}),
  claimResolutions: (claimId:string) => request<ClaimResolutionListResponse>(`/api/corporate/claims/persistent/${encodeURIComponent(claimId)}/resolutions`),
  claimSyncTasks: (params?:{entity_id?:string; status?:string; limit?:number; offset?:number}) => {
    const q = new URLSearchParams()
    if (params?.entity_id) q.set('entity_id', params.entity_id)
    if (params?.status) q.set('status', params.status)
    if (params?.limit !== undefined) q.set('limit', String(params.limit))
    if (params?.offset !== undefined) q.set('offset', String(params.offset))
    const qs = q.toString()
    return request<ClaimSyncTaskListResponse>(`/api/corporate/claims/sync/tasks${qs?`?${qs}`:''}`)
  },
  claimSyncTask: (taskId:string) => request<ClaimSyncTask>(`/api/corporate/claims/sync/tasks/${encodeURIComponent(taskId)}`),
  retryClaimSyncTask: (taskId:string) => request<ClaimSyncTask>(`/api/corporate/claims/sync/tasks/${encodeURIComponent(taskId)}/retry`, {method:'POST'}),
  claimSyncStatus: (entityId?:string) => request<ClaimSyncStatusResponse>(`/api/corporate/claims/operations/sync-status${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  claimMatchReviews: (params?:{status?:string; entity_id?:string; match_result?:string; limit?:number; offset?:number}) => {
    const q = new URLSearchParams()
    if (params?.status) q.set('status', params.status)
    if (params?.entity_id) q.set('entity_id', params.entity_id)
    if (params?.match_result) q.set('match_result', params.match_result)
    if (params?.limit !== undefined) q.set('limit', String(params.limit))
    if (params?.offset !== undefined) q.set('offset', String(params.offset))
    const qs = q.toString()
    return request<ClaimMatchReviewListResponse>(`/api/corporate/claims/match-reviews${qs?`?${qs}`:''}`)
  },
  claimMatchReview: (reviewId:string) => request<ClaimMatchReviewDetail>(`/api/corporate/claims/match-reviews/${encodeURIComponent(reviewId)}`),
  decideClaimMatchReview: (reviewId:string, body:ClaimMatchReviewDecisionBody) => request<ClaimMatchReviewDetail>(`/api/corporate/claims/match-reviews/${encodeURIComponent(reviewId)}/decision`, {method:'POST', body:JSON.stringify(body)}),
  claimOperationsOverview: (entityId?:string) => request<OperationsOverviewResponse>(`/api/corporate/claims/operations/overview${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  claimPendingVerification: (entityId?:string) => request<PendingVerificationResponse>(`/api/corporate/claims/operations/pending-verification${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  claimPendingResolution: (entityId?:string) => request<PendingResolutionResponse>(`/api/corporate/claims/operations/pending-resolution${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  claimInactiveClaims: (entityId?:string) => request<InactiveClaimsResponse>(`/api/corporate/claims/operations/inactive${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  seedHypotheticalOperations: () => request<HypotheticalOperationsSeedResponse>('/api/corporate/demo/hypothetical-operations', {method:'POST'}),
  claimChanges: (entityId:string, assessmentId?:string|null) => request<ClaimCompareResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/claim-changes${assessmentId?`?assessment_id=${encodeURIComponent(assessmentId)}`:''}`),
  claimCompare: (entityId:string, previousAssessmentId?:string|null, currentAssessmentId?:string|null) => {
    const q = new URLSearchParams()
    if (previousAssessmentId) q.set('previous_assessment_id', previousAssessmentId)
    if (currentAssessmentId) q.set('current_assessment_id', currentAssessmentId)
    const qs = q.toString()
    return request<ClaimCompareResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/claim-compare${qs?`?${qs}`:''}`)
  },
  claimLifecycleOverview: (entityId:string, assessmentId?:string|null) => request<LifecycleOverviewResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/claim-lifecycle-overview${assessmentId?`?assessment_id=${encodeURIComponent(assessmentId)}`:''}`),
  claimLongitudinal: (entityId:string, persistentClaimId?:string|null) => request<ClaimLongitudinalResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/claim-longitudinal${persistentClaimId?`?persistent_claim_id=${encodeURIComponent(persistentClaimId)}`:''}`),
  explainClaimEvolution: (entityId:string, body:{previous_assessment_id?:string|null; current_assessment_id?:string|null; persistent_claim_id?:string|null; assessment_id?:string|null}) => request<ClaimEvolutionExplanationResponse>(`/api/corporate/entities/${encodeURIComponent(entityId)}/claim-evolution-explain`, {method:'POST', body:JSON.stringify(body)}),
  seedHypotheticalClaims: () => request<{entities:{entity_id:string; snapshots:{snapshot_id:string; risk_score:number|null}[]}[]; note:string}>('/api/corporate/demo/hypothetical-claims', {method:'POST'}),
  monitorStatus: () => request<MonitorStatus>('/api/monitor/status'),
  monitorTargets: () => request<MonitorTarget[]>('/api/monitor/targets'),
  createTarget: (body:{company_name:string; aliases?:string[]; keywords?:string[]; industry?:string}) => request<MonitorTarget>('/api/monitor/targets', {method:'POST', body:JSON.stringify(body)}),
  deleteTarget: (entityId:string) => request<{deleted:string}>(`/api/monitor/targets/${entityId}`, {method:'DELETE'}),
  monitorFeeds: () => request<MonitorFeed[]>('/api/monitor/feeds'),
  monitorRuns: (entityId?:string) => request<import('../types').MonitorRun[]>(`/api/monitor/runs${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  runTarget: (entityId:string) => request<MonitorRunSummary>(`/api/monitor/targets/${entityId}/run`, {method:'POST'}),
  monitorDocuments: (entityId?:string) => request<MonitorDocument[]>(`/api/monitor/documents${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  updateDocumentMatch: (documentId:string, match_status:string) => request<MonitorDocument>(`/api/monitor/documents/${documentId}/match`, {method:'PATCH', body:JSON.stringify({match_status})}),
  monitorEvents: (entityId?:string) => request<MonitorEvent[]>(`/api/monitor/events${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  monitorEvidence: (entityId?:string) => request<MonitorEvidence[]>(`/api/monitor/evidence${entityId?`?entity_id=${encodeURIComponent(entityId)}`:''}`),
  monitorAlerts: (status?:string) => request<MonitorAlert[]>(`/api/monitor/alerts${status?`?status=${status}`:''}`),
  updateAlert: (alertId:string, status:string) => request<MonitorAlert>(`/api/monitor/alerts/${alertId}`, {method:'PATCH', body:JSON.stringify({status})}),
  monitorRules: () => request<MonitorRule[]>('/api/monitor/rules'),
  createRule: (body:{name:string; rule_type:string; threshold?:number|null}) => request<MonitorRule>('/api/monitor/rules', {method:'POST', body:JSON.stringify(body)}),
  toggleRule: (ruleId:string, enabled:boolean) => request<MonitorRule>(`/api/monitor/rules/${ruleId}`, {method:'PATCH', body:JSON.stringify({enabled})}),
  orchestratorOverview: () => request<OrchestratorOverview>('/api/orchestrator/overview'),
  orchestratorTasks: () => request<OrchestratorTaskSummary[]>('/api/orchestrator/tasks'),
  createOrchestratorTask: (body:{goal:string; company_name?:string; entity_id?:string}) => request<OrchestratorTask>('/api/orchestrator/tasks', {method:'POST', body:JSON.stringify(body)}),
  orchestratorTask: (taskId:string) => request<OrchestratorTask>(`/api/orchestrator/tasks/${taskId}`),
  resumeOrchestratorTask: (taskId:string) => request<OrchestratorTask>(`/api/orchestrator/tasks/${taskId}/resume`, {method:'POST'}),
  orchestratorTrace: (taskId?:string) => request<ExecutionStep[]>(`/api/orchestrator/trace${taskId?`?task_id=${encodeURIComponent(taskId)}`:''}`),
  orchestratorReviews: (params?:{status?:string; task_id?:string; review_type?:string}) => {
    const q = new URLSearchParams()
    if (params?.status) q.set('status', params.status)
    if (params?.task_id) q.set('task_id', params.task_id)
    if (params?.review_type) q.set('review_type', params.review_type)
    const qs = q.toString()
    return request<HumanReview[]>(`/api/orchestrator/reviews${qs?`?${qs}`:''}`)
  },
  updateReview: (reviewId:string, body:{status:string; notes?:string|null}) => request<HumanReview>(`/api/orchestrator/reviews/${reviewId}`, {method:'PATCH', body:JSON.stringify(body)}),
  orchestratorCases: (status?:string) => request<RiskCase[]>(`/api/orchestrator/cases${status?`?status=${status}`:''}`),
  updateCase: (caseId:string, body:{status?:string; owner?:string; note?:string; resolution?:string}) => request<RiskCase>(`/api/orchestrator/cases/${caseId}`, {method:'PATCH', body:JSON.stringify(body)}),
}
