import { useEffect, useState } from 'react'
import { api } from '../../../../shared/services/api'
import type { AuditTrail, AuditTrailListItem, ChangeEntity } from '../../../../shared/types'
import { dimName, fmt, ts } from '../change/helpers'
import { EvidenceStatusChip, ROLE_META, ScopeBar, TierChip } from './shared'
import { openAuditPdf } from './auditPrint'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

export default function AuditTrailTab({ entityId, assessmentId, entities, setEntityId, trails, trailsEntityId, setAssessmentId, refreshToken }: {
  entityId: string; assessmentId: string | null
  entities: ChangeEntity[]; setEntityId: (id: string) => void; trails: AuditTrailListItem[]; trailsEntityId: string; setAssessmentId: (id: string) => void
  refreshToken: number
}) {
  const { t } = useTranslation()
  const [data, setData] = useState<AuditTrail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!entityId || !assessmentId || trailsEntityId !== entityId || !trails.some((t) => t.snapshot_id === assessmentId)) { setData(null); return }
    let cancelled = false
    setLoading(true); setError('')
    api.auditTrail(entityId, assessmentId)
      .then((res) => { if (!cancelled) setData(res) })
      .catch((e) => { if (!cancelled) { setData(null); setError(e instanceof Error ? e.message : tStatic('Could not load the audit trail')) } })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [entityId, assessmentId, trails, trailsEntityId, refreshToken])

  const legacy = data?.context_status === 'LEGACY_CONTEXT_UNAVAILABLE'
  return (
    <div className="rc-module ep-tab">
      <section className="panel module-panel rc-section">
        <ScopeBar entities={entities} entityId={entityId} setEntityId={setEntityId} trails={trails} assessmentId={assessmentId} setAssessmentId={setAssessmentId} dataNature={data?.data_nature} label={data?.label} />
        {data && (
          <div className="mon-actions" style={{ marginTop: 8 }}>
            <button className="rc-btn primary" onClick={() => openAuditPdf(data)}>{t("Export PDF (print)")}</button>
            <span className="muted ep-small">{t("Opens a print-ready audit-trail report — use the browser print dialog to save it as PDF.")}</span>
          </div>
        )}
        {error && <div className="error-box">{error}</div>}
        {loading && !data && <div className="empty-note">{t("Loading audit trail…")}</div>}
        {data && (
          <>
            <div className={`ep-audit-banner ${legacy ? 'legacy' : 'recorded'}`}>
              <b>{legacy ? t('LEGACY / HISTORICAL CONTEXT UNAVAILABLE') : t('RECORDED SNAPSHOT CONTEXT')}</b>
              <span>{legacy
                ? t('This assessment predates snapshot-context recording. Evidence status at assessment time was NOT recorded and is not inferred from the current rows.')
                : t('This assessment has a recorded snapshot context: events and per-evidence statuses as they were at assessment time.')}</span>
            </div>
            <div className="rc-kpis ep-kpis-6">
              <div className="rc-kpi"><small>{t("Assessment")}</small><b>{fmt(data.assessment.risk_score)}</b><span><code>{data.assessment.snapshot_id}</code> · {ts(data.assessment.created_at)}</span></div>
              <div className="rc-kpi"><small>{t("Events included")}</small><b>{data.summary.events_included}</b><span>{t("basis:")}{' '}{data.events_basis}</span></div>
              <div className="rc-kpi"><small>{t("Evidence included")}</small><b>{data.summary.evidence_included}</b><span>{t("basis:")}{' '}{data.evidence_state_basis}</span></div>
              <div className="rc-kpi"><small>{t("Supporting / Contradicting")}</small><b>{data.summary.supporting_evidence === null ? 'N/A' : `${data.summary.supporting_evidence} / ${data.summary.contradicting_evidence}`}</b><span>{legacy ? t('not recorded at assessment time') : `${t('pending')} ${data.summary.pending_evidence}`}</span></div>
              <div className="rc-kpi"><small>{t("Not included")}</small><b>{data.summary.events_not_included}{' '}{t("ev /")}{' '}{data.summary.evidence_not_included}{' '}{t("evid")}</b><span>{t("created later / not in context")}</span></div>
              <div className="rc-kpi"><small>{t("Completeness")}</small><b>{data.assessment.completeness_status}</b><span>{(data.assessment.missing_dimensions ?? []).length}{' '}{t("missing dimension(s)")}</span></div>
            </div>
          </>
        )}
      </section>

      {data && (
        <>
          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Evidence used at this assessment")}</h3><p>{legacy ? t('Status at assessment time is NOT RECORDED for legacy snapshots. The current recorded status is shown in a separate reference column only.') : t('Per-evidence status as recorded in the snapshot context.')}</p></div></div>
            <div className="rc-table-wrap">
              <table className="rc-table">
                <thead><tr><th>{t("Evidence")}</th><th>{t("Event")}</th><th>{t("Status at assessment")}</th><th>{t("Role at assessment")}</th><th>{t("Presence basis")}</th><th>{t("Source")}</th><th>{t("Published")}</th><th>{t("Collected")}</th>{legacy && <th>{t("Current recorded status (reference only)")}</th>}<th>{t("Note")}</th></tr></thead>
                <tbody>
                  {data.evidence_included.length === 0 && <tr><td colSpan={legacy ? 10 : 9} className="muted">{t("No evidence recorded or reconstructed for this assessment.")}</td></tr>}
                  {data.evidence_included.map((e) => (
                    <tr key={e.evidence_id}>
                      <td><code>{e.evidence_id}</code></td>
                      <td><code>{e.event_id ?? '—'}</code></td>
                      <td>{e.status_at_assessment ? <EvidenceStatusChip status={e.status_at_assessment} /> : <span className="rc-chip warn">{t("NOT RECORDED")}</span>}<br /><small className="muted">{e.status_basis}</small></td>
                      <td>{e.role_at_assessment ? <span style={{ color: ROLE_META[e.role_at_assessment]?.color }}>{ROLE_META[e.role_at_assessment]?.label ?? e.role_at_assessment}</span> : <span className="muted">{t("not available")}</span>}</td>
                      <td><code className="ep-small">{e.presence_basis}</code></td>
                      <td>{e.source_name ?? '—'}{e.source_url && <><br /><a href={e.source_url} target="_blank" rel="noreferrer">{t("source ↗")}</a></>}</td>
                      <td>{ts(e.published_at)}</td>
                      <td>{ts(e.collected_at)}</td>
                      {legacy && <td className="muted"><i>{e.current_recorded_status ?? '—'}{' '}{t("(reference only — not the historical status)")}</i></td>}
                      <td><small className="muted">{e.note}</small></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Events included")}</h3><p>{t("Presence basis:")}{' '}{data.events_basis}{t(". The event → dimension link is a rule-based classification (INFERRED).")}</p></div></div>
            <div className="rc-table-wrap">
              <table className="rc-table">
                <thead><tr><th>{t("Event")}</th><th>{t("Type")}</th><th>{t("Dimension (INFERRED)")}</th><th>{t("Event time")}</th><th>{t("Presence basis")}</th><th>{t("Claim")}</th><th>{t("Description")}</th></tr></thead>
                <tbody>
                  {data.events_included.map((e) => (
                    <tr key={e.event_id}>
                      <td><code>{e.event_id}</code></td>
                      <td>{String(e.event_type ?? '').replace(/_/g, ' ')}</td>
                      <td>{dimName(e.dimension_id)}</td>
                      <td>{ts(e.event_time)}</td>
                      <td><code className="ep-small">{e.presence_basis}</code></td>
                      <td><code>{e.claim_id ?? '—'}</code></td>
                      <td><small className="muted">{e.description ?? '—'}</small></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Not included in this assessment")}</h3><p>{t("Data that exists today but was not part of this assessment (and therefore not used in its risk judgment).")}</p></div></div>
            <div className="ep-audit-cols">
              <div>
                <h4>{t("Events not included (")}{data.events_not_included.length})</h4>
                {data.events_not_included.length === 0 ? <p className="muted ep-small">{t("None.")}</p> : data.events_not_included.map((e) => (
                  <div className="ep-kv" key={e.event_id}><span><code>{e.event_id}</code> · {String(e.event_type).replace(/_/g, ' ')}</span><b className="ep-small muted">{e.reason}</b></div>
                ))}
              </div>
              <div>
                <h4>{t("Evidence not included (")}{data.evidence_not_included.length})</h4>
                {data.evidence_not_included.length === 0 ? <p className="muted ep-small">{t("None.")}</p> : data.evidence_not_included.map((e) => (
                  <div className="ep-kv" key={e.evidence_id}><span><code>{e.evidence_id}</code></span><b className="ep-small muted">{e.reason}</b></div>
                ))}
              </div>
            </div>
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Derived relations")}</h3><p>{t("Relations in this audit trail that are rule-based (INFERRED) versus recorded (OBSERVED).")}</p></div></div>
            <div className="rc-table-wrap">
              <table className="rc-table">
                <thead><tr><th>{t("Relation")}</th><th>{t("Tier")}</th><th>{t("Basis")}</th><th>{t("Items")}</th></tr></thead>
                <tbody>
                  {data.derived_relations.map((r, i) => (
                    <tr key={i}>
                      <td><code>{r.relation}</code></td>
                      <td><TierChip tier={r.tier} /></td>
                      <td>{r.basis}</td>
                      <td><small className="muted">{r.items.slice(0, 6).map((it, j) => <span key={j}>{Object.values(it).filter(Boolean).join(' → ')}{j < Math.min(r.items.length, 6) - 1 ? ' ; ' : ''}</span>)}{r.items.length > 6 ? ` … +${r.items.length - 6} ${t('more')}` : ''}</small></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Unavailable information & limitations")}</h3></div></div>
            <div className="ep-audit-cols">
              <div>
                <h4>{t("Not available at this assessment")}</h4>
                <ul className="rc-limitations">{data.unavailable_information.map((u, i) => <li key={i}>{u}</li>)}</ul>
              </div>
              <div>
                <h4>{t("Audit trail limitations")}</h4>
                <ul className="rc-limitations">{data.limitations.map((u, i) => <li key={i}>{u}</li>)}</ul>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  )
}
