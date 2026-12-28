import { CheckCircle2, Clock3, FileText, ShieldCheck } from 'lucide-react'
import type { CorporateAssessment } from '../../../shared/types'
import type { DrillDetail } from '../components/DetailDrawer'
import { aiExplanationTrace } from './explanation'
import { useTranslation } from '../i18n/useTranslation'

export default function AIExplanation({ assessment, onOpenDetail }: { assessment: CorporateAssessment; onOpenDetail: (d: DrillDetail) => void }) {
  const { t } = useTranslation()
  const rep = assessment.report
  return (
    <div className="corp-module">
      <div className="welcome-row"><div><h2>{t("AI Risk Explanation")}</h2><p>{t("Evidence-grounded narrative. It never overrides the deterministic risk score.")}</p></div></div>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Executive summary")}</h3></div><FileText size={16} /></div>
        <p className="corp-summary">{rep.executive_summary}</p>
      </section>

      <section className="grid-2">
        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Key risk drivers")}</h3><p>{t("Click to inspect a dimension")}</p></div></div>
          {rep.key_risk_drivers.length > 0
            ? rep.key_risk_drivers.map((d) => <div className="ov-driver clickable" key={d.dimension_id} onClick={() => onOpenDetail({ type: 'dimension', dimensionId: d.dimension_id })}><span>{t(d.dimension_name)}</span><b>{d.weighted_contribution.toFixed(1)}</b></div>)
            : <p className="muted">{t("No drivers available.")}</p>}
        </div>
        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Recommended attention")}</h3></div></div>
          {rep.recommended_attention.map((m) => <p key={m} className="ov-note"><CheckCircle2 size={13} /> {m}</p>)}
        </div>
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Dimension explanations")}</h3><p>{t("Click to inspect a dimension")}</p></div></div>
        {assessment.dimension_scores.map((d) => (
          <div className="ov-status-row clickable" key={d.dimension_id} onClick={() => onOpenDetail({ type: 'dimension', dimensionId: d.dimension_id })}>
            <span>{t(d.dimension_name)}</span>
            <b>{d.score === null ? t('no score available') : `${Math.round(d.score)}/100`}</b>
          </div>
        ))}
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Missing information & limitations")}</h3></div></div>
        {rep.missing_information.map((m) => <p key={m} className="ov-note"><Clock3 size={13} /> {m}</p>)}
        <div className="ev-note"><ShieldCheck size={14} />{' '}{t("The formal risk score, risk level, dimension scores and evidence confidence are produced by the deterministic backend engine only.")}</div>
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Traceability — where each explanation comes from")}</h3><p>{t("Maps report sections to their data source.")}</p></div></div>
        {aiExplanationTrace(assessment).map((tr) => (
          <div key={tr.field} className="fx-source"><span>{tr.field}</span><code>{tr.source}</code><small className="muted">{tr.value}</small></div>
        ))}
      </section>
    </div>
  )
}
