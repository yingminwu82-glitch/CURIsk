import { useEffect, useState } from 'react'
import { Copy, Play, RefreshCw, Save } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type {
  A6Scenario, A6ScenarioCompareResponse, A6ScenarioRunListResponse, A6SensitivityAnalysisResponse, A6StressTestResponse,
} from './types/agent6'
import { useA6 } from './i18n'
import { DataNatureChip, DIMENSION_LABELS, ErrorBox, Field, Notice, Section, fmtDateTime, fmtMoney, fmtNum } from './shared'
import { relationshipTypeLabel } from './relationshipMeta'
import {
  ComparisonCharts, ScenarioValueChart, SensitivityChart, StressCaseChart, StressEntityRankingChart, StressPerCurrencyChart,
} from './components/Module03Charts'

export type ScenarioStudioView = 'studio' | 'stress' | 'sensitivity' | 'comparison' | 'history' | 'all'

const SEVERITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const SENS_PARAMS: { value: string; key: string }[] = [
  { value: 'dimension_threshold', key: 'Dimension score threshold' },
  { value: 'affected_fraction', key: 'Affected fraction' },
  { value: 'score_shock', key: 'Score shock' },
  { value: 'loss_rate', key: 'Loss rate' },
  { value: 'exposure_change_pct', key: 'Exposure change (%)' },
  { value: 'confidence_scale', key: 'Relationship confidence scale' },
  { value: 'duration_months', key: 'Duration (months)' },
  { value: 'network_depth', key: 'Network depth' },
]
const PARAM_KEEP = [
  'dimension_threshold', 'affected_fraction', 'loss_rate', 'score_shock', 'thresholds', 'scenario_type',
  'network_depth', 'network_types', 'network_basis', 'network_min_confidence', 'affected_entities',
  'exposure_change_pct', 'duration_months', 'confidence_scale', 'severity', 'event_types', 'event_window_days', 'user_assumptions',
]

const toNum = (s: string): number | null => (s.trim() === '' ? null : Number(s))
const numStr = (v: any): string => (v === null || v === undefined ? '' : String(v))
const splitList = (s: string): string[] => s.split(',').map((x) => x.trim()).filter(Boolean)

function baseParamsOf(s: A6Scenario): Record<string, any> {
  const p = (s.parameters || {}) as Record<string, any>
  const out: Record<string, any> = {}
  for (const k of PARAM_KEEP) if (p[k] !== undefined && p[k] !== null) out[k] = p[k]
  return out
}

interface EditForm {
  name: string; description: string; loss_rate: string; network_depth: string; exposure_change_pct: string
  duration_months: string; confidence_scale: string; score_shock: string; severity: string; affected_entities: string
  event_types: string; event_window_days: string
}
function editFormOf(s: A6Scenario): EditForm {
  const p = (s.parameters || {}) as Record<string, any>
  return {
    name: s.name, description: s.description ?? '', loss_rate: numStr(p.loss_rate), network_depth: numStr(p.network_depth ?? 0),
    exposure_change_pct: numStr(p.exposure_change_pct), duration_months: numStr(p.duration_months),
    confidence_scale: numStr(p.confidence_scale), score_shock: numStr(p.score_shock), severity: p.severity ?? '',
    affected_entities: (p.affected_entities || []).join(', '), event_types: (p.event_types || []).join(', '),
    event_window_days: numStr(p.event_window_days),
  }
}

