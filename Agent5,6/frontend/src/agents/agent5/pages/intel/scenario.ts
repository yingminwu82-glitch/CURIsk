// What-if scoring simulation — a pure in-browser mirror of corporate_risk_v1 scoring
// (backend/app/services/corporate_risk/scoring.py):
//   effective_weight_i = weight_i / Σ(weight over available dimensions)
//   score = Σ(effective_weight_i × score_i)   (rounded to 2 dp)
// Missing scores are excluded (never treated as zero).
// Results are SIMULATED: never written to assessment history and never an official rating.
import { DIMENSION_KEYS } from '../shared'

export interface SimDim {
  id: string
  score: number | null
  weight: number
  effectiveWeight: number | null
  contribution: number | null
}

export interface SimResult {
  score: number | null
  completeness: 'COMPLETE' | 'PARTIAL' | 'EMPTY'
  weightCoverage: number
  dimensions: SimDim[]
}

export function clampScore(v: number): number {
  return Math.max(0, Math.min(100, Math.round(v * 10) / 10))
}

export function simulateScore(scores: Record<string, number | null>, weights: Record<string, number>): SimResult {
  const available = DIMENSION_KEYS.filter((k) => scores[k] != null)
  const totalWeight = available.reduce((s, k) => s + (weights[k] ?? 0), 0)

  if (available.length === 0) {
    return {
      score: null,
      completeness: 'EMPTY',
      weightCoverage: 0,
      dimensions: DIMENSION_KEYS.map((k) => ({ id: k, score: null, weight: weights[k] ?? 0, effectiveWeight: null, contribution: null })),
    }
  }

  const dimensions: SimDim[] = DIMENSION_KEYS.map((k) => {
    const s = scores[k]
    if (s == null || totalWeight <= 0) {
      return { id: k, score: s ?? null, weight: weights[k] ?? 0, effectiveWeight: null, contribution: null }
    }
    const ew = (weights[k] ?? 0) / totalWeight
    return { id: k, score: s, weight: weights[k] ?? 0, effectiveWeight: ew, contribution: ew * s }
  })

  const raw = dimensions.reduce((acc, d) => acc + (d.contribution ?? 0), 0)
  return {
    score: Math.round(raw * 100) / 100,
    completeness: available.length === DIMENSION_KEYS.length ? 'COMPLETE' : 'PARTIAL',
    weightCoverage: Math.round(totalWeight * 1e6) / 1e6,
    dimensions,
  }
}
