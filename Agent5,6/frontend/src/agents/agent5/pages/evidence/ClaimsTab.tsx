import { useEffect, useMemo, useState } from 'react'
import { api } from '../../../../shared/services/api'
import type { ClaimsResponse, EvidenceView, RiskClaim } from '../../../../shared/types'
import { dimName, ts } from '../change/helpers'
import { ClaimStatusChip, ClaimStatusChip as StatusChip, DIM_ORDER, EvidenceDrawer, INDEPENDENCE_LABEL, ScopeBar, claimStatusMeta } from './shared'
import type { AuditTrailListItem, ChangeEntity } from '../../../../shared/types'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

const STATUS_KEYS = ['SUPPORTED', 'PARTIALLY_SUPPORTED', 'PENDING_VERIFICATION', 'CONTRADICTED', 'INSUFFICIENT_EVIDENCE']

export default function ClaimsTab({ entityId, assessmentId, claimsData, onOpenVisualiserClaim, entities, setEntityId, trails, setAssessmentId, refreshToken }: {
  entityId: string; assessmentId: string | null; claimsData: ClaimsResponse | null
  onOpenVisualiserClaim: (claimId: string) => void
  entities: ChangeEntity[]; setEntityId: (id: string) => void; trails: AuditTrailListItem[]; setAssessmentId: (id: string) => void
  refreshToken: number
}) {
  const { t } = useTranslation()
  const [statusFilter, setStatusFilter] = useState('')
  const [dimFilter, setDimFilter] = useState('')
  const [drawer, setDrawer] = useState<{ claim?: RiskClaim; evidence?: EvidenceView; fromClaim?: RiskClaim } | null>(null)
  const [loadingDetail, setLoadingDetail] = useState('')
  const [error, setError] = useState('')

  useEffect(() => { setStatusFilter(''); setDimFilter(''); setDrawer(null) }, [entityId, assessmentId, refreshToken])

  const openClaim = async (claimId: string) => {
    setLoadingDetail(claimId); setError('')
    try {
      const detail = await api.corporateClaimDetail(entityId, claimId, assessmentId)
      setDrawer({ claim: detail })
    } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not load the claim detail')) }
    finally { setLoadingDetail('') }
  }

  const claims = claimsData?.claims ?? []
  const filtered = useMemo(() => claims.filter((c) => (!statusFilter || c.verification_status === statusFilter) && (!dimFilter || c.related_dimension === dimFilter)), [claims, statusFilter, dimFilter])
  const counts = claimsData?.summary.by_status ?? {}

  return (
    <div className="rc-module ep-tab">
      <section className="panel module-panel rc-section">
        <ScopeBar entities={entities} entityId={entityId} setEntityId={setEntityId} trails={trails} assessmentId={assessmentId} setAssessmentId={setAssessmentId} dataNature={claimsData?.data_nature} label={claimsData?.evidence_state_basis ? t('evidence basis: {basis}', { basis: claimsData.evidence_state_basis }) : undefined} />
        {claimsData?.context_status === 'LEGACY_CONTEXT_UNAVAILABLE' && (
          <div className="rc-notice warn"><b>{t("LEGACY snapshot.")}</b>{' '}{t("Evidence statuses used are the CURRENT recorded state (CURRENT_RECORDED_STATE); the status at assessment time was not recorded.")}</div>
        )}
        <div className="rc-kpis ep-kpis-6">
          <div className="rc-kpi"><small>{t("Claims in assessment")}</small><b>{claimsData?.summary.total ?? '—'}</b><span>{assessmentId ? <code>{assessmentId}</code> : ''}</span></div>
          {STATUS_KEYS.map((k) => {
            const m = claimStatusMeta(k)
            return (
              <button key={k} className={`rc-kpi ep-kpi-btn ${statusFilter === k ? 'active' : ''}`} onClick={() => setStatusFilter(statusFilter === k ? '' : k)} style={{ borderColor: statusFilter === k ? m.color : undefined }}>
                <small style={{ color: m.color }}>{m.label}</small><b>{counts[k] ?? 0}</b><span>{t("click to filter")}</span>
              </button>
            )
          })}
        </div>
        <div className="mon-form ep-tab-form">
          <select value={dimFilter} onChange={(e) => setDimFilter(e.target.value)}>
            <option value="">{t("All dimensions")}</option>
            {DIM_ORDER.map((k) => <option key={k} value={k}>{dimName(k)}</option>)}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">{t("All verification statuses")}</option>
            {STATUS_KEYS.map((k) => <option key={k} value={k}>{claimStatusMeta(k).label}</option>)}
          </select>
          <span className="muted">{filtered.length}{' '}{t("claim(s)")}</span>
        </div>
      </section>

      {error && <div className="error-box">{error}</div>}

      {filtered.length === 0 ? (
        <section className="panel module-panel rc-section"><div className="empty-note">{claimsData ? t('No claims match the filter for this assessment.') : t('Loading claims…')}</div></section>
      ) : filtered.map((c) => {
        const m = claimStatusMeta(c.verification_status)
        return (
          <section className="panel module-panel rc-section ep-claim-row" key={c.claim_id} style={{ borderLeft: `3px solid ${m.color}` }}>
            <div className="ep-claim-row-head">
              <ClaimStatusChip status={c.verification_status} />
              <span className="rc-chip muted">{dimName(c.related_dimension, true)}</span>
              <code>{c.claim_id}</code>
              <span className="muted ep-small">{t("event")}{' '}<code>{c.related_event_ids[0]}</code>{' '}{t("· first observed")}{' '}{ts(c.first_observed_time)}</span>
              <span className="ep-claim-row-actions">
                <button className="rc-btn primary" onClick={() => void openClaim(c.claim_id)} disabled={loadingDetail === c.claim_id}>{loadingDetail === c.claim_id ? t('Loading…') : t('Claim detail')}</button>
                <button className="rc-btn" onClick={() => onOpenVisualiserClaim(c.claim_id)}>{t("Focus in Visualiser →")}</button>
              </span>
            </div>
            <p className="ep-claim-text">{c.claim_text}</p>
            <p className="ep-explain-text">{c.verification_explanation}</p>
            <div className="ep-claim-meta">
              <span>{t("Supporting")}{' '}<b>{c.supporting_evidence_ids.length}</b>{c.supporting_evidence_ids.length > 0 && <> · {c.supporting_evidence_ids.map((id) => <code key={id}>{id} </code>)}</>}</span>
              <span>{t("Contradicting")}{' '}<b>{c.contradicting_evidence_ids.length}</b>{c.contradicting_evidence_ids.length > 0 && <> · {c.contradicting_evidence_ids.map((id) => <code key={id}>{id} </code>)}</>}</span>
              <span>{t("Pending")}{' '}<b>{c.pending_evidence_ids.length}</b>{c.pending_evidence_ids.length > 0 && <> · {c.pending_evidence_ids.map((id) => <code key={id}>{id} </code>)}</>}</span>
              <span>{t("Independence")}{' '}<b>{INDEPENDENCE_LABEL[c.independence.status] ?? c.independence.status}</b>{c.independence.supporting_sources.length > 0 ? ` (${c.independence.supporting_sources.join(', ')})` : ''}</span>
              <span>{t("Rules")}{' '}{c.rules_applied.map((r) => <code key={r}>{r} </code>)}</span>
            </div>
          </section>
        )
      })}

      {claimsData?.methodology && (
        <section className="panel module-panel rc-section">
          <div className="panel-head"><div><h3>{t("Claim verification methodology")}</h3><p>{String(claimsData.methodology.method ?? '')}</p></div></div>
          <div className="rc-table-wrap">
            <table className="rc-table">
              <thead><tr><th>{t("Status")}</th><th>{t("Deterministic rule definition")}</th></tr></thead>
              <tbody>{Object.entries(claimsData.methodology.status_definitions ?? {}).map(([k, v]) => (
                <tr key={k}><td><StatusChip status={k} /></td><td>{String(v)}</td></tr>
              ))}</tbody>
            </table>
          </div>
          <ul className="rc-limitations" style={{ marginTop: 10 }}>{(claimsData.methodology.notes ?? []).map((n: string, i: number) => <li key={i}>{n}</li>)}</ul>
        </section>
      )}

      <EvidenceDrawer
        detail={drawer?.evidence ? { kind: 'evidence', evidence: drawer.evidence, entityId, assessmentId, claimId: drawer.fromClaim?.claim_id, fromClaim: drawer.fromClaim } : drawer?.claim ? { kind: 'claim', claim: drawer.claim, entityId, assessmentId } : null}
        onClose={() => setDrawer(null)}
        onBackToClaim={() => setDrawer((d) => d?.fromClaim ? { claim: d.fromClaim } : null)}
        onOpenEvidence={(ev, fromClaim) => setDrawer({ claim: fromClaim, evidence: ev, fromClaim })}
      />
    </div>
  )
}
