import { useCallback, useEffect, useState } from 'react'
import type { AssessmentSnapshot, CorporateAssessment } from '../../../shared/types'
import { api } from '../../../shared/services/api'
import { DIMENSION_KEYS } from '../pages/shared'
import { tStatic } from '../i18n/runtime'

export interface CorporateRiskState {
  assessment: CorporateAssessment | null
  history: AssessmentSnapshot[]
  busy: boolean
  error: string
  online: boolean
  reload: () => void
  preview: () => void
  weights: Record<string, number>
  setWeights: (w: Record<string, number>) => void
  weightTotal: number
  weightValid: boolean
}

export function useCorporateRisk(): CorporateRiskState {
  const [assessment, setAssessment] = useState<CorporateAssessment | null>(null)
  const [history, setHistory] = useState<AssessmentSnapshot[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [online, setOnline] = useState(false)
  const [weights, setWeights] = useState<Record<string, number>>(() =>
    Object.fromEntries(DIMENSION_KEYS.map((k) => [k, 100 / 6])),
  )

  const reload = useCallback(async () => {
    setBusy(true); setError('')
    try {
      const preferredEntity = new URLSearchParams(window.location.search).get('entity') || 'ENT-ABC'
      let result: CorporateAssessment
      try {
        result = await api.latestCorporate(preferredEntity)
      } catch {
        // Standalone demos without an integrated assessment still fall back to MOCK-CO.
        result = await api.demoAssessment()
      }
      setAssessment(result)
      setHistory(await api.corporateHistory(result.entity_id))
      setOnline(true)
    } catch (err) {
      setOnline(false)
      setError(err instanceof Error ? err.message : tStatic('Could not load the corporate risk assessment.'))
    } finally { setBusy(false) }
  }, [])

  const preview = useCallback(async () => {
    if (!assessment) return
    setBusy(true); setError('')
    try {
      const fractionWeights = Object.fromEntries(Object.entries(weights).map(([k, v]) => [k, v / 100]))
      const dimensionScores = Object.fromEntries(
        DIMENSION_KEYS.map((k) => [k, assessment.dimension_scores.find((d) => d.dimension_id === k)?.score ?? null]),
      )
      const result = await api.assessCorporate(assessment.entity_id, { weights: fractionWeights, dimension_scores: dimensionScores })
      setAssessment(result)
      setHistory(await api.corporateHistory(result.entity_id))
    } catch (err) {
      setError(err instanceof Error ? err.message : tStatic('Preview failed.'))
    } finally { setBusy(false) }
  }, [assessment, weights])

  useEffect(() => { void reload() }, [reload])

  const weightTotal = Object.values(weights).reduce((a, b) => a + b, 0)
  const weightValid = Math.abs(weightTotal - 100) < 0.01

  return { assessment, history, busy, error, online, reload, preview, weights, setWeights, weightTotal, weightValid }
}
