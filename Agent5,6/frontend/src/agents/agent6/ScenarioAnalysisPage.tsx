import { useEffect, useState } from 'react'
import { FlaskConical, GitCompare, History, LayoutDashboard, RefreshCw, SlidersHorizontal, Trash2 } from 'lucide-react'
import { agent6Api, type A6ScenarioListResponse } from './services/agent6Api'
import type { A6Scenario } from './types/agent6'
import { useA6 } from './i18n'
import ScenarioStudio from './ScenarioStudio'
import ModuleSubNav, { type A6SubTab } from './components/ModuleSubNav'
import { useA6Subtab } from './urlState'
import {
  DataNatureChip, DIMENSION_LABELS, ErrorBox, Field, fmtDateTime, fmtMoney, fmtNum, fmtPct, Kpi, Notice, RefBadge, Section, useLoader,
} from './shared'

type M03Tab = 'studio' | 'stress' | 'sensitivity' | 'comparison' | 'history'
const M03_TABS: A6SubTab<M03Tab>[] = [
  { id: 'studio', label: 'Scenario Studio', icon: LayoutDashboard, description: 'Create, edit, duplicate and run scenarios' },
  { id: 'stress', label: 'Stress Testing', icon: FlaskConical, description: 'Best / Base / Worst and custom stress scenarios' },
  { id: 'sensitivity', label: 'Sensitivity Analysis', icon: SlidersHorizontal, description: 'One-at-a-time parameter sensitivity' },
  { id: 'comparison', label: 'Scenario Comparison', icon: GitCompare, description: 'Compare multiple scenarios for the same enterprise' },
  { id: 'history', label: 'Run History', icon: History, description: 'Historical run results and input assumptions' },
]
const M03_TAB_IDS = M03_TABS.map((tab) => tab.id)

interface ScenForm {
  name: string; description: string; scenario_type: string; dimension_threshold: string; affected_fraction: string
  loss_rate: string; score_shock: string; thresholds: string
  network_depth: string; exposure_change_pct: string; duration_months: string; confidence_scale: string; severity: string
  affected_entities: string; user_assumptions: string
  event_types: string; event_window_days: string
}
const EMPTY_FORM: ScenForm = {
  name: '', description: '', scenario_type: 'BASE', dimension_threshold: '40', affected_fraction: '1', loss_rate: '',
  score_shock: '', thresholds: '', network_depth: '0', exposure_change_pct: '', duration_months: '', confidence_scale: '',
  severity: '', affected_entities: '', user_assumptions: '', event_types: '', event_window_days: '',
}
const SCENARIO_TYPES = ['BASE', 'DOWNSIDE', 'SEVERE', 'CUSTOM', 'HYPOTHETICAL']
const SEVERITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']

const optionalNumber = (s: string): number | null => (s.trim() === '' ? null : Number(s))

