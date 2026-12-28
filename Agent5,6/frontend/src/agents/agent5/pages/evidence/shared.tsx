import { useEffect, useState, type ReactNode } from 'react'
import { Sparkles, X } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { AuditTrail, AuditTrailListItem, ChangeEntity, EvidenceExplanationResponse, EvidenceQualityItem, EvidenceView, RiskClaim } from '../../../../shared/types'
import { dimName, fmt, natureClass, natureLabel, ts } from '../change/helpers'
import { tStatic } from '../../i18n/runtime'
import { useTranslation } from '../../i18n/useTranslation'

export const DIM_ORDER = ['financial_risk', 'legal_regulatory_risk', 'reputation_risk', 'operational_risk', 'transaction_risk', 'cyber_network_risk']

export const EVIDENCE_STATUS_META: Record<string, { label: string; color: string; bg: string }> = {
  verified: { get label() { return tStatic('status.VERIFIED') }, color: '#5fe0b8', bg: 'rgba(47,160,128,.16)' },
  partially_supported: { get label() { return tStatic('status.PARTIALLY_SUPPORTED') }, color: '#f0b654', bg: 'rgba(240,182,84,.14)' },
  pending: { get label() { return tStatic('status.PENDING') }, color: '#9fb3ca', bg: 'rgba(159,179,202,.12)' },
  contradicted: { get label() { return tStatic('status.CONTRADICTED') }, color: '#ff7a80', bg: 'rgba(224,86,86,.16)' },
  NOT_RECORDED: { get label() { return tStatic('status.NOT_RECORDED') }, color: '#8fa2b3', bg: 'rgba(143,162,179,.12)' },
}

export const CLAIM_STATUS_META: Record<string, { label: string; color: string; bg: string }> = {
  SUPPORTED: { get label() { return tStatic('claim.SUPPORTED') }, color: '#5fe0b8', bg: 'rgba(47,160,128,.16)' },
  PARTIALLY_SUPPORTED: { get label() { return tStatic('claim.PARTIALLY_SUPPORTED') }, color: '#f0b654', bg: 'rgba(240,182,84,.14)' },
  PENDING_VERIFICATION: { get label() { return tStatic('claim.PENDING_VERIFICATION') }, color: '#9fb3ca', bg: 'rgba(159,179,202,.12)' },
  CONTRADICTED: { get label() { return tStatic('claim.CONTRADICTED') }, color: '#ff7a80', bg: 'rgba(224,86,86,.16)' },
  INSUFFICIENT_EVIDENCE: { get label() { return tStatic('claim.INSUFFICIENT_EVIDENCE') }, color: '#c4b1ff', bg: 'rgba(196,177,255,.14)' },
}

export const SEVERITY_META: Record<string, { label: string; color: string; bg: string }> = {
  DESCRIPTIVE_HIGH: { get label() { return tStatic('severity.DESCRIPTIVE_HIGH') }, color: '#ff7a80', bg: 'rgba(224,86,86,.16)' },
  DESCRIPTIVE_MEDIUM: { get label() { return tStatic('severity.DESCRIPTIVE_MEDIUM') }, color: '#f0b654', bg: 'rgba(240,182,84,.14)' },
  DESCRIPTIVE_LOW: { get label() { return tStatic('severity.DESCRIPTIVE_LOW') }, color: '#9fb3ca', bg: 'rgba(159,179,202,.12)' },
}

export const ROLE_META: Record<string, { label: string; color: string }> = {
  SUPPORTING: { get label() { return tStatic('role.SUPPORTING') }, color: '#5fe0b8' },
  CONTRADICTING: { get label() { return tStatic('role.CONTRADICTING') }, color: '#ff7a80' },
  PENDING: { get label() { return tStatic('role.PENDING') }, color: '#9fb3ca' },
  UNKNOWN: { get label() { return tStatic('role.UNKNOWN') }, color: '#8fa2b3' },
}

