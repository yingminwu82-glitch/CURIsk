import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Sparkles, X } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { ClaimEvolutionExplanationResponse, ClaimObservation, ClaimResolutionListResponse, ClaimTimelineEvent, PersistentClaimDetail, ResolutionCreateBody } from '../../../../shared/types'
import { dimName, fmt, ts } from '../change/helpers'
import { ClaimStatusChip, INDEPENDENCE_LABEL, NatureBadge, evStatusMeta } from '../evidence/shared'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

export const LIFECYCLE_META: Record<string, { label: string; color: string; bg: string }> = {
  NEW: { get label() { return tStatic('lifecycle.NEW') }, color: '#8ad1f0', bg: 'rgba(120,180,220,.14)' },
  PENDING: { get label() { return tStatic('lifecycle.PENDING') }, color: '#c3cfdb', bg: 'rgba(159,179,202,.14)' },
  SUPPORTED: { get label() { return tStatic('lifecycle.SUPPORTED') }, color: '#5fe0b8', bg: 'rgba(47,160,128,.16)' },
  PARTIALLY_SUPPORTED: { get label() { return tStatic('lifecycle.PARTIALLY_SUPPORTED') }, color: '#f0b654', bg: 'rgba(240,182,84,.14)' },
  CONTRADICTED: { get label() { return tStatic('lifecycle.CONTRADICTED') }, color: '#ff7a80', bg: 'rgba(224,86,86,.16)' },
  RESOLVED: { get label() { return tStatic('lifecycle.RESOLVED') }, color: '#7fd6ff', bg: 'rgba(80,170,220,.16)' },
  INACTIVE: { get label() { return tStatic('lifecycle.INACTIVE') }, color: '#9aa7b5', bg: 'rgba(143,162,179,.14)' },
  UNCERTAIN: { get label() { return tStatic('lifecycle.UNCERTAIN') }, color: '#c4b1ff', bg: 'rgba(196,177,255,.14)' },
}
export const LIFECYCLE_ORDER = ['NEW', 'PENDING', 'SUPPORTED', 'PARTIALLY_SUPPORTED', 'CONTRADICTED', 'RESOLVED', 'INACTIVE', 'UNCERTAIN']

export const RESOLUTION_TYPE_LABELS: Record<string, string> = {
  get ISSUE_REMEDIATED() { return tStatic('resolutionType.ISSUE_REMEDIATED') },
  get REGULATORY_MATTER_CLOSED() { return tStatic('resolutionType.REGULATORY_MATTER_CLOSED') },
  get CONTRACTUAL_DISPUTE_SETTLED() { return tStatic('resolutionType.CONTRACTUAL_DISPUTE_SETTLED') },
  get INCIDENT_CONTAINED() { return tStatic('resolutionType.INCIDENT_CONTAINED') },
  get FALSE_POSITIVE_CONFIRMED() { return tStatic('resolutionType.FALSE_POSITIVE_CONFIRMED') },
  get OTHER() { return tStatic('resolutionType.OTHER') },
}

export function ResolutionStatusChip({ status }: { status: string }) {
  const { t } = useTranslation()
  return status === 'EFFECTIVE'
    ? <span className="rc-chip ok" title={t("EFFECTIVE")}>{t("EFFECTIVE")}</span>
    : <span className="rc-chip warn" title={t("PENDING_EFFECTIVE")}>{t("PENDING_EFFECTIVE")}</span>
}

export function BasisChip({ basis }: { basis: string }) {
  const { t } = useTranslation()
  return basis === 'MANUAL_VERIFICATION'
    ? <Chip text="Manual verification · no evidence row" color="#f0b654" bg="rgba(240,182,84,.14)" title={t("MANUAL_VERIFICATION")} />
    : <span className="rc-chip info" title={t("EVIDENCE_BACKED")}>{t("Evidence backed")}</span>
}

export const CHANGE_TYPE_META: Record<string, { label: string; color: string; bg: string }> = {
  NEW_CLAIM: { get label() { return tStatic('change.NEW_CLAIM') }, color: '#8ad1f0', bg: 'rgba(120,180,220,.14)' },
  CONTINUING_CLAIM: { get label() { return tStatic('change.CONTINUING_CLAIM') }, color: '#c3cfdb', bg: 'rgba(159,179,202,.14)' },
  STATUS_UPGRADED: { get label() { return tStatic('change.STATUS_UPGRADED') }, color: '#5fe0b8', bg: 'rgba(47,160,128,.16)' },
  STATUS_DOWNGRADED: { get label() { return tStatic('change.STATUS_DOWNGRADED') }, color: '#ff7a80', bg: 'rgba(224,86,86,.16)' },
  CONTRADICTION_ADDED: { get label() { return tStatic('change.CONTRADICTION_ADDED') }, color: '#ff7a80', bg: 'rgba(224,86,86,.16)' },
  CONTRADICTION_REMOVED: { get label() { return tStatic('change.CONTRADICTION_REMOVED') }, color: '#f0b654', bg: 'rgba(240,182,84,.14)' },
  CONFLICT_RESOLVED: { get label() { return tStatic('change.CONFLICT_RESOLVED') }, color: '#5fe0b8', bg: 'rgba(47,160,128,.16)' },
  RESOLVED: { get label() { return tStatic('change.RESOLVED') }, color: '#7fd6ff', bg: 'rgba(80,170,220,.16)' },
  INACTIVE: { get label() { return tStatic('change.INACTIVE') }, color: '#9aa7b5', bg: 'rgba(143,162,179,.14)' },
  NOT_OBSERVED: { get label() { return tStatic('change.NOT_OBSERVED') }, color: '#c3cfdb', bg: 'rgba(159,179,202,.14)' },
  UNCERTAIN_MATCH: { get label() { return tStatic('change.UNCERTAIN_MATCH') }, color: '#c4b1ff', bg: 'rgba(196,177,255,.14)' },
  EVIDENCE_CHANGED: { get label() { return tStatic('change.EVIDENCE_CHANGED') }, color: '#f0b654', bg: 'rgba(240,182,84,.14)' },
  INSUFFICIENT_COVERAGE: { get label() { return tStatic('change.INSUFFICIENT_COVERAGE') }, color: '#f0b654', bg: 'rgba(240,182,84,.14)' },
}

