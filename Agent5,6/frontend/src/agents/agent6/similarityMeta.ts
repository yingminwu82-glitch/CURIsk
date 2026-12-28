import type { A6Translate } from './i18n'
import type { A6CorrelationReason, A6SimilarityReference } from './types/agent6'

export interface SignalMeta {
  color: string
  dash?: string
  labelKey: string
  shortKey: string
}

/** Display metadata for deterministic similarity signals. Codes stay in the API; labels are localized via t(). */
export const SIGNAL_META: Record<string, SignalMeta> = {
  EVENT_MATCH: { color: '#55d7b9', labelKey: 'Shared event', shortKey: 'Event' },
  EVIDENCE_MATCH: { color: '#6fb4e8', labelKey: 'Shared evidence', shortKey: 'Evidence' },
  FACILITY_MATCH: { color: '#f3a35c', labelKey: 'Shared facility', shortKey: 'Facility' },
  SAME_IMPACT: { color: '#b69bf5', labelKey: 'Same impact assessment', shortKey: 'Impact' },
  SAME_TRIGGER_RULE: { color: '#f3c58a', dash: '2 4', labelKey: 'Same trigger rule', shortKey: 'Trigger rule' },
  SAME_ENTERPRISE: { color: '#8fa2b3', dash: '5 5', labelKey: 'Same enterprise (contextual)', shortKey: 'Enterprise' },
  CLUSTER_MEMBERSHIP: { color: '#55d7b9', labelKey: 'Cluster membership', shortKey: 'Cluster' },
}

export const SIGNAL_ORDER = [
  'EVENT_MATCH', 'EVIDENCE_MATCH', 'FACILITY_MATCH', 'SAME_IMPACT', 'SAME_TRIGGER_RULE', 'SAME_ENTERPRISE',
]

/** Canonical order used by the cluster relationship graph legend (additive; A6-02 signal order unchanged). */
export const CLUSTER_SIGNAL_ORDER = ['CLUSTER_MEMBERSHIP']

export const CLASSIFICATION_ORDER = ['STRONG', 'MODERATE', 'CONTEXTUAL']

export function signalMeta(signal: string): SignalMeta {
  return SIGNAL_META[signal] ?? { color: '#8fa2b3', labelKey: signal, shortKey: signal }
}

export function signalLabel(t: A6Translate, signal: string): string {
  const meta = SIGNAL_META[signal]
  return meta ? t(meta.labelKey) : signal
}

export function signalShortLabel(t: A6Translate, signal: string): string {
  const meta = SIGNAL_META[signal]
  return meta ? t(meta.shortKey) : signal
}

export function signalTone(signal: string): string {
  switch (signal) {
    case 'EVENT_MATCH': return 'ok'
    case 'EVIDENCE_MATCH': return 'info'
    case 'FACILITY_MATCH': return 'warn'
    case 'SAME_IMPACT': return 'info'
    case 'SAME_TRIGGER_RULE': return 'warn'
    case 'SAME_ENTERPRISE': return 'muted'
    case 'CLUSTER_MEMBERSHIP': return 'ok'
    default: return 'muted'
  }
}

export function classificationLabel(t: A6Translate, classification: string | null | undefined): string {
  switch ((classification || '').toUpperCase()) {
    case 'STRONG': return t('Strong match')
    case 'MODERATE': return t('Moderate match')
    case 'CONTEXTUAL': return t('Contextual only')
    default: return classification || '—'
  }
}

export function classificationTone(classification: string | null | undefined): string {
  switch ((classification || '').toUpperCase()) {
    case 'STRONG': return 'ok'
    case 'MODERATE': return 'warn'
    case 'CONTEXTUAL': return 'muted'
    default: return 'muted'
  }
}

export function reasonClassificationLabel(t: A6Translate, classification: string | null | undefined): string {
  return (classification || '').toUpperCase() === 'CONTEXTUAL' ? t('Contextual') : t('Direct shared reference')
}

export function referenceIds(references: A6SimilarityReference[] | undefined, refType: string): string {
  return (references ?? []).filter((r) => r.ref_type === refType && r.ref_id).map((r) => r.ref_id).join(', ')
}

/**
 * Localized, neutral correlation explanation built from the structured reason (never from raw English
 * backend messages). Every reason references actual shared records; no causal language is used.
 */
export function reasonText(t: A6Translate, reason: A6CorrelationReason): string {
  const refs = reason.references ?? []
  switch (reason.signal) {
    case 'EVENT_MATCH':
      return t('Shared risk event(s): {refs}', { refs: referenceIds(refs, 'EVENT') })
    case 'EVIDENCE_MATCH':
      return t('Shared evidence record(s): {refs}', { refs: referenceIds(refs, 'EVIDENCE') })
    case 'FACILITY_MATCH':
      return t('Shared banking facility record(s): {refs}', { refs: referenceIds(refs, 'FACILITY') })
    case 'SAME_IMPACT': {
      const parts: string[] = []
      const impact = referenceIds(refs, 'IMPACT')
      const snapshot = referenceIds(refs, 'ASSESSMENT_SNAPSHOT')
      if (impact) parts.push(t('Same Agent 6 impact assessment: {refs}', { refs: impact }))
      if (snapshot) parts.push(t('Same assessment snapshot: {refs}', { refs: snapshot }))
      return parts.length ? parts.join(' · ') : t('Same impact assessment or assessment snapshot')
    }
    case 'SAME_TRIGGER_RULE':
      return t('Same alert trigger rule: {refs}', { refs: referenceIds(refs, 'TRIGGER_RULE') })
    case 'SAME_ENTERPRISE':
      return t('Same enterprise ({id}) — contextual information only; not a direct shared-reference match.', {
        id: referenceIds(refs, 'ENTERPRISE') || '—',
      })
    default:
      return reason.signal
  }
}
