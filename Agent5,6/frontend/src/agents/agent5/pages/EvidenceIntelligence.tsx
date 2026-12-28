import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { CircleAlert, ShieldCheck } from 'lucide-react'
import type { CorporateAssessment } from '../../../shared/types'
import type { DrillDetail } from '../components/DetailDrawer'
import { CONF_COLORS } from './shared'
import { EVIDENCE_STATES, EVIDENCE_CONFIDENCE_FORMULA, EVIDENCE_COMPONENTS, evidenceStateLabel, evidenceStateMeaning } from './explanation'
import { useTranslation } from '../i18n/useTranslation'

export default function EvidenceIntelligence({ assessment, onOpenDetail, selectedDimension }: { assessment: CorporateAssessment; onOpenDetail: (d: DrillDetail) => void; selectedDimension: string | null }) {
  const { t } = useTranslation()
  const conf = assessment.evidence_confidence
  const donutData = [
    { name: t('Verified'), value: conf.verified_count, color: CONF_COLORS.verified },
    { name: t('Unverified'), value: conf.unverified_count, color: CONF_COLORS.unverified },
    { name: t('Contradicted'), value: conf.contradictory_count, color: CONF_COLORS.contradictory },
    { name: t('Missing'), value: conf.missing_dimensions.length, color: CONF_COLORS.missing },
  ].filter((d) => d.value > 0)

  const openEvidence = () => onOpenDetail({ type: 'evidence' })

  return (
    <div className="corp-module">
      <div className="welcome-row"><div><h2>{t("Evidence Intelligence")}</h2><p>{t("Evidence confidence is independent of the risk score. Click for detail.")}</p></div></div>

      {selectedDimension && <div className="ev-note new-accent">{t("Dimension selected: per-dimension evidence detail is not available in contract v1.0.0 (evidence is aggregated across dimensions).")}{' '}<span className="new-badge">{t("NEW")}</span></div>}

      <section className="grid-2">
        <div className="panel module-panel clickable" onClick={openEvidence}>
          <div className="panel-head"><div><h3>{t("Evidence confidence")}</h3><p>{conf.confidence_level}</p></div><b className="corp-conf">{Math.round(conf.confidence_score * 100)}%</b></div>
          <div style={{ height: 220 }}>{donutData.length > 0
            ? <ResponsiveContainer width="100%" height="100%"><PieChart onClick={openEvidence}><Pie data={donutData} dataKey="value" nameKey="name" innerRadius={55} outerRadius={82} paddingAngle={2}>{donutData.map((d) => <Cell key={d.name} fill={d.color} />)}</Pie><Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} /><Legend wrapperStyle={{ fontSize: 11, color: '#74889b' }} /></PieChart></ResponsiveContainer>
            : <div className="empty-note">{t("No evidence supplied.")}</div>}
          </div>
        </div>

        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Verification status")}</h3><p>{t("Four-state evidence classification — click for detail")}</p></div></div>
          <div className="ev-stat clickable" onClick={openEvidence}><span className="ev-dot" style={{ background: CONF_COLORS.verified }} /><span>{t("Verified")}</span><b>{conf.verified_count}</b></div>
          <div className="ev-stat clickable" onClick={openEvidence}><span className="ev-dot" style={{ background: CONF_COLORS.unverified }} /><span>{t("Unverified (partially supported + pending)")}</span><b>{conf.unverified_count}</b></div>
          <div className="ev-stat clickable" onClick={openEvidence}><span className="ev-dot" style={{ background: CONF_COLORS.contradictory }} /><span>{t("Contradicted")}</span><b>{conf.contradictory_count}</b></div>
          <div className="ev-stat clickable" onClick={openEvidence}><span className="ev-dot" style={{ background: CONF_COLORS.missing }} /><span>{t("Missing dimensions")}</span><b>{conf.missing_dimensions.length}</b></div>
          <div className="ev-note"><ShieldCheck size={14} />{' '}{t("The frozen contract v1.0.0 aggregates")}{' '}<code>{t("partially_supported")}</code>{' '}{t("and")}{' '}<code>{t("pending")}</code>{' '}{t("into")}{' '}<code>{t("unverified_count")}</code>{t("; per-evidence status detail is not exposed by the current API.")}</div>
        </div>
      </section>

      <section className="panel module-panel clickable" onClick={openEvidence}>
        <div className="panel-head"><div><h3>{t("Coverage & sources")}</h3><p>{t("Reliability and coverage of supportive (verified) evidence")}</p></div></div>
        <div className="ov-status-row"><span>{t("Coverage ratio")}</span><b>{Math.round(conf.coverage_ratio * 100)}%</b></div>
        <div className="ov-status-row"><span>{t("Source reliability (mean)")}</span><b>{Math.round(conf.source_reliability_mean * 100)}%</b></div>
        <div className="ov-status-row"><span>{t("Freshness (mean days)")}</span><b>{conf.freshness_days_mean ?? 'N/A'}</b></div>
        <div className="ov-status-row"><span>{t("Covered dimensions")}</span><b>{conf.covered_dimensions.length}/{conf.covered_dimensions.length + conf.missing_dimensions.length}</b></div>
        {conf.human_review_flags.length > 0 && <div className="conf-flags">{conf.human_review_flags.map((f) => <span key={f}><CircleAlert size={13} /> {f}</span>)}</div>}
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Evidence methodology")}</h3><p>{t("Four verification states and how Evidence Confidence is computed.")}</p></div></div>
        <div className="ev-states">
          {EVIDENCE_STATES.map((s) => (
            <div key={s.id} className={`ev-state-row ${s.supportive ? 'ok' : ''}`}>
              <b>{evidenceStateLabel(s.id)}</b>
              {s.supportive && <span className="status-badge current">{t("supportive")}</span>}
              <span>{evidenceStateMeaning(s.meaning)}</span>
            </div>
          ))}
        </div>
        <div className="fx-formula"><span>{t("Formula")}</span><code>{EVIDENCE_CONFIDENCE_FORMULA}</code></div>
        {EVIDENCE_COMPONENTS.map((c) => (
          <div key={c.name} className="fx-source"><span>{t(c.name)}</span><code>{t(c.formula)}</code><small className="muted">{t(c.note)}</small></div>
        ))}
        <div className="ev-note"><ShieldCheck size={14} />{' '}{t("Per-evidence detail is not provided by contract v1.0.0 (aggregated counts only) — not fabricated.")}</div>
      </section>
    </div>
  )
}
