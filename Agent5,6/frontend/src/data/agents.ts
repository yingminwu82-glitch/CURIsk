// CURisk six-Agent metadata. All six agents are implemented:
// Agent 5 (Phase 1-9), Agents 1-4 & 6 (Phase 11 — monitoring pipeline).
export interface AgentMeta {
  number: number
  name: string
  short: string
  status: 'COMPLETED' | 'PENDING'
  inputs: string
  outputs: string
  dependencies: string
  view: string
}

export const AGENTS: AgentMeta[] = [
  { number: 1, name: 'Information Monitoring', short: 'Collect news, announcements and regulatory updates, then monitor changes.', status: 'COMPLETED', inputs: '企业名称/别名/关键词、RSS 信息源', outputs: 'document_id · source · title · published_at · url · content', dependencies: '—', view: 'monitoring' },
  { number: 2, name: 'Entity Intelligence', short: 'Identify companies, resolve entities and map corporate relationships.', status: 'COMPLETED', inputs: '采集文档 + 监测目标（名称/别名）', outputs: 'entity_id · match_status · match_confidence · entity graph', dependencies: 'Agent 1', view: 'entities' },
  { number: 3, name: 'Event Detection', short: 'Extract, classify, deduplicate and track risk events.', status: 'COMPLETED', inputs: '已匹配文档', outputs: 'event_id · entity_id · event_type · dimension_id · event_time · cluster', dependencies: 'Agent 1, 2', view: 'events' },
  { number: 4, name: 'Evidence Verification', short: 'Cross-check sources, assess reliability and identify contradictions.', status: 'COMPLETED', inputs: '风险事件 + 来源文档', outputs: 'evidence_id · verification_status(4态) · reliability · provenance', dependencies: 'Agent 3', view: 'evidence' },
  { number: 5, name: 'Corporate Risk Assessment', short: 'Score six risk dimensions, levels, trends and evidence confidence.', status: 'COMPLETED', inputs: '已验证事件 + 证据（4 态 verification_status）', outputs: 'risk_score · risk_level · dimension_scores · evidence_confidence', dependencies: 'Agent 3, 4', view: 'agent5' },
  { number: 6, name: 'Impact & Alert', short: 'Analyze banking impact, exposure scenarios, alerts and follow-up actions.', status: 'COMPLETED', inputs: 'Agent 5 风险评分/维度/证据置信度（只读）+ 银行关系与敞口数据 + 告警规则', outputs: 'impact_assessment · exposure_scenario · alert_id · priority · recommended_actions · investigation_case', dependencies: 'Agent 5', view: 'agent6' },
]
