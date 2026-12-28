import { useEffect, useState } from 'react'
import { api } from '../../../../shared/services/api'
import type { AuditTrailListItem, ChangeEntity, EvidenceQualityItem, EvidenceQualityResponse } from '../../../../shared/types'
import { dimName, ts } from '../change/helpers'
import { EvidenceDrawer, EvidenceStatusChip, INDEPENDENCE_LABEL, ROLE_META, ScopeBar, TRACEABILITY_LABEL, ClaimStatusChip } from './shared'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

export default function QualityTab({ entityId, assessmentId, entities, setEntityId, trails, trailsEntityId, setAssessmentId, refreshToken }: {
  entityId: string; assessmentId: string | null
  entities: ChangeEntity[]; setEntityId: (id: string) => void; trails: AuditTrailListItem[]; trailsEntityId: string; setAssessmentId: (id: string) => void
  refreshToken: number
}) {
  const { t } = useTranslation()
  const [data, setData] = useState<EvidenceQualityResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [drawer, setDrawer] = useState<EvidenceQualityItem | null>(null)

  useEffect(() => {
    if (!entityId || !assessmentId || trailsEntityId !== entityId || !trails.some((t) => t.snapshot_id === assessmentId)) { setData(null); return }
    let cancelled = false
    setLoading(true); setError(''); setDrawer(null)
    api.evidenceQuality(entityId, assessmentId)
      .then((res) => { if (!cancelled) setData(res) })
      .catch((e) => { if (!cancelled) { setData(null); setError(e instanceof Error ? e.message : tStatic('Could not load evidence quality')) } })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [entityId, assessmentId, trails, trailsEntityId, refreshToken])

  const s = data?.summary
  return (
    <div className="rc-module ep-tab">
      <section className="panel module-panel rc-section">
        <ScopeBar entities={entities} entityId={entityId} setEntityId={setEntityId} trails={trails} assessmentId={assessmentId} setAssessmentId={setAssessmentId} dataNature={data?.data_nature} label={data ? t('reference time {time} ({basis}) · basis {eb}', { time: ts(data.reference_time), basis: data.reference_time_basis, eb: data.evidence_state_basis }) : undefined} />
        {data?.context_status === 'LEGACY_CONTEXT_UNAVAILABLE' && (
          <div className="rc-notice warn"><b>{t("LEGACY snapshot.")}</b>{' '}{t("Evidence statuses are the CURRENT recorded state (CURRENT_RECORDED_STATE); the historical status at assessment time was not recorded.")}</div>
        )}
        {error && <div className="error-box">{error}</div>}
        {loading && !data && <div className="empty-note">{t("Loading evidence quality…")}</div>}
        {data && s && (
          <div className="rc-kpis ep-kpis-6">
            <div className="rc-kpi"><small>{t("Evidence items")}</small><b>{s.evidence_count}</b><span>{t("in this assessment scope")}</span></div>
            <div className="rc-kpi"><small>{t("Traceability")}</small><b>{s.traceability.fully_traceable}/{s.evidence_count}</b><span>{t("fully traceable ·")}{' '}{s.traceability.partially_traceable}{' '}{t("partial ·")}{' '}{s.traceability.not_traceable}{' '}{t("none")}</span></div>
            <div className="rc-kpi"><small>{t("Support (4-state)")}</small><b>{s.support.verified} ✓ / {s.support.partially_supported} ◐</b><span>{s.support.pending}{' '}{t("pending ·")}{' '}{s.support.contradicted}{' '}{t("contradicted")}</span></div>
            <div className="rc-kpi"><small>{t("Independence")}</small><b>{s.independence.multiple_independent_sources}{' '}{t("multi /")}{' '}{s.independence.single_source}{' '}{t("single")}</b><span>{s.independence.reprint_detected}{' '}{t("reprint ·")}{' '}{s.independence.unknown}{' '}{t("unknown")}</span></div>
            <div className="rc-kpi"><small>{t("Temporal (system rule)")}</small><b>{s.temporal.older_than_window_system_rule}</b><span>{t("older than")}{' '}{data.temporal_rule.window_days}{t("d ·")}{' '}{s.temporal.missing_published_at + s.temporal.missing_collected_at}{' '}{t("missing time fields")}</span></div>
            <div className="rc-kpi"><small>{t("Conflicts")}</small><b>{s.conflicts.claims_with_support_and_contradiction + s.conflicts.duplicate_source_corroboration_risks}</b><span>{s.conflicts.claims_with_support_and_contradiction}{' '}{t("support+contradiction ·")}{' '}{s.conflicts.duplicate_source_corroboration_risks}{' '}{t("duplicate-source risk")}</span></div>
          </div>
        )}
      </section>

      {data && (
        <>
          {data.summary.quality_index && (
            <section className="panel module-panel rc-section">
              <div className="panel-head">
                <div><h3>{t("Evidence quality index")}{' '}<small className="muted">{t("(SYSTEM_INDEX — not an approved methodology)")}</small></h3><p>{data.summary.quality_index.note}</p></div>
                <span className="rc-chip warn">{t("SYSTEM_INDEX")}</span>
              </div>
              <div className="lc-chips lc-dist-item-row">
                <span className="lc-dist-item"><b>{data.summary.quality_index.mean ?? '—'}</b><small className="muted">{t("/ 100 mean over")}{' '}{data.summary.evidence_count}{' '}{t("evidence item(s)")}</small></span>
                <span className="lc-dist-item"><small className="muted">{t("traceability ×")}{' '}{Math.round((data.summary.quality_index.weights.traceability ?? 0) * 100)}%</small></span>
                <span className="lc-dist-item"><small className="muted">{t("independence ×")}{' '}{Math.round((data.summary.quality_index.weights.independence ?? 0) * 100)}%</small></span>
                <span className="lc-dist-item"><small className="muted">{t("temporal freshness ×")}{' '}{Math.round((data.summary.quality_index.weights.temporal ?? 0) * 100)}%</small></span>
              </div>
            </section>
          )}
          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Evidence quality — per item")}</h3><p>{t("Traceability, source independence, support state, temporal relevance and conflict, each with its recorded basis. Click a row for the full detail.")}</p></div></div>
            <div className="rc-table-wrap">
              <table className="rc-table ep-click-table">
                <thead><tr><th>{t("Evidence")}</th><th>{t("Status")}</th><th>{t("Source (name · type)")}</th><th>{t("Published")}</th><th>{t("Collected")}</th><th>{t("Age at ref.")}</th><th>{t("Traceability")}</th><th>{t("Independence")}</th><th>{t("Reliability (recorded)")}</th><th>{t("Quality index*")}</th><th>{t("Flags")}</th></tr></thead>
                <tbody>
                  {data.evidence.length === 0 && <tr><td colSpan={11} className="muted">{t("No evidence in this assessment scope.")}</td></tr>}
                  {data.evidence.map((e) => (
                    <tr key={e.evidence_id} className="clickable" onClick={() => setDrawer(e)}>
                      <td><code>{e.evidence_id}</code><br /><small className="muted">{e.event_id} · {dimName(e.dimension_id, true)}</small></td>
                      <td><EvidenceStatusChip status={e.verification_status} /><br /><small className="muted">{ROLE_META[e.role]?.label ?? e.role}</small></td>
                      <td>{e.traceability.source_name ?? t('Unknown')}<br /><small className="muted">{e.traceability.source_url ? t('URL recorded') : t('no URL')}</small></td>
                      <td>{ts(e.temporal.published_at)}</td>
                      <td>{ts(e.temporal.collected_at)}</td>
                      <td>{e.temporal.age_days_at_reference === null ? 'N/A' : t('{days}d', { days: e.temporal.age_days_at_reference })}</td>
                      <td><span className={`rc-chip ${e.traceability.status === 'FULLY_TRACEABLE' ? 'ok' : e.traceability.status === 'PARTIALLY_TRACEABLE' ? 'warn' : 'err'}`}>{TRACEABILITY_LABEL[e.traceability.status] ?? e.traceability.status}</span></td>
                      <td><span className={`rc-chip ${e.independence.status === 'MULTIPLE_INDEPENDENT_SOURCES' ? 'ok' : e.independence.status === 'UNKNOWN' ? 'muted' : e.independence.status === 'REPRINT_DETECTED' ? 'err' : 'warn'}`}>{INDEPENDENCE_LABEL[e.independence.status] ?? e.independence.status}</span><br /><small className="muted">{e.independence.independent_sources ? e.independence.independent_sources.join(', ') : t('no metadata')}</small></td>
                      <td>{String(e.source_reliability.display)}</td>
                      <td>{e.quality_index ? <><b>{e.quality_index.value}</b><br /><small className="muted">{t("system index")}</small></> : <span className="muted">—</span>}</td>
                      <td>{e.temporal.flags.length ? e.temporal.flags.map((f) => <code key={f} className="ep-flag">{f}</code>) : <span className="muted">—</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted ep-small">{t("* Quality index is a labelled SYSTEM_INDEX composite (traceability 40% · independence 35% · temporal freshness 25%) for analyst triage — not an approved methodology; it does not change Evidence Confidence or the risk score.")}</p>
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Source independence & conflicts")}</h3><p>{t("Per-claim independent-source analysis and detected conflicts. Duplicate sources and reprints are not independent corroboration.")}</p></div></div>
            <div className="rc-table-wrap">
              <table className="rc-table">
                <thead><tr><th>{t("Claim")}</th><th>{t("Verification")}</th><th>{t("Supporting evidence")}</th><th>{t("Distinct independent sources (supporting)")}</th><th>{t("Independence")}</th><th>{t("Duplicate-source risk")}</th><th>{t("Reprint")}</th></tr></thead>
                <tbody>
                  {data.claims.map((c) => (
                    <tr key={c.claim_id}>
                      <td><code>{c.claim_id}</code><br /><small className="muted">{dimName(c.related_dimension, true)}</small></td>
                      <td><ClaimStatusChip status={c.verification_status} /></td>
                      <td>{c.supporting_evidence_count}{' '}{t("supporting")}{c.contradicting_evidence_ids.length ? ` · ${c.contradicting_evidence_ids.length} ${t('contradicting')}` : ''}{c.pending_evidence_ids.length ? ` · ${c.pending_evidence_ids.length} ${t('pending')}` : ''}</td>
                      <td>{c.distinct_supporting_independent_sources.length ? c.distinct_supporting_independent_sources.join(', ') : <span className="muted">{t("none recorded")}</span>}</td>
                      <td>{INDEPENDENCE_LABEL[c.independence_status] ?? c.independence_status}</td>
                      <td>{c.duplicate_source_corroboration_risk ? <span className="rc-chip err">{t("risk")}</span> : <span className="rc-chip ok">{t("none")}</span>}</td>
                      <td>{c.reprint_detected ? <span className="rc-chip err">{t("yes")}</span> : <span className="muted">{t("no")}</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="ep-conflicts">
              {data.conflicts.length === 0 ? <p className="muted ep-small">{t("No conflicts detected between supporting and contradicting evidence in this scope.")}</p> : data.conflicts.map((c, i) => (
                <div className="ep-conflict" key={i}>
                  <span className={`rc-chip ${c.type === 'REPRINT_DETECTED' || c.type === 'CONTRADICTION_GROUP' ? 'warn' : 'err'}`}>{c.type.replace(/_/g, ' ')}</span>
                  {c.claim_id && <code>{c.claim_id}</code>}
                  {(c.evidence_ids ?? []).map((id) => <code key={id}>{id}</code>)}
                  {(c.supporting_evidence_ids ?? []).map((id) => <code key={id}>+{id}</code>)}
                  {(c.contradicting_evidence_ids ?? []).map((id) => <code key={id}>−{id}</code>)}
                  <p>{c.explanation}</p>
                </div>
              ))}
            </div>
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Temporal rule & methodology notes")}</h3><p>{data.temporal_rule.label}{' '}{t("· window")}{' '}{data.temporal_rule.window_days}{' '}{t("days")}</p></div></div>
            <div className="rc-notice warn">{data.temporal_rule.note}</div>
            <ul className="rc-limitations">{data.methodology_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
          </section>
        </>
      )}

      <EvidenceDrawer detail={drawer ? { kind: 'quality', item: drawer } : null} onClose={() => setDrawer(null)} />
    </div>
  )
}
