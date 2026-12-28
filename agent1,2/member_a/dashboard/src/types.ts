export interface ApiError {
  code: string;
  message: string;
  source_id?: string | null;
  retryable?: boolean;
  details?: Record<string, unknown> | null;
}

export interface ApiEnvelope<T> {
  schema_version: string;
  task_id: string | null;
  status: "success" | "partial" | "failed";
  created_at: string;
  data: T | null;
  errors: ApiError[];
}

export interface SourceError {
  code: string;
  message: string;
  retryable?: boolean;
}

export interface SourceHealth {
  source_id: string;
  source_name: string;
  source_type: string;
  adapter: string;
  enabled: boolean;
  schedule_seconds: number;
  endpoint?: string | null;
  config: Record<string, unknown>;
  last_attempt_at: string | null;
  last_success_at: string | null;
  health_status: string;
  consecutive_failures: number;
  last_error: SourceError | null;
  last_document_count: number;
}

export interface CoverageSummary {
  generated_at: string;
  total_sources: number;
  enabled_sources: number;
  covered_sources: number;
  failed_sources: number;
  never_attempted_sources: number;
  disabled_sources: number;
  coverage_ratio: number;
  sources: SourceHealth[];
}

export interface RunCounts {
  new_documents: number;
  updated_documents: number;
  unchanged_documents: number;
  failed_sources: number;
}

export interface SourceRunResult {
  source_id: string;
  status: string;
  new_documents: number;
  updated_documents: number;
  unchanged_documents: number;
  error: SourceError | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface MonitoringRun {
  run_id: string;
  status: string;
  mode: string;
  target_ids: string[];
  source_ids: string[];
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  counts: RunCounts;
  source_results: SourceRunResult[];
  errors: SourceError[];
}

export interface RunList {
  total: number;
  limit: number;
  offset: number;
  items: MonitoringRun[];
}

export interface MonitoringDocument {
  document_id: string;
  revision_id: string;
  revision_no: number;
  title: string;
  content: string;
  url: string;
  canonical_url: string;
  source: {
    source_id: string;
    source_name: string;
    source_type: string;
  };
  published_at: string | null;
  fetched_at: string;
  language: string | null;
}

export interface DocumentList {
  total: number;
  limit: number;
  offset: number;
  items: MonitoringDocument[];
}

export interface EntityAlias {
  name: string;
  alias_type: string;
  is_confirmed: boolean;
}

export interface EntityProfile {
  entity_id: string;
  entity_kind: string;
  company_name: string;
  aliases: EntityAlias[];
  identifiers: Array<{
    identifier_type: string;
    value: string;
    exchange?: string | null;
    is_primary: boolean;
  }>;
  registration: Record<string, unknown>;
  status: string;
}

export interface EntityCandidate {
  entity_id: string;
  company_name: string;
  match_confidence: number;
  matched_terms: string[];
}

export interface EvidenceSpan {
  field: string;
  start: number;
  end: number;
  term: string;
  quote: string;
  mention_type: string;
  candidate_entity_ids: string[];
}

export interface RelationshipEvidence {
  document_id?: string | null;
  revision_id?: string | null;
  source_url?: string | null;
  quote?: string | null;
}

export interface Relationship {
  relationship_id: string;
  source_entity_id: string;
  target_entity_id: string;
  relationship_type: string;
  ownership_pct?: number | null;
  valid_from?: string | null;
  valid_to?: string | null;
  confidence: number;
  evidence: RelationshipEvidence[];
  extraction_method: string;
  review_status: string;
}

export interface RelationshipPathStep {
  relationship_id: string;
  source_entity_id: string;
  target_entity_id: string;
  relationship_type: string;
  ownership_pct?: number | null;
  confidence: number;
  review_status: string;
  evidence: RelationshipEvidence[];
}

export interface EntityMatchResult {
  match_id: string;
  document_id: string;
  revision_id: string;
  target_entity_id: string;
  decision: "direct" | "indirect" | "ambiguous" | "unmatched";
  matched_entity_ids: string[];
  match_confidence: number;
  evidence: EvidenceSpan[];
  relation_path: string[];
  via_entity_ids: string[];
  relationship_path: RelationshipPathStep[];
  candidates: EntityCandidate[];
  needs_human_review: boolean;
  review_reason: string | null;
  algorithm_version: string;
  created_at: string;
}

export interface EntityMatchList {
  total: number;
  limit: number;
  offset: number;
  items: EntityMatchResult[];
}

export interface GraphNode {
  entity_id: string;
  company_name: string;
  entity_kind: string;
  aliases: string[];
  industry: string | null;
}

export interface GraphSubgraph {
  root_entity_id: string;
  depth: number;
  as_of: string;
  nodes: GraphNode[];
  relationships: Relationship[];
}
