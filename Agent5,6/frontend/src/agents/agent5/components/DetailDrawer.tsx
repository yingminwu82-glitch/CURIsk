import { useEffect } from 'react'
import { CheckCircle2, CircleAlert, Clock3, X } from 'lucide-react'
import type { AssessmentSnapshot, CorporateAssessment } from '../../../shared/types'
import { DIMENSION_COLORS, DIMENSIONS } from '../pages/shared'
import FormulaExplorer from '../pages/FormulaExplorer'
import { dimensionExplanation } from '../pages/explanation'
import { useTranslation } from '../i18n/useTranslation'

export type DrillDetail =
  | { type: 'dimension'; dimensionId: string }
  | { type: 'evidence' }
  | { type: 'trend'; index: number }
  | { type: 'event'; eventId: string }
  | { type: 'overview' }

export default function DetailDrawer({ detail, assessment, history, onClose }: {
  detail: DrillDetail | null
  assessment: CorporateAssessment
  history: AssessmentSnapshot[]
  onClose: () => void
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
    <aside className="panel-drawer" role="dialog" aria-modal="false" aria-label={t('Analysis detail')}>
      <div className="drawer-head">
        <div className="eyebrow">{t('ANALYSIS DETAIL')}</div>
        <button className="drawer-close" onClick={onClose} aria-label={t('Close')}><X size={17} /></button>
      </div>
      {detail.type === 'dimension' && <DimensionDetail dimensionId={detail.dimensionId} assessment={assessment} history={history} />}
      {detail.type === 'evidence' && <EvidenceDetail assessment={assessment} />}
      {detail.type === 'trend' && <TrendDetail index={detail.index} history={history} />}
      {detail.type === 'event' && <EventDetail eventId={detail.eventId} assessment={assessment} />}
      {detail.type === 'overview' && <OverviewDetail assessment={assessment} />}
    </aside>
  )
}

function DimensionDetail({ dimensionId, assessment, history }: { dimensionId: string; assessment: CorporateAssessment; history: AssessmentSnapshot[] }) {
  const { t } = useTranslation()
  const d = assessment.dimension_scores.find((x) => x.dimension_id === dimensionId)
  if (!d) return <p className="muted">{t('Dimension not found.')}</p>
  const historical = history.map((h, i) => ({ index: i + 1, score: h.dimension_scores_snapshot?.[dimensionId] ?? null }))
  const relatedEvents = (assessment.events ?? []).filter((e) => e.dimension_id === dimensionId)
  const block = dimensionExplanation(assessment, dimensionId)
  return (
    <div className="detail-body">
      <h3>{t(d.dimension_name)}</h3>
      <span className="detail-badge" style={{ background: DIMENSION_COLORS[dimensionId] ?? '#6e96ff' }}>{t(DIMENSIONS.find((x) => x.id === dimensionId)?.label ?? dimensionId)}</span>
      <div className="detail-fact"><span>{t('Score')}</span><b>{d.score === null ? 'N/A' : `${Math.round(d.score)}/100`}</b></div>
      <div className="detail-fact"><span>{t('Weight')}</span><b>{(d.weight * 100).toFixed(1)}%</b></div>
      <div className="detail-fact"><span>{t('Weighted contribution')}</span><b>{d.weighted_contribution?.toFixed(1) ?? '—'}</b></div>
      <div className="detail-fact"><span>{t('Status')}</span><b>{t(d.status)}</b></div>
      {block && <div className="drawer-section"><b>{t('Calculation')}</b><FormulaExplorer block={block} /></div>}
      <div className="drawer-section"><b>{t('Historical comparison')}</b>{historical.length > 0 ? historical.map((h) => <p key={h.index}>{t('Assessment {index}', { index: h.index })}: {h.score === null || h.score === undefined ? 'N/A' : `${Math.round(h.score)}/100`}</p>) : <p className="muted">{t('No history.')}</p>}</div>
      <div className="drawer-section"><b>{t('Related events')} <span className="new-badge">{t('NEW')}</span></b>{relatedEvents.length > 0 ? relatedEvents.map((e) => <p key={e.event_id}>{e.event_type.replace(/_/g, ' ')} · {new Date(e.event_time).toLocaleString()}</p>) : <p className="muted">{t('No events for this dimension.')}</p>}</div>
    </div>
  )
}