export function relationshipLabel(r: string | null | undefined): string {
  const known = ['SUPPORTING', 'CONTRADICTING', 'PENDING', 'UNKNOWN']
  return known.includes(String(r)) ? tStatic(`role.${r}`) : String(r ?? '—')
}

export function Chip({ text, color, bg, title }: { text: string; color: string; bg: string; title?: string }) {
  return <span className="ep-chip" style={{ color, background: bg, borderColor: `${color}44` }} title={title}>{text}</span>
}

export function LifecycleChip({ status }: { status: string | null | undefined }) {
  const m = LIFECYCLE_META[status ?? ''] ?? { label: status ?? '—', color: '#9fb3ca', bg: 'rgba(159,179,202,.12)' }
  return <Chip text={m.label} color={m.color} bg={m.bg} title={tStatic('lifecycle: {status}', { status: status ?? '—' })} />
}

export function ChangeTypeChip({ type }: { type: string }) {
  const m = CHANGE_TYPE_META[type] ?? { label: type.replace(/_/g, ' '), color: '#9fb3ca', bg: 'rgba(159,179,202,.12)' }
  return <Chip text={m.label} color={m.color} bg={m.bg} title={type} />
}

export function ChangeTypeChips({ types }: { types: string[] }) {
  return <span className="lc-chips">{types.map((t) => <ChangeTypeChip key={t} type={t} />)}</span>
}

export function EvSnapshotChip({ evidenceId, status, relationship, onClick }: { evidenceId: string; status: string | null; relationship?: string; onClick?: () => void }) {
  const m = evStatusMeta(status)
  const roleColor = relationship === 'CONTRADICTING' ? '#ff9d9d' : relationship === 'PENDING' ? '#c3cfdb' : relationship === 'SUPPORTING' ? '#8fe6c8' : m.color
  return (
    <button className="lc-ev-chip" style={{ borderColor: `${roleColor}66`, color: roleColor }} onClick={onClick} title={onClick ? 'Open evidence in Evidence Provenance' : undefined}>
      <b>{evidenceId}</b><small>{status ?? tStatic('not recorded')}{relationship ? ` · ${relationshipLabel(relationship)}` : ''}</small>
    </button>
  )
}

export function EvidenceSnapshotTable({ obs, onOpenProvenance }: { obs: ClaimObservation; onOpenProvenance?: (evidenceId: string, assessmentId: string) => void }) {
  const { t } = useTranslation()
  const rows = obs.evidence_snapshot ?? []
  if (rows.length === 0) return <p className="muted ep-small">{t("No evidence snapshot recorded for this observation.")}</p>
  return (
    <table className="rc-table lc-mini-table">
      <thead><tr><th>{t("Evidence")}</th><th>{t("Status at observation")}</th><th>{t("Relationship")}</th><th>{t("Source")}</th><th>{t("Independence")}</th><th>{t("Provenance")}</th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.evidence_id}>
          <td><code>{r.evidence_id}</code></td>
          <td>{r.evidence_status_at_observation ?? <span className="muted">{t("not recorded")}</span>}</td>
          <td>{relationshipLabel(r.evidence_relationship)}</td>
          <td>{r.source_name ?? '—'}</td>
          <td>{r.independence_status ? (INDEPENDENCE_LABEL[r.independence_status] ?? r.independence_status) : '—'}{r.source_independence?.length ? <><br /><small className="muted">{r.source_independence.join(', ')}</small></> : null}</td>
          <td>{onOpenProvenance
            ? <button className="rc-btn" onClick={() => onOpenProvenance(r.evidence_id, obs.assessment_id)}>{t("Open ↗")}</button>
            : (r.source_url ? <a href={r.source_url} target="_blank" rel="noreferrer">{t("source ↗")}</a> : '—')}</td>
        </tr>
      ))}</tbody>
    </table>
  )
}

// --- AI Evolution Explanation block -------------------------------------------------------------
const AI_LISTS: { key: keyof ClaimEvolutionExplanationResponse['explanation']; title: string }[] = [
  { key: 'claim_changes', title: 'Claim changes' },
  { key: 'evidence_evolution', title: 'Evidence evolution' },
  { key: 'risk_score_independence', title: 'Risk score independence' },
  { key: 'unresolved_or_uncertain', title: 'Unresolved / uncertain' },
  { key: 'open_questions', title: 'Open questions' },
]

