import type { AssessmentSnapshot, CorporateAssessment } from '../../../shared/types'
import { tStatic } from '../i18n/runtime'

export type DataStatus = 'CURRENT' | 'DERIVED' | 'FUTURE' | 'PENDING'

export interface ExplanationBlock {
  metric: string
  value: string
  formula?: string
  steps?: string[]
  dataStatus: DataStatus
  dataSource: string
  limitations?: string[]
  codeReference?: string
}

// --- Overall Risk Score composition (CURRENT fields, DERIVED steps) ---------
export function overallScoreExplanation(a: CorporateAssessment): ExplanationBlock {
  const avail = a.dimension_scores.filter((d) => d.status === 'available' && d.weighted_contribution != null)
  const sum = avail.reduce((s, d) => s + (d.weighted_contribution ?? 0), 0)
  const steps = avail.map(
    (d) => tStatic('{name}: effective_weight {ew} × score {score} = {contrib}', {
      name: tStatic(d.dimension_name), ew: (d.effective_weight ?? 0).toFixed(4), score: d.score ?? 'N/A', contrib: (d.weighted_contribution ?? 0).toFixed(2),
    }),
  )
  const finalStep = avail.length > 0
    ? tStatic('Σ contributions = {sum} → risk_score = {score} (rounded to 2 dp)', { sum: sum.toFixed(2), score: a.risk_score ?? 'N/A' })
    : tStatic('No available dimension scores — risk score cannot be computed.')
  const limitations: string[] = []
  if (a.risk_level === 'PENDING_APPROVAL') limitations.push(tStatic('Risk-level thresholds are PENDING_APPROVAL; no official risk level has been assigned.'))
  if (a.missing_dimensions.length) limitations.push(tStatic('Missing dimensions excluded (not treated as zero): {dims}.', { dims: a.missing_dimensions.map((m) => tStatic(m)).join(', ') }))
  if (a.completeness_status !== 'COMPLETE') limitations.push(tStatic('Completeness: {status}; weight coverage {coverage}%.', { status: a.completeness_status, coverage: (a.weight_coverage * 100).toFixed(1) }))
  return {
    metric: tStatic('Overall Corporate Risk Score'),
    value: a.risk_score === null ? 'N/A' : `${a.risk_score} / 100`,
    formula: 'risk_score = Σ(effective_weightᵢ × scoreᵢ) over available dimensions;  effective_weightᵢ = weightᵢ / Σ(weightⱼ over available)',
    steps: [...steps, finalStep],
    dataStatus: 'CURRENT',
    dataSource: 'assessment.risk_score + dimension_scores[].{score, weight, effective_weight, weighted_contribution}',
    limitations,
    codeReference: 'backend/app/services/corporate_risk/scoring.py:69-71,83',
  }
}

// --- Per-dimension explanation ----------------------------------------------
export function dimensionExplanation(a: CorporateAssessment, dimensionId: string): ExplanationBlock | null {
  const d = a.dimension_scores.find((x) => x.dimension_id === dimensionId)
  if (!d) return null
  const limitations: string[] = []
  if (d.status === 'unavailable') limitations.push(tStatic('Dimension score unavailable — excluded from the total, not treated as zero.'))
  const steps = d.status === 'available'
    ? [
        tStatic('score (sᵢ) = {score} / 100  [CURRENT input]', { score: d.score ?? 'N/A' }),
        tStatic('weight (wᵢ) = {weight}  [user-set, validated sum = 1]', { weight: d.weight.toFixed(4) }),
        tStatic('effective_weightᵢ = wᵢ / Σ(wⱼ over available) = {ew}', { ew: (d.effective_weight ?? 0).toFixed(4) }),
        tStatic('weighted_contribution = {ew} × {score} = {contrib}', { ew: (d.effective_weight ?? 0).toFixed(4), score: d.score ?? 'N/A', contrib: (d.weighted_contribution ?? 0).toFixed(2) }),
      ]
    : [tStatic('This dimension has no score input; it is excluded from the total.')]
  return {
    metric: tStatic('{name} — Dimension Score', { name: tStatic(d.dimension_name) }),
    value: d.score === null ? 'N/A' : `${Math.round(d.score)} / 100`,
    formula: 'weighted_contribution = effective_weight × score;  risk_score = Σ weighted_contribution',
    steps,
    dataStatus: 'CURRENT',
    dataSource: `assessment.dimension_scores[${dimensionId}]`,
    limitations,
    codeReference: 'backend/app/services/corporate_risk/scoring.py:69-83',
  }
}

// --- Evidence methodology (static explanation of CURRENT fields) -----------
export const EVIDENCE_STATES: { id: string; label: string; supportive: boolean; meaning: string }[] = [
  { id: 'verified', label: 'verified', supportive: true, meaning: 'Confirmed supportive evidence — the ONLY state counted as supportive.' },
  { id: 'partially_supported', label: 'partially_supported', supportive: false, meaning: 'Partial support; NOT treated as verified evidence.' },
  { id: 'pending', label: 'pending', supportive: false, meaning: 'Awaiting verification; NOT treated as verified evidence.' },
  { id: 'contradicted', label: 'contradicted', supportive: false, meaning: 'Conflicting evidence; reduces confidence and raises a human-review flag.' },
]

export function evidenceStateLabel(stateId: string): string {
  const labels: Record<string, string> = { verified: 'Verified', partially_supported: 'Partially Supported', pending: 'Pending', contradicted: 'Contradicted' }
  return tStatic(labels[stateId] ?? stateId)
}

export function evidenceStateMeaning(meaning: string): string {
  return tStatic(meaning)
}

