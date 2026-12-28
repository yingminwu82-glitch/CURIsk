// Agent 5 — eight-module navigation architecture (CURisk).
// Each module is a first-level sidebar group; subpages map to existing Agent 5 pages,
// existing page tabs or focused sections (no duplicate pages are created).
// Page ids kept in `Agent5Workspace` and `Sidebar`; the ids below preserve the previously
// available pages and their deep-link behaviour.

export interface Agent5SubPage {
  /** Unique subpage id, also used as the `a5` URL query parameter value. */
  id: string
  label: string
  description: string
  /** Existing tab inside the reused page, when the function lives in a tab. */
  tab?: string
  /** Existing panel/section the reused page should focus when it lives inside a longer page. */
  focus?: string
  /** Shown when the proposed subpage is a function embedded in an existing tab/panel. */
  embeddedNote?: string
}

export interface Agent5Module {
  number: string
  id: string
  name: string
  pages: Agent5SubPage[]
}

export const AGENT5_MODULES: Agent5Module[] = [
  {
    number: '01', id: 'corporate-risk-assessment', name: 'Corporate Risk Assessment',
    pages: [
      { id: 'overview', label: 'Overview', description: 'Overall corporate risk score and assessment status.' },
      { id: 'risk-analysis', label: 'Risk Analysis', description: 'Six-dimension scores, weights and weighted contributions.' },
      { id: 'risk-preferences', label: 'Risk Preferences', description: 'Configure the six dimension weights.' },
    ],
  },
  {
    number: '02', id: 'risk-explainability', name: 'Risk Explainability',
    pages: [
      { id: 'score-contribution', label: 'Score Contribution', description: 'How each available dimension contributes to the overall risk score — weighted_contribution = effective_weight × score.' },
      { id: 'calculation-methodology', label: 'Calculation Methodology', description: 'Formulas, worked steps, data sources and limitations behind the risk score and the independent evidence confidence.' },
      { id: 'historical-snapshots', label: 'Historical Snapshots', description: 'Risk score trend and weight-change tracking across immutable assessment snapshots.' },
      { id: 'ai-explanation', label: 'AI Explanation', description: 'Evidence-grounded narrative explanation.' },
    ],
  },
  {
    number: '03', id: 'risk-reasoning-propagation', name: 'Risk Reasoning & Propagation',
    pages: [
      { id: 'risk-dependency-graph', label: 'Risk Dependency Graph', description: 'Corporate entity · risk dimensions · events · evidence · inferred risk dependencies.', focus: 'graph' },
      { id: 'risk-propagation', label: 'Risk Propagation', description: 'Modeled cross-dimension transmission paths (INFERRED — not observed evidence).', focus: 'propagation' },
      { id: 'what-if-scenario', label: 'What-if Scenario', description: 'What-if scenario simulator — model how a dimension score change could affect the overall score.', focus: 'what-if' },
      { id: 'decision-intelligence', label: 'Decision Intelligence', description: 'Rule-based management summary with traceable drivers, dependencies, gaps and uncertainty.', focus: 'decision' },
    ],
  },
  {
    number: '04', id: 'autonomous-corporate-monitoring', name: 'Autonomous Corporate Monitoring',
    pages: [
      { id: 'monitoring-overview', label: 'Monitoring Overview', description: 'Agent 5 corporate monitoring overview: monitored companies, runs, discovered events and recorded assessments.' },
      { id: 'event-timeline', label: 'Event Timeline', description: 'Corporate risk events of monitored companies discovered by Agent 5 monitoring, with their recorded evidence verification status.' },
      { id: 'monitoring-runs', label: 'Monitoring Runs', description: 'Execution history of Agent 5 corporate monitoring runs: sources, discovered events and the assessment result recorded in each run summary.' },
      { id: 'monitoring-alerts', label: 'Monitoring Alerts', description: 'Operational exceptions of Agent 5 corporate monitoring derived from monitoring run and source records (failed runs, unavailable sources).' },
    ],
  },
  {
    number: '05', id: 'risk-change-intelligence', name: 'Risk Change Intelligence',
    pages: [
      { id: 'risk-change-analysis', label: 'Risk Change Analysis', description: 'What changed between two real assessment snapshots, why, which events and evidence drove it, and what is inferred or unknown.', focus: 'overview' },
      { id: 'driver-attribution', label: 'Driver Attribution', description: 'Risk driver explorer — drivers sorted by absolute score impact with their evidence chain.', focus: 'drivers' },
      { id: 'waterfall-analysis', label: 'Waterfall Analysis', description: 'Bridge from the previous score to the current score through each dimension’s contribution change.', focus: 'waterfall' },
      { id: 'shapley-attribution', label: 'Shapley Attribution', description: '2-factor Shapley attributed split of the risk-data effect and the weight effect.', focus: 'shapley' },
    ],
  },
  {
    number: '06', id: 'evidence-to-risk-intelligence', name: 'Evidence-to-Risk Intelligence',
    pages: [
      { id: 'evidence-intelligence', label: 'Evidence Intelligence', description: 'Evidence confidence, independent of the risk score.' },
      { id: 'evidence-provenance', label: 'Evidence Provenance', description: 'Evidence provenance graph from assessment → dimension → driver → event → evidence → source.', tab: 'visualiser' },
      { id: 'claim-verification', label: 'Claim Verification', description: 'Deterministic risk claim verification from the recorded evidence states.', tab: 'claims' },
      { id: 'evidence-quality', label: 'Evidence Quality', description: 'Evidence quality index (traceability, independence, temporal) and evidence gaps.', tab: 'quality' },
      { id: 'audit-trail', label: 'Audit Trail', description: 'Assessment evidence audit trail — how each assessment used its recorded evidence.', tab: 'audit' },
    ],
  },
  {
    number: '07', id: 'persistent-claim-temporal-intelligence', name: 'Persistent Claim & Temporal Intelligence',
    pages: [
      { id: 'claim-lifecycle', label: 'Claim Lifecycle', description: 'Persistent claims across assessments — lifecycle overview and identity matching.', tab: 'overview' },
      { id: 'claim-evolution', label: 'Claim Evolution', description: 'Claim changes between assessments: status transitions, contradictions, conflicts resolved, new and not-observed claims.', tab: 'changes' },
      { id: 'evidence-evolution', label: 'Evidence Evolution', description: 'Temporal timeline and evidence evolution for each persistent claim.', tab: 'timeline' },
      { id: 'longitudinal-analysis', label: 'Longitudinal Analysis', description: 'Every assessment in chronological order with its claim observations.', tab: 'longitudinal' },
    ],
  },
  {
    number: '08', id: 'claim-lifecycle-operations', name: 'Claim Lifecycle Operations',
    pages: [
      { id: 'operations-dashboard', label: 'Operations Dashboard', description: 'Operational overview: verification queue, match reviews, resolutions, inactive claims and sync health.', tab: 'operations' },
      { id: 'synchronization-monitor', label: 'Synchronization Monitor', description: 'Automatic claim observation sync tasks, failures and retry.', tab: 'operations', focus: 'sync-monitor' },
      { id: 'match-review', label: 'Match Review', description: 'Human review of POSSIBLE_MATCH / UNCERTAIN identity candidates (CONFIRM_MATCH / KEEP_SEPARATE).', tab: 'match-review' },
      { id: 'resolution-management', label: 'Resolution Management', description: 'Resolution queue and resolution recording (via the claim drawer).', tab: 'operations', focus: 'resolution-queue', embeddedNote: 'The Resolution Queue is a panel in the Operations tab; new resolutions are recorded from a persistent claim’s detail drawer (Resolution Management).' },
    ],
  },
]