export function AiEvolutionBlock({ entityId, previousAssessmentId, currentAssessmentId, persistentClaimId, compact }: {
  entityId: string; previousAssessmentId?: string | null; currentAssessmentId?: string | null; persistentClaimId?: string | null; compact?: boolean
}) {
  const { t } = useTranslation()
  const [res, setRes] = useState<ClaimEvolutionExplanationResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [showChecks, setShowChecks] = useState(false)
  useEffect(() => { setRes(null); setErr(''); setShowChecks(false) }, [entityId, previousAssessmentId, currentAssessmentId, persistentClaimId])

  const run = async () => {
    setBusy(true); setErr('')
    try { setRes(await api.explainClaimEvolution(entityId, { previous_assessment_id: previousAssessmentId, current_assessment_id: currentAssessmentId, persistent_claim_id: persistentClaimId })) }
    catch (e) { setErr(e instanceof Error ? e.message : tStatic('Could not generate the evolution explanation')) }
    finally { setBusy(false) }
  }
  const modeLabel = (m: string) => m === 'AI_GENERATED' ? t('AI generated') : m === 'RULE_BASED_FALLBACK' ? t('Rule-based fallback') : t('Rule-based grounded')
  return (
    <div className={`ep-ai ${compact ? 'compact' : ''}`}>
      <div className="ep-ai-head">
        <b><Sparkles size={12} />{' '}{t("AI Evolution Explanation")}</b>
        <button className="rc-btn primary" onClick={() => void run()} disabled={busy}>{busy ? t('Generating…') : res ? t('Regenerate') : persistentClaimId ? t('Explain this claim history') : t('Explain this evolution')}</button>
      </div>
      {err && <div className="error-box">{err}</div>}
      {!res && !busy && <p className="muted ep-ai-hint">{t("Narrative only — built from stored observations and evidence snapshots. IDs, entity ownership, numbers, statuses and legacy-context honesty are validated; the deterministic explanation is used on failure.")}</p>}
      {res && (
        <div className="ep-ai-body">
          <div className="rc-explanation-meta">
            <Chip text={modeLabel(res.generation_mode)} color={res.generation_mode === 'AI_GENERATED' ? '#5fe0b8' : '#8ad1f0'} bg="rgba(120,180,220,.12)" />
            <button className={`rc-chip ${res.grounding.valid ? 'ok' : 'err'}`} onClick={() => setShowChecks((v) => !v)}>{t("Grounding:")}{' '}{res.grounding.valid ? t('valid') : t('INVALID')} · {res.grounding.checks.length}{' '}{t("checks ·")}{' '}{res.grounding.numbers_checked}{' '}{t("numbers")}{' '}</button>
            {res.fallback_reason && <span className="muted">{res.fallback_reason}</span>}
            {!!res.rejected_citations?.length && <Chip text={t('Rejected IDs: {ids}', { ids: res.rejected_citations.join(', ') })} color="#ff9d9d" bg="rgba(224,86,86,.14)" />}
            {!!res.rejected_numbers?.length && <Chip text={t('Rejected numbers: {ids}', { ids: res.rejected_numbers.join(', ') })} color="#ff9d9d" bg="rgba(224,86,86,.14)" />}
            {!!res.rejected_statuses?.length && <Chip text={t('Rejected statuses: {ids}', { ids: res.rejected_statuses.join(', ') })} color="#ff9d9d" bg="rgba(224,86,86,.14)" />}
          </div>
          {showChecks && (
            <ul className="ep-grounding-checks">
              {res.grounding.checks.map((c) => <li key={c.name}><span className={`rc-chip ${c.passed ? 'ok' : 'err'}`}>{c.passed ? t('PASS') : t('FAIL')}</span> <code>{c.name}</code> — {c.detail}</li>)}
            </ul>
          )}
          <p className="ep-ai-summary">{res.explanation.summary}</p>
          {AI_LISTS.map((s) => (
            <div className="ep-ai-section" key={s.key}>
              <small>{t(s.title)}</small>
              {(res.explanation[s.key] as string[]).length === 0 ? <span className="muted">{' '}{t("None.")}</span> : (
                <ul>{(res.explanation[s.key] as string[]).map((line, i) => <li key={i}>{line}</li>)}</ul>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// --- Timeline event colour ------------------------------------------------------------------------
export function timelineMeta(type: string): { color: string; bg: string } {
  if (type === 'RESOLVED') return LIFECYCLE_META.RESOLVED
  if (type === 'INACTIVE') return LIFECYCLE_META.INACTIVE
  if (type === 'NOT_OBSERVED' || type === 'CONTINUING_CLAIM') return { color: '#c3cfdb', bg: 'rgba(159,179,202,.14)' }
  if (type === 'CONFLICT_RESOLVED' || type === 'STATUS_UPGRADED' || type === 'EVIDENCE_VERIFIED') return { color: '#5fe0b8', bg: 'rgba(47,160,128,.16)' }
  if (type === 'CONTRADICTION_ADDED' || type === 'STATUS_DOWNGRADED' || type === 'EVIDENCE_CONTRADICTED') return { color: '#ff7a80', bg: 'rgba(224,86,86,.16)' }
  if (type === 'CONTRADICTION_REMOVED' || type === 'EVIDENCE_NO_LONGER_ASSOCIATED' || type === 'LEGACY_CONTEXT') return { color: '#f0b654', bg: 'rgba(240,182,84,.14)' }
  if (type === 'LEGACY_CONTEXT') return { color: '#f0b654', bg: 'rgba(240,182,84,.14)' }
  return { color: '#8ad1f0', bg: 'rgba(120,180,220,.14)' }
}

export function TimelineList({ events, assessmentLabel }: { events: ClaimTimelineEvent[]; assessmentLabel?: (assessmentId: string) => string }) {
  const { t } = useTranslation()
  if (events.length === 0) return <p className="muted ep-small">{t("No timeline events recorded.")}</p>
  return (
    <ol className="lc-timeline">
      {events.map((e) => {
        const m = timelineMeta(e.type)
        return (
          <li key={e.event_id} className="lc-tl-item">
            <span className="lc-tl-dot" style={{ background: m.color }} />
            <div className="lc-tl-body">
              <div className="lc-tl-head">
                <Chip text={e.type.replace(/_/g, ' ')} color={m.color} bg={m.bg} />
                <b>{e.title}</b>
                <small className="muted">{assessmentLabel ? assessmentLabel(e.assessment_id) : e.assessment_id} · {ts(e.at)}</small>
              </div>
              <p>{e.detail}</p>
              <div className="lc-tl-meta">
                <span><code>{e.observation_id}</code></span>
                {e.evidence_id && <span>{t("evidence")}{' '}<code>{e.evidence_id}</code></span>}
                {e.from_status && e.to_status && <span>{String(e.from_status)} → {String(e.to_status)}</span>}
                {e.observation_basis === 'CURRENT_RECORDED_STATE' && <Chip text="LEGACY context · current recorded state" color="#f0b654" bg="rgba(240,182,84,.14)" />}
                <span className={`rc-tier ${e.tier.toLowerCase().includes('inferred') ? 'inferred' : 'observed'}`}>{e.tier}</span>
              </div>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

// --- Persistent claim detail drawer ------------------------------------------------------------------
export function ClaimLifecycleDrawer({ detail, loading, onClose, onOpenProvenance, onMutated, onOpenClaim }: {
  detail: PersistentClaimDetail | null; loading?: boolean; onClose: () => void
  onOpenProvenance?: (intent: { entityId: string; assessmentId?: string; evidenceId?: string }) => void
  onMutated?: () => void
  onOpenClaim?: (persistentClaimId: string) => void
}) {
  const { t } = useTranslation()
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  if (!detail && !loading) return null
  return (
    <aside className="panel-drawer ep-drawer lc-drawer" role="dialog" aria-modal="false" aria-label={t("Persistent claim detail")}>
      <div className="drawer-head">
        <div className="eyebrow">{t("PERSISTENT CLAIM")}</div>
        <button className="drawer-close" onClick={onClose} aria-label={t("Close")}><X size={17} /></button>
      </div>
      {loading && !detail && <p className="muted ep-small">{t("Loading persistent claim…")}</p>}
      {detail && <ClaimDetailContent detail={detail} onOpenProvenance={onOpenProvenance} onMutated={onMutated} onOpenClaim={onOpenClaim} />}
    </aside>
  )
}

function ClaimDetailContent({ detail, onOpenProvenance, onMutated, onOpenClaim }: {
  detail: PersistentClaimDetail; onOpenProvenance?: (intent: { entityId: string; assessmentId?: string; evidenceId?: string }) => void
  onMutated?: () => void; onOpenClaim?: (persistentClaimId: string) => void
}) {
  const { t } = useTranslation()
  const latest = detail.latest_observation
  const openProv = (evidenceId: string, assessmentId: string) => onOpenProvenance?.({ entityId: detail.entity_id, assessmentId, evidenceId })
  const assessmentLabel = (id: string) => tStatic('assessment {id}', { id: id.slice(-6) })
  const mb = detail.match_basis || {}
  return (
    <div className="lc-detail">
      <div className="ep-detail-status">
        <NatureBadge nature={detail.data_nature} />
        <LifecycleChip status={detail.current_lifecycle_status} />
        {detail.latest_verification_status && <ClaimStatusChip status={detail.latest_verification_status} />}
      </div>
      <h3 className="lc-detail-title">{detail.canonical_proposition}</h3>
      <div className="ep-kv"><span>{t("Persistent claim ID")}</span><b><code>{detail.persistent_claim_id}</code></b></div>
      <div className="ep-kv"><span>{t("Entity")}</span><b>{detail.entity_id}</b></div>
      <div className="ep-kv"><span>{t("Risk dimension")}</span><b>{dimName(detail.risk_dimension)}</b></div>
      <div className="ep-kv"><span>{t("Event type")}</span><b>{String(detail.event_type ?? '—').replace(/_/g, ' ')}</b></div>
      <div className="ep-kv"><span>{t("Anchor events")}</span><b>{detail.anchor_event_ids.map((id) => <code key={id}>{id} </code>)}</b></div>
      <div className="ep-kv"><span>{t("First observed")}</span><b>{ts(detail.first_observed_at)} · <code>{detail.first_assessment_id}</code></b></div>
      <div className="ep-kv"><span>{t("Last observed")}</span><b>{ts(detail.last_observed_at)} · <code>{detail.last_assessment_id}</code></b></div>
      <div className="ep-kv"><span>{t("Observations")}</span><b>{detail.observation_count}</b></div>
      <div className="ep-kv"><span>{t("Identity match certainty")}</span><b>{fmt(detail.match_certainty, 2)}{' '}{t("· identity confidence")}{' '}{fmt(detail.identity_confidence, 2)}</b></div>

      <h5 className="ep-h5">{t("Match explanation (identity)")}</h5>
      <p className="ep-explain-text muted">{String(mb.note ?? '—')}</p>
      <p className="ep-rules">{t("Rules:")}{' '}{(mb.rules ?? []).map((r: string) => <code key={r}>{r} </code>)} {Array.isArray(mb.candidate_persistent_claim_ids) && mb.candidate_persistent_claim_ids.length > 0 && <>{t("· candidates:")}{' '}{mb.candidate_persistent_claim_ids.map((c: string) => <code key={c}>{c} </code>)}</>}</p>

      {detail.canonical && (detail.canonical.canonical_persistent_claim_id || detail.canonical.linked_persistent_claim_ids.length > 0) && (
        <div className="lc-canonical" data-testid="canonical-block">
          <h5 className="ep-h5">{t("Canonical relationship (human-confirmed)")}</h5>
          {detail.canonical.canonical_persistent_claim_id && (
            <div className="ep-kv"><span>{t("Canonical persistent claim")}</span><b>
              <code>{detail.canonical.canonical_persistent_claim_id}</code>
              {onOpenClaim && <button className="rc-link-btn" onClick={() => onOpenClaim(detail.canonical!.canonical_persistent_claim_id!)}>{' '}{t("open →")}</button>}
            </b></div>
          )}
          {detail.canonical.linked_claims.length > 0 && (
            <div className="ep-kv"><span>{t("Linked persistent claims")}</span><b>
              {detail.canonical.linked_claims.map((l) => (
                <span key={l.persistent_claim_id} className="lc-canonical-row">
                  <code>{l.persistent_claim_id}</code> {l.current_lifecycle_status ? `· ${l.current_lifecycle_status}` : ''}
                  {onOpenClaim && <button className="rc-link-btn" onClick={() => onOpenClaim(l.persistent_claim_id)}>{' '}{t("open →")}</button>}
                </span>
              ))}
            </b></div>
          )}
          <p className="muted ep-small">{detail.canonical.note}</p>
        </div>
      )}

      {latest && latest.observation_result === 'OBSERVED' && (
        <>
          <h5 className="ep-h5">{t("Current evidence snapshot (latest observation")}{' '}<code>{latest.observation_id}</code>{t(", assessment")}{' '}<code>{latest.assessment_id}</code>)</h5>
          <div className="lc-ev-groups">
            {(['supporting', 'contradicting', 'pending'] as const).map((k) => {
              const ids = (latest.evidence_status_summary?.[k] ?? []) as string[]
              return (
                <div key={k} className="lc-ev-group">
                  <small>{k} ({ids.length})</small>
                  <div className="lc-ev-list">
                    {ids.length === 0 ? <span className="muted ep-small">{t("none")}</span> : ids.map((eid) => {
                      const snap = (latest.evidence_snapshot ?? []).find((s) => s.evidence_id === eid)
                      return <EvSnapshotChip key={eid} evidenceId={eid} status={snap?.evidence_status_at_observation ?? null} relationship={snap?.evidence_relationship} onClick={() => openProv(eid, latest.assessment_id)} />
                    })}
                  </div>
                </div>
              )
            })}
          </div>
        </>
      )}
      {latest && latest.observation_result === 'NOT_OBSERVED' && (
        <div className="rc-notice warn">{t("Latest assessment")}{' '}{latest.assessment_id}: <b>{t("NOT_OBSERVED")}</b>{' '}{t("(coverage:")}{' '}{latest.coverage_status}{t("). Not observed is not the same as RESOLVED.")}</div>
      )}

      <h5 className="ep-h5">{t("Observation history (")}{detail.observations.length})</h5>
      <div className="lc-obs-list">
        {detail.observations.map((o) => (
          <div className="lc-obs" key={o.observation_id}>
            <div className="lc-obs-head">
              <span className="lc-obs-idx">#{o.assessment_index}</span>
              <code>{o.assessment_id}</code>
              <small className="muted">{ts(o.observed_at)}</small>
              <code className="muted">{o.observation_id}</code>
            </div>
            <div className="lc-obs-status">
              {o.observation_result === 'OBSERVED'
                ? <><ClaimStatusChip status={o.verification_status ?? ''} /><span className="lc-arrow">·</span></>
                : <Chip text={o.observation_result} color="#c3cfdb" bg="rgba(159,179,202,.14)" />}
              <LifecycleChip status={o.lifecycle_status_after} />
              <ChangeTypeChips types={o.change_types || []} />
              {o.observation_basis === 'CURRENT_RECORDED_STATE' && <Chip text="LEGACY · current recorded state" color="#f0b654" bg="rgba(240,182,84,.14)" />}
            </div>
            <p className="ep-explain-text">{o.change_explanation}</p>
            <div className="lc-obs-meta">
              <span>{t("match:")}{' '}<b>{o.match_result}{o.match_certainty !== null ? ` (${fmt(o.match_certainty, 2)})` : ''}</b></span>
              <span>{t("coverage:")}{' '}<b>{o.coverage_status}</b></span>
              {o.claim_id && <span>{t("claim:")}{' '}<code>{o.claim_id}</code></span>}
              {o.resolution_applied && <span><Chip text="resolution applied" color="#7fd6ff" bg="rgba(80,170,220,.16)" /></span>}
            </div>
            {o.observation_result === 'OBSERVED' && (
              <details className="lc-obs-details">
                <summary>{t("Evidence snapshot (")}{o.evidence_snapshot?.length ?? 0}{t(") · evidence changes · rules")}</summary>
                <EvidenceSnapshotTable obs={o} onOpenProvenance={onOpenProvenance ? (eid, aid) => openProv(eid, aid) : undefined} />
                {o.evidence_changes && (o.evidence_changes.new.length + o.evidence_changes.removed.length + o.evidence_changes.status_changed.length) > 0 && (
                  <div className="lc-changes-mini">
                    {o.evidence_changes.new.length > 0 && <span>{t("new:")}{' '}{o.evidence_changes.new.map((x) => <code key={x}>{x} </code>)}</span>}
                    {o.evidence_changes.status_changed.map((c) => <span key={c.evidence_id}>{t("status:")}{' '}<code>{c.evidence_id}</code> {c.from} → {c.to}</span>)}
                    {o.evidence_changes.removed.length > 0 && <span>{t("no longer associated:")}{' '}{o.evidence_changes.removed.map((x) => <code key={x}>{x} </code>)}</span>}
                    {o.evidence_changes.conflict_resolved.length > 0 && <span>{t("conflict resolved:")}{' '}{o.evidence_changes.conflict_resolved.map((x) => <code key={x}>{x} </code>)}</span>}
                    {o.evidence_changes.contradiction_removed.length > 0 && o.evidence_changes.conflict_resolved.length === 0 && <span>{t("contradiction removed:")}{' '}{o.evidence_changes.contradiction_removed.map((x) => <code key={x}>{x} </code>)}</span>}
                    {o.evidence_changes.contradiction_added.length > 0 && <span>{t("contradiction added:")}{' '}{o.evidence_changes.contradiction_added.map((x) => <code key={x}>{x} </code>)}</span>}
                  </div>
                )}
                <p className="ep-rules">{t("Rules:")}{' '}{(o.rules_applied || []).map((r) => <code key={r}>{r} </code>)}</p>
                {(o.limitations || []).length > 0 && <ul className="ep-limits">{o.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>}
              </details>
            )}
          </div>
        ))}
      </div>

      <h5 className="ep-h5">{t("Evidence evolution (")}{detail.evidence_evolution.length})</h5>
      {detail.evidence_evolution.length === 0 ? <p className="muted ep-small">{t("No evidence recorded for this claim.")}</p> : detail.evidence_evolution.map((e) => (
        <div className="lc-evo-item" key={e.evidence_id}>
          <div className="lc-evo-head">
            <EvSnapshotChip evidenceId={e.evidence_id} status={e.current_status} onClick={() => openProv(e.evidence_id, e.last_observed_assessment_id ?? detail.last_assessment_id ?? '')} />
            <small className="muted">{e.source_name ?? t('unknown source')}{e.source_url ? <> · <a href={e.source_url} target="_blank" rel="noreferrer">{t("source ↗")}</a></> : null}</small>
          </div>
          <div className="lc-evo-track">
            {e.observations.map((o) => (
              <span key={o.observation_id} className="lc-evo-step" title={`${o.assessment_id} · ${relationshipLabel(o.relationship)}`}>
                <small className="muted">#{o.assessment_index}</small>
                <Chip text={`${o.status ? evStatusMeta(o.status).label : '—'} · ${relationshipLabel(o.relationship)}`} color={evStatusMeta(o.status).color} bg={evStatusMeta(o.status).bg} />
              </span>
            ))}
            {e.no_longer_associated_at && <span className="lc-evo-gone">{t("no longer associated at")}{' '}<code>{e.no_longer_associated_at}</code>{' '}{t("(not revoked)")}</span>}
          </div>
          {e.status_changes.length > 0 && <p className="ep-rules">{t("Status changes:")}{' '}{e.status_changes.map((s, i) => <span key={i}><code>{s.from} → {s.to}</code>{' '}{t("at")}{' '}<code>{s.at_assessment_id}</code> </span>)}</p>}
        </div>
      ))}

      <h5 className="ep-h5">{t("Temporal timeline (")}{detail.timeline.length}{' '}{t("events)")}</h5>
      <TimelineList events={detail.timeline} assessmentLabel={assessmentLabel} />

      <ResolutionPanel detail={detail} onOpenProvenance={onOpenProvenance} onMutated={onMutated} />

      <AiEvolutionBlock entityId={detail.entity_id} persistentClaimId={detail.persistent_claim_id} compact />

      <h5 className="ep-h5">{t("Limitations")}</h5>
      <ul className="ep-limits">{detail.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
      <div className="lc-prov-actions">
        <span className="muted ep-small">{t("Evidence Provenance (Phase 13B) is reused for evidence detail:")}</span>
        {latest && latest.observation_result === 'OBSERVED' && onOpenProvenance && (
          <button className="rc-btn" onClick={() => onOpenProvenance({ entityId: detail.entity_id, assessmentId: latest.assessment_id })}>{t("Open assessment in Evidence Provenance Visualiser →")}</button>
        )}
      </div>
    </div>
  )
}

const RESOLUTION_TYPES: { value: string; label: string }[] = [
  { value: '', label: 'Select a resolution type…' },
  { value: 'ISSUE_REMEDIATED', label: 'Issue remediated' },
  { value: 'REGULATORY_MATTER_CLOSED', label: 'Regulatory matter closed' },
  { value: 'CONTRACTUAL_DISPUTE_SETTLED', label: 'Contractual dispute settled' },
  { value: 'INCIDENT_CONTAINED', label: 'Incident contained' },
  { value: 'FALSE_POSITIVE_CONFIRMED', label: 'False positive confirmed' },
  { value: 'OTHER', label: 'Other (description required)' },
]

function todayLocal(): string {
  const d = new Date()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

// --- Resolution management: record a resolution + resolution history (Phase 13D Module B) ----------------
export function ResolutionPanel({ detail, onOpenProvenance, onMutated }: {
  detail: PersistentClaimDetail; onOpenProvenance?: (intent: { entityId: string; assessmentId?: string; evidenceId?: string }) => void
  onMutated?: () => void
}) {
  const { t } = useTranslation()
  const claimId = detail.persistent_claim_id
  const entityId = detail.entity_id
  const [history, setHistory] = useState<ClaimResolutionListResponse | null>(null)
  const [histErr, setHistErr] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [rtype, setRtype] = useState('')
  const [reason, setReason] = useState('')
  const [description, setDescription] = useState('')
  const [notes, setNotes] = useState('')
  const [resDate, setResDate] = useState(todayLocal())
  const [recordedBy, setRecordedBy] = useState('')
  const [evSelected, setEvSelected] = useState<string[]>([])
  const [evOptions, setEvOptions] = useState<{ evidence_id: string; verification_status: string | null; source_name: string | null }[] | null>(null)
  const [evErr, setEvErr] = useState('')
  const [saving, setSaving] = useState(false)
  const [formErr, setFormErr] = useState('')
  const [formMsg, setFormMsg] = useState('')

  const loadHistory = useCallback(async () => {
    try {
      const res = await api.claimResolutions(claimId)
      setHistory(res); setHistErr('')
    } catch (e) { setHistErr(e instanceof Error ? e.message : tStatic('Could not load the resolution history')) }
  }, [claimId])

  useEffect(() => { setHistory(null); setHistErr(''); setFormMsg(''); setFormErr(''); setShowForm(false); void loadHistory() }, [loadHistory])

  // Supporting evidence options: only evidence that exists for this entity (from the Evidence Provenance graph) plus the claim's own evidence history.
  useEffect(() => {
    if (!showForm) return
    let cancelled = false
    setEvOptions(null); setEvErr('')
    const fallback = () => (detail.evidence_evolution || []).map((e) => ({ evidence_id: e.evidence_id, verification_status: e.current_status, source_name: e.source_name }))
    api.evidenceGraph(entityId).then((g) => {
      if (cancelled) return
      const fromGraph = g.nodes.filter((n) => n.kind === 'evidence').map((n) => ({
        evidence_id: String(n.data?.evidence_id ?? n.data_id),
        verification_status: (n.data?.verification_status ?? null) as string | null,
        source_name: (n.data?.source_name ?? null) as string | null,
      }))
      const seen = new Set(fromGraph.map((e) => e.evidence_id))
      setEvOptions([...fromGraph, ...fallback().filter((e) => !seen.has(e.evidence_id))])
    }).catch(() => {
      if (cancelled) return
      setEvOptions(fallback())
      setEvErr(tStatic('Could not load the entity evidence graph; showing the claim evidence history only. The server validates every selected evidence id against the same entity.'))
    })
    return () => { cancelled = true }
  }, [showForm, entityId, detail.evidence_evolution])

  const toggleEv = (id: string) => setEvSelected((cur) => cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id])

  const submit = async () => {
    setFormErr(''); setFormMsg('')
    if (!rtype) { setFormErr(t('Select a resolution type.')); return }
    if (!reason.trim()) { setFormErr(t('A resolution reason is required.')); return }
    if (rtype === 'OTHER' && !description.trim()) { setFormErr(t('Resolution type OTHER requires a resolution description.')); return }
    if (evSelected.length === 0 && notes.trim().length < 20) {
      setFormErr(t('No supporting evidence is selected: the resolution will be recorded as MANUAL_VERIFICATION and needs detailed verification notes (at least 20 characters). It is never presented as evidence-backed.'))
      return
    }
    const body: ResolutionCreateBody = { resolution_type: rtype, resolution_reason: reason.trim(), evidence_ids: evSelected }
    if (description.trim()) body.resolution_description = description.trim()
    if (notes.trim()) body.verification_notes = notes.trim()
    if (resDate) body.resolution_date = resDate
    if (recordedBy.trim()) body.recorded_by = recordedBy.trim()
    setSaving(true)
    try {
      const r = await api.recordClaimResolution(claimId, body)
      setFormMsg(t('Resolution recorded · {id} · {basis} · {status}{suffix}', { id: r.record_id, basis: r.basis, status: r.status, suffix: r.future_effective ? t(' — applies from the next assessment (past observations are not rewritten)') : t(' — effective from {assessment}', { assessment: r.effective_from_assessment_id ?? '—' }) }))
      setRtype(''); setReason(''); setDescription(''); setNotes(''); setEvSelected([]); setRecordedBy('')
      setShowForm(false)
      await loadHistory()
      onMutated?.()
    } catch (e) { setFormErr(e instanceof Error ? e.message : tStatic('Could not record the resolution')) }
    finally { setSaving(false) }
  }

  return (
    <div className="res-section" data-testid="resolution-section">
      <div className="res-head">
        <h5 className="ep-h5">{t("Resolution management (")}{history?.total ?? 0})</h5>
        <button className="rc-btn primary" data-testid="res-open-form" onClick={() => { setShowForm((v) => !v); setFormErr(''); setFormMsg('') }}>{showForm ? t('Close form') : t('Record Resolution')}</button>
      </div>
      {histErr && <div className="error-box">{histErr}</div>}
      {formMsg && <div className="rc-notice" data-testid="res-msg">{formMsg}</div>}
      {history && history.total === 0 && !showForm && !formMsg && (
        <p className="muted ep-small">{t("No resolution recorded for this persistent claim. A claim becomes RESOLVED only through a recorded resolution (or explicit resolution evidence) — never through INACTIVE or NOT_OBSERVED.")}</p>
      )}
      {showForm && (
        <div className="res-form" data-testid="res-form">
          {formErr && <div className="error-box" data-testid="res-error">{formErr}</div>}
          <label className="res-field">{t("Resolution type")}{' '}<select value={rtype} onChange={(e) => setRtype(e.target.value)} data-testid="res-type">
              {RESOLUTION_TYPES.map((rt) => <option key={rt.value} value={rt.value}>{t(rt.label)}</option>)}
            </select>
          </label>
          <label className="res-field">{t("Resolution reason (required)")}{' '}<textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t("Why is this claim being resolved?")} data-testid="res-reason" />
          </label>
          <label className="res-field">{t("Description")}{rtype === 'OTHER' ? t(' (required for OTHER)') : t(' (optional)')}
            <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} placeholder={t("Short description of the resolution / outcome")} data-testid="res-description" />
          </label>
          <div className="res-field">{t("Supporting evidence (existing evidence of the same entity")}{' '}<code>{entityId}</code>)
            {evErr && <div className="rc-notice warn">{evErr}</div>}
            {evOptions === null ? <small className="muted">{t("Loading entity evidence…")}</small> : evOptions.length === 0 ? (
              <small className="muted">{t("This entity has no evidence rows. A resolution without evidence is recorded as MANUAL_VERIFICATION and needs detailed verification notes.")}</small>
            ) : (
              <div className="res-ev-list">
                {evOptions.map((e) => (
                  <label key={e.evidence_id} className={`res-ev-item ${evSelected.includes(e.evidence_id) ? 'on' : ''}`}>
                    <input type="checkbox" checked={evSelected.includes(e.evidence_id)} onChange={() => toggleEv(e.evidence_id)} data-testid={`res-evidence-${e.evidence_id}`} />
                    <code>{e.evidence_id}</code>
                    <small>{e.verification_status ? evStatusMeta(e.verification_status).label : t('status n/a')}{e.source_name ? ` · ${e.source_name}` : ''}</small>
                  </label>
                ))}
              </div>
            )}
            <small className="muted">{evSelected.length === 0 ? t('None selected → recorded as MANUAL_VERIFICATION (requires detailed verification notes, ≥ 20 characters).') : t('{count} selected → EVIDENCE_BACKED', { count: evSelected.length })}</small>
          </div>
          <label className="res-field">{t("Verification notes")}{evSelected.length === 0 ? t(' (required, detailed — MANUAL_VERIFICATION)') : t(' (optional)')}
            <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder={t("What was verified, how, and by whom")} data-testid="res-notes" />
          </label>
          <div className="res-row">
            <label className="res-field">{t("Resolution date")}{' '}<input type="date" value={resDate} onChange={(e) => setResDate(e.target.value)} data-testid="res-date" />
            </label>
            <label className="res-field">{t("Recorded by (optional)")}{' '}<input type="text" value={recordedBy} onChange={(e) => setRecordedBy(e.target.value)} placeholder={t("Analyst name or id")} data-testid="res-recorded-by" />
            </label>
          </div>
          <div className="res-actions">
            <button className="rc-btn primary" onClick={() => void submit()} disabled={saving} data-testid="res-submit">{saving ? t('Recording…') : t('Record resolution')}</button>
            <span className="muted ep-small">{t("A new resolution becomes PENDING_EFFECTIVE and applies from the next assessment; past observations are never rewritten.")}</span>
          </div>
        </div>
      )}
      {history && history.resolutions.length > 0 && (
        <div className="res-history" data-testid="res-history">
          {history.resolutions.map((r) => (
            <div className="res-record" key={r.record_id} data-testid={`res-record-${r.record_id}`}>
              <div className="res-record-head">
                <ResolutionStatusChip status={r.status} />
                <Chip text={RESOLUTION_TYPE_LABELS[r.resolution_type] ?? r.resolution_type} color="#8ad1f0" bg="rgba(120,180,220,.14)" />
                <BasisChip basis={r.basis} />
                <code>{r.record_id}</code>
                <small className="muted">{ts(r.recorded_at)}</small>
              </div>
              <div className="ep-kv"><span>{t("Reason")}</span><b>{r.resolution_reason}</b></div>
              {r.resolution_description && r.resolution_description !== r.resolution_reason && <div className="ep-kv"><span>{t("Description")}</span><b>{r.resolution_description}</b></div>}
              {r.verification_notes && <div className="ep-kv"><span>{t("Verification notes")}</span><b>{r.verification_notes}</b></div>}
              <div className="ep-kv"><span>{t("Resolution date")}</span><b>{r.resolution_date ? r.resolution_date.slice(0, 10) : '—'}</b></div>
              <div className="ep-kv"><span>{t("Supporting evidence")}</span><b>
                {(r.supporting_evidence ?? []).length === 0 ? <span className="muted">{t("none — MANUAL_VERIFICATION")}</span> : (
                  <span className="lc-ev-list">
                    {(r.supporting_evidence ?? []).map((e) => (
                      <EvSnapshotChip key={e.evidence_id} evidenceId={e.evidence_id} status={e.exists ? e.verification_status : t('not found')} onClick={() => onOpenProvenance?.({ entityId, evidenceId: e.evidence_id, assessmentId: r.effective_assessment_id ?? r.effective_from_assessment_id ?? undefined })} />
                    ))}
                  </span>
                )}
              </b></div>
              <div className="ep-kv"><span>{t("Effective from → applied at")}</span><b><code>{r.effective_from_assessment_id ?? t('next assessment')}</code> → <code>{r.effective_assessment_id ?? '—'}</code></b></div>
              <div className="ep-kv"><span>{t("Lifecycle result")}</span><b>{r.lifecycle_result}</b></div>
              <div className="ep-kv"><span>{t("Recorded by")}</span><b>{r.recorded_by ?? '—'}</b></div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export function SmallStat({ label, value, tone, hint, onClick, active }: { label: string; value: ReactNode; tone?: string; hint?: string; onClick?: () => void; active?: boolean }) {
  const cls = `rc-kpi ${onClick ? 'ep-kpi-btn' : ''} ${active ? 'active' : ''}`
  const body = <><small>{label}</small><b className={tone ? `rc-${tone}` : undefined}>{value}</b><span>{hint ?? ''}</span></>
  return onClick ? <button className={cls} onClick={onClick}>{body}</button> : <div className={cls}>{body}</div>
}
