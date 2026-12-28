import type { CorporateAssessment } from '../../../shared/types'
import { DIMENSION_COLORS, DIMENSIONS } from './shared'
import ContributionWaterfall from './ContributionWaterfall'
import FormulaExplorer from './FormulaExplorer'
import { EVIDENCE_COMPONENTS, EVIDENCE_CONFIDENCE_FORMULA, EVIDENCE_STATES, overallScoreExplanation, evidenceStateLabel, evidenceStateMeaning } from './explanation'
import { useTranslation } from '../i18n/useTranslation'

const num = (v: number | null | undefined, digits = 2) => (v === null || v === undefined || Number.isNaN(Number(v)) ? 'N/A' : Number(v).toFixed(digits))

/** 02 · Score Contribution — reuse of the existing ContributionWaterfall + dimension contribution fields. */
export function ScoreContributionView({ assessment }: { assessment: CorporateAssessment }) {
  const { t } = useTranslation()
  const dims = assessment.dimension_scores
  const total = dims.reduce((s, d) => s + (d.weighted_contribution ?? 0), 0)
  return (
    <div className="corp-module">
      <div className="welcome-row">
        <div>
          <h2>{t("Score Contribution")}</h2>
          <p>{t("How each available dimension contributes to the overall risk score: weighted_contribution = effective_weight × score. Missing dimensions are excluded, never counted as zero.")}</p>
        </div>
      </div>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Score composition (Σ weighted_contribution)")}</h3><p>{t("Each segment is one dimension's weighted contribution; the sum equals the overall risk score.")}</p></div></div>
        <ContributionWaterfall assessment={assessment} />
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Weighted contribution per dimension")}</h3><p>{t("effective_weight = weight / Σ weights over available dimensions. Values come from the deterministic engine (CURRENT fields).")}</p></div></div>
        <div className="rc-table-wrap">
          <table className="rc-table">
            <thead><tr><th>{t("Dimension")}</th><th>{t("Status")}</th><th>{t("Score")}</th><th>{t("Weight")}</th><th>{t("Effective weight")}</th><th>{t("Weighted contribution")}</th></tr></thead>
            <tbody>
              {dims.map((d) => (
                <tr key={d.dimension_id}>
                  <td><span className="ov-dot" style={{ background: DIMENSION_COLORS[d.dimension_id] ?? '#6e96ff', display: 'inline-block', marginRight: 6 }} /><b>{t(DIMENSIONS.find((x) => x.id === d.dimension_id)?.full ?? d.dimension_name)}</b></td>
                  <td><span className={`rc-chip ${d.status === 'available' ? 'ok' : 'muted'}`}>{t(d.status)}</span></td>
                  <td>{d.score === null ? 'N/A' : `${Math.round(d.score)} / 100`}</td>
                  <td>{(d.weight * 100).toFixed(1)}%</td>
                  <td>{d.effective_weight === null ? '—' : num(d.effective_weight, 4)}</td>
                  <td><b>{d.weighted_contribution === null ? '—' : num(d.weighted_contribution)}</b></td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td><b>{t("Total (Σ weighted_contribution)")}</b></td>
                <td />
                <td />
                <td />
                <td />
                <td><b>{num(total)}{' '}{t("→ risk_score")}{' '}{assessment.risk_score === null ? 'N/A' : assessment.risk_score}</b></td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p className="muted rc-foot">{t("Overall risk score is produced by the deterministic Risk Engine only. Risk-level thresholds remain PENDING_APPROVAL.")}</p>
      </section>
    </div>
  )
}

/** 02 · Calculation Methodology — reuse of the existing FormulaExplorer + explanation constants. */
export function CalculationMethodologyView({ assessment }: { assessment: CorporateAssessment }) {
  const { t } = useTranslation()
  const block = overallScoreExplanation(assessment)
  return (
    <div className="corp-module">
      <div className="welcome-row">
        <div>
          <h2>{t("Calculation Methodology")}</h2>
          <p>{t("Transparent, reproducible formulas behind the risk score and the independent evidence confidence. Every block states its formula, steps, data source and limitations.")}</p>
        </div>
      </div>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Overall risk score — formula & worked steps")}</h3><p>{t("Static explanation of CURRENT engine fields (not a recalculation of the official value).")}</p></div></div>
        <FormulaExplorer block={block} />
      </section>

      <section className="grid-2">
        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Evidence Confidence — independent formula")}</h3><p>{t("Evidence confidence is computed independently of the risk score.")}</p></div></div>
          <div className="fx-formula"><span>{t("Formula")}</span><code>{EVIDENCE_CONFIDENCE_FORMULA}</code></div>
          {EVIDENCE_COMPONENTS.map((c) => (
            <div className="fx-source" key={c.name}><span>{t(c.name)}</span><code>{t(c.formula)}</code><small className="muted">{t(c.note)}</small></div>
          ))}
        </div>
        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Evidence states (4-state verification)")}</h3><p>{t("Only")}{' '}<code>{t("verified")}</code>{' '}{t("evidence is counted as supportive.")}</p></div></div>
          {EVIDENCE_STATES.map((s) => (
            <div className="fx-source" key={s.id}><span>{evidenceStateLabel(s.id)}</span><code>{s.supportive ? t('supportive') : t('not supportive')}</code><small className="muted">{evidenceStateMeaning(s.meaning)}</small></div>
          ))}
        </div>
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Methodology notes & limitations")}</h3><p>{t("Scope of the current assessment")}{' '}<code>{assessment.entity_id}</code>.</p></div></div>
        {(block.limitations ?? []).length === 0 ? <p className="ov-note">{t("No assessment-specific limitations reported for this snapshot.")}</p> : (block.limitations ?? []).map((l, i) => <p key={i} className="ov-note">{l}</p>)}
        <p className="ov-note">{t("Risk-level thresholds and severity mapping remain PENDING_APPROVAL; monitoring-derived dimension scores remain PROVISIONAL. The AI explanation is narrative only and never overrides the deterministic score, dimension scores or evidence confidence.")}</p>
      </section>
    </div>
  )
}