export const AGENT5_SUBPAGES: { page: Agent5SubPage; module: Agent5Module }[] = AGENT5_MODULES.flatMap((m) => m.pages.map((p) => ({ page: p, module: m })))

export function findAgent5Subpage(id: string): { page: Agent5SubPage; module: Agent5Module } | null {
  return AGENT5_SUBPAGES.find((x) => x.page.id === id) ?? null
}

/** Lifecycle subpages reuse `ClaimLifecyclePage`; each maps to an existing tab (and optional focus section). */
export const LIFECYCLE_PAGE_TABS: Record<string, { tab: string; focus?: string }> = {
  'claim-lifecycle': { tab: 'overview' },
  'claim-evolution': { tab: 'changes' },
  'evidence-evolution': { tab: 'timeline' },
  'longitudinal-analysis': { tab: 'longitudinal' },
  'operations-dashboard': { tab: 'operations' },
  'synchronization-monitor': { tab: 'operations', focus: 'sync-monitor' },
  'match-review': { tab: 'match-review' },
  'resolution-management': { tab: 'operations', focus: 'resolution-queue' },
}

/** Existing `lc_tab` deep-link values → subpage (used when the workspace boots from a lifecycle deep link). */
export const LIFECYCLE_TAB_TO_SUBPAGE: Record<string, string> = {
  overview: 'claim-lifecycle',
  operations: 'operations-dashboard',
  changes: 'claim-evolution',
  claims: 'claim-lifecycle',
  'match-review': 'match-review',
  compare: 'claim-lifecycle',
  longitudinal: 'longitudinal-analysis',
  timeline: 'evidence-evolution',
}

export const LIFECYCLE_TABS = ['overview', 'operations', 'changes', 'claims', 'match-review', 'compare', 'longitudinal', 'timeline']
