import { useEffect, useMemo, useState } from 'react'
import type { CorporateAssessment } from '../../../../shared/types'
import type { DrillDetail } from '../../components/DetailDrawer'
import { DIMENSIONS } from '../shared'
import { computePropagation, dimName } from './propagation'
import { buildDecisionSummary } from './decision'
import RiskGraphView from './RiskGraphView'
import ScenarioSimulator from './ScenarioSimulator'
import { useTranslation } from '../../i18n/useTranslation'

export default function RiskIntelligence({ assessment, onOpenDetail, onSelectDimension, focusSection }: {
  assessment: CorporateAssessment
  onOpenDetail: (d: DrillDetail) => void
  onSelectDimension: (id: string) => void
  focusSection?: string
}) {
  const { t, language } = useTranslation()
  const [filterDim, setFilterDim] = useState<string | null>(null)
  const [highlightEdges, setHighlightEdges] = useState<string[]>([])

  const scores = useMemo<Record<string, number | null>>(() => {
    const m: Record<string, number | null> = {}
    for (const d of assessment.dimension_scores) m[d.dimension_id] = d.score
    return m
  }, [assessment])
  const paths = useMemo(() => computePropagation(scores), [scores])
  // Recompute when the language changes: evidence-gap/uncertainty/top-path labels are localized display strings.
  const decision = useMemo(() => buildDecisionSummary(assessment), [assessment, language])

  // Module 03 subpages focus the matching existing section of this page (graph / propagation / what-if / decision).
  useEffect(() => {
    if (!focusSection) return
    const t = window.setTimeout(() => {
      const el = document.getElementById(`ri-sec-${focusSection}`)
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' })
        el.classList.add('rc-focus-flash')
        window.setTimeout(() => el.classList.remove('rc-focus-flash'), 2600)
      }
    }, 120)
    return () => window.clearTimeout(t)
  }, [focusSection])

  return (
    <div className="corp-module">
      <div className="welcome-row">
        <div>
          <h2>{t("Risk Intelligence")}{' '}{assessment.entity_id.startsWith('MOCK') && <span className="mock-badge">{t("MOCK DATA")}</span>}</h2>
          <p>{t("Risk dependency graph, propagation analysis, what-if simulation and a traceable decision summary.")}</p>
        </div>
      </div>

      <section className="panel module-panel" id="ri-sec-graph">
        <div className="panel-head">
          <div><h3>{t("Risk Dependency Graph")}</h3><p>{t("Corporate entity · risk dimensions · risk events · evidence · inferred risk dependencies.")}</p></div>
          <label className="ri-filter">{t("Filter by dimension")}{' '}<select value={filterDim ?? ''} onChange={(e) => setFilterDim(e.target.value || null)}>
              <option value="">{t("All dimensions")}</option>
              {DIMENSIONS.map((d) => <option key={d.id} value={d.id}>{t(d.full)}</option>)}
            </select>
          </label>
        </div>
        <RiskGraphView assessment={assessment} onOpenDetail={onOpenDetail} onSelectDimension={onSelectDimension} filterDim={filterDim} highlightEdges={highlightEdges} />
      </section>

      <section className="panel module-panel" id="ri-sec-propagation">
        <div className="panel-head">
          <div><h3>{t("Risk Propagation Analysis")}</h3><p>{t("Modeled cross-dimension transmission paths (INFERRED — not observed evidence).")}</p></div>
          {highlightEdges.length > 0 && <button className="primary-button" onClick={() => setHighlightEdges([])}>{t("Clear highlight")}</button>}
        </div>
        {paths.length === 0 ? (
          <div className="empty-note">{t("Insufficient Evidence — no dimension scores are available to model propagation.")}</div>
        ) : (
          <>
            <table className="sim-table">
              <thead><tr><th>{t("Path")}</th><th>{t("Basis per hop")}</th><th>{t("Start score")}</th><th>{t("Modeled strength")}</th><th>{t("Type")}</th><th /></tr></thead>
              <tbody>
                {paths.slice(0, 8).map((p, i) => (
                  <tr key={p.nodes.join('>')} className={i === 0 ? 'ri-top' : ''}>
                    <td>{p.nodes.map(dimName).join(' → ')}</td>
                    <td>{p.edges.map((e) => t(e.rationale)).join(' ')}</td>
                    <td>{Math.round(p.startScore)}</td>
                    <td>{p.strength}</td>
                    <td><span className="ri-tag inferred">{t("INFERRED")}</span></td>
                    <td><button className="text-btn" onClick={() => setHighlightEdges(p.edges.map((e) => `inf:${e.from}->${e.to}`))}>{t("show on graph")}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted">{t("Modeled strength = (start score / 100) × product of modeled edge strengths. This is a heuristic estimate, NOT Evidence Confidence.")}</p>
          </>
        )}
      </section>

      <div id="ri-sec-what-if">
        <ScenarioSimulator assessment={assessment} />
      </div>

      <section className="panel module-panel" id="ri-sec-decision">
        <div className="panel-head"><div><h3>{t("Risk Decision Intelligence")}</h3><p>{t("Rule-based management summary — every item traces to backend fields or the INFERRED model.")}</p></div></div>
        <div className="grid-2">
          <div>
            <div className="ri-block"><b>{t("Top Risk Drivers")}{' '}<small>{t("[report.key_risk_drivers]")}</small></b>
              {decision.topDrivers.length === 0 ? <p className="muted">{t("Not available.")}</p> : decision.topDrivers.map((d) => <p key={d.dimensionId} className="ov-note">{t(d.name)}{' '}{t("· contribution")}{' '}{d.contribution.toFixed(1)}</p>)}
            </div>
            <div className="ri-block"><b>{t("Critical Risk Dependencies")}{' '}<small>{t("[INFERRED model]")}</small></b>
              {decision.criticalDependencies.length === 0 ? <p className="muted">{t("Not available.")}</p> : decision.criticalDependencies.map((e) => <p key={`${e.from}->${e.to}`} className="ov-note"><span className="ri-tag inferred">{t("INFERRED")}</span> {dimName(e.from)} → {dimName(e.to)} · {e.strength} · {t(e.rationale)}</p>)}
            </div>
            <div className="ri-block"><b>{t("Risk Propagation Paths")}{' '}<small>{t("[INFERRED model]")}</small></b>
              {decision.topPaths.length === 0 ? <p className="muted">{t("Insufficient Evidence.")}</p> : decision.topPaths.map((p) => <p key={p.path} className="ov-note">{p.path} · {p.strength}</p>)}
            </div>
          </div>
          <div>
            <div className="ri-block"><b>{t("Evidence Gaps")}{' '}<small>{t("[evidence_confidence / missing_dimensions]")}</small></b>
              {decision.evidenceGaps.length === 0 ? <p className="muted">{t("None.")}</p> : decision.evidenceGaps.map((g, i) => <p key={`${g}-${i}`} className="ov-note">{g}</p>)}
            </div>
            <div className="ri-block"><b>{t("Recommended Actions")}{' '}<small>{t("[report.recommended_attention]")}</small></b>
              {decision.recommendedActions.length === 0 ? <p className="muted">{t("Not available.")}</p> : decision.recommendedActions.map((r) => <p key={r} className="ov-note">{r}</p>)}
            </div>
            <div className="ri-block"><b>{t("Uncertainty & Limitations")}</b>
              {decision.uncertainty.map((u) => <p key={u} className="ov-note">{u}</p>)}
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