export const EVIDENCE_CONFIDENCE_FORMULA = 'confidence = (0.45·reliability + 0.30·freshness + 0.25·coverage) × penalty'
export const EVIDENCE_COMPONENTS: { name: string; formula: string; note: string }[] = [
  { name: 'reliability', formula: 'mean(source_reliability) over verified evidence', note: 'Only verified evidence is supportive.' },
  { name: 'freshness', formula: 'mean(1 − age_days / 365) over verified evidence', note: 'age_days = (now − published_at).days; clipped to [0,1].' },
  { name: 'coverage', formula: '|dimensions with ≥1 verified evidence| / |all dimensions|', note: 'Coverage is over the six dimensions.' },
  { name: 'penalty', formula: '0.7 if any contradicted evidence, else 1.0', note: 'Contradicted = status contradicted OR contradiction_group_id set.' },
]

// --- Historical change attribution (DERIVED from snapshots) -----------------
export interface DimDelta { dimensionId: string; name: string; from: number | null; to: number | null; delta: number | null; completenessChanged: boolean }
export interface WeightChange { dimensionId: string; name: string; from: number | null; to: number | null; changed: boolean }
export interface HistoricalDiff {
  hasComparison: boolean
  fromIndex: number
  toIndex: number
  fromScore: number | null
  toScore: number | null
  scoreDelta: number | null
  levelChange: string | null
  dimensionDeltas: DimDelta[]
  weightChanges: WeightChange[]
  scoreChange: string[]
  weightChange: string[]
  completenessChange: string[]
}

const DIM_NAMES: Record<string, string> = {
  financial_risk: 'Financial Risk',
  legal_regulatory_risk: 'Legal & Regulatory Risk',
  reputation_risk: 'Reputation Risk',
  operational_risk: 'Operational Risk',
  transaction_risk: 'Transaction Risk',
  cyber_network_risk: 'Cyber & Network Risk',
}
const DIM_KEYS = Object.keys(DIM_NAMES)

export function historicalAttribution(history: AssessmentSnapshot[]): HistoricalDiff {
  const empty: HistoricalDiff = {
    hasComparison: false, fromIndex: 0, toIndex: 0, fromScore: null, toScore: null, scoreDelta: null, levelChange: null,
    dimensionDeltas: [], weightChanges: [], scoreChange: [], weightChange: [], completenessChange: [],
  }
  if (history.length < 2) return empty
  const from = history[history.length - 2]
  const to = history[history.length - 1]
  const fromIdx = history.length - 1
  const toIdx = history.length
  const fromScore = from.risk_score ?? null
  const toScore = to.risk_score ?? null
  const scoreDelta = fromScore !== null && toScore !== null ? Number((toScore - fromScore).toFixed(2)) : null

  const dimensionDeltas: DimDelta[] = []
  const weightChanges: WeightChange[] = []
  const scoreChange: string[] = []
  const weightChange: string[] = []
  const completenessChange: string[] = []

  for (const id of DIM_KEYS) {
    const f = from.dimension_scores_snapshot?.[id] ?? null
    const t = to.dimension_scores_snapshot?.[id] ?? null
    const both = f !== null && t !== null
    const completenessChanged = (f === null) !== (t === null)
    const delta = both ? Number(((t as number) - (f as number)).toFixed(1)) : null
    dimensionDeltas.push({ dimensionId: id, name: DIM_NAMES[id], from: f, to: t, delta, completenessChanged })
    const name = tStatic(DIM_NAMES[id])
    if (both && delta !== null && delta !== 0) scoreChange.push(tStatic('{name}: {from} → {to} (Δ {delta})', { name, from: f ?? 'N/A', to: t ?? 'N/A', delta }))
    if (completenessChanged) completenessChange.push(tStatic('{name}: {from} → {to}', { name, from: f === null ? tStatic('unavailable') : f, to: t === null ? tStatic('unavailable') : t }))

    const wf = from.weights_snapshot?.[id] ?? null
    const wt = to.weights_snapshot?.[id] ?? null
    const changed = wf !== null && wt !== null && Math.abs(wf - wt) > 1e-9
    weightChanges.push({ dimensionId: id, name: DIM_NAMES[id], from: wf, to: wt, changed })
    if (wf !== null && wt !== null && Math.abs(wf - wt) > 1e-9) weightChange.push(tStatic('{name}: {from}% → {to}%', { name, from: (wf * 100).toFixed(1), to: (wt * 100).toFixed(1) }))
  }

  return {
    hasComparison: true, fromIndex: fromIdx, toIndex: toIdx, fromScore, toScore, scoreDelta,
    levelChange: from.risk_level !== to.risk_level ? `${from.risk_level} → ${to.risk_level}` : null,
    dimensionDeltas, weightChanges, scoreChange, weightChange, completenessChange,
  }
}

// --- AI explanation traceability --------------------------------------------
export interface TraceItem { field: string; source: string; value: string }

export function aiExplanationTrace(a: CorporateAssessment): TraceItem[] {
  const r = a.report
  const none = tStatic('None')
  return [
    { field: tStatic('Executive summary'), source: 'report.executive_summary (DERIVED from risk_score + risk_level)', value: r.executive_summary },
    { field: tStatic('Key risk drivers'), source: 'report.key_risk_drivers (DERIVED: top-3 by weighted_contribution)', value: r.key_risk_drivers.map((d) => tStatic(d.dimension_name)).join(', ') || none },
    { field: tStatic('Missing information'), source: 'report.missing_information (DERIVED from thresholds / missing dims / evidence flags)', value: r.missing_information.join(' | ') || none },
    { field: tStatic('Recommended attention'), source: 'report.recommended_attention (DERIVED)', value: r.recommended_attention.join(' | ') || none },
  ]
}