export default function ScenarioAnalysisPage({ entityId, tick }: { entityId: string; tick: number }) {
  const { t, e, language } = useA6()
  const [sub, setSub] = useA6Subtab<M03Tab>('scenarios', M03_TAB_IDS, 'studio')
  const { data, loading, error, reload } = useLoader<A6ScenarioListResponse>(() => agent6Api.scenarios(entityId), [entityId, tick])
  const [form, setForm] = useState<ScenForm>(EMPTY_FORM)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { setSelectedId(null); setErr(''); setMsg(''); setForm(EMPTY_FORM) }, [entityId])

  const items = data?.items ?? []
  const selected: A6Scenario | null = items.find((s) => s.scenario_id === selectedId) ?? items[0] ?? null
  const set = (k: keyof ScenForm, v: string) => setForm((p) => ({ ...p, [k]: v }))

  const create = async () => {
    setErr(''); setMsg(''); setBusy(true)
    try {
      const thresholds = form.thresholds.trim() === '' ? null : form.thresholds.split(',').map((x) => Number(x.trim())).filter((n) => !Number.isNaN(n))
      const body: Record<string, unknown> = {
        name: form.name.trim(), scenario_type: form.scenario_type,
        dimension_threshold: Number(form.dimension_threshold), affected_fraction: Number(form.affected_fraction),
      }
      if (form.description.trim()) body.description = form.description.trim()
      const lr = optionalNumber(form.loss_rate); if (lr !== null) body.loss_rate = lr
      const sh = optionalNumber(form.score_shock); if (sh !== null) body.score_shock = sh
      if (thresholds && thresholds.length) body.thresholds = thresholds
      const nd = optionalNumber(form.network_depth); if (nd !== null) body.network_depth = nd
      const ep = optionalNumber(form.exposure_change_pct); if (ep !== null) body.exposure_change_pct = ep
      const dm = optionalNumber(form.duration_months); if (dm !== null) body.duration_months = dm
      const cs = optionalNumber(form.confidence_scale); if (cs !== null) body.confidence_scale = cs
      if (form.severity) body.severity = form.severity
      const affected = form.affected_entities.split(',').map((x) => x.trim()).filter(Boolean)
      if (affected.length) body.affected_entities = affected
      const ua = form.user_assumptions.split('\n').map((x) => x.trim()).filter(Boolean)
      if (ua.length) body.user_assumptions = ua
      const eventTypes = form.event_types.split(',').map((x) => x.trim()).filter(Boolean)
      if (eventTypes.length) body.event_types = eventTypes
      const ewd = optionalNumber(form.event_window_days); if (ewd !== null) body.event_window_days = ewd
      const created = await agent6Api.createScenario(entityId, body)
      setSelectedId(created.scenario_id); setMsg(t('Scenario calculated from recorded exposure and Agent 5 dimension scores.')); setForm({ ...EMPTY_FORM, scenario_type: form.scenario_type })
      reload()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const remove = async (id: string) => {
    if (!window.confirm(t('Delete scenario {id}?', { id }))) return
    setErr('')
    try { await agent6Api.deleteScenario(id); if (selectedId === id) setSelectedId(null); reload() } catch (error) { setErr(error instanceof Error ? error.message : String(error)) }
  }

  const cur = selected ? (selected.currency ?? (selected.currencies && selected.currencies.length === 1 ? selected.currencies[0] : null)) : null

  return (
    <div className="corp-module a6-page" data-testid="a6-page-scenarios">
      <div className="ep-page-head">
        <div>
          <span className="a6-page-eyebrow">{t('AGENT 6 · MODULE 03 · EXPOSURE SCENARIOS')}</span>
          <h2>{t('Exposure & Scenario Analysis')}</h2>
          <p>{t('Exposure mapping, potentially affected exposure, scenario simulation, sensitivity analysis and exposure concentration — using recorded facilities and Agent 5 dimension scores. Actual outstanding exposure, potentially affected exposure and estimated loss are always distinguished.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={reload} disabled={loading}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      <ModuleSubNav moduleId="scenarios" tabs={M03_TABS} active={sub} onChange={setSub} />

      {error && <ErrorBox message={error} />}
      {err && <ErrorBox message={err} />}
      {msg && <Notice tone="info" testId="a6-scen-msg">{msg}</Notice>}

      {items.length > 0 && (
        <div className="a6-scen-selector" data-testid="a6-scen-selector">
          <label className="a6-filter"><span>{t('Selected scenario')}</span>
            <select data-testid="a6-scen-select" value={selected?.scenario_id ?? ''} onChange={(ev) => setSelectedId(ev.target.value)}>
              {items.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.name} · {s.scenario_id}</option>)}
            </select>
          </label>
          {selected && (
            <div className="a6-chip-row">
              <span className="rc-chip info">{e(selected.scenario_type)}</span>
              <span className="rc-chip muted">{selected.scenario_id}</span>
              {selected.currency && <span className="rc-chip muted">{t('Currency {currency}', { currency: selected.currency })}</span>}
              <span className="rc-chip muted">{fmtDateTime(selected.created_at, language)}</span>
            </div>
          )}
        </div>
      )}

      <Notice tone="muted" testId="a6-scen-data-layers">
        <b>{t('Data layers:')}</b> <span className="rc-chip ok">{e('RECORDED')}</span> {t('actual outstanding exposure comes from recorded facilities (not re-estimated).')} <span className="rc-chip info">{e('DERIVED')}</span> {t('potentially affected exposure maps Agent 5 dimension scores against each facility above the scenario threshold.')} <span className="rc-chip warn">{e('ASSUMPTION')}</span> {t('estimated loss is calculated only when a loss rate is supplied by the user (potentially affected exposure × loss rate); Agent 6 never infers loss rates or unsupported financial losses.')}
      </Notice>

      {sub === 'studio' && (
      <Section title={t('Create Exposure Scenario')} testId="a6-scen-form"
        sub={t('Scenario simulation over the recorded facilities of this entity. A score shock only affects the scenario calculation (HYPOTHETICAL sensitivity assumption) — Agent 5 scores are never modified.')}>
        <div className="a6-form-grid">
          <Field label={t('Scenario name')}><input data-testid="a6-scen-name" placeholder={t('e.g. Downside — legal escalation')} value={form.name} onChange={(ev) => set('name', ev.target.value)} /></Field>
          <Field label={t('Scenario type')}>
            <select data-testid="a6-scen-type" value={form.scenario_type} onChange={(ev) => set('scenario_type', ev.target.value)}>
              {SCENARIO_TYPES.map((st) => <option key={st} value={st}>{e(st)}</option>)}
            </select>
          </Field>
          <Field label={t('Dimension score threshold (0–100)')}><input data-testid="a6-scen-threshold" type="number" min={0} max={100} value={form.dimension_threshold} onChange={(ev) => set('dimension_threshold', ev.target.value)} /></Field>
          <Field label={t('Affected fraction of outstanding (0–1)')}><input data-testid="a6-scen-fraction" type="number" min={0} max={1} step={0.05} value={form.affected_fraction} onChange={(ev) => set('affected_fraction', ev.target.value)} /></Field>
          <Field label={t('Loss rate (optional, 0–1 — leave empty: not calculated)')}><input data-testid="a6-scen-loss-rate" type="number" min={0} max={1} step={0.01} placeholder={t('not supplied')} value={form.loss_rate} onChange={(ev) => set('loss_rate', ev.target.value)} /></Field>
          <Field label={t('Score shock (optional, −100…100, hypothetical sensitivity)')}><input data-testid="a6-scen-shock" type="number" min={-100} max={100} placeholder={t('none')} value={form.score_shock} onChange={(ev) => set('score_shock', ev.target.value)} /></Field>
          <Field label={t('Sensitivity thresholds (optional, comma separated)')}><input data-testid="a6-scen-thresholds" placeholder={t('e.g. 30, 40, 50, 60')} value={form.thresholds} onChange={(ev) => set('thresholds', ev.target.value)} /></Field>
          <Field label={t('Network depth (0–3, 0 = own entity only)')}>
            <select data-testid="a6-scen-network-depth" value={form.network_depth} onChange={(ev) => set('network_depth', ev.target.value)}>
              {[0, 1, 2, 3].map((d) => <option key={d} value={String(d)}>{t('{n} hop(s)', { n: d })}</option>)}
            </select>
          </Field>
          <Field label={t('Severity assumption')}>
            <select data-testid="a6-scen-severity" value={form.severity} onChange={(ev) => set('severity', ev.target.value)}>
              <option value="">{t('None')}</option>
              {SEVERITIES.map((s) => <option key={s} value={s}>{e(s)}</option>)}
            </select>
          </Field>
          <Field label={t('Exposure change (%)')}><input data-testid="a6-scen-exposure-pct" type="number" min={-100} max={100} placeholder={t('none')} value={form.exposure_change_pct} onChange={(ev) => set('exposure_change_pct', ev.target.value)} /></Field>
          <Field label={t('Duration (months)')}><input data-testid="a6-scen-duration" type="number" min={0.25} max={120} step={0.25} placeholder={t('none')} value={form.duration_months} onChange={(ev) => set('duration_months', ev.target.value)} /></Field>
          <Field label={t('Relationship confidence scale (0–1.5)')}><input data-testid="a6-scen-confidence-scale" type="number" min={0} max={1.5} step={0.05} placeholder={t('none')} value={form.confidence_scale} onChange={(ev) => set('confidence_scale', ev.target.value)} /></Field>
          <Field label={t('Affected related enterprises (comma separated, empty = all in network)')} wide><input data-testid="a6-scen-affected-entities" value={form.affected_entities} onChange={(ev) => set('affected_entities', ev.target.value)} /></Field>
          <Field label={t('Risk event types (optional, comma separated, e.g. lawsuit, regulatory_investigation)')}><input data-testid="a6-scen-event-types" value={form.event_types} onChange={(ev) => set('event_types', ev.target.value)} /></Field>
          <Field label={t('Event window (days, optional; Agent 5 snapshot event_time UTC inclusive window ending at origin snapshot createdAt)')}><input data-testid="a6-scen-event-window-days" type="number" min={1} max={3650} placeholder={t('no window filter')} value={form.event_window_days} onChange={(ev) => set('event_window_days', ev.target.value)} /></Field>
          <Field label={t('User assumptions (one per line, explicitly labelled)')} wide><textarea data-testid="a6-scen-user-assumptions" rows={2} value={form.user_assumptions} onChange={(ev) => set('user_assumptions', ev.target.value)} /></Field>
          <Field label={t('Description')} wide><input data-testid="a6-scen-desc" value={form.description} onChange={(ev) => set('description', ev.target.value)} /></Field>
        </div>
        <div className="mon-actions a6-actions-row">
          <button className="rc-btn primary" data-testid="a6-scen-create" onClick={create} disabled={busy || !form.name.trim()}>{busy ? t('Calculating…') : t('Run scenario')}</button>
        </div>
      </Section>
      )}

      {sub === 'studio' && data && items.length === 0 && !loading && (
        <div className="empty-note" data-testid="a6-scen-empty">{t('No scenarios have been created for this entity yet. Run a scenario above to map recorded exposure against Agent 5 dimension scores.')}</div>
      )}

      {sub === 'studio' && selected && (
        <Section title={t('Scenario Result — {name}', { name: selected.name })} testId="a6-scen-detail"
          actions={<><span className="rc-chip info">{e(selected.scenario_type)}</span><DataNatureChip nature={selected.data_nature} /><span className="rc-chip muted">{selected.scenario_id}</span></>}>
          {selected.description && <p className="a6-summary-text">{selected.description}</p>}
          {selected.multi_currency && <Notice tone="warn">{t('Multiple currencies recorded ({currencies}). Totals are not summed without FX rates — amounts are reported per currency.', { currencies: (selected.currencies ?? []).join(', ') })}</Notice>}
          {selected.score_shock_comparison && (
            <Notice tone="warn" testId="a6-scen-shock-note">
              <b>{t('Hypothetical score shock ({shock}):', { shock: `${(selected.dimension_score_shock ?? 0) > 0 ? '+' : ''}${selected.dimension_score_shock}` })}</b>{' '}
              {t('potentially affected exposure with shock {withShock} vs without shock {withoutShock} (delta {delta}).', {
                withShock: fmtMoney(selected.score_shock_comparison.potentially_affected_exposure_with_shock, cur, { notRecorded: t('not available') }),
                withoutShock: fmtMoney(selected.score_shock_comparison.potentially_affected_exposure_without_shock, cur, { notRecorded: t('not available') }),
                delta: fmtMoney(selected.score_shock_comparison.delta, cur, { notRecorded: '—' }),
              })} {t(selected.score_shock_comparison.note ?? '')}
            </Notice>
          )}
          <div className="a6-kpi-grid">
            <Kpi testId="a6-scen-actual" label={t('Actual outstanding exposure')} value={fmtMoney(selected.actual_outstanding_exposure, cur, { notRecorded: selected.multi_currency ? t('Multiple currencies — see breakdown') : t('Not recorded') })} hint={<>{e('RECORDED')} · {t(selected.actual_outstanding_basis ?? '')}</>} />
            <Kpi testId="a6-scen-potentially-affected" label={t('Potentially affected exposure')} value={fmtMoney(selected.potentially_affected_exposure, cur, { notRecorded: t('Not available') })} hint={selected.potentially_affected_partial
              ? t('DERIVED · partial · threshold {threshold} · fraction {fraction}', { threshold: selected.parameters?.dimension_threshold ?? '—', fraction: selected.parameters?.affected_fraction ?? '—' })
              : t('DERIVED · threshold {threshold} · fraction {fraction}', { threshold: selected.parameters?.dimension_threshold ?? '—', fraction: selected.parameters?.affected_fraction ?? '—' })} />
            <Kpi testId="a6-scen-estimated-loss" label={t('Estimated loss')} value={selected.estimated_loss === null || selected.estimated_loss === undefined ? t('Not calculated') : fmtMoney(selected.estimated_loss, cur)} hint={selected.estimated_loss_calculated ? t('ASSUMPTION_BASED · potentially affected exposure × supplied loss rate') : t('NOT CALCULATED — no loss rate supplied')} />
            <Kpi testId="a6-scen-concentration" label={t('Exposure concentration')} value={selected.concentration?.top_facility_share === null || selected.concentration?.top_facility_share === undefined ? '—' : fmtPct(selected.concentration.top_facility_share)} hint={selected.concentration ? t('Top facility share · HHI {hhi} · {n} facility(ies) with affected exposure', { hhi: fmtNum(selected.concentration.hhi, 3), n: selected.concentration.facilities_with_affected_exposure ?? 0 }) : t('No active facilities available')} />
          </div>
          <div className="a6-basis-lines">
            <p className="muted rc-foot"><b>{t('Potentially affected basis:')}</b> {t(selected.potentially_affected_basis ?? '—')}</p>
            <p className="muted rc-foot"><b>{t('Estimated loss basis:')}</b> <span data-testid="a6-scen-loss-basis">{t(selected.estimated_loss_basis ?? '—')}</span></p>
            {selected.concentration?.basis && <p className="muted rc-foot"><b>{t('Concentration basis:')}</b> {t(selected.concentration.basis)}</p>}
          </div>

          {(selected.data_gaps?.length ?? 0) > 0 && (
            <div data-testid="a6-scen-gaps"><b className="a6-block-title">{t('Data gaps')}</b><ul className="a6-list a6-list-warn">{selected.data_gaps!.map((g, i) => <li key={i}>{t(g)}</li>)}</ul></div>
          )}

          {selected.dimension_scores_used && (
            <div className="rc-table-wrap" style={{ marginTop: 10 }}>
              <table className="rc-table" data-testid="a6-scen-dimensions">
                <thead><tr><th>{t('Dimension (score used in this scenario)')}</th><th>{t('Score')}</th></tr></thead>
                <tbody>
                  {Object.entries(selected.dimension_scores_used).filter(([k]) => k in DIMENSION_LABELS).map(([k, v]) => (
                    <tr key={k}><td>{t(DIMENSION_LABELS[k] ?? k)}</td><td>{fmtNum(v)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <b className="a6-block-title">{t('Exposure mapping ({n} active facilities)', { n: selected.exposure_mapping?.length ?? 0 })}</b>
          {(selected.exposure_mapping?.length ?? 0) === 0
            ? <p className="muted">{t('No active facilities to map.')}</p>
            : (
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-scen-mapping">
                  <thead><tr><th>{t('Facility')}</th><th>{t('Type')}</th><th>{t('Outstanding')}</th><th>{t('Mapped dimensions & scores')}</th><th>{t('Max score')}</th><th>{t('Affected')}</th><th>{t('Affected exposure')}</th><th>{t('Basis')}</th></tr></thead>
                  <tbody>
                    {selected.exposure_mapping!.map((m) => (
                      <tr key={m.facility_id} data-testid={`a6-scen-map-${m.facility_id}`}>
                        <td><code>{m.facility_id}</code></td>
                        <td>{e(m.facility_type)}</td>
                        <td>{fmtMoney(m.outstanding_amount, m.currency, { notRecorded: t('Not recorded') })}</td>
                        <td>
                          {m.mapped_dimensions.map((d) => (
                            <span key={d} className="rc-chip muted a6-dim-chip" title={d}>{t(DIMENSION_LABELS[d] ?? d)}: {fmtNum((m.dimension_scores ?? {})[d])}</span>
                          ))}
                        </td>
                        <td>{fmtNum(m.max_dimension_score)}</td>
                        <td>{m.affected === null || m.affected === undefined ? <span className="rc-chip muted">{t('Unavailable')}</span> : m.affected ? <span className="rc-chip err">{t('Yes')}</span> : <span className="rc-chip ok">{t('No')}</span>}</td>
                        <td>{m.affected_exposure === null || m.affected_exposure === undefined ? '—' : fmtMoney(m.affected_exposure, m.currency)}</td>
                        <td><div>{t(m.basis)}</div><RefBadge tier={m.tier} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

          {selected.multi_currency && selected.by_currency && (
            <>
              <b className="a6-block-title">{t('Per-currency breakdown')}</b>
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-scen-by-currency">
                  <thead><tr><th>{t('Currency')}</th><th>{t('Actual outstanding')}</th><th>{t('Potentially affected')}</th><th>{t('Estimated loss')}</th></tr></thead>
                  <tbody>
                    {Object.values(selected.by_currency).map((row: any) => (
                      <tr key={row.currency}>
                        <td>{row.currency}</td>
                        <td>{fmtMoney(row.actual_outstanding_exposure, row.currency, { notRecorded: t('Not recorded') })}</td>
                        <td>{fmtMoney(row.potentially_affected_exposure, row.currency, { notRecorded: t('Not available') })}</td>
                        <td>{row.estimated_loss === null || row.estimated_loss === undefined ? t('Not calculated') : fmtMoney(row.estimated_loss, row.currency)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {(selected.sensitivity?.length ?? 0) > 0 && (
            <>
              <b className="a6-block-title">{t('Sensitivity analysis — potentially affected exposure by dimension threshold')}</b>
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-scen-sensitivity">
                  <thead><tr><th>{t('Dimension threshold')}</th><th>{t('Affected facilities')}</th><th>{t('Potentially affected exposure')}</th><th>{t('Estimated loss')}</th></tr></thead>
                  <tbody>
                    {selected.sensitivity!.map((s) => (
                      <tr key={s.dimension_threshold} data-threshold={s.dimension_threshold} className={Number(selected.parameters?.dimension_threshold) === s.dimension_threshold ? 'm04-row-active' : ''}>
                        <td>{s.dimension_threshold}</td><td>{s.affected_facilities}</td>
                        <td>{fmtMoney(s.potentially_affected_exposure, cur, { notRecorded: t('Not available') })}</td>
                        <td>{s.estimated_loss === null || s.estimated_loss === undefined ? t('Not calculated') : fmtMoney(s.estimated_loss, cur)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </Section>
      )}

      <ScenarioStudio entityId={entityId} tick={tick} scenarios={items} selected={selected} onSelect={setSelectedId} onReload={reload} view={sub} />

      {sub !== 'studio' && data && items.length === 0 && !loading && (
        <div className="empty-note" data-testid="a6-scen-tab-empty">{t('No scenarios exist for this entity yet. Create a scenario in Scenario Studio first.')}</div>
      )}

      {sub === 'studio' && data && items.length > 0 && (
        <Section title={t('Stored Scenarios ({n})', { n: items.length })} testId="a6-scen-comparison"
          sub={t('All scenarios recorded for this entity, newest first. Estimated loss is only populated when a loss rate was supplied.')}>
          <div className="rc-table-wrap">
            <table className="rc-table" data-testid="a6-scen-table">
              <thead><tr><th>{t('Scenario')}</th><th>{t('Type')}</th><th>{t('Threshold')}</th><th>{t('Fraction')}</th><th>{t('Loss rate')}</th><th>{t('Actual outstanding')}</th><th>{t('Potentially affected')}</th><th>{t('Estimated loss')}</th><th>{t('Created')}</th><th /></tr></thead>
              <tbody>
                {(data.comparison ?? []).map((r) => (
                  <tr key={r.scenario_id} className={selected?.scenario_id === r.scenario_id ? 'm04-row-active' : ''} data-testid={`a6-scen-row-${r.scenario_id}`}>
                    <td><b>{r.name}</b><br /><code>{r.scenario_id}</code></td>
                    <td><span className="rc-chip info">{e(r.scenario_type)}</span></td>
                    <td>{r.dimension_threshold ?? '—'}</td>
                    <td>{r.affected_fraction ?? '—'}</td>
                    <td>{r.loss_rate ?? t('not supplied')}</td>
                    <td>{fmtMoney(r.actual_outstanding_exposure, r.currency, { notRecorded: t('Multiple currencies') })}</td>
                    <td>{fmtMoney(r.potentially_affected_exposure, r.currency, { notRecorded: t('Not available') })}</td>
                    <td>{r.estimated_loss === null || r.estimated_loss === undefined ? t('Not calculated') : fmtMoney(r.estimated_loss, r.currency)}</td>
                    <td>{fmtDateTime(r.created_at, language)}</td>
                    <td>
                      <div className="mon-actions">
                        <button className="rc-btn" data-testid={`a6-scen-view-${r.scenario_id}`} onClick={() => setSelectedId(r.scenario_id)}>{t('View')}</button>
                        <button className="rc-btn" data-testid={`a6-scen-delete-${r.scenario_id}`} onClick={() => void remove(r.scenario_id)}><Trash2 size={12} /> {t('Delete')}</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.note && <p className="muted rc-foot">{t(data.note)}</p>}
        </Section>
      )}

      {loading && !data && <div className="empty-note">{t('Loading scenario analysis…')}</div>}
      {selected && <p className="muted rc-foot">{t('Scenario: {type} · methodology {methodology} · created {created}', { type: e(selected.scenario_type), methodology: selected.methodology_version ?? '—', created: fmtDateTime(selected.created_at, language) })}</p>}
    </div>
  )
}
