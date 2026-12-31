import { CircleAlert, LoaderCircle, RefreshCw, ShieldAlert } from 'lucide-react'
import type { CorporateAssessment } from '../../../shared/types'
import type { DrillDetail } from '../components/DetailDrawer'
import { DIMENSION_COLORS } from './shared'
import FormulaExplorer from './FormulaExplorer'
import ContributionWaterfall from './ContributionWaterfall'
import { overallScoreExplanation } from './explanation'
import { useTranslation } from '../i18n/useTranslation'

export default function Overview({ assessment, busy, onReload, onOpenDetail, selectedDimension, onSelectDimension }: {
  assessment: CorporateAssessment
  busy: boolean
  onReload: () => void
  onOpenDetail: (d: DrillDetail) => void
  selectedDimension: string | null
  onSelectDimension: (id: string) => void
}) {
  const { t } = useTranslation()
  const score = assessment.risk_score
  const conf = assessment.evidence_confidence
  const levelKey = assessment.risk_level.split(' ')[0].toLowerCase()
  const drivers = assessment.report.key_risk_drivers ?? []

  return (
    <div className="corp-module">
      <div className="welcome-row">
        <div>
          <h2>{t("Corporate Risk Overview")}{' '}{assessment.entity_id.startsWith('MOCK') && <span className="mock-badge">{t("MOCK DATA")}</span>}</h2>
          <p>{t("Deterministic six-dimension assessment for entity")}{' '}<b>{assessment.entity_id}</b>.</p>
        </div>
        <button className="primary-button" onClick={onReload} disabled={busy}>{busy ? <LoaderCircle className="spin" size={15} /> : <><RefreshCw size={15} />{' '}{t("Reload")}</>}</button>
      </div>

      <section className="grid-3">
        <div className="panel module-panel clickable" onClick={() => onOpenDetail({ type: 'overview' })}>
          <div className="panel-head"><div><h3>{t("Overall risk score")}</h3><p>{assessment.model_version}{' '}{t("· schema")}{' '}{assessment.schema_version}</p></div><span className={`risk-badge ${levelKey}`}>{assessment.risk_level}</span></div>
          <div className="corp-score-row">
            <div className="corp-score">{score === null ? 'N/A' : score}<small>/100</small></div>
            <div className="corp-facts">
              <span><b>{t("Evidence confidence")}</b> {Math.round(conf.confidence_score * 100)}% · {conf.confidence_level}</span>
              <span><b>{t("Completeness")}</b> {assessment.completeness_status}</span>
              <span><b>{t("Updated")}</b> {new Date(assessment.created_at).toLocaleString()}</span>
            </div>
          </div>
          <div className="corp-meter"><i style={{ width: `${score ?? 0}%` }} /></div>
          <div className="provider-pills"><span><ShieldAlert size={14} />{' '}{t("Thresholds: PENDING_APPROVAL")}</span><span><ShieldAlert size={14} />{' '}{t("Severity: PENDING_APPROVAL")}</span></div>
        </div>

        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Key risk signals")}</h3><p>{t("Largest weighted contributors — click to select and inspect")}</p></div></div>
          {drivers.length > 0
            ? drivers.map((d) => <div className={`ov-driver clickable ${selectedDimension === d.dimension_id ? 'selected' : ''}`} key={d.dimension_id} onClick={() => onSelectDimension(d.dimension_id)}><span className="ov-dot" style={{ background: DIMENSION_COLORS[d.dimension_id] ?? '#6e96ff' }} /><span>{t(d.dimension_name)}</span><b>{d.weighted_contribution.toFixed(1)}</b></div>)
            : <p className="muted">{t("No contributions available.")}</p>}
        </div>

        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Assessment status")}</h3></div></div>
          <div className="ov-status-row"><span>{t("Entity ID")}</span><b>{assessment.entity_id}</b></div>
          <div className="ov-status-row"><span>{t("Assessment")}</span><b>{assessment.assessment_id ?? 'N/A'}</b></div>
          <div className="ov-status-row"><span>{t("Completeness")}</span><b>{assessment.completeness_status}</b></div>
          <div className="ov-status-row"><span>{t("Missing dimensions")}</span><b>{assessment.missing_dimensions.length ? assessment.missing_dimensions.length : t('None')}</b></div>
          {assessment.missing_dimensions.length > 0 && <div className="missing-note"><CircleAlert size={15} /> {assessment.missing_dimensions.map((m) => t(m)).join(', ')}</div>}
        </div>
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Score composition & methodology")}</h3><p>{t("How the overall risk score is computed (transparent, reproducible).")}</p></div></div>
        <ContributionWaterfall assessment={assessment} />
        <FormulaExplorer block={overallScoreExplanation(assessment)} />
      </section>
    </div>
  )
}