export const INDEPENDENCE_LABEL: Record<string, string> = {
  get MULTIPLE_INDEPENDENT_SOURCES() { return tStatic('independence.MULTIPLE_INDEPENDENT_SOURCES') },
  get SINGLE_SOURCE() { return tStatic('independence.SINGLE_SOURCE') },
  get REPRINT_DETECTED() { return tStatic('independence.REPRINT_DETECTED') },
  get UNKNOWN() { return tStatic('independence.UNKNOWN') },
  get CONFIRMED_MULTIPLE_INDEPENDENT_SOURCES() { return tStatic('independence.CONFIRMED_MULTIPLE_INDEPENDENT_SOURCES') },
  get UNKNOWN_OR_UNCONFIRMED() { return tStatic('independence.UNKNOWN_OR_UNCONFIRMED') },
  get NOT_APPLICABLE() { return tStatic('independence.NOT_APPLICABLE') },
}

export const TRACEABILITY_LABEL: Record<string, string> = {
  get FULLY_TRACEABLE() { return tStatic('traceability.FULLY_TRACEABLE') },
  get PARTIALLY_TRACEABLE() { return tStatic('traceability.PARTIALLY_TRACEABLE') },
  get NOT_TRACEABLE() { return tStatic('traceability.NOT_TRACEABLE') },
}

export function evStatusMeta(status: string | null | undefined) {
  return EVIDENCE_STATUS_META[status ?? 'NOT_RECORDED'] ?? EVIDENCE_STATUS_META.NOT_RECORDED
}

export function claimStatusMeta(status: string | null | undefined) {
  return CLAIM_STATUS_META[status ?? ''] ?? { label: status ?? '—', color: '#9fb3ca', bg: 'rgba(159,179,202,.12)' }
}

export function Chip({ text, color, bg, title }: { text: string; color: string; bg: string; title?: string }) {
  return <span className="ep-chip" style={{ color, background: bg, borderColor: `${color}44` }} title={title}>{text}</span>
}

export function EvidenceStatusChip({ status }: { status: string | null | undefined }) {
  const m = evStatusMeta(status)
  return <Chip text={m.label} color={m.color} bg={m.bg} />
}

export function ClaimStatusChip({ status, label }: { status: string; label?: string }) {
  const m = claimStatusMeta(status)
  return <Chip text={label ?? m.label} color={m.color} bg={m.bg} />
}

export function NatureBadge({ nature }: { nature: string }) {
  return <span className={`rc-nature ${natureClass(nature)}`} title={natureLabel(nature)}>{nature}</span>
}

export function TierChip({ tier }: { tier: string }) {
  return <span className={`rc-tier ${String(tier).toLowerCase()}`}>{tier}</span>
}

// --- Scope bar for the non-visualiser tabs ---------------------------------------------------
export function ScopeBar({ entities, entityId, setEntityId, trails, assessmentId, setAssessmentId, dataNature, label }: {
  entities: ChangeEntity[]; entityId: string; setEntityId: (id: string) => void
  trails: AuditTrailListItem[]; assessmentId: string | null; setAssessmentId: (id: string) => void
  dataNature?: string; label?: string
}) {
  const { t } = useTranslation()
  return (
    <section className="rc-section ep-scopebar">
      <div className="rc-control-row">
        <label>{t("Entity")}{' '}<select value={entityId} onChange={(e) => setEntityId(e.target.value)}>
            {entities.map((e) => (
              <option key={e.entity_id} value={e.entity_id}>{e.entity_id}{e.label !== e.entity_id ? ` · ${e.label}` : ''} · {e.data_nature}</option>
            ))}
          </select>
        </label>
        <label>{t("Assessment snapshot")}{' '}<select value={assessmentId ?? ''} onChange={(e) => setAssessmentId(e.target.value)} disabled={trails.length === 0}>
            {trails.map((tr) => (
              <option key={tr.snapshot_id} value={tr.snapshot_id}>
                #{tr.index}{' '}{t("· score")}{' '}{fmt(tr.risk_score)} · {tr.context_status === 'RECORDED_CONTEXT' ? t('recorded context') : t('legacy (no context)')} · {ts(tr.created_at)}
              </option>
            ))}
          </select>
        </label>
        {dataNature && <NatureBadge nature={dataNature} />}
        {label && <span className="muted ep-scope-label">{label}</span>}
      </div>
    </section>
  )
}