function EvidenceDetail({ assessment }: { assessment: CorporateAssessment }) {
  const { t } = useTranslation()
  const c = assessment.evidence_confidence
  return (
    <div className="detail-body">
      <h3>{t('Evidence Confidence')}</h3>
      <div className="detail-fact"><span>{t('Confidence')}</span><b>{Math.round(c.confidence_score * 100)}% · {c.confidence_level}</b></div>
      <div className="detail-fact"><span>{t('Verified')}</span><b>{c.verified_count}</b></div>
      <div className="detail-fact"><span>{t('Unverified (partially supported + pending)')}</span><b>{c.unverified_count}</b></div>
      <div className="detail-fact"><span>{t('Contradicted')}</span><b>{c.contradictory_count}</b></div>
      <div className="detail-fact"><span>{t('Coverage')}</span><b>{Math.round(c.coverage_ratio * 100)}%</b></div>
      <div className="drawer-section"><b>{t('Human review flags')}</b>{c.human_review_flags.length ? c.human_review_flags.map((f) => <p key={f}><CircleAlert size={13} /> {f}</p>) : <p className="muted">{t('None.')}</p>}</div>
      <div className="drawer-section"><b>{t('Per-evidence detail')}</b><p className="muted">{t('Not available in contract v1.0.0 (aggregated counts only).')}</p></div>
    </div>
  )
}

function TrendDetail({ index, history }: { index: number; history: AssessmentSnapshot[] }) {
  const { t } = useTranslation()
  const s = history[index - 1]
  if (!s) return <p className="muted">{t('Snapshot not found.')}</p>
  const dims = Object.entries(s.dimension_scores_snapshot ?? {})
  const dimLabel = (k: string) => t(DIMENSIONS.find((d) => d.id === k)?.full ?? k.replace(/_/g, ' '))
  return (
    <div className="detail-body">
      <h3>{t('Assessment {index}', { index })}</h3>
      <div className="detail-fact"><span>{t('Risk score')}</span><b>{s.risk_score ?? 'N/A'}</b></div>
      <div className="detail-fact"><span>{t('Risk level')}</span><b>{s.risk_level}</b></div>
      <div className="detail-fact"><span>{t('Timestamp')}</span><b>{new Date(s.created_at).toLocaleString()}</b></div>
      <div className="drawer-section"><b>{t('Dimension scores at this snapshot')}</b>{dims.map(([k, v]) => <p key={k}>{dimLabel(k)}: {v === null || v === undefined ? 'N/A' : Math.round(Number(v))}</p>)}</div>
    </div>
  )
}

function EventDetail({ eventId, assessment }: { eventId: string; assessment: CorporateAssessment }) {
  const { t } = useTranslation()
  const e = assessment.events.find((x) => x.event_id === eventId)
  if (!e) return <p className="muted">{t('Event not found.')}</p>
  return (
    <div className="detail-body">
      <h3>{e.event_type.replace(/_/g, ' ')}</h3>
      <div className="detail-fact"><span>{t('Event ID')}</span><b>{e.event_id}</b></div>
      <div className="detail-fact"><span>{t('Dimension')}</span><b>{e.dimension_id ? t(DIMENSIONS.find((d) => d.id === e.dimension_id)?.full ?? e.dimension_id) : t('unclassified')}</b></div>
      <div className="detail-fact"><span>{t('Time')}</span><b>{new Date(e.event_time).toLocaleString()}</b></div>
      <div className="detail-fact"><span>{t('Related evidence')}</span><b>{e.evidence_ids.length}</b></div>
      {e.description && <div className="drawer-section"><b>{t('Description')}</b><p>{e.description}</p></div>}
      <div className="drawer-section"><b>{t('Severity')}</b><p className="muted">{t('Not available — severity mapping is PENDING_APPROVAL.')}</p></div>
    </div>
  )
}

function OverviewDetail({ assessment }: { assessment: CorporateAssessment }) {
  const { t } = useTranslation()
  return (
    <div className="detail-body">
      <h3>{t('Assessment Overview')}</h3>
      <div className="detail-fact"><span>{t('Risk score')}</span><b>{assessment.risk_score ?? 'N/A'}</b></div>
      <div className="detail-fact"><span>{t('Risk level')}</span><b>{assessment.risk_level}</b></div>
      <div className="detail-fact"><span>{t('Completeness')}</span><b>{assessment.completeness_status}</b></div>
      <div className="drawer-section"><b>{t('Key risk drivers')}</b>{assessment.report.key_risk_drivers.map((d) => <p key={d.dimension_id}>{t(d.dimension_name)} · {d.weighted_contribution.toFixed(1)}</p>)}</div>
      <div className="drawer-section"><b>{t('Missing information')}</b>{assessment.report.missing_information.map((m) => <p key={m}><Clock3 size={13} /> {m}</p>)}</div>
      <div className="ev-note"><CheckCircle2 size={14} /> {t('Risk score, level, dimension scores and confidence are produced by the deterministic engine only.')}</div>
    </div>
  )
}
