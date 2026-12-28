import { useEffect, useMemo, useState } from 'react'
import { api } from '../../../../shared/services/api'
import type { AuditTrailListItem, ChangeEntity, EvidenceGap, EvidenceGapsResponse } from '../../../../shared/types'
import { dimName } from '../change/helpers'
import { DIM_ORDER, ScopeBar, SEVERITY_META, Chip } from './shared'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

export default function GapsTab({ entityId, assessmentId, entities, setEntityId, trails, trailsEntityId, setAssessmentId, refreshToken }: {
  entityId: string; assessmentId: string | null
  entities: ChangeEntity[]; setEntityId: (id: string) => void; trails: AuditTrailListItem[]; trailsEntityId: string; setAssessmentId: (id: string) => void
  refreshToken: number
}) {
  const { t } = useTranslation()
  const [data, setData] = useState<EvidenceGapsResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [dimFilter, setDimFilter] = useState('')
  const [sevFilter, setSevFilter] = useState('')

  useEffect(() => {
    if (!entityId || !assessmentId || trailsEntityId !== entityId || !trails.some((t) => t.snapshot_id === assessmentId)) { setData(null); return }
    let cancelled = false
    setLoading(true); setError(''); setDimFilter(''); setSevFilter('')
    api.evidenceGaps(entityId, assessmentId)
      .then((res) => { if (!cancelled) setData(res) })
      .catch((e) => { if (!cancelled) { setData(null); setError(e instanceof Error ? e.message : tStatic('Could not load evidence gaps')) } })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [entityId, assessmentId, trails, trailsEntityId, refreshToken])

  const filtered = useMemo(() => (data?.gaps ?? []).filter((g) => (!dimFilter || g.related_dimension === dimFilter) && (!sevFilter || g.severity === sevFilter)), [data, dimFilter, sevFilter])
  const grouped = useMemo(() => {
    const map = new Map<string, EvidenceGap[]>()
    for (const g of filtered) {
      const key = g.related_dimension ?? '__unassigned__'
      map.set(key, [...(map.get(key) ?? []), g])
    }
    return map
  }, [filtered])
  const dimCount = (dim: string) => data?.by_dimension[dim]?.length ?? 0

  const gapCard = (g: EvidenceGap) => {
    const sm = SEVERITY_META[g.severity] ?? { label: g.severity, color: '#9fb3ca', bg: 'rgba(159,179,202,.12)' }
    return (
      <div className="ep-gap-card" key={g.gap_id} style={{ borderLeftColor: sm.color }}>
        <div className="ep-gap-head">
          <span className="ep-gap-rank">{g.rank}</span>
          <Chip text={sm.label} color={sm.color} bg={sm.bg} />
          <code className="ep-gap-type">{g.gap_type}</code>
          {g.related_dimension && <span className="rc-chip muted">{dimName(g.related_dimension)}</span>}
          <code className="muted ep-small">{g.gap_id}</code>
        </div>
        <p className="ep-gap-reason">{g.detection_reason}</p>
        <div className="ep-gap-grid">
          <div><small>{t("Missing information")}</small><span>{g.missing_information}</span></div>
          <div><small>{t("Recommended verification action")}</small><span>{g.recommended_verification_action}</span></div>
        </div>
        {(g.related_event_ids.length > 0 || g.related_evidence_ids.length > 0 || g.related_claim_ids.length > 0 || g.related_snapshot_ids.length > 0) && (
          <div className="ep-gap-refs">
            {g.related_event_ids.map((id) => <code key={id}>{t("event")}{' '}{id}</code>)}
            {g.related_evidence_ids.map((id) => <code key={id}>{t("evidence")}{' '}{id}</code>)}
            {g.related_claim_ids.map((id) => <code key={id}>{t("claim")}{' '}{id}</code>)}
            {g.related_snapshot_ids.map((id) => <code key={id}>{t("snapshot")}{' '}{id}</code>)}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="rc-module ep-tab">
      <section className="panel module-panel rc-section">
        <ScopeBar entities={entities} entityId={entityId} setEntityId={setEntityId} trails={trails} assessmentId={assessmentId} setAssessmentId={setAssessmentId} dataNature={data?.data_nature} label={data ? t('scope basis: {basis}', { basis: data.evidence_state_basis }) : undefined} />
        {error && <div className="error-box">{error}</div>}
        {loading && !data && <div className="empty-note">{t("Detecting evidence gaps…")}</div>}
        {data && (
          <>
            <div className="rc-kpis ep-kpis-6">
              <div className="rc-kpi"><small>{t("Total gaps")}</small><b>{data.summary.total}</b><span>{t("by system gap rules")}</span></div>
              <div className="rc-kpi"><small>{t("High attention")}</small><b className="rc-up">{data.summary.by_severity.DESCRIPTIVE_HIGH ?? 0}</b><span>{t("descriptive priority")}</span></div>
              <div className="rc-kpi"><small>{t("Medium attention")}</small><b>{data.summary.by_severity.DESCRIPTIVE_MEDIUM ?? 0}</b><span>{t("descriptive priority")}</span></div>
              <div className="rc-kpi"><small>{t("Low attention")}</small><b>{data.summary.by_severity.DESCRIPTIVE_LOW ?? 0}</b><span>{t("descriptive priority")}</span></div>
              <div className="rc-kpi"><small>{t("Dimensions with gaps")}</small><b>{data.summary.dimensions_with_gaps.length}</b><span>{t("of 6 dimensions")}</span></div>
              <div className="rc-kpi"><small>{t("Gap types detected")}</small><b>{data.summary.by_type.length}</b><span>{t("distinct rule types")}</span></div>
            </div>
            <div className="rc-notice warn">{data.severity_note}</div>
            <div className="ep-dim-chips">
              <button className={`ep-dim-chip ${dimFilter === '' ? 'active' : ''}`} onClick={() => setDimFilter('')}>{t("All dimensions")}{' '}<b>{data.gaps.length}</b></button>
              {DIM_ORDER.map((k) => (
                <button key={k} className={`ep-dim-chip ${dimFilter === k ? 'active' : ''}`} onClick={() => setDimFilter(k)}>{dimName(k, true)} <b>{dimCount(k)}</b></button>
              ))}
              {data.unassigned_gap_ids.length > 0 && <button className={`ep-dim-chip ${dimFilter === '__unassigned__' ? 'active' : ''}`} onClick={() => setDimFilter('__unassigned__')}>{t("Entity-level")}{' '}<b>{data.unassigned_gap_ids.length}</b></button>}
            </div>
            <div className="mon-form ep-tab-form">
              <select value={sevFilter} onChange={(e) => setSevFilter(e.target.value)}>
                <option value="">{t("All attention levels")}</option>
                <option value="DESCRIPTIVE_HIGH">{t("High attention")}</option>
                <option value="DESCRIPTIVE_MEDIUM">{t("Medium attention")}</option>
                <option value="DESCRIPTIVE_LOW">{t("Low attention")}</option>
              </select>
              <span className="muted">{filtered.length}{' '}{t("gap(s)")}</span>
            </div>
          </>
        )}
      </section>

      {data && filtered.length === 0 && <section className="panel module-panel rc-section"><div className="empty-note">{t("No evidence gaps match the current filter.")}</div></section>}
      {data && [...grouped.entries()].map(([key, gaps]) => (
        <section className="panel module-panel rc-section" key={key}>
          <div className="panel-head"><div><h3>{key === '__unassigned__' ? t('Entity-level / cross-dimension') : dimName(key)}</h3><p>{gaps.length}{' '}{t("gap(s)")}</p></div></div>
          {gaps.map(gapCard)}
        </section>
      ))}
      {data && (
        <section className="panel module-panel rc-section">
          <div className="panel-head"><div><h3>{t("Gap detection methodology")}</h3></div></div>
          <ul className="rc-limitations">{data.methodology_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </section>
      )}
    </div>
  )
}