// --- AI evidence explanation block (claim-scoped or assessment-scoped) -------------------------
const EXPLANATION_LISTS: { key: keyof EvidenceExplanationResponse['explanation']; title: string }[] = [
  { key: 'chain_of_evidence', title: 'Chain of evidence' },
  { key: 'evidence_interpretation', title: 'Evidence interpretation' },
  { key: 'source_independence', title: 'Source independence' },
  { key: 'evidence_gaps_summary', title: 'Evidence gaps' },
  { key: 'open_verification_questions', title: 'Open verification questions' },
]

export function EvidenceExplanationBlock({ entityId, assessmentId, claimId, compact }: {
  entityId: string; assessmentId: string | null; claimId: string | null; compact?: boolean
}) {
  const { t } = useTranslation()
  const [res, setRes] = useState<EvidenceExplanationResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [showChecks, setShowChecks] = useState(false)
  useEffect(() => { setRes(null); setErr(''); setShowChecks(false) }, [entityId, assessmentId, claimId])

  const run = async () => {
    setBusy(true); setErr('')
    try { setRes(await api.explainEvidence(entityId, { assessment_id: assessmentId, claim_id: claimId })) }
    catch (e) { setErr(e instanceof Error ? e.message : tStatic('Could not generate the evidence explanation')) }
    finally { setBusy(false) }
  }

  const modeLabel = (m: string) => m === 'AI_GENERATED' ? t('AI generated') : m === 'RULE_BASED_FALLBACK' ? t('Rule-based fallback') : t('Rule-based grounded')
  return (
    <div className={`ep-ai ${compact ? 'compact' : ''}`}>
      <div className="ep-ai-head">
        <b><Sparkles size={12} />{' '}{t("AI Evidence Explanation")}</b>
        <button className="rc-btn primary" onClick={() => void run()} disabled={busy}>{busy ? t('Generating…') : res ? t('Regenerate') : claimId ? t('Explain claim') : t('Explain assessment')}</button>
      </div>
      {err && <div className="error-box">{err}</div>}
      {!res && !busy && <p className="muted ep-ai-hint">{t("Narrative only. Every referenced ID, entity, scope and number is validated against the deterministic analysis (falls back to the rule-based explanation on failure).")}</p>}
      {res && (
        <div className="ep-ai-body">
          <div className="rc-explanation-meta">
            <Chip text={modeLabel(res.generation_mode)} color={res.generation_mode === 'AI_GENERATED' ? '#5fe0b8' : '#8ad1f0'} bg="rgba(120,180,220,.12)" />
            <button className={`rc-chip ${res.grounding.valid ? 'ok' : 'err'}`} onClick={() => setShowChecks((v) => !v)} title={t("Show grounding checks")}>{t("Grounding:")}{' '}{res.grounding.valid ? t('valid') : t('INVALID')} · {res.grounding.checks.length}{' '}{t("checks ·")}{' '}{res.grounding.numbers_checked}{' '}{t("numbers")}{' '}</button>
            {res.fallback_reason && <span className="muted">{res.fallback_reason}</span>}
            {!!res.rejected_citations?.length && <Chip text={t('Rejected IDs: {ids}', { ids: res.rejected_citations.join(', ') })} color="#ff9d9d" bg="rgba(224,86,86,.14)" />}
            {!!res.rejected_numbers?.length && <Chip text={t('Rejected numbers: {ids}', { ids: res.rejected_numbers.join(', ') })} color="#ff9d9d" bg="rgba(224,86,86,.14)" />}
          </div>
          {showChecks && (
            <ul className="ep-grounding-checks">
              {res.grounding.checks.map((c) => (
                <li key={c.name}><span className={`rc-chip ${c.passed ? 'ok' : 'err'}`}>{c.passed ? t('PASS') : t('FAIL')}</span> <code>{c.name}</code> — {c.detail}</li>
              ))}
            </ul>
          )}
          <p className="ep-ai-summary">{res.explanation.claim_summary}</p>
          {EXPLANATION_LISTS.map((s) => (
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

// --- Claim detail body (used by drawer and aggregator) -------------------------------------------
export function ClaimDetailBody({ claim, onEvidenceClick, onEventClick, entityId, assessmentId, explanation = true }: {
  claim: RiskClaim; onEvidenceClick?: (id: string) => void; onEventClick?: (id: string) => void
  entityId: string; assessmentId: string | null; explanation?: boolean
}) {
  const { t } = useTranslation()
  const evList = (ids: string[], role: string, empty: string) => (
    ids.length === 0 ? <p className="muted ep-small">{empty}</p> : (
      <div className="ep-id-list">
        {ids.map((id) => onEvidenceClick
          ? <button key={id} className={`ep-id-btn ${role}`} onClick={() => onEvidenceClick(id)}>{id}</button>
          : <span key={id} className={`ep-id-btn static ${role}`}>{id}</span>)}
      </div>
    )
  )
  return (
    <div className="ep-claim-detail">
      <div className="ep-detail-status"><ClaimStatusChip status={claim.verification_status} /><span className="muted ep-small">· {dimName(claim.related_dimension, true)}</span></div>
      <p className="ep-claim-text">{claim.claim_text}</p>
      <p className="ep-explain-text">{claim.verification_explanation}</p>
      <div className="ep-kv"><span>{t("Claim ID")}</span><b><code>{claim.claim_id}</code></b></div>
      <div className="ep-kv"><span>{t("Assessment")}</span><b><code>{claim.assessment_id}</code></b></div>
      <div className="ep-kv"><span>{t("Related dimension")}</span><b>{claim.related_dimension ? dimName(claim.related_dimension) : '—'}</b></div>
      <div className="ep-kv"><span>{t("Related events")}</span><b>{claim.related_event_ids.map((id) => onEventClick ? <button key={id} className="ep-id-btn" onClick={() => onEventClick(id)}>{id}</button> : <code key={id}>{id} </code>)}</b></div>
      <div className="ep-kv"><span>{t("First observed")}</span><b>{ts(claim.first_observed_time)}</b></div>
      <div className="ep-kv"><span>{t("Last updated")}</span><b>{ts(claim.last_updated_time)}</b></div>

      <h5 className="ep-h5">{t("Supporting evidence (")}{claim.supporting_evidence_ids.length})</h5>
      {evList(claim.supporting_evidence_ids, 'supporting', t('No supporting evidence.'))}
      <h5 className="ep-h5">{t("Contradicting evidence (")}{claim.contradicting_evidence_ids.length})</h5>
      {evList(claim.contradicting_evidence_ids, 'contradicting', t('No contradicting evidence.'))}
      <h5 className="ep-h5">{t("Pending evidence (")}{claim.pending_evidence_ids.length})</h5>
      {evList(claim.pending_evidence_ids, 'pending', t('No pending evidence.'))}

      {claim.source_details && claim.source_details.length > 0 && (
        <>
          <h5 className="ep-h5">{t("Sources")}</h5>
          <div className="ep-id-list">
            {claim.source_details.map((s) => s.source_url
              ? <a key={s.source_id} className="ep-id-btn" href={s.source_url} target="_blank" rel="noreferrer">{s.source_name ?? s.source_id} ↗</a>
              : <span key={s.source_id} className="ep-id-btn static">{s.source_name ?? s.source_id}</span>)}
          </div>
        </>
      )}

      <h5 className="ep-h5">{t("Verification method")}</h5>
      <p className="muted ep-small">{claim.verification_method ?? 'DETERMINISTIC_CLAIM_RULES_V1'}</p>
      <p className="ep-rules">{t("Rules applied:")}{' '}{claim.rules_applied.length ? claim.rules_applied.map((r) => <code key={r}>{r} </code>) : '—'}</p>
      <div className="ep-kv"><span>{t("Source independence")}</span><b>{INDEPENDENCE_LABEL[claim.independence.status] ?? claim.independence.status}{claim.independence.supporting_sources.length ? ` (${claim.independence.supporting_sources.join(', ')})` : ''}</b></div>
      <div className="ep-kv"><span>{t("Evidence state basis")}</span><b><code>{claim.evidence_state_basis}</code></b></div>
      {claim.limitations.length > 0 && (
        <>
          <h5 className="ep-h5">{t("Limitations")}</h5>
          <ul className="ep-limits">{claim.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </>
      )}
      {explanation && <EvidenceExplanationBlock entityId={entityId} assessmentId={assessmentId} claimId={claim.claim_id} compact />}
    </div>
  )
}

// --- Evidence detail body (generic) ------------------------------------------------------------------
export function EvidenceDetailBody({ ev }: { ev: EvidenceView }) {
  const { t } = useTranslation()
  const meta = evStatusMeta(ev.verification_status)
  const rel = ev.source_reliability_display ?? (ev.source_reliability ?? t('Unknown'))
  return (
    <div className="ep-ev-detail">
      <div className="ep-detail-status"><EvidenceStatusChip status={ev.verification_status} />{ev.role && <span className="muted ep-small">· {ROLE_META[ev.role]?.label ?? ev.role}</span>}</div>
      <div className="ep-kv"><span>{t("Evidence ID")}</span><b><code>{ev.evidence_id}</code></b></div>
      <div className="ep-kv"><span>{t("Status basis")}</span><b><code>{ev.status_basis ?? '—'}</code></b></div>
      <div className="ep-kv"><span>{t("Related event")}</span><b><code>{ev.event_id ?? '—'}</code>{ev.event_type ? ` · ${ev.event_type.replace(/_/g, ' ')}` : ''}</b></div>
      <div className="ep-kv"><span>{t("Dimension")}</span><b>{dimName(ev.dimension_id)}</b></div>
      <div className="ep-kv"><span>{t("Source")}</span><b>{ev.source_name ?? t('Unknown')}{ev.source_type ? ` · ${ev.source_type}` : ''}</b></div>
      <div className="ep-kv"><span>{t("Original source URL")}</span><b>{ev.source_url ? <a href={ev.source_url} target="_blank" rel="noreferrer">{t("open original source ↗")}</a> : t('not recorded')}</b></div>
      <div className="ep-kv"><span>{t("Published")}</span><b>{ts(ev.published_at)}</b></div>
      <div className="ep-kv"><span>{t("Collected")}</span><b>{ts(ev.collected_at)}</b></div>
      {ev.verified_at && <div className="ep-kv"><span>{t("Verified at")}</span><b>{ts(ev.verified_at)}</b></div>}
      <div className="ep-kv"><span>{t("Source reliability (recorded)")}</span><b>{String(rel)}</b></div>
      <div className="ep-kv"><span>{t("Independent sources")}</span><b>{ev.independent_sources ? ev.independent_sources.join(', ') : t('Unknown (no metadata)')}</b></div>
      <div className="ep-kv"><span>{t("Reprint")}</span><b>{ev.is_reprint === null || ev.is_reprint === undefined ? t('Unknown') : ev.is_reprint ? t('Yes — not an independent source') : t('No')}</b></div>
      <div className="ep-kv"><span>{t("Contradiction group")}</span><b>{ev.contradiction_group_id ?? '—'}</b></div>
      {ev.claim_id && <div className="ep-kv"><span>{t("Related claim")}</span><b><code>{ev.claim_id}</code></b></div>}
      {ev.verification_notes && <><h5 className="ep-h5">{t("Recorded provenance notes")}</h5><p className="muted ep-small">{ev.verification_notes}</p></>}
      <p className="muted ep-small" style={{ color: meta.color }}>{t("Status uses the frozen four-state evidence definition; no status is invented here.")}</p>
    </div>
  )
}

// --- Shared right-side drawer ---------------------------------------------------------------------------
export type EvidenceDrawerDetail =
  | { kind: 'claim'; claim: RiskClaim; entityId: string; assessmentId: string | null }
  | { kind: 'evidence'; evidence: EvidenceView; entityId: string; assessmentId: string | null; claimId?: string | null; fromClaim?: RiskClaim }
  | { kind: 'quality'; item: EvidenceQualityItem }

export function EvidenceDrawer({ detail, onClose, onOpenEvidence, onBackToClaim }: {
  detail: EvidenceDrawerDetail | null; onClose: () => void
  onOpenEvidence?: (ev: EvidenceView, fromClaim?: RiskClaim) => void
  onBackToClaim?: () => void
}) {
  const { t } = useTranslation()
  useEffect(() => {
    if (!detail) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [detail, onClose])
  if (!detail) return null
  return (
    <aside className="panel-drawer ep-drawer" role="dialog" aria-modal="false" aria-label={t("Evidence detail")}>
      <div className="drawer-head">
        <div className="eyebrow">{t("EVIDENCE DETAIL")}</div>
        <button className="drawer-close" onClick={onClose} aria-label={t("Close")}><X size={17} /></button>
      </div>
      {detail.kind === 'claim' && (
        <>
          <h3>{t("Risk Claim")}</h3>
          <ClaimDetailBody
            claim={detail.claim} entityId={detail.entityId} assessmentId={detail.assessmentId}
            onEvidenceClick={(id) => {
              const ev = (detail.claim.evidence ?? []).find((e) => e.evidence_id === id)
              if (ev && onOpenEvidence) onOpenEvidence(ev, detail.claim)
            }}
          />
        </>
      )}
      {detail.kind === 'evidence' && (
        <>
          {detail.fromClaim && onBackToClaim && <button className="rc-btn" onClick={onBackToClaim}>{t("← Back to claim")}</button>}
          <h3>{t("Evidence")}</h3>
          <EvidenceDetailBody ev={detail.evidence} />
          {detail.fromClaim && (
            <EvidenceExplanationBlock entityId={detail.entityId} assessmentId={detail.assessmentId} claimId={detail.fromClaim.claim_id} compact />
          )}
        </>
      )}
      {detail.kind === 'quality' && (
        <>
          <h3>{t("Evidence quality ·")}{' '}{detail.item.evidence_id}</h3>
          <QualityDetail item={detail.item} />
        </>
      )}
    </aside>
  )
}

export function QualityDetail({ item }: { item: EvidenceQualityItem }) {
  const { t } = useTranslation()
  return (
    <div className="ep-quality-detail">
      <div className="ep-detail-status"><EvidenceStatusChip status={item.verification_status} /><span className="muted ep-small">· {ROLE_META[item.role]?.label ?? item.role}</span></div>
      <div className="ep-kv"><span>{t("Related event")}</span><b><code>{item.event_id ?? '—'}</code></b></div>
      <div className="ep-kv"><span>{t("Dimension")}</span><b>{dimName(item.dimension_id)}</b></div>
      <h5 className="ep-h5">{t("Source traceability")}</h5>
      <div className="ep-kv"><span>{t("Status")}</span><b>{TRACEABILITY_LABEL[item.traceability.status] ?? item.traceability.status}</b></div>
      <div className="ep-kv"><span>{t("Source URL")}</span><b>{item.traceability.source_url ? <a href={item.traceability.source_url} target="_blank" rel="noreferrer">{t("open original source ↗")}</a> : t('not recorded')}</b></div>
      <div className="ep-kv"><span>{t("Source name")}</span><b>{item.traceability.source_name ?? t('not recorded')}</b></div>
      <div className="ep-kv"><span>{t("Basis")}</span><b className="muted ep-small">{item.traceability.basis}</b></div>
      <h5 className="ep-h5">{t("Source independence")}</h5>
      <div className="ep-kv"><span>{t("Status")}</span><b>{INDEPENDENCE_LABEL[item.independence.status] ?? item.independence.status}</b></div>
      <div className="ep-kv"><span>{t("Recorded independent sources")}</span><b>{item.independence.independent_sources ? item.independence.independent_sources.join(', ') : t('Unknown')}</b></div>
      <div className="ep-kv"><span>{t("Reprint flag")}</span><b>{item.independence.is_reprint === null ? t('Unknown') : item.independence.is_reprint ? t('Yes (reprint)') : t('No')}</b></div>
      <div className="ep-kv"><span>{t("Basis")}</span><b className="muted ep-small">{item.independence.basis}</b></div>
      <h5 className="ep-h5">{t("Temporal relevance")}{' '}<small className="muted">{t("(reference:")}{' '}{ts(item.temporal.reference_time)} · {item.temporal.reference_time_basis})</small></h5>
      <div className="ep-kv"><span>{t("Published")}</span><b>{ts(item.temporal.published_at)}</b></div>
      <div className="ep-kv"><span>{t("Collected")}</span><b>{ts(item.temporal.collected_at)}</b></div>
      <div className="ep-kv"><span>{t("Event time")}</span><b>{ts(item.temporal.event_time)}</b></div>
      <div className="ep-kv"><span>{t("Age at reference")}</span><b>{item.temporal.age_days_at_reference === null ? 'N/A' : t('{days} days', { days: item.temporal.age_days_at_reference })}</b></div>
      <div className="ep-kv"><span>{t("Flags")}</span><b>{item.temporal.flags.length ? item.temporal.flags.map((f) => <code key={f}>{f} </code>) : t('none')}</b></div>
      <h5 className="ep-h5">{t("Source reliability (recorded)")}</h5>
      <div className="ep-kv"><span>{t("Value")}</span><b>{String(item.source_reliability.display)}</b></div>
      <div className="ep-kv"><span>{t("Basis")}</span><b className="muted ep-small">{item.source_reliability.basis}</b></div>
      {item.quality_index && (
        <>
          <h5 className="ep-h5">{t("Quality index")}{' '}<small className="muted">{t("(SYSTEM_INDEX — not an approved methodology)")}</small></h5>
          <div className="ep-kv"><span>{t("Value")}</span><b>{item.quality_index.value} / 100</b></div>
          {Object.entries(item.quality_index.components).map(([k, c]) => (
            <div className="ep-kv" key={k}><span>{k}{' '}{t("· weight")}{' '}{c.weight}</span><b>{c.score} · {c.basis}</b></div>
          ))}
          <p className="muted ep-small">{item.quality_index.note}</p>
        </>
      )}
      <h5 className="ep-h5">{t("Conflict")}</h5>
      <div className="ep-kv"><span>{t("Contradicted")}</span><b>{item.conflict.is_contradicted ? t('Yes') : t('No')}</b></div>
      <div className="ep-kv"><span>{t("Contradiction group")}</span><b>{item.conflict.contradiction_group_id ?? '—'}</b></div>
    </div>
  )
}

export function DrawerShell({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const { t } = useTranslation()
  return (
    <aside className="panel-drawer ep-drawer" role="dialog" aria-modal="false">
      <div className="drawer-head">
        <div className="eyebrow">{title}</div>
        <button className="drawer-close" onClick={onClose} aria-label={t("Close")}><X size={17} /></button>
      </div>
      {children}
    </aside>
  )
}

export function auditEvidenceToView(item: AuditTrail['evidence_included'][number], event: AuditTrail['events_included'][number] | undefined): EvidenceView {
  return {
    evidence_id: item.evidence_id, event_id: item.event_id, event_type: event?.event_type ?? null, dimension_id: event?.dimension_id ?? null,
    verification_status: item.status_at_assessment, role: item.role_at_assessment ?? 'UNKNOWN', status_basis: item.status_basis,
    source_name: item.source_name, source_url: item.source_url, source_type: undefined,
    published_at: item.published_at, collected_at: item.collected_at, independent_sources: null, is_reprint: null, verification_notes: item.note,
  }
}
