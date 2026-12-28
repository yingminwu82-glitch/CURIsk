import { Bar, BarChart, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { ChangeDimension, RiskChangeComparison } from '../../../../shared/types'
import { RISK_DOWN, RISK_NEUTRAL, RISK_UP, barColor, dirClass, dirLabel, dimName, fmt, fmtPct, fmtSigned, ts } from './helpers'
import { useTranslation } from '../../i18n/useTranslation'

export type ChangeSelection =
  | { kind: 'dimension'; id: string }
  | { kind: 'event'; id: string }
  | { kind: 'evidence'; id: string }
  | null

// --- A. Risk Change Overview ---------------------------------------------------
export function ChangeOverview({ cmp }: { cmp: RiskChangeComparison }) {
  const { t } = useTranslation()
  const o = cmp.overall
  if (!o) return null
  const d = cmp.decomposition ?? {}
  const mc = cmp.missing_information
  const ec = cmp.evidence_confidence
  const eg = ec?.previous as { confidence_score?: number; verified_count?: number; unverified_count?: number; contradictory_count?: number } | null
  const cg = ec?.current as { confidence_score?: number; verified_count?: number; unverified_count?: number; contradictory_count?: number } | null
  const limitations = cmp.limitations ?? []

  return (
    <section className="panel module-panel rc-section" id="rc-sec-overview">
      <div className="panel-head">
        <div>
          <h3>{t("Risk change overview")}</h3>
          <p>{t("Two real Assessment Snapshots:")}{' '}<code>{cmp.previous_snapshot?.snapshot_id}</code> → <code>{cmp.current_snapshot?.snapshot_id}</code>{t(". Scores come from the deterministic engine; nothing is recalculated as an official value here.")}</p>
        </div>
        <span className={`rc-nature ${cmp.data_nature === 'HYPOTHETICAL' ? 'hypothetical' : cmp.data_nature === 'MOCK' ? 'mock' : 'real'}`}>{cmp.data_nature}</span>
      </div>

      <div className="rc-kpis">
        <div className="rc-kpi">
          <small>{t("Previous risk score")}</small>
          <b>{fmt(o.previous_score)}</b>
          <span>{ts(o.previous_created_at)}</span>
          <code>{cmp.previous_snapshot?.snapshot_id}</code>
        </div>
        <div className="rc-kpi">
          <small>{t("Current risk score")}</small>
          <b>{fmt(o.current_score)}</b>
          <span>{ts(o.current_created_at)}</span>
          <code>{cmp.current_snapshot?.snapshot_id}</code>
        </div>
        <div className="rc-kpi">
          <small>{t("Absolute change")}</small>
          <b className={`rc-${dirClass(o.change_direction)}`}>{o.absolute_change === null ? 'N/A' : `${o.absolute_change > 0 ? '+' : ''}${fmt(o.absolute_change)}`}</b>
          <span>{t("points (0–100 scale)")}</span>
        </div>
        <div className="rc-kpi">
          <small>{t("Change direction")}</small>
          <b className={`rc-${dirClass(o.change_direction)}`}>{dirLabel(o.change_direction)}</b>
          <span>{o.weights_changed ? t('weights differ between snapshots') : t('weights identical in both snapshots')}</span>
        </div>
      </div>

      {o.weights_changed && (
        <div className="rc-notice warn">
          <b>{t("Weights differ between the two snapshots.")}</b>{' '}{t("A weight change is a methodology/preference change, not an observed change in the company's risk. The decomposition below separates the risk-data effect from the weight effect.")}{' '}</div>
      )}

      {d.comparable ? (
        <>
          <div className="rc-decomp-grid">
            <div className="rc-decomp-card">
              <small>{t("Risk-data effect")}</small>
              <b className={dirClass((d.data_only ?? 0) > 0 ? 'increase' : (d.data_only ?? 0) < 0 ? 'decrease' : 'unchanged')}>{fmtSigned(d.data_only, 4)}</b>
              <span>{t("dimension scores & availability changed, previous weights held")}</span>
            </div>
            <div className="rc-decomp-card">
              <small>{t("Weight effect")}</small>
              <b className={dirClass((d.weight_only ?? 0) > 0 ? 'increase' : (d.weight_only ?? 0) < 0 ? 'decrease' : 'unchanged')}>{fmtSigned(d.weight_only, 4)}</b>
              <span>{t("weights changed, previous dimension scores held")}</span>
            </div>
            <div className="rc-decomp-card">
              <small>{t("Interaction (both changed)")}</small>
              <b>{fmtSigned(d.interaction, 4)}</b>
              <span>{t("present only when data and weights change together")}</span>
            </div>
            <div className="rc-decomp-card">
              <small>{t("Total change (decomposition)")}</small>
              <b>{fmtSigned(d.total_change, 4)}</b>
              <span>{t("engine Δ")}{' '}{fmtSigned(d.engine_delta, 2)}{' '}{t("· difference")}{' '}{fmtSigned(d.decomposition_vs_engine_delta, 4)}{' '}{t("(rounding)")}</span>
            </div>
          </div>
          <div className="rc-decomp-split" id="rc-shapley-split">
            <span>{t("Attributed split (2-factor Shapley): risk data")}{' '}<b>{fmtSigned(d.data_attributed, 4)}</b>{' '}{t("· weights")}{' '}<b>{fmtSigned(d.weight_attributed, 4)}</b></span>
            <span className={`rc-chip ${d.exact_consistency ? 'ok' : 'warn'}`}>
              {d.exact_consistency ? t('Exact: recomputed scores match the stored snapshot scores') : t('Recomputed score differs from the stored snapshot score — see limitations')}
            </span>
          </div>
          <p className="muted rc-method">{t("Counterfactuals: f(previous) =")}{' '}{fmt(d.previous_score_recomputed, 4)}{' '}{t("· f(current data, previous weights) =")}{' '}{fmt(d.counterfactual_current_data_previous_weights, 4)}{' '}{t("· f(previous data, current weights) =")}{' '}{fmt(d.counterfactual_previous_data_current_weights, 4)}{' '}{t("· f(current) =")}{' '}{fmt(d.current_score_recomputed, 4)}
          </p>
          <p className="muted rc-method">{d.method_note}</p>
          {(d.limitations ?? []).map((l, i) => <div className="rc-notice warn" key={i}>{l}</div>)}
        </>
      ) : (
        <div className="rc-notice warn">{t("Contribution decomposition is not available: at least one snapshot has no computable risk score (no available dimension scores).")}</div>
      )}

      {d.weights_changed && d.weights_changed.length > 0 && (
        <div className="rc-subblock">
          <h4>{t("Weight changes (methodology)")}</h4>
          <div className="rc-weight-list">
            {d.weights_changed.map((w) => (
              <span className="rc-weight-chip" key={w.dimension_id}>
                {t(w.dimension_name)}: {fmtPct(w.previous_weight)} → {fmtPct(w.current_weight)} <b>{fmtSigned((w.change ?? 0) * 100, 2)}{' '}{t("pp")}</b>
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="rc-info-grid">
        <div className="rc-info-card">
          <h4>{t("Data completeness")}</h4>
          {mc && (
            <>
              <div className="rc-info-row"><span>{t("Completeness")}</span><b>{mc.previous_completeness} → {mc.current_completeness}</b></div>
              <div className="rc-info-row"><span>{t("Newly available")}</span><b>{mc.newly_available_dimensions.length ? mc.newly_available_dimensions.map((x) => dimName(x)).join(', ') : '—'}</b></div>
              <div className="rc-info-row"><span>{t("Newly missing")}</span><b>{mc.newly_missing_dimensions.length ? mc.newly_missing_dimensions.map((x) => dimName(x)).join(', ') : '—'}</b></div>
              <p className="muted">{t("Missing dimensions are excluded from the score and weights are renormalized over available dimensions — they are never treated as zero.")}</p>
            </>
          )}
        </div>
        <div className="rc-info-card">
          <h4>{t("Evidence confidence")}{' '}<small className="muted">{t("(independent of risk score)")}</small></h4>
          {ec && (
            <>
              <div className="rc-info-row"><span>{t("Confidence score")}</span><b>{fmt(eg?.confidence_score, 4)} → {fmt(cg?.confidence_score, 4)}{ec.confidence_score_change !== null ? ` (Δ ${fmtSigned(ec.confidence_score_change, 4)})` : ''}</b></div>
              <div className="rc-info-row"><span>{t("Verified / unverified / contradicted")}</span><b>{eg?.verified_count ?? '—'}/{eg?.unverified_count ?? '—'}/{eg?.contradictory_count ?? '—'} → {cg?.verified_count ?? '—'}/{cg?.unverified_count ?? '—'}/{cg?.contradictory_count ?? '—'}</b></div>
              <p className="muted">{ec.note}</p>
            </>
          )}
        </div>
      </div>

      {limitations.length > 0 && (
        <div className="rc-limitations">
          <h4>{t("Methodology limitations & notes for this comparison")}</h4>
          <ul>{limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </div>
      )}
    </section>
  )
}

// --- B. Dimension Change Analysis ----------------------------------------------
export function ChangeDimensions({ cmp, onSelect }: { cmp: RiskChangeComparison; onSelect: (s: ChangeSelection) => void }) {
  const { t } = useTranslation()
  const dims = cmp.dimensions ?? []
  const chartData = dims.filter((d) => d.contribution_change !== null && Math.abs(d.contribution_change) > 1e-9).map((d) => ({
    id: d.dimension_id, name: dimName(d.dimension_id, true), value: d.contribution_change as number, direction: d.direction,
  }))
  const maxAbs = Math.max(1, ...chartData.map((x) => Math.abs(x.value)))
  const domain = Math.ceil(maxAbs * 1.15 * 10) / 10

  const effects = (d: ChangeDimension) => {
    const parts: string[] = []
    if (d.availability_status === 'newly_available') parts.push(`availability +${fmt(d.availability_effect, 4)}`)
    else if (d.availability_status === 'no_longer_available') parts.push(`availability ${fmtSigned(d.availability_effect, 4)}`)
    else {
      if (d.score_effect !== null && Math.abs(d.score_effect) > 1e-9) parts.push(t('score {value}', { value: fmtSigned(d.score_effect, 4) }))
      if (d.weight_effect !== null && Math.abs(d.weight_effect) > 1e-9) parts.push(t('weight/renorm {value}', { value: fmtSigned(d.weight_effect, 4) }))
    }
    return parts.length ? parts.join(' · ') : '—'
  }

  return (
    <section className="panel module-panel rc-section" id="rc-sec-dimensions">
      <div className="panel-head">
        <div>
          <h3>{t("Dimension change analysis")}</h3>
          <p>{t("Six dimensions, effective weights and weighted contributions. Missing dimensions are shown as N/A (never 0). Click a row for the dimension's detail.")}</p>
        </div>
      </div>

      {chartData.length > 0 ? (
        <div className="rc-chart">
          <div className="rc-chart-title">{t("Contribution change by dimension (points added to the total score)")}</div>
          <div style={{ height: Math.max(120, chartData.length * 34 + 30) }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart layout="vertical" data={chartData} margin={{ top: 6, right: 24, left: 8, bottom: 6 }}>
                <XAxis type="number" domain={[-domain, domain]} tick={{ fill: '#74889b', fontSize: 10 }} tickFormatter={(v: number) => `${v > 0 ? '+' : ''}${Number(v).toFixed(1)}`} />
                <YAxis type="category" dataKey="name" width={120} tick={{ fill: '#a9b7c3', fontSize: 10 }} />
                <ReferenceLine x={0} stroke="#3a4c60" />
                <Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} formatter={(v: number) => [t('{value} points', { value: `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(4)}` }), t('Contribution change')]} />
                <Bar dataKey="value" barSize={16} radius={[3, 3, 3, 3]} onClick={(entry: any) => { if (entry?.id) onSelect({ kind: 'dimension', id: entry.id }) }} cursor="pointer">
                  {chartData.map((x) => <Cell key={x.id} fill={barColor(x.direction)} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="rc-legend">
            <span><i style={{ background: RISK_UP }} />{' '}{t("Increases the risk score")}</span>
            <span><i style={{ background: RISK_DOWN }} />{' '}{t("Decreases the risk score")}</span>
            <span><i style={{ background: RISK_NEUTRAL }} />{' '}{t("No contribution change")}</span>
            <span className="muted">{t("Only dimensions with a non-zero contribution change have a bar; unavailable dimensions are never drawn as zero.")}</span>
          </div>
        </div>
      ) : <div className="empty-note">{t("No dimension contribution change between these snapshots — nothing to chart.")}</div>}

      <div className="rc-table-wrap">
        <table className="rc-table">
          <thead>
            <tr>
              <th>{t("Dimension")}</th><th>{t("Prev score")}</th><th>{t("Curr score")}</th><th>{t("Δ score")}</th>
              <th>{t("Prev eff. weight")}</th><th>{t("Curr eff. weight")}</th>
              <th>{t("Prev contribution")}</th><th>{t("Curr contribution")}</th><th>{t("Δ contribution")}</th>
              <th>{t("Effect split")}</th><th>{t("Availability")}</th>
            </tr>
          </thead>
          <tbody>
            {dims.map((d) => (
              <tr key={d.dimension_id} className="clickable" onClick={() => onSelect({ kind: 'dimension', id: d.dimension_id })}>
                <td><b>{d.dimension_name}</b></td>
                <td>{fmt(d.previous.score)}</td>
                <td>{fmt(d.current.score)}</td>
                <td>{d.score_change === null ? '—' : fmtSigned(d.score_change)}</td>
                <td>{d.previous.effective_weight === null ? '—' : fmt(d.previous.effective_weight, 4)}</td>
                <td>{d.current.effective_weight === null ? '—' : fmt(d.current.effective_weight, 4)}</td>
                <td>{d.previous.weighted_contribution === null ? '—' : fmt(d.previous.weighted_contribution, 2)}</td>
                <td>{d.current.weighted_contribution === null ? '—' : fmt(d.current.weighted_contribution, 2)}</td>
                <td className={`rc-${dirClass(d.direction)}`}>{d.contribution_change === null ? '—' : fmtSigned(d.contribution_change, 4)}</td>
                <td><small>{effects(d)}</small></td>
                <td><span className={`rc-chip ${d.availability_status === 'available_in_both' ? 'ok' : d.availability_status === 'unavailable_in_both' ? 'muted' : 'warn'}`}>{d.availability_status.replace(/_/g, ' ')}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted rc-method">{t("score_effect = mean(prev effective weight, curr effective weight) × Δscore · weight_effect = mean(prev score, curr score) × Δeffective weight. Unavailable dimensions have no values (never zero).")}</p>
    </section>
  )
}

// --- C. Contribution Waterfall -----------------------------------------------------
export function ChangeWaterfall({ cmp, onSelect, selectedDim }: { cmp: RiskChangeComparison; onSelect: (s: ChangeSelection) => void; selectedDim?: string | null }) {
  const { t } = useTranslation()
  const wf = cmp.waterfall
  if (!wf || wf.start_score === null || wf.end_score === null) {
    return (
      <section className="panel module-panel rc-section" id="rc-sec-waterfall">
        <div className="panel-head"><div><h3>{t("Overall risk change waterfall")}</h3><p>{t("Bridge from the previous score to the current score through each dimension's contribution change.")}</p></div></div>
        <div className="empty-note">{t("Waterfall not available — one of the snapshots has no computable risk score.")}</div>
      </section>
    )
  }
  const steps = wf.steps
  let cum = wf.start_score
  const rows = steps.map((s) => {
    const from = cum
    const to = cum + (s.contribution_change ?? 0)
    cum = to
    return { ...s, from, to }
  })
  const values = [wf.start_score, wf.end_score, ...rows.flatMap((r) => [r.from, r.to])]
  const max = Math.max(5, Math.ceil(Math.max(...values) * 1.08 / 5) * 5)
  const pct = (v: number) => `${Math.max(0, Math.min(100, (v / max) * 100))}%`

  return (
    <section className="panel module-panel rc-section" id="rc-sec-waterfall">
      <div className="panel-head">
        <div>
          <h3>{t("Overall risk change waterfall")}</h3>
          <p>{t("Previous score → dimension contribution changes (effective_weight × score) → current score. Click a bar for the dimension detail. Exact additive decomposition, not an approximation.")}</p>
        </div>
      </div>
      <div className="rc-wf">
        <div className="rc-wf-axis">
          <span className="rc-wf-label" />
          <div className="rc-wf-track rc-wf-axis-track"><span>0</span><span>{Math.round(max / 2)}</span><span>{max}</span></div>
          <span className="rc-wf-val">Δ</span>
        </div>
        <div className="rc-wf-row rc-wf-total">
          <span className="rc-wf-label"><b>{t("Previous score")}</b><small className="muted">{cmp.previous_snapshot?.snapshot_id}</small></span>
          <div className="rc-wf-track"><div className="rc-wf-bar neutral" style={{ left: '0%', width: pct(wf.start_score) }} /></div>
          <span className="rc-wf-val">{fmt(wf.start_score)}</span>
        </div>
        {rows.map((r) => (
          <div key={r.dimension_id} className={`rc-wf-row rc-wf-step ${selectedDim === r.dimension_id ? 'selected' : ''}`} onClick={() => onSelect({ kind: 'dimension', id: r.dimension_id })}>
            <span className="rc-wf-label">{dimName(r.dimension_id, true)}<small className="muted">{r.effect_type.replace(/_/g, ' ')}</small></span>
            <div className="rc-wf-track">
              <div
                className="rc-wf-bar"
                style={{ left: pct(Math.min(r.from, r.to)), width: `max(2px, ${Math.abs((r.to - r.from) / max) * 100}%)`, background: barColor(r.direction) }}
                title={t('{name}: contribution {from} → {to}', { name: t(r.dimension_name), from: fmt(r.from_contribution, 2), to: fmt(r.to_contribution, 2) })}
              />
              <span className="rc-wf-cum" style={{ left: pct(r.to) }}>{fmt(r.to, 2)}</span>
            </div>
            <span className={`rc-wf-val rc-${dirClass(r.direction)}`}>{fmtSigned(r.contribution_change, 2)}</span>
          </div>
        ))}
        <div className="rc-wf-row rc-wf-total">
          <span className="rc-wf-label"><b>{t("Current score")}</b><small className="muted">{cmp.current_snapshot?.snapshot_id}</small></span>
          <div className="rc-wf-track"><div className="rc-wf-bar end" style={{ left: '0%', width: pct(wf.end_score) }} /></div>
          <span className="rc-wf-val">{fmt(wf.end_score)}</span>
        </div>
      </div>
      <div className="rc-wf-foot">
        <span>{t("Σ dimension changes =")}{' '}<b>{fmtSigned(wf.sum_of_step_changes, 4)}</b></span>
        <span>{t("Total change (recomputed) =")}{' '}<b>{fmtSigned(wf.total_change, 4)}</b></span>
        <span>{t("Rounding residual =")}{' '}<b>{fmt(wf.rounding_residual, 6)}</b></span>
        {wf.engine_delta_vs_sum_of_steps !== null && wf.engine_delta_vs_sum_of_steps !== undefined && (
          <span>{t("Engine Δ − Σ steps =")}{' '}<b>{fmtSigned(wf.engine_delta_vs_sum_of_steps, 4)}</b> <small className="muted">{t("(from 2-dp rounding of the stored scores)")}</small></span>
        )}
      </div>
      {cmp.decomposition && !cmp.decomposition.exact_consistency && (
        <div className="rc-notice warn">{t("Methodology limitation: the stored snapshot scores differ from the scores recomputed from their dimension scores and weights. Treat the waterfall as approximate and see the limitations.")}</div>
      )}
    </section>
  )
}
