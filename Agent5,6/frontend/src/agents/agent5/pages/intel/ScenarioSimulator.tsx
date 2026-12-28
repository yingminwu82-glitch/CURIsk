import { useEffect, useMemo, useState } from 'react'
import type { CorporateAssessment } from '../../../../shared/types'
import { DIMENSIONS } from '../shared'
import { clampScore, simulateScore } from './scenario'
import { computePropagation, dimName } from './propagation'
import { EVENT_DIMENSION_CLASSIFICATION, HYPOTHETICAL_EVENT_TYPES } from './eventTaxonomy'
import { useTranslation } from '../../i18n/useTranslation'

interface HypoEvent { id: number; type: string; dimId: string; uplift: number }
interface SavedScenario { id: number; name: string; scores: Record<string, number | null>; total: number | null }

function fmtDelta(v: number | null): string {
  if (v === null) return '—'
  return `${v > 0 ? '+' : ''}${v}`
}

export default function ScenarioSimulator({ assessment }: { assessment: CorporateAssessment }) {
  const { t } = useTranslation()
  const baseScores = useMemo<Record<string, number | null>>(() => {
    const m: Record<string, number | null> = {}
    for (const d of assessment.dimension_scores) m[d.dimension_id] = d.score
    return m
  }, [assessment])
  const weights = useMemo<Record<string, number>>(() => {
    const m: Record<string, number> = {}
    for (const d of assessment.dimension_scores) m[d.dimension_id] = d.weight
    return m
  }, [assessment])

  const [simScores, setSimScores] = useState<Record<string, number | null>>(() => ({ ...baseScores }))
  const [hypo, setHypo] = useState<HypoEvent[]>([])
  const [hypoType, setHypoType] = useState(HYPOTHETICAL_EVENT_TYPES[0])
  const [hypoUplift, setHypoUplift] = useState(15)
  const [saved, setSaved] = useState<SavedScenario[]>([])
  const [seq, setSeq] = useState(1)

  useEffect(() => {
    setSimScores({ ...baseScores })
    setHypo([])
    setSaved([])
  }, [baseScores])

  const base = useMemo(() => simulateScore(baseScores, weights), [baseScores, weights])
  const sim = useMemo(() => simulateScore(simScores, weights), [simScores, weights])
  const basePaths = useMemo(() => computePropagation(baseScores), [baseScores])
  const simPaths = useMemo(() => computePropagation(simScores), [simScores])

  const basePathStrength = useMemo(() => {
    const m: Record<string, number> = {}
    for (const p of basePaths) m[p.nodes.join('>')] = p.strength
    return m
  }, [basePaths])

  const setDim = (id: string, value: number) => setSimScores((s) => ({ ...s, [id]: clampScore(value) }))
  const reset = () => { setSimScores({ ...baseScores }); setHypo([]) }

  const addHypo = () => {
    const dimId = EVENT_DIMENSION_CLASSIFICATION[hypoType]
    if (!dimId) return
    const cur = simScores[dimId] ?? 0
    setSimScores((s) => ({ ...s, [dimId]: clampScore(cur + hypoUplift) }))
    setHypo((h) => [...h, { id: seq, type: hypoType, dimId, uplift: hypoUplift }])
    setSeq((n) => n + 1)
  }

  const saveScenario = () => {
    setSaved((s) => [...s, { id: seq, name: t('Scenario {n}', { n: s.length + 1 }), scores: { ...simScores }, total: sim.score }])
    setSeq((n) => n + 1)
  }

  const totalDelta = base.score !== null && sim.score !== null ? Math.round((sim.score - base.score) * 100) / 100 : null

  return (
    <section className="panel module-panel">
      <div className="panel-head">
        <div><h3>{t("What-if Scenario Simulator")}</h3><p>{t("Adjust dimension scores or add a hypothetical event; results are computed in-browser.")}</p></div>
        <span className="sim-badge">{t("SIMULATED")}</span>
      </div>
      <div className="ev-note">{t("SIMULATED: computed with the corporate_risk_v1 formula (Σ effective_weight × score) in the browser. It is NOT written to assessment history and is NOT an official rating.")}</div>

      <div className="grid-2 sim-grid">
        <div>
          <div className="sim-head"><b>{t("Simulated dimension scores")}</b><button className="primary-button" onClick={reset}>{t("Reset")}</button></div>
          {DIMENSIONS.map((d) => {
            const val = simScores[d.id]
            const baseVal = baseScores[d.id]
            return (
              <label className="slider-row" key={d.id}>
                <span className="slider-label"><b>{t(d.full)}</b><small>{val == null ? t('unavailable (excluded)') : t('sim {sim} · base {base}', { sim: Math.round(val), base: baseVal ?? 'N/A' })}</small></span>
                <input type="range" min="0" max="100" step="1" value={val ?? 0} onChange={(e) => setDim(d.id, Number(e.target.value))} />
                <span className="slider-value">{val == null ? '—' : Math.round(val)}</span>
              </label>
            )
          })}
        </div>

        <div>
          <div className="sim-total">
            <div><small>{t("Base risk score")}</small><b>{base.score ?? 'N/A'}</b></div>
            <span>→</span>
            <div><small>{t("Simulated score")}</small><b>{sim.score ?? 'N/A'}</b></div>
            <div className={`sim-delta ${totalDelta && totalDelta > 0 ? 'up' : totalDelta && totalDelta < 0 ? 'down' : ''}`}>Δ {fmtDelta(totalDelta)}</div>
          </div>
          <table className="sim-table">
            <thead><tr><th>{t("Dimension")}</th><th>{t("Base")}</th><th>{t("Sim")}</th><th>Δ</th><th>{t("Base contrib")}</th><th>{t("Sim contrib")}</th></tr></thead>
            <tbody>
              {sim.dimensions.map((d) => {
                const b = base.dimensions.find((x) => x.id === d.id)
                const sd = d.score == null ? null : Math.round(d.score) - (b?.score == null ? 0 : Math.round(b.score))
                return (
                  <tr key={d.id}>
                    <td>{dimName(d.id)}</td>
                    <td>{b?.score == null ? 'N/A' : Math.round(b.score)}</td>
                    <td>{d.score == null ? 'N/A' : Math.round(d.score)}</td>
                    <td>{d.score == null || b?.score == null ? '—' : fmtDelta(sd)}</td>
                    <td>{b?.contribution == null ? '—' : b.contribution.toFixed(1)}</td>
                    <td>{d.contribution == null ? '—' : d.contribution.toFixed(1)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="sim-block">
        <b>{t("Hypothetical risk event")}{' '}<span className="sim-badge">{t("HYPOTHETICAL")}</span></b>
        <div className="sim-hypo-row">
          <select value={hypoType} onChange={(e) => setHypoType(e.target.value)}>
            {HYPOTHETICAL_EVENT_TYPES.map((t) => <option key={t} value={t}>{t.replace(/_/g, ' ')} → {dimName(EVENT_DIMENSION_CLASSIFICATION[t])}</option>)}
          </select>
          <label>{t("uplift")}{' '}<input type="number" min={0} max={100} value={hypoUplift} onChange={(e) => setHypoUplift(Number(e.target.value))} /></label>
          <button className="primary-button" onClick={addHypo}>{t("Add hypothetical event")}</button>
        </div>
        {hypo.length > 0 && <div className="sim-hypo-list">{hypo.map((h) => <span key={h.id} className="driver-chip">{t("HYPOTHETICAL ·")}{' '}{h.type.replace(/_/g, ' ')} → {dimName(h.dimId)} (+{h.uplift})</span>)}</div>}
        <p className="muted">{t("Event severity mapping is PENDING_APPROVAL; the uplift is user-supplied, not an approved severity.")}</p>
      </div>

      <div className="sim-block">
        <div className="sim-head">
          <b>{t("Saved scenarios & comparison")}</b>
          <button className="primary-button" onClick={saveScenario}>{t("Save scenario")}</button>
        </div>
        {saved.length === 0 ? <p className="muted">{t("No saved scenarios yet.")}</p> : (
          <table className="sim-table">
            <thead><tr><th>{t("Scenario")}</th>{DIMENSIONS.map((d) => <th key={d.id}>{t(d.label)}</th>)}<th>{t("Total")}</th><th>{t("Δ vs base")}</th></tr></thead>
            <tbody>
              <tr><td>{t("Base")}</td>{DIMENSIONS.map((d) => <td key={d.id}>{baseScores[d.id] == null ? 'N/A' : Math.round(baseScores[d.id] as number)}</td>)}<td>{base.score ?? 'N/A'}</td><td>—</td></tr>
              {saved.map((s) => (
                <tr key={s.id}>
                  <td>{s.name}</td>
                  {DIMENSIONS.map((d) => <td key={d.id}>{s.scores[d.id] == null ? 'N/A' : Math.round(s.scores[d.id] as number)}</td>)}
                  <td>{s.total ?? 'N/A'}</td>
                  <td>{base.score !== null && s.total !== null ? fmtDelta(Math.round((s.total - base.score) * 100) / 100) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="sim-block">
        <b>{t("Propagation paths after simulation")}{' '}<span className="sim-badge">{t("INFERRED")}</span></b>
        {simPaths.length === 0 ? <p className="muted">{t("Insufficient Evidence — no dimension scores available.")}</p> : (
          <table className="sim-table">
            <thead><tr><th>{t("Path (modeled)")}</th><th>{t("Base strength")}</th><th>{t("Sim strength")}</th><th>Δ</th></tr></thead>
            <tbody>
              {simPaths.slice(0, 4).map((p) => {
                const key = p.nodes.join('>')
                const b = basePathStrength[key]
                const delta = b == null ? null : Math.round((p.strength - b) * 1000) / 1000
                return (
                  <tr key={key}>
                    <td>{p.nodes.map(dimName).join(' → ')}</td>
                    <td>{b == null ? '—' : b}</td>
                    <td>{p.strength}</td>
                    <td>{fmtDelta(delta)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
        <p className="muted">{t("Propagation strength = (source score / 100) × product of modeled edge strengths; it is NOT Evidence Confidence.")}</p>
      </div>
    </section>
  )
}