export default function ScenarioStudio({ entityId, tick, scenarios, selected, onSelect, onReload, view = 'all' }: {
  entityId: string
  tick: number
  scenarios: A6Scenario[]
  selected: A6Scenario | null
  onSelect: (scenarioId: string) => void
  onReload: () => void
  view?: ScenarioStudioView
}) {
  const { t, e, language } = useA6()
  const showStudio = view === 'all' || view === 'studio'
  const showStress = view === 'all' || view === 'stress'
  const showSensitivity = view === 'all' || view === 'sensitivity'
  const showComparison = view === 'all' || view === 'comparison'
  const showHistory = view === 'all' || view === 'history'
  const [viewRunId, setViewRunId] = useState<string | null>(null)
  const [dataTick, setDataTick] = useState(0)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [editOpen, setEditOpen] = useState(false)
  const [edit, setEdit] = useState<EditForm | null>(null)
  const [runs, setRuns] = useState<A6ScenarioRunListResponse | null>(null)
  const [runsErr, setRunsErr] = useState('')
  const [stress, setStress] = useState<A6StressTestResponse | null>(null)
  const [stressErr, setStressErr] = useState('')
  const [stressBusy, setStressBusy] = useState(false)
  const [sensParam, setSensParam] = useState('dimension_threshold')
  const [sensValues, setSensValues] = useState('')
  const [sens, setSens] = useState<A6SensitivityAnalysisResponse | null>(null)
  const [sensErr, setSensErr] = useState('')
  const [sensBusy, setSensBusy] = useState(false)
  const [compareIds, setCompareIds] = useState<string[]>([])
  const [compare, setCompare] = useState<A6ScenarioCompareResponse | null>(null)
  const [compareErr, setCompareErr] = useState('')
  const [compareBusy, setCompareBusy] = useState(false)

  useEffect(() => { setEditOpen(false); setEdit(null); setErr(''); setMsg(''); setViewRunId(null) }, [entityId])
  useEffect(() => { setViewRunId(null) }, [selected?.scenario_id])
  useEffect(() => {
    let cancelled = false
    if (!selected) { setRuns(null); setRunsErr(''); return }
    setRunsErr('')
    agent6Api.scenarioRuns(selected.scenario_id)
      .then((d) => { if (!cancelled) setRuns(d) })
      .catch((error) => { if (!cancelled) { setRuns(null); setRunsErr(error instanceof Error ? error.message : String(error)) } })
    return () => { cancelled = true }
  }, [selected?.scenario_id, tick, dataTick]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setCompareIds((ids) => ids.filter((id) => scenarios.some((s) => s.scenario_id === id)))
  }, [scenarios])

  const afterChange = (selectId?: string) => {
    if (selectId) onSelect(selectId)
    setDataTick((k) => k + 1)
    onReload()
  }

  const startEdit = () => { if (!selected) return; setErr(''); setMsg(''); setEdit(editFormOf(selected)); setEditOpen(true) }
  const setEd = (k: keyof EditForm, v: string) => setEdit((p) => (p ? { ...p, [k]: v } : p))

  const saveEdit = async () => {
    if (!selected || !edit || busy) return
    if (!edit.name.trim()) { setErr(t('Scenario name is required.')); return }
    setErr(''); setMsg(''); setBusy(true)
    try {
      const body: Record<string, unknown> = {
        name: edit.name.trim(), description: edit.description.trim(),
        network_depth: edit.network_depth.trim() === '' ? 0 : Number(edit.network_depth),
        // Explicit null clears optional values under Wave 2D-04 (SV-05) PATCH semantics.
        loss_rate: toNum(edit.loss_rate),
        exposure_change_pct: toNum(edit.exposure_change_pct),
        duration_months: toNum(edit.duration_months),
        confidence_scale: toNum(edit.confidence_scale),
        score_shock: toNum(edit.score_shock),
        severity: edit.severity.trim() ? edit.severity.trim() : null,
        event_window_days: toNum(edit.event_window_days),
        affected_entities: splitList(edit.affected_entities),
        event_types: splitList(edit.event_types),
      }
      const updated = await agent6Api.updateScenario(selected.scenario_id, body)
      setMsg(t('Scenario {id} updated and re-run (run {n}).', { id: updated.scenario_id, n: updated.latest_run?.run_number ?? runs?.total ?? 1 }))
      setEditOpen(false); setEdit(null)
      afterChange(updated.scenario_id)
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const duplicate = async () => {
    if (!selected || busy) return
    setErr(''); setMsg(''); setBusy(true)
    try {
      const created = await agent6Api.duplicateScenario(selected.scenario_id, { name: `${selected.name} (copy)`.slice(0, 200) })
      setMsg(t('Scenario duplicated: {id}.', { id: created.scenario_id }))
      afterChange(created.scenario_id)
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const runAgain = async () => {
    if (!selected || busy) return
    setErr(''); setMsg(''); setBusy(true)
    try {
      const res = await agent6Api.runScenario(selected.scenario_id, {})
      setMsg(t('Scenario re-run recorded as run {n}. The latest run is shown.', { n: res.run.run_number }))
      afterChange(selected.scenario_id)
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const runStress = async () => {
    if (!selected || stressBusy) return
    setStressErr(''); setStressBusy(true)
    try {
      const res = await agent6Api.stressTestScenarios(entityId, { base_parameters: baseParamsOf(selected) })
      setStress(res)
    } catch (error) { setStressErr(error instanceof Error ? error.message : String(error)); setStress(null) } finally { setStressBusy(false) }
  }

  const runSens = async () => {
    if (!selected || sensBusy) return
    setSensErr(''); setSensBusy(true)
    try {
      const values = sensValues.trim() === '' ? undefined : splitList(sensValues).map((x) => Number(x))
      if (values && values.some((v) => Number.isNaN(v))) { setSensErr(t('Sensitivity values must be comma-separated numbers.')); setSensBusy(false); return }
      const res = await agent6Api.sensitivityAnalysis(entityId, { parameter: sensParam, ...(values ? { values } : {}), base_parameters: baseParamsOf(selected) })
      setSens(res)
    } catch (error) { setSensErr(error instanceof Error ? error.message : String(error)); setSens(null) } finally { setSensBusy(false) }
  }

  const toggleCompare = (id: string) => setCompareIds((ids) => ids.includes(id) ? ids.filter((x) => x !== id) : (ids.length >= 6 ? ids : [...ids, id]))
  const runCompare = async () => {
    if (compareBusy || compareIds.length < 2) return
    setCompareErr(''); setCompareBusy(true)
    try {
      const res = await agent6Api.compareScenarios(entityId, compareIds)
      setCompare(res)
    } catch (error) { setCompareErr(error instanceof Error ? error.message : String(error)); setCompare(null) } finally { setCompareBusy(false) }
  }

  const net = selected?.network as any
  const baseCur = selected?.currency ?? (selected?.currencies && selected.currencies.length === 1 ? selected.currencies[0] : null)
  const money = (v: any, cur?: string | null) => fmtMoney(v === null || v === undefined ? null : Number(v), cur ?? baseCur)

  return (
    <>
      {selected && showStudio && (
        <Section title={t('Scenario Studio — edit, re-run and inspect the selected scenario')} testId="a6-scen-studio"
          actions={<><DataNatureChip nature={selected.data_nature} /><span className="rc-chip muted">{selected.methodology_version}</span></>}>
          {err && <ErrorBox message={err} />}
          {msg && <Notice tone="info" testId="a6-scen-studio-msg">{msg}</Notice>}
          <Notice tone="muted" testId="a6-scen-separation">{t(selected.scenario_separation_note ?? selected.causation_note ?? 'Scenario results are hypothetical simulations separate from real assessments.')}</Notice>
          <div className="mon-actions a6-actions-row">
            <button type="button" className="rc-btn" data-testid="a6-scen-edit-open" onClick={startEdit} disabled={busy}><Save size={12} /> {t('Edit scenario')}</button>
            <button type="button" className="rc-btn" data-testid="a6-scen-duplicate" onClick={() => void duplicate()} disabled={busy}><Copy size={12} /> {t('Duplicate scenario')}</button>
            <button type="button" className="rc-btn primary" data-testid="a6-scen-run-again" onClick={() => void runAgain()} disabled={busy}><Play size={12} /> {busy ? t('Running…') : t('Run again')}</button>
            <button type="button" className="rc-btn" data-testid="a6-scen-runs-refresh" onClick={() => setDataTick((k) => k + 1)} disabled={busy}><RefreshCw size={12} /> {t('Refresh history')}</button>
          </div>
          {editOpen && edit && (
            <div className="a6-cls-result" data-testid="a6-scen-edit-form">
              <b>{t('Edit scenario {id}', { id: selected.scenario_id })}</b>
              <div className="a6-form-grid">
                <Field label={t('Scenario name')}><input data-testid="a6-scen-edit-name" value={edit.name} onChange={(ev) => setEd('name', ev.target.value)} /></Field>
                <Field label={t('Loss rate (optional, 0–1 — leave empty: not calculated)')}><input data-testid="a6-scen-edit-loss-rate" type="number" min={0} max={1} step={0.01} value={edit.loss_rate} onChange={(ev) => setEd('loss_rate', ev.target.value)} /></Field>
                <Field label={t('Score shock (optional, −100…100, hypothetical sensitivity)')}><input data-testid="a6-scen-edit-shock" type="number" min={-100} max={100} value={edit.score_shock} onChange={(ev) => setEd('score_shock', ev.target.value)} /></Field>
                <Field label={t('Network depth (0–3, 0 = own entity only)')}>
                  <select data-testid="a6-scen-edit-network-depth" value={edit.network_depth} onChange={(ev) => setEd('network_depth', ev.target.value)}>
                    {[0, 1, 2, 3].map((d) => <option key={d} value={String(d)}>{t('{n} hop(s)', { n: d })}</option>)}
                  </select>
                </Field>
                <Field label={t('Exposure change (%)')}><input data-testid="a6-scen-edit-exposure-pct" type="number" min={-100} max={100} value={edit.exposure_change_pct} onChange={(ev) => setEd('exposure_change_pct', ev.target.value)} /></Field>
                <Field label={t('Duration (months)')}><input data-testid="a6-scen-edit-duration" type="number" min={0.25} max={120} step={0.25} value={edit.duration_months} onChange={(ev) => setEd('duration_months', ev.target.value)} /></Field>
                <Field label={t('Relationship confidence scale (0–1.5)')}><input data-testid="a6-scen-edit-confidence-scale" type="number" min={0} max={1.5} step={0.05} value={edit.confidence_scale} onChange={(ev) => setEd('confidence_scale', ev.target.value)} /></Field>
                <Field label={t('Severity assumption')}>
                  <select data-testid="a6-scen-edit-severity" value={edit.severity} onChange={(ev) => setEd('severity', ev.target.value)}>
                    <option value="">{t('None')}</option>
                    {SEVERITIES.map((s) => <option key={s} value={s}>{e(s)}</option>)}
                  </select>
                </Field>
                <Field label={t('Affected related enterprises (comma separated, empty = all in network)')} wide><input data-testid="a6-scen-edit-affected" value={edit.affected_entities} onChange={(ev) => setEd('affected_entities', ev.target.value)} /></Field>
                <Field label={t('Risk event types (optional, comma separated)')}><input data-testid="a6-scen-edit-event-types" value={edit.event_types} onChange={(ev) => setEd('event_types', ev.target.value)} /></Field>
                <Field label={t('Event window (days, optional)')}><input data-testid="a6-scen-edit-event-window-days" type="number" min={1} max={3650} value={edit.event_window_days} onChange={(ev) => setEd('event_window_days', ev.target.value)} /></Field>
                <Field label={t('Description')} wide><input data-testid="a6-scen-edit-description" value={edit.description} onChange={(ev) => setEd('description', ev.target.value)} /></Field>
              </div>
              <div className="mon-actions a6-actions-row">
                <button type="button" className="rc-btn primary" data-testid="a6-scen-edit-save" onClick={() => void saveEdit()} disabled={busy}>{busy ? t('Saving…') : t('Save changes and re-run')}</button>
                <button type="button" className="rc-btn" onClick={() => { setEditOpen(false); setEdit(null) }} disabled={busy}>{t('Cancel')}</button>
              </div>
            </div>
          )}

          <div className="a6-kpi-grid">
            <div className="rc-kpi"><small>{t('Adjusted potentially affected exposure')}</small><b data-testid="a6-scen-adjusted-pot">{selected.adjusted_potentially_affected_exposure === null || selected.adjusted_potentially_affected_exposure === undefined ? t('Not available') : money(selected.adjusted_potentially_affected_exposure)}</b><span className="a6-kpi-hint">{t('Exposure change {pct}% assumption applied to mapped exposure', { pct: selected.exposure_change_pct ?? 0 })}</span></div>
            <div className="rc-kpi"><small>{t('Adjusted estimated loss')}</small><b data-testid="a6-scen-adjusted-loss">{selected.adjusted_estimated_loss === null || selected.adjusted_estimated_loss === undefined ? t('Not calculated') : money(selected.adjusted_estimated_loss)}</b><span className="a6-kpi-hint">{t('ASSUMPTION_BASED · adjusted exposure × supplied loss rate')}</span></div>
            <div className="rc-kpi"><small>{t('Duration-scaled estimated loss')}</small><b data-testid="a6-scen-duration-loss">{selected.duration_scaled_estimated_loss === null || selected.duration_scaled_estimated_loss === undefined ? t('Not calculated') : money(selected.duration_scaled_estimated_loss)}</b><span className="a6-kpi-hint">{t('Duration {n} month(s) · linear scaling assumption, no discounting', { n: selected.duration_months ?? 1 })}</span></div>
          </div>
          <ScenarioValueChart scenario={selected} />
          {(selected.assumption_notes?.length ?? 0) > 0 && (
            <div data-testid="a6-scen-assumption-notes">
              <b className="a6-block-title">{t('Assumptions applied (user inputs)')}</b>
              <ul className="a6-list">{selected.assumption_notes!.map((a, i) => <li key={i}>{t(a)}</li>)}</ul>
            </div>
          )}

          {net && net.enabled === false && (
            <p className="muted" data-testid="a6-scen-network-disabled">{t(net.note ?? 'Network simulation disabled (network_depth=0); only the origin entity is simulated.')}</p>
          )}
          {net && net.enabled && (
            <div data-testid="a6-scen-network">
              <b className="a6-block-title">{t('Network scenario impact ({n} enterprise(s), depth {d})', { n: net.included_entity_count ?? (net.entities?.length ?? 0), d: net.depth })}</b>
              <div className="a6-chip-row">
                <span className="rc-chip info">{t('Confidence scale {v}', { v: fmtNum(net.confidence_scale ?? 1, 2) })}</span>
                {(net.excluded_entities?.length ?? 0) > 0 && <span className="rc-chip warn">{t('Excluded by selection: {ids}', { ids: net.excluded_entities.join(', ') })}</span>}
                {net.truncated && <span className="rc-chip err">{t('Graph truncated at max node limit')}</span>}
              </div>
              {(net.gaps?.length ?? 0) > 0 && <ul className="a6-list a6-list-warn">{net.gaps.map((g: string, i: number) => <li key={i}>{t(g)}</li>)}</ul>}
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-scen-network-table">
                  <thead><tr><th>{t('Enterprise')}</th><th>{t('Depth / path')}</th><th>{t('Path weight')}</th><th>{t('Currency')}</th><th>{t('Actual outstanding')}</th><th>{t('Adjusted potentially affected')}</th><th>{t('Weighted potentially affected')}</th><th>{t('Weighted estimated loss')}</th><th>{t('Duration-scaled weighted loss')}</th></tr></thead>
                  <tbody>
                    {(net.entities ?? []).flatMap((row: any) => (row.exposures ?? []).map((x: any, idx: number) => (
                      <tr key={`${row.entity_id}-${x.currency}`} data-testid={`a6-scen-network-row-${row.entity_id}-${x.currency}`}>
                        {idx === 0 && <td rowSpan={(row.exposures ?? []).length}><b>{row.entity_label}</b><div className="muted rc-foot"><code>{row.entity_id}</code></div></td>}
                        {idx === 0 && <td rowSpan={(row.exposures ?? []).length}>{t('depth {n}', { n: row.depth })}<div className="muted rc-foot">{(row.path?.entity_ids ?? []).join(' → ')}</div><div className="muted rc-foot">{(row.path?.relationship_types ?? []).map((rt: string) => relationshipTypeLabel(t, language, rt)).join(' → ')}</div></td>}
                        {idx === 0 && <td rowSpan={(row.exposures ?? []).length}>{fmtNum(row.path_weight, 3)}</td>}
                        <td>{x.currency}</td>
                        <td>{fmtMoney(x.actual_outstanding_exposure, x.currency, { notRecorded: t('Not recorded') })}</td>
                        <td>{fmtMoney(x.adjusted_potentially_affected_exposure, x.currency, { notRecorded: t('Not available') })}</td>
                        <td>{fmtMoney(x.weighted_potentially_affected_exposure, x.currency, { notRecorded: t('Not available') })}</td>
                        <td>{fmtMoney(x.weighted_estimated_loss, x.currency, { notRecorded: t('Not calculated') })}</td>
                        <td>{fmtMoney(x.duration_scaled_estimated_loss, x.currency, { notRecorded: t('Not calculated') })}</td>
                      </tr>
                    )))}
                  </tbody>
                </table>
              </div>
              {(net.by_currency?.length ?? 0) > 0 && (
                <div className="rc-table-wrap" style={{ marginTop: 10 }}>
                  <table className="rc-table" data-testid="a6-scen-network-currency-table">
                    <thead><tr><th>{t('Currency')}</th><th>{t('Entities')}</th><th>{t('Actual outstanding')}</th><th>{t('Scenario potentially affected')}</th><th>{t('Weighted potentially affected')}</th><th>{t('Weighted estimated loss')}</th><th>{t('Duration-scaled weighted loss')}</th><th>{t('Partial')}</th></tr></thead>
                    <tbody>
                      {net.by_currency.map((x: any) => (
                        <tr key={x.currency} data-testid={`a6-scen-network-currency-${x.currency}`}>
                          <td>{x.currency}</td><td>{x.entities_in_currency}</td>
                          <td>{fmtMoney(x.actual_outstanding_exposure, x.currency, { notRecorded: t('Not recorded') })}</td>
                          <td>{fmtMoney(x.scenario_potentially_affected_exposure, x.currency, { notRecorded: t('Not available') })}</td>
                          <td>{fmtMoney(x.weighted_potentially_affected_exposure, x.currency, { notRecorded: t('Not available') })}</td>
                          <td>{fmtMoney(x.weighted_estimated_loss, x.currency, { notRecorded: t('Not calculated') })}</td>
                          <td>{fmtMoney(x.duration_scaled_weighted_loss, x.currency, { notRecorded: t('Not calculated') })}</td>
                          <td>{x.partial ? <span className="rc-chip warn">{t('Partial')}</span> : <span className="rc-chip ok">{t('Complete')}</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {(net.top_entities_by_currency ?? []).map((grp: any) => (
                <p key={grp.currency} className="muted rc-foot" data-testid={`a6-scen-network-top-${grp.currency}`}>
                  {t('Top weighted exposure ({currency}):', { currency: grp.currency })}{' '}
                  {(grp.top ?? []).slice(0, 5).map((x: any) => `${x.entity_id} · ${fmtMoney(x.weighted_potentially_affected_exposure, grp.currency, { notRecorded: '—' })}`).join(' · ') || '—'}
                </p>
              ))}
              {net.risk_contribution_summary && (
                <div data-testid="a6-scen-risk-contribution">
                  <b className="a6-block-title">{t('Risk contribution summary (Module 02 engine, {v})', { v: net.risk_contribution_summary.methodology_version })}</b>
                  {(net.risk_contribution_summary.by_currency ?? []).map((b: any) => (
                    <div key={b.currency}>
                      <p className="muted rc-foot">{t('Currency {currency}', { currency: b.currency })} · {t('Weighted impact')}: {fmtNum(b.totals?.risk_weighted_impact)} · {t('Recorded outstanding')}: {fmtNum(b.totals?.recorded_outstanding_exposure)}</p>
                      <div className="rc-table-wrap">
                        <table className="rc-table" data-testid={`a6-scen-rc-dim-table-${b.currency}`}>
                          <thead><tr><th>{t('Dimension')}</th><th>{t('Weighted score')}</th><th>{t('Contribution share')}</th></tr></thead>
                          <tbody>
                            {(b.by_dimension ?? []).map((r: any) => (
                              <tr key={r.dimension}><td>{t(DIMENSION_LABELS[r.dimension] ?? r.dimension)}</td><td>{fmtNum(r.weighted_score)}</td><td>{r.contribution_pct === null ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}</td></tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ))}
                  <p className="muted rc-foot">{t(net.risk_contribution_summary.basis)}</p>
                </div>
              )}
              <p className="muted rc-foot">{t(net.basis ?? '')}</p>
            </div>
          )}

          {selected.event_contribution && (() => {
            const ec = selected.event_contribution
            const ef = ec.filter || ({} as any)
            return (
              <div data-testid="a6-scen-event-contribution">
                <b className="a6-block-title">{t('Event contribution ({n} event(s), filtered by event types / time window)')}</b>
                <div className="a6-chip-row" data-testid="a6-scen-event-filter">
                  <span className="rc-chip muted">{t('Event types')}: {(ef.event_types || []).length ? (ef.event_types || []).join(', ') : t('All')}</span>
                  <span className="rc-chip muted">{t('Event window')}: {ef.event_window_days ? t('{n} day(s)', { n: ef.event_window_days }) : t('no window filter')}</span>
                  {ef.window_applied ? <span className="rc-chip info">{t('UTC inclusive [{start} → {end}]', { start: ef.window_start ?? '—', end: ef.window_end ?? '—' })}</span> : (ef.event_window_days ? <span className="rc-chip warn">{t('Window not applied (no reference snapshot)')}</span> : null)}
                  <span className="rc-chip ok">{t('Included')}: {ef.events_included ?? 0}</span>
                  <span className="rc-chip muted">{t('Excluded by type')}: {ef.events_excluded_by_type ?? 0}</span>
                  <span className="rc-chip muted">{t('Excluded by window')}: {ef.events_excluded_by_time_window ?? 0}</span>
                  <span className="rc-chip muted">{t('Excluded missing time')}: {ef.events_excluded_missing_time ?? 0}</span>
                </div>
                <p className="muted rc-foot" data-testid="a6-scen-event-scope">{t('Scoped enterprises: {ids}', { ids: (ec.scoped_entity_ids || ef.scoped_entity_ids || []).join(', ') || '—' })}{ef.reference_time ? ` · ${t('Reference time (origin snapshot createdAt)')}: ${ef.reference_time}` : ''}{ef.boundary_policy ? ` · ${t(ef.boundary_policy)}` : ''}</p>
                {(ec.rows || []).length === 0 ? <p className="muted" data-testid="a6-scen-event-empty">{t('No Agent 5 snapshot events in scope match the current event types / time window filters.')}</p> : (
                  <div className="rc-table-wrap">
                    <table className="rc-table" data-testid="a6-scen-event-table">
                      <thead><tr><th>{t('Enterprise')}</th><th>{t('Event')}</th><th>{t('Type')}</th><th>{t('Dimension')}</th><th>{t('Event time')}</th><th>{t('Dimension score')}</th><th>{t('Share')}</th><th>{t('Evidence')}</th></tr></thead>
                      <tbody>
                        {(ec.rows || []).map((r: any) => (
                          <tr key={`${r.entity_id}-${r.event_id}`} data-testid={`a6-scen-event-row-${r.entity_id}-${r.event_id}`}>
                            <td><code>{r.entity_id}</code>{r.role ? <div className="muted rc-foot">{t(r.role === 'ORIGIN' ? 'Origin enterprise' : r.role === 'DIRECT' ? 'Direct relationship' : 'Indirect relationship')}</div> : null}</td>
                            <td><code>{r.event_id}</code><div className="muted rc-foot">{r.description}</div></td>
                            <td>{e(r.event_type ?? '')}</td>
                            <td>{r.dimension ? t(DIMENSION_LABELS[r.dimension] ?? r.dimension) : '—'}</td>
                            <td>{r.event_time ?? '—'}</td>
                            <td>{fmtNum(r.dimension_score)}</td>
                            <td>{r.contribution_pct === null || r.contribution_pct === undefined ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}</td>
                            <td>{r.evidence_count} <span className="muted">({r.verified_evidence_count} {t('verified')})</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {(ec.gaps || []).map((g: string, i: number) => <p key={i} className="muted rc-foot">{t(g)}</p>)}
                <p className="muted rc-foot">{t(ec.basis ?? '')}</p>
              </div>
            )
          })()}

        </Section>
      )}

      {selected && showHistory && (() => {
        const selectedRun = runs?.items.find((r) => r.run_id === viewRunId) ?? null
        return (
          <Section title={t('Run History')} testId="a6-scen-run-history"
            sub={t('Append-only run history for the selected scenario. Each run stores the exact inputs and result of that simulation; scenario results remain hypothetical and never modify real records.')}
            actions={<><DataNatureChip nature={selected.data_nature} /><span className="rc-chip muted">{selected.scenario_id}</span><button type="button" className="rc-btn" data-testid="a6-scen-history-refresh" onClick={() => setDataTick((k) => k + 1)} disabled={busy}><RefreshCw size={12} /> {t('Refresh history')}</button></>}>
            {runsErr && <ErrorBox message={runsErr} />}
            {!runs && !runsErr && <p className="muted">{t('Loading scenario run history…')}</p>}
            {runs && runs.items.length === 0 && <p className="muted" data-testid="a6-scen-runs-empty">{t('No run history recorded for this scenario yet.')}</p>}
            {runs && runs.items.length > 0 && (
              <>
                <b className="a6-block-title">{t('Run history ({n})', { n: runs.total })}</b>
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-scen-runs-table">
                    <thead><tr><th>{t('Run')}</th><th>{t('Created')}</th><th>{t('By')}</th><th>{t('Potentially affected')}</th><th>{t('Adjusted potentially affected')}</th><th>{t('Estimated loss')}</th><th>{t('Adjusted estimated loss')}</th><th>{t('Network')}</th><th>{t('Result')}</th></tr></thead>
                    <tbody>
                      {runs.items.map((run, idx) => (
                        <tr key={run.run_id} data-testid={`a6-scen-run-row-${run.run_number}`} className={viewRunId === run.run_id ? 'm04-row-active' : ''}>
                          <td><b>#{run.run_number}</b> {idx === 0 && <span className="rc-chip ok">{t('Latest')}</span>}<div className="muted rc-foot"><code>{run.run_id}</code></div></td>
                          <td>{fmtDateTime(run.created_at, language)}</td>
                          <td>{run.created_by ?? '—'}</td>
                          <td>{fmtNum(run.result?.potentially_affected_exposure)}</td>
                          <td>{fmtNum(run.result?.adjusted_potentially_affected_exposure)}</td>
                          <td>{fmtNum(run.result?.estimated_loss)}</td>
                          <td>{fmtNum(run.result?.adjusted_estimated_loss)}</td>
                          <td>{run.result?.network?.enabled ? `${t('depth {n}', { n: run.result.network.depth })}` : t('Disabled')}</td>
                          <td><button type="button" className="rc-btn" data-testid={`a6-scen-run-view-${run.run_number}`} onClick={() => setViewRunId(viewRunId === run.run_id ? null : run.run_id)}>{viewRunId === run.run_id ? t('Hide details') : t('View result')}</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {selectedRun && (
              <div className="a6-cls-result" data-testid="a6-scen-run-detail">
                <div className="a6-chip-row">
                  <b>{t('Run #{n} details', { n: selectedRun.run_number })}</b>
                  <span className="rc-chip muted">{selectedRun.methodology_version}</span>
                  <DataNatureChip nature={selectedRun.data_nature} />
                  <span className="rc-chip muted">{fmtDateTime(selectedRun.created_at, language)}</span>
                  <button type="button" className="rc-btn" data-testid="a6-scen-run-detail-close" onClick={() => setViewRunId(null)}>{t('Close')}</button>
                </div>
                <div className="a6-kpi-grid">
                  <div className="rc-kpi"><small>{t('Potentially affected')}</small><b>{fmtNum(selectedRun.result?.potentially_affected_exposure)}</b></div>
                  <div className="rc-kpi"><small>{t('Adjusted potentially affected')}</small><b>{fmtNum(selectedRun.result?.adjusted_potentially_affected_exposure)}</b></div>
                  <div className="rc-kpi"><small>{t('Estimated loss')}</small><b>{fmtNum(selectedRun.result?.estimated_loss)}</b></div>
                  <div className="rc-kpi"><small>{t('Duration-scaled estimated loss')}</small><b>{fmtNum(selectedRun.result?.duration_scaled_estimated_loss)}</b></div>
                </div>
                <div className="a6-two-col">
                  <div>
                    <b className="a6-block-title">{t('Inputs recorded for this run')}</b>
                    <dl className="a6-kv">
                      {Object.entries(selectedRun.parameters ?? {}).filter(([, v]) => v !== null && v !== undefined && !(Array.isArray(v) && v.length === 0)).map(([k, v]) => (
                        <div key={k}><dt>{t(k)}</dt><dd>{Array.isArray(v) ? v.join(', ') : typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd></div>
                      ))}
                    </dl>
                  </div>
                  <div>
                    <b className="a6-block-title">{t('Assumptions & scope recorded for this run')}</b>
                    {(selectedRun.result?.assumption_notes?.length ?? 0) === 0
                      ? <p className="muted">{t('No assumption notes recorded in this run.')}</p>
                      : <ul className="a6-list">{(selectedRun.result?.assumption_notes ?? []).map((a: string, i: number) => <li key={i}>{t(a)}</li>)}</ul>}
                    {selectedRun.result?.network?.enabled && (
                      <p className="muted rc-foot">{t('Network depth {d} · {n} enterprise(s) included · confidence scale {s}', { d: selectedRun.result.network.depth, n: selectedRun.result.network.included_entity_count ?? (selectedRun.result.network.entities?.length ?? 0), s: fmtNum(selectedRun.result.network.confidence_scale ?? 1, 2) })}</p>
                    )}
                    {selectedRun.result?.event_contribution?.filter && (
                      <p className="muted rc-foot">{t('Event filter: {types} · window {window} · included {inc}', { types: (selectedRun.result.event_contribution.filter.event_types || []).join(', ') || t('All'), window: selectedRun.result.event_contribution.filter.event_window_days ? `${selectedRun.result.event_contribution.filter.event_window_days} ${t('day(s)')}` : t('no window filter'), inc: selectedRun.result.event_contribution.filter.events_included ?? 0 })}</p>
                    )}
                  </div>
                </div>
              </div>
            )}
          </Section>
        )
      })()}

      {showStress && (
      <Section title={t('Stress Testing (Best / Base / Worst / Custom)')} testId="a6-scen-stress"
        sub={t('Stress cases are deterministic variations around the selected scenario parameters: Best Case (+10 threshold, half affected fraction, −10 score shock), Base Case, Worst Case (−10 threshold, +0.25 fraction capped at 1, +10 shock) and optional custom cases. Read-only hypothetical simulations — no real records are modified.')}>
        {!selected && <p className="muted">{t('Select or create a scenario to use its parameters as the stress-test base.')}</p>}
        {selected && (
          <>
            <div className="mon-actions a6-actions-row">
              <button type="button" className="rc-btn primary" data-testid="a6-scen-stress-run" onClick={() => void runStress()} disabled={stressBusy}><Play size={12} /> {stressBusy ? t('Running…') : t('Run stress test')}</button>
              <span className="muted rc-foot">{t('Base: scenario {id} parameters', { id: selected.scenario_id })}</span>
            </div>
            {stressErr && <ErrorBox message={stressErr} />}
            {stress && (
              <>
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-scen-stress-table">
                    <thead><tr><th>{t('Case')}</th><th>{t('Type')}</th><th>{t('Threshold')}</th><th>{t('Fraction')}</th><th>{t('Score shock')}</th><th>{t('Potentially affected')}</th><th>{t('Adjusted potentially affected')}</th><th>{t('Estimated loss')}</th><th>{t('Network weighted affected')}</th><th>{t('Top network enterprise')}</th></tr></thead>
                    <tbody>
                      {stress.cases.map((c) => {
                        const s = c.summary || {}
                        const netFirst = (s.network_by_currency || [])[0]
                        const topFirst = (s.top_entity_by_currency || [])[0]
                        return (
                          <tr key={c.case_id} data-testid={`a6-scen-stress-row-${c.case_id}`} data-case-type={c.case_type}>
                            <td><b>{c.label}</b> <span className="muted"><code>{c.case_id}</code></span></td>
                            <td>{e(c.case_type)}</td>
                            <td>{fmtNum(c.parameters.dimension_threshold)}</td>
                            <td>{fmtNum(c.parameters.affected_fraction)}</td>
                            <td>{fmtNum(c.parameters.score_shock)}</td>
                            <td>{fmtNum(s.potentially_affected_exposure)}</td>
                            <td>{fmtNum(s.adjusted_potentially_affected_exposure)}</td>
                            <td>{fmtNum(s.estimated_loss)}</td>
                            <td>{netFirst ? `${netFirst.currency} ${fmtNum(netFirst.weighted_potentially_affected_exposure)}` : '—'}</td>
                            <td>{topFirst?.top ? `${topFirst.top.entity_id} (${fmtNum(topFirst.top.weighted_potentially_affected_exposure)})` : '—'}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
                <ul className="a6-list">{stress.notes.map((note, i) => <li key={i}>{t(note)}</li>)}</ul>
                <div className="a6-chart-grid a6-chart-grid-2">
                  <StressCaseChart stress={stress} />
                  <StressPerCurrencyChart stress={stress} />
                </div>
                <StressEntityRankingChart stress={stress} />
              </>
            )}
          </>
        )}
      </Section>
      )}

      {showSensitivity && (
      <Section title={t('Sensitivity Analysis (one parameter at a time)')} testId="a6-scen-sensitivity-analysis"
        sub={t('Vary one scenario parameter across a list of values and re-run the deterministic engine. Results are one-at-a-time parameter variations, not statistical correlation or causal inference.')}>
        {!selected && <p className="muted">{t('Select or create a scenario to use its parameters as the sensitivity base.')}</p>}
        {selected && (
          <>
            <div className="a6-form-grid">
              <Field label={t('Parameter')}>
                <select data-testid="a6-scen-sens-param" value={sensParam} onChange={(ev) => setSensParam(ev.target.value)}>
                  {SENS_PARAMS.map((p) => <option key={p.value} value={p.value}>{t(p.key)}</option>)}
                </select>
              </Field>
              <Field label={t('Values (optional, comma separated; empty = default sweep)')} wide>
                <input data-testid="a6-scen-sens-values" value={sensValues} placeholder={t('e.g. 20, 30, 40, 50, 60')} onChange={(ev) => setSensValues(ev.target.value)} />
              </Field>
            </div>
            <div className="mon-actions a6-actions-row">
              <button type="button" className="rc-btn primary" data-testid="a6-scen-sens-run" onClick={() => void runSens()} disabled={sensBusy}><Play size={12} /> {sensBusy ? t('Running…') : t('Run sensitivity analysis')}</button>
            </div>
            {sensErr && <ErrorBox message={sensErr} />}
            {sens && (
              <>
                <div className="a6-chip-row" data-testid="a6-scen-sens-meta">
                  <span className="rc-chip info">{sens.methodology_version}</span>
                  <span className="rc-chip muted">{t('Parameter')}: {t(sens.parameter_label)}</span>
                  <span className="rc-chip muted">{t('Rows')}: {sens.row_count}</span>
                </div>
                <SensitivityChart sens={sens} selected={selected} />
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-scen-sens-table">
                    <thead><tr><th>{t(sens.parameter_label)}</th><th>{t('Potentially affected')}</th><th>{t('Adjusted potentially affected')}</th><th>{t('Estimated loss')}</th><th>{t('Adjusted estimated loss')}</th><th>{t('Network weighted affected')}</th><th>{t('Top network enterprise')}</th></tr></thead>
                    <tbody>
                      {sens.rows.map((r, i) => {
                        const netFirst = (r.network_by_currency || [])[0]
                        const topFirst = (r.top_entity_by_currency || [])[0]
                        return (
                          <tr key={i} data-testid={`a6-scen-sens-row-${i}`} data-value={String(r.value)}>
                            <td><b>{String(r.value)}</b></td>
                            <td>{fmtNum(r.potentially_affected_exposure)}</td>
                            <td>{fmtNum(r.adjusted_potentially_affected_exposure)}</td>
                            <td>{fmtNum(r.estimated_loss)}</td>
                            <td>{fmtNum(r.adjusted_estimated_loss)}</td>
                            <td>{netFirst ? `${netFirst.currency} ${fmtNum(netFirst.weighted_potentially_affected_exposure)}` : '—'}</td>
                            <td>{topFirst?.top ? topFirst.top.entity_id : '—'}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
                <ul className="a6-list">{sens.notes.map((note, i) => <li key={i}>{t(note)}</li>)}</ul>
              </>
            )}
          </>
        )}
      </Section>
      )}

      {showComparison && (
      <Section title={t('Scenario Comparison Studio')} testId="a6-scen-compare-studio"
        sub={t('Compare 2–6 stored scenarios of this enterprise: exposure and loss metrics, deltas against the baseline (first selected), parameter differences, related-enterprise impacts and Module 02 risk contribution decomposition.')}>
        {scenarios.length < 2 && <p className="muted">{t('At least two scenarios are required for comparison.')}</p>}
        {scenarios.length >= 2 && (
          <>
            <div className="a6-chip-row" data-testid="a6-scen-compare-picker">
              {scenarios.map((s) => (
                <label key={s.scenario_id} className="a6-check">
                  <input type="checkbox" data-testid={`a6-scen-compare-check-${s.scenario_id}`} checked={compareIds.includes(s.scenario_id)} onChange={() => toggleCompare(s.scenario_id)} />
                  <span>{s.name} <span className="muted">({s.scenario_id})</span></span>
                </label>
              ))}
            </div>
            <div className="mon-actions a6-actions-row">
              <button type="button" className="rc-btn primary" data-testid="a6-scen-compare-run" onClick={() => void runCompare()} disabled={compareBusy || compareIds.length < 2}><Play size={12} /> {compareBusy ? t('Comparing…') : t('Compare selected scenarios')}</button>
              <span className="muted rc-foot">{t('{n} of 6 selected', { n: compareIds.length })}</span>
            </div>
            {compareErr && <ErrorBox message={compareErr} />}
            {compare && (
              <>
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-scen-compare-table">
                    <thead><tr><th>{t('Scenario')}</th><th>{t('Type')}</th><th>{t('Potentially affected')}</th><th>{t('Adjusted potentially affected')}</th><th>{t('Estimated loss')}</th><th>{t('Adjusted estimated loss')}</th><th>{t('Network weighted affected')}</th><th>{t('Δ adjusted affected vs baseline')}</th></tr></thead>
                    <tbody>
                      {compare.scenarios.map((s) => {
                        const netFirst = (s.summary.network_by_currency || [])[0]
                        return (
                          <tr key={s.scenario_id} data-testid={`a6-scen-compare-row-${s.scenario_id}`} className={s.scenario_id === compare.baseline_scenario_id ? 'm04-row-active' : ''}>
                            <td><b>{s.name}</b><div className="muted rc-foot"><code>{s.scenario_id}</code>{s.scenario_id === compare.baseline_scenario_id ? ` · ${t('baseline')}` : ''}</div></td>
                            <td>{e(s.scenario_type)}</td>
                            <td>{fmtNum(s.summary.potentially_affected_exposure)}</td>
                            <td>{fmtNum(s.summary.adjusted_potentially_affected_exposure)}</td>
                            <td>{fmtNum(s.summary.estimated_loss)}</td>
                            <td>{fmtNum(s.summary.adjusted_estimated_loss)}</td>
                            <td>{netFirst ? `${netFirst.currency} ${fmtNum(netFirst.weighted_potentially_affected_exposure)}` : '—'}</td>
                            <td>{s.deltas_vs_baseline?.adjusted_potentially_affected_exposure === null || s.deltas_vs_baseline?.adjusted_potentially_affected_exposure === undefined ? '—' : fmtNum(s.deltas_vs_baseline.adjusted_potentially_affected_exposure)}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
                <ComparisonCharts compare={compare} />
                <b className="a6-block-title">{t('Parameter differences')}</b>
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-scen-compare-params">
                    <thead><tr><th>{t('Parameter')}</th><th>{t('Baseline')}</th>{compare.scenarios.map((s) => <th key={s.scenario_id}>{s.name}</th>)}<th>{t('Differs')}</th></tr></thead>
                    <tbody>
                      {compare.parameter_diff.filter((p) => p.differs).map((p) => (
                        <tr key={p.parameter} data-testid={`a6-scen-compare-param-${p.parameter}`}>
                          <td>{t(p.label)}</td><td>{String(p.baseline_value ?? '—')}</td>
                          {compare.scenarios.map((s) => <td key={s.scenario_id}>{String(p.values?.[s.scenario_id] ?? '—')}</td>)}
                          <td><span className="rc-chip warn">{t('Differs')}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {compare.parameter_diff.every((p) => !p.differs) && <p className="muted">{t('No parameter differences between the selected scenarios.')}</p>}
                <b className="a6-block-title">{t('Related-enterprise impact comparison')}</b>
                {compare.entity_comparison.length === 0 ? <p className="muted">{t('No network entity impacts recorded in the compared scenarios.')}</p> : (
                  <div className="rc-table-wrap">
                    <table className="rc-table" data-testid="a6-scen-compare-entities">
                      <thead><tr><th>{t('Enterprise')}</th>{compare.scenarios.map((s) => <th key={s.scenario_id}>{s.name}</th>)}</tr></thead>
                      <tbody>
                        {compare.entity_comparison.map((row) => (
                          <tr key={row.entity_id} data-testid={`a6-scen-compare-entity-${row.entity_id}`}>
                            <td><b>{row.entity_label}</b><div className="muted rc-foot"><code>{row.entity_id}</code></div></td>
                            {compare.scenarios.map((s) => {
                              const sc = row.scenarios?.[s.scenario_id]
                              if (!sc) return <td key={s.scenario_id} className="muted">—</td>
                              const parts = Object.entries(sc).map(([cur, x]: [string, any]) => `${cur} ${t('weighted')} ${fmtNum(x.weighted_potentially_affected_exposure)} · ${t('loss')} ${fmtNum(x.estimated_loss)}`)
                              return <td key={s.scenario_id}>{parts.join('; ') || '—'}</td>
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {compare.scenarios.some((s) => (s.risk_contribution || []).length > 0) && (
                  <>
                    <b className="a6-block-title">{t('Risk contribution comparison (Module 02 engine)')}</b>
                    <div className="rc-table-wrap">
                      <table className="rc-table" data-testid="a6-scen-compare-risk">
                        <thead><tr><th>{t('Scenario')}</th><th>{t('Currency')}</th><th>{t('Weighted impact')}</th><th>{t('Top dimension contributions')}</th><th>{t('Direct layer exposure')}</th><th>{t('Indirect layer exposure')}</th></tr></thead>
                        <tbody>
                          {compare.scenarios.flatMap((s) => (s.risk_contribution || []).map((b: any) => (
                            <tr key={`${s.scenario_id}-${b.currency}`}>
                              <td>{s.name}</td><td>{b.currency}</td>
                              <td>{fmtNum(b.totals?.risk_weighted_impact)}</td>
                              <td>{(b.by_dimension || []).slice(0, 3).map((d: any) => `${t(DIMENSION_LABELS[d.dimension] ?? d.dimension)} ${d.contribution_pct === null ? '—' : `${fmtNum(d.contribution_pct, 1)}%`}`).join(' · ') || '—'}</td>
                              <td>{fmtNum(b.direct_indirect?.direct_layer?.recorded_outstanding_exposure)}</td>
                              <td>{fmtNum(b.direct_indirect?.indirect_layer?.recorded_outstanding_exposure)}</td>
                            </tr>
                          )))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
                <ul className="a6-list">{compare.notes.map((note, i) => <li key={i}>{t(note)}</li>)}</ul>
                <p className="muted rc-foot">{t(compare.causation_note)}</p>
              </>
            )}
          </>
        )}
      </Section>
      )}
    </>
  )
}
