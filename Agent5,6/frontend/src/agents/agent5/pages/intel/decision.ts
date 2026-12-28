import type { CorporateAssessment } from '../../../../shared/types'
import { computePropagation, dimName, PROPAGATION_MODEL } from './propagation'
import { tStatic } from '../../i18n/runtime'

export interface DecisionSummary {
  topDrivers: { dimensionId: string; name: string; contribution: number }[]
  criticalDependencies: { from: string; to: string; strength: number; rationale: string }[]
  topPaths: { path: string; strength: number }[]
  evidenceGaps: string[]
  recommendedActions: string[]
  uncertainty: string[]
}

/** Rule-based management summary. Every item is derived from CURRENT backend fields or the INFERRED model. */
export function buildDecisionSummary(a: CorporateAssessment): DecisionSummary {
  const scores: Record<string, number | null> = {}
  for (const d of a.dimension_scores) scores[d.dimension_id] = d.score

  const topDrivers = (a.report.key_risk_drivers ?? []).map((d) => ({
    dimensionId: d.dimension_id, name: d.dimension_name, contribution: d.weighted_contribution,
  }))

  const criticalDependencies = PROPAGATION_MODEL
    .filter((e) => scores[e.from] != null)
    .map((e) => ({
      from: e.from, to: e.to,
      strength: Math.round(((scores[e.from] as number) / 100) * e.strength * 1000) / 1000,
      rationale: e.rationale,
    }))
    .sort((x, y) => y.strength - x.strength)
    .slice(0, 5)

  const topPaths = computePropagation(scores).slice(0, 5).map((p) => ({
    path: p.nodes.map(dimName).join(' → '), strength: p.strength,
  }))

  const evidenceGaps: string[] = []
  for (const m of a.missing_dimensions) evidenceGaps.push(tStatic('Missing dimension score: {dim} (report.missing_dimensions)', { dim: dimName(m) }))
  const c = a.evidence_confidence
  if (c.unverified_count > 0) evidenceGaps.push(tStatic('{count} unverified evidence item(s) (evidence_confidence.unverified_count)', { count: c.unverified_count }))
  if (c.contradictory_count > 0) evidenceGaps.push(tStatic('{count} contradicted evidence item(s) (evidence_confidence.contradictory_count)', { count: c.contradictory_count }))
  for (const f of c.human_review_flags) evidenceGaps.push(f)

  const recommendedActions = [...(a.report.recommended_attention ?? [])]

  const uncertainty: string[] = [
    tStatic('Risk-level thresholds are PENDING_APPROVAL (report.missing_information).'),
    tStatic('Cross-dimension dependencies are a heuristic model (INFERRED) — not verified evidence.'),
    tStatic('Propagation strength is a modeled estimate, not Evidence Confidence.'),
  ]
  if (a.completeness_status !== 'COMPLETE') uncertainty.push(tStatic('Assessment completeness is {status}.', { status: a.completeness_status }))

  return { topDrivers, criticalDependencies, topPaths, evidenceGaps, recommendedActions, uncertainty }
}
