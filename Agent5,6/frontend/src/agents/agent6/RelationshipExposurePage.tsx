import { useEffect, useState } from 'react'
import { ChartColumnBig, LayoutDashboard, ListTree, Network, Pencil, Plus, RefreshCw, Save, Trash2, X } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6EntityRelationshipGraph, A6ExposureContext, A6ExposureNetwork, A6Facility } from './types/agent6'
import { useA6 } from './i18n'
import { DataNatureChip, ErrorBox, Field, fmtDate, fmtMoney, fmtNum, fmtPct, Kpi, Notice, Section, useLoader } from './shared'
import RelationshipNetworkPanel from './RelationshipNetworkPanel'
import ModuleSubNav, { type A6SubTab } from './components/ModuleSubNav'
import Module01Overview from './components/Module01Overview'
import { useA6Subtab } from './urlState'

type M01Tab = 'overview' | 'network' | 'relationships' | 'exposure'
const M01_TABS: A6SubTab<M01Tab>[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, description: 'Core relationship & exposure metrics and risk association summary' },
  { id: 'network', label: 'Relationship Network', icon: Network, description: 'Interactive enterprise relationship network' },
  { id: 'relationships', label: 'Entity Relationships', icon: ListTree, description: 'Relationship list, create, edit and delete' },
  { id: 'exposure', label: 'Exposure Analysis', icon: ChartColumnBig, description: 'Direct/indirect exposure, currency breakdown, concentration, top entities and gaps' },
]
const M01_TAB_IDS = M01_TABS.map((tab) => tab.id)

const FACILITY_TYPES = ['TERM_LOAN', 'REVOLVING_CREDIT', 'WORKING_CAPITAL_FACILITY', 'TRADE_FINANCE', 'LETTER_OF_CREDIT', 'GUARANTEE', 'OTHER']
const TRANSACTION_TYPES = ['PAYMENTS_AND_SETTLEMENTS', 'TRADE_FINANCE', 'CASH_MANAGEMENT', 'LOAN_SERVICING', 'SUPPLIER_PAYMENTS', 'OTHER']
const STATUSES = ['ACTIVE', 'CLOSED', 'MATURED']
const REPAYMENT_FREQUENCIES = ['MONTHLY', 'QUARTERLY', 'SEMI_ANNUAL', 'ANNUAL', 'BULLET']
const CRITICALITIES = ['HIGH', 'MEDIUM', 'LOW']

interface RelForm { relationship_manager: string; segment: string; industry: string; monitoring_objective: string; business_context: string; relationship_since: string; notes: string; related_parties: string }
interface FacForm { facility_type: string; status: string; limit_amount: string; outstanding_amount: string; currency: string; maturity_date: string; next_payment_date: string; next_payment_amount: string; repayment_frequency: string; collateral_value: string; collateral_description: string; guarantee_value: string; guarantor: string; notes: string }
interface TxForm { relationship_type: string; description: string; criticality: string; monthly_volume: string; currency: string; notes: string }

const EMPTY_FAC: FacForm = { facility_type: 'TERM_LOAN', status: 'ACTIVE', limit_amount: '', outstanding_amount: '', currency: 'USD', maturity_date: '', next_payment_date: '', next_payment_amount: '', repayment_frequency: '', collateral_value: '', collateral_description: '', guarantee_value: '', guarantor: '', notes: '' }
const EMPTY_TX: TxForm = { relationship_type: 'PAYMENTS_AND_SETTLEMENTS', description: '', criticality: 'MEDIUM', monthly_volume: '', currency: 'USD', notes: '' }
const EMPTY_REL: RelForm = { relationship_manager: '', segment: '', industry: '', monitoring_objective: '', business_context: '', relationship_since: '', notes: '', related_parties: '' }

const numOrNull = (s: string): number | null => (s.trim() === '' ? null : Number(s))

export default function RelationshipExposurePage({ entityId, tick }: { entityId: string; tick: number }) {
  const { t, e, language } = useA6()
  const [sub, setSub] = useA6Subtab<M01Tab>('relationship', M01_TAB_IDS, 'overview')
  const { data: ctx, loading, error, reload } = useLoader<A6ExposureContext>(() => agent6Api.relationship(entityId), [entityId, tick])
  const ovNet = useLoader<A6ExposureNetwork | null>(
    () => (sub === 'overview' ? agent6Api.exposureNetwork(entityId, { depth: 2 }) : Promise.resolve(null)),
    [entityId, tick, sub],
  )
  const ovGraph = useLoader<A6EntityRelationshipGraph | null>(
    () => (sub === 'overview' ? agent6Api.relationshipGraph(entityId, { depth: 2 }) : Promise.resolve(null)),
    [entityId, tick, sub],
  )
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [rel, setRel] = useState<RelForm>(EMPTY_REL)
  const [fac, setFac] = useState<FacForm>(EMPTY_FAC)
  const [editingFac, setEditingFac] = useState<string | null>(null)
  const [tx, setTx] = useState<TxForm>(EMPTY_TX)

  useEffect(() => { setErr(''); setMsg(''); setEditingFac(null); setFac(EMPTY_FAC); setTx(EMPTY_TX) }, [entityId])
  useEffect(() => {
    const r = ctx?.relationship
    setRel(r ? {
      relationship_manager: r.relationship_manager ?? '', segment: r.segment ?? '', industry: r.industry ?? '',
      monitoring_objective: r.monitoring_objective ?? '', business_context: r.business_context ?? '',
      relationship_since: r.relationship_since ?? '', notes: r.notes ?? '',
      related_parties: (r.related_parties ?? []).join(', '),
    } : EMPTY_REL)
  }, [ctx?.relationship?.updated_at, entityId]) // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (fn: () => Promise<unknown>, okMsg: string) => {
    setErr(''); setMsg('')
    try { await fn(); setMsg(okMsg); reload() } catch (error) { setErr(error instanceof Error ? error.message : String(error)) }
  }

  const saveRel = () => run(() => agent6Api.saveRelationship(entityId, {
    relationship_manager: rel.relationship_manager || null, segment: rel.segment || null, industry: rel.industry || null,
    monitoring_objective: rel.monitoring_objective || null, business_context: rel.business_context || null,
    relationship_since: rel.relationship_since || null, notes: rel.notes || null,
    related_parties: rel.related_parties.split(',').map((x) => x.trim()).filter(Boolean),
  }), t('Banking relationship profile saved.'))

  const startEdit = (f: A6Facility) => {
    setEditingFac(f.facility_id)
    setFac({
      facility_type: f.facility_type, status: f.status, limit_amount: f.limit_amount === null ? '' : String(f.limit_amount),
      outstanding_amount: f.outstanding_amount === null ? '' : String(f.outstanding_amount), currency: f.currency || 'USD',
      maturity_date: f.maturity_date ?? '', next_payment_date: f.next_payment_date ?? '',
      next_payment_amount: f.next_payment_amount === null ? '' : String(f.next_payment_amount),
      repayment_frequency: f.repayment_frequency ?? '', collateral_value: f.collateral_value === null ? '' : String(f.collateral_value),
      collateral_description: f.collateral_description ?? '', guarantee_value: f.guarantee_value === null ? '' : String(f.guarantee_value),
      guarantor: f.guarantor ?? '', notes: f.notes ?? '',
    })
  }

  const submitFac = () => {
    const payload: Record<string, unknown> = {
      facility_type: fac.facility_type, status: fac.status, currency: fac.currency || 'USD',
      limit_amount: numOrNull(fac.limit_amount), outstanding_amount: numOrNull(fac.outstanding_amount),
      maturity_date: fac.maturity_date || null, next_payment_date: fac.next_payment_date || null,
      next_payment_amount: numOrNull(fac.next_payment_amount), repayment_frequency: fac.repayment_frequency || null,
      collateral_value: numOrNull(fac.collateral_value), collateral_description: fac.collateral_description || null,
      guarantee_value: numOrNull(fac.guarantee_value), guarantor: fac.guarantor || null, notes: fac.notes || null,
    }
    if (editingFac) {
      void run(() => agent6Api.updateFacility(editingFac, payload), t('Facility updated.')).then(() => { setEditingFac(null); setFac(EMPTY_FAC) })
    } else {
      const compact = Object.fromEntries(Object.entries(payload).filter(([, v]) => v !== null && v !== ''))
      void run(() => agent6Api.addFacility(entityId, compact), t('Facility recorded.')).then(() => setFac(EMPTY_FAC))
    }
  }

  const submitTx = () => {
    const payload: Record<string, unknown> = {
      relationship_type: tx.relationship_type, criticality: tx.criticality,
      description: tx.description || null, monthly_volume: numOrNull(tx.monthly_volume), currency: tx.currency || null, notes: tx.notes || null,
    }
    const compact = Object.fromEntries(Object.entries(payload).filter(([, v]) => v !== null && v !== ''))
    void run(() => agent6Api.addTransaction(entityId, compact), t('Transaction relationship recorded.')).then(() => setTx(EMPTY_TX))
  }

  const exp = ctx?.exposure
  const cur = exp && exp.currencies.length === 1 ? exp.currencies[0] : null
  const setF = (k: keyof FacForm, v: string) => setFac((p) => ({ ...p, [k]: v }))
  const setR = (k: keyof RelForm, v: string) => setRel((p) => ({ ...p, [k]: v }))
  const setT = (k: keyof TxForm, v: string) => setTx((p) => ({ ...p, [k]: v }))

  return (
    <div className="corp-module a6-page" data-testid="a6-page-relationship">
      <div className="ep-page-head">
        <div>
          <span className="a6-page-eyebrow">{t('AGENT 6 · MODULE 01 · RELATIONSHIP & EXPOSURE')}</span>
          <h2>{t('Banking Relationship & Exposure Intelligence')}</h2>
          <p>{t('Banking relationship profile and exposure context for {name}.', { name: ctx?.entity_label ?? entityId })} {ctx && <DataNatureChip nature={ctx.data_nature} />}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={reload} disabled={loading}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      <ModuleSubNav moduleId="relationship" tabs={M01_TABS} active={sub} onChange={setSub} />

      {error && <ErrorBox message={error} />}
      {err && <ErrorBox message={err} />}
      {msg && <Notice tone="info" testId="a6-rel-msg">{msg}</Notice>}
      {ctx && String(ctx.entity_id).startsWith('HYPOTHETICAL') && (
        <Notice tone="warn" testId="a6-hypo-warning">{t('HYPOTHETICAL demo entity — the relationship, facilities and transaction relationships below are fabricated test data recorded by the hypothetical demo seed, not real banking records.')}</Notice>
      )}
      {loading && !ctx && <div className="empty-note">{t('Loading exposure context…')}</div>}

      {ctx && exp && (
        <>
          {sub === 'overview' && (
            <Module01Overview
              ctx={ctx} network={ovNet.data} graph={ovGraph.data}
              networkLoading={ovNet.loading} networkError={ovNet.error}
              graphError={ovGraph.error}
              onNavigate={(tab) => setSub(tab)}
            />
          )}

          {sub === 'overview' && (
          <Section title={t('Exposure Context Summary')} testId="a6-exposure-summary"
            sub={t('Recorded exposure values are shown only where they were recorded. Missing values are shown as “Not recorded” — Agent 6 never invents credit limits, outstanding balances, collateral, guarantees or customer relationships.')}>
            {exp.multi_currency && (
              <Notice tone="warn" testId="a6-multi-currency-note">{t('Facilities are recorded in multiple currencies ({currencies}). Totals are not summed without FX rates — see the per-currency breakdown below.', { currencies: exp.currencies.join(', ') })}</Notice>
            )}
            <div className="a6-kpi-grid">
              <Kpi testId="a6-kpi-outstanding" label={t('Actual outstanding exposure')} value={fmtMoney(exp.actual_outstanding_exposure, cur, { notRecorded: t('Not recorded') })} hint={exp.basis === 'RECORDED_FACILITY_DATA' ? t('Recorded facility data · OBSERVED') : t('No active facilities recorded')} />
              <Kpi testId="a6-kpi-limit" label={t('Total credit limit')} value={fmtMoney(exp.total_credit_limit, cur, { notRecorded: t('Not recorded') })} hint={t('Recorded credit limits (active facilities)')} />
              <Kpi testId="a6-kpi-undrawn" label={t('Undrawn commitments')} value={fmtMoney(exp.total_undrawn, cur, { notRecorded: t('Not recorded') })} hint={t('DERIVED: recorded limit − recorded outstanding')} />
              <Kpi testId="a6-kpi-coverage" label={t('Collateral & guarantee coverage')} value={exp.collateral_guarantee_coverage_ratio === null ? t('Not recorded') : fmtPct(exp.collateral_guarantee_coverage_ratio)} hint={t('Collateral {collateral} · Guarantees {guarantees}', { collateral: fmtMoney(exp.total_collateral_value, cur, { notRecorded: t('not recorded') }), guarantees: fmtMoney(exp.total_guarantee_value, cur, { notRecorded: t('not recorded') }) })} />
              <Kpi testId="a6-kpi-unsecured" label={t('Unsecured outstanding (estimate)')} value={fmtMoney(exp.unsecured_outstanding_estimate, cur, { notRecorded: t('Not available') })} hint={t('DERIVED estimate from recorded values; not a valuation')} />
              <Kpi testId="a6-kpi-maturity" label={t('Nearest maturity')} value={exp.nearest_maturity_date ? fmtDate(exp.nearest_maturity_date, language) : t('Not recorded')} hint={exp.nearest_maturity_days !== null ? t('in {n} day(s)', { n: exp.nearest_maturity_days }) : t('No maturity date recorded')} />
              <Kpi testId="a6-kpi-next-payment" label={t('Next repayment')} value={exp.next_payment ? fmtDate(exp.next_payment.date, language) : t('Not recorded')} hint={exp.next_payment ? t('{amount} · in {n} day(s)', { amount: fmtMoney(exp.next_payment.amount, exp.next_payment.currency, { notRecorded: t('amount not recorded') }), n: exp.next_payment.days_until ?? '—' }) : t('No next payment date recorded')} />
              <Kpi testId="a6-kpi-completeness" label={t('Exposure data completeness')} value={fmtPct(ctx.completeness.score, 0)} hint={t('{recorded} recorded · {partial} partial · {missing} not recorded', { recorded: ctx.completeness.recorded, partial: ctx.completeness.partial, missing: ctx.completeness.not_recorded })} />
            </div>
            <p className="muted rc-foot">{t(exp.coverage_basis ?? '')}</p>
            {exp.multi_currency && (
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-by-currency-table">
                  <thead><tr><th>{t('Currency')}</th><th>{t('Facilities')}</th><th>{t('Outstanding')}</th><th>{t('Credit limit')}</th><th>{t('Undrawn')}</th><th>{t('Collateral')}</th><th>{t('Guarantees')}</th><th>{t('Coverage')}</th></tr></thead>
                  <tbody>
                    {Object.values(exp.by_currency ?? {}).map((row: any) => (
                      <tr key={row.currency}>
                        <td>{row.currency}</td><td>{row.facilities}</td>
                        <td>{fmtMoney(row.outstanding, row.currency, { notRecorded: t('Not recorded') })}</td>
                        <td>{fmtMoney(row.credit_limit, row.currency, { notRecorded: t('Not recorded') })}</td>
                        <td>{fmtMoney(row.undrawn, row.currency, { notRecorded: t('Not recorded') })}</td>
                        <td>{fmtMoney(row.collateral, row.currency, { notRecorded: t('Not recorded') })}</td>
                        <td>{fmtMoney(row.guarantees, row.currency, { notRecorded: t('Not recorded') })}</td>
                        <td>{row.collateral_guarantee_coverage_ratio === null ? '—' : fmtPct(row.collateral_guarantee_coverage_ratio)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>
          )}

          {sub === 'exposure' && (
          <div className="a6-two-col">
            <Section title={t('Exposure Data Availability & Completeness')} testId="a6-completeness">
              <div className="rc-table-wrap">
                <table className="rc-table">
                  <thead><tr><th>{t('Check')}</th><th>{t('Status')}</th><th>{t('Detail')}</th></tr></thead>
                  <tbody>
                    {ctx.completeness.checks.map((c) => (
                      <tr key={c.key}>
                        <td>{t(c.label)}</td>
                        <td><span className={`rc-chip ${c.status === 'RECORDED' ? 'ok' : c.status === 'PARTIAL' ? 'warn' : 'muted'}`} data-check-status={c.status}>{e(c.status)}</span></td>
                        <td>{t(c.detail)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Section>
            <Section title={t('Data Gaps')} testId="a6-data-gaps">
              {ctx.data_gaps.length === 0
                ? <p className="muted">{t('No exposure data gaps recorded for the current profile.')}</p>
                : <ul className="a6-list">{ctx.data_gaps.map((g, i) => <li key={i}>{t(g)}</li>)}</ul>}
              {(ctx.notes ?? []).map((n, i) => <p key={i} className="muted rc-foot">{t(n)}</p>)}
            </Section>
          </div>
          )}

          {sub === 'overview' && (
          <Section title={t('Banking Relationship Profile')} testId="a6-rel-form"
            sub={t('Recorded customer / related-party relationship context. Saving updates the Agent 6 recorded inputs only — Agent 5 results are not modified.')}>
            <div className="a6-form-grid">
              <Field label={t('Relationship manager')}><input data-testid="a6-rel-manager" value={rel.relationship_manager} onChange={(ev) => setR('relationship_manager', ev.target.value)} /></Field>
              <Field label={t('Segment')}><input data-testid="a6-rel-segment" value={rel.segment} onChange={(ev) => setR('segment', ev.target.value)} /></Field>
              <Field label={t('Industry')}><input data-testid="a6-rel-industry" value={rel.industry} onChange={(ev) => setR('industry', ev.target.value)} /></Field>
              <Field label={t('Relationship since')}><input data-testid="a6-rel-since" placeholder="YYYY-MM-DD" value={rel.relationship_since} onChange={(ev) => setR('relationship_since', ev.target.value)} /></Field>
              <Field label={t('Related parties (comma separated)')} wide><input data-testid="a6-rel-parties" value={rel.related_parties} onChange={(ev) => setR('related_parties', ev.target.value)} /></Field>
              <Field label={t('Monitoring objective')} wide><textarea rows={2} data-testid="a6-rel-objective" value={rel.monitoring_objective} onChange={(ev) => setR('monitoring_objective', ev.target.value)} /></Field>
              <Field label={t('Business context')} wide><textarea rows={2} data-testid="a6-rel-context" value={rel.business_context} onChange={(ev) => setR('business_context', ev.target.value)} /></Field>
              <Field label={t('Notes')} wide><input data-testid="a6-rel-notes" value={rel.notes} onChange={(ev) => setR('notes', ev.target.value)} /></Field>
            </div>
            <div className="mon-actions a6-actions-row">
              <button className="rc-btn primary" data-testid="a6-rel-save" onClick={saveRel}><Save size={13} /> {t('Save relationship profile')}</button>
              {!ctx.relationship && <span className="muted rc-foot">{t('No relationship profile is recorded yet.')}</span>}
            </div>
          </Section>
          )}

          {sub === 'exposure' && (
          <>
          <Section title={t('Credit Facilities & Limits ({n})', { n: ctx.facilities.length })} testId="a6-facilities"
            sub={t('Credit facilities, outstanding exposure, loan maturity / repayment, guarantees and collateral — recorded banking inputs (OBSERVED).')}>
            {ctx.facilities.length === 0
              ? <div className="empty-note" data-testid="a6-fac-empty">{t('No credit facilities are recorded for this entity. Exposure-dependent analysis is reported as unavailable until facilities are recorded.')}</div>
              : (
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-fac-table">
                    <thead><tr><th>{t('Facility')}</th><th>{t('Type')}</th><th>{t('Status')}</th><th>{t('Limit')}</th><th>{t('Outstanding')}</th><th>{t('Undrawn')}</th><th>{t('Maturity')}</th><th>{t('Next payment')}</th><th>{t('Collateral')}</th><th>{t('Guarantee')}</th><th>{t('Data source')}</th><th /></tr></thead>
                    <tbody>
                      {ctx.facilities.map((f) => (
                        <tr key={f.facility_id} data-testid={`a6-fac-row-${f.facility_id}`} className={editingFac === f.facility_id ? 'm04-row-active' : ''}>
                          <td><code>{f.facility_id}</code></td>
                          <td>{e(f.facility_type)}</td>
                          <td><span className={`rc-chip ${f.status === 'ACTIVE' ? 'ok' : 'muted'}`}>{e(f.status)}</span></td>
                          <td>{fmtMoney(f.limit_amount, f.currency, { notRecorded: t('Not recorded') })}</td>
                          <td>{fmtMoney(f.outstanding_amount, f.currency, { notRecorded: t('Not recorded') })}</td>
                          <td>{fmtMoney(f.undrawn_amount, f.currency, { notRecorded: t('Not recorded') })}</td>
                          <td>{f.maturity_date ? `${fmtDate(f.maturity_date, language)}${f.maturity_days !== null && f.maturity_days !== undefined ? ` (${t('{n}d', { n: f.maturity_days })})` : ''}` : '—'}</td>
                          <td>{f.next_payment_date ? `${fmtDate(f.next_payment_date, language)} · ${fmtMoney(f.next_payment_amount, f.currency, { notRecorded: t('Not recorded') })}${f.repayment_frequency ? ` · ${e(f.repayment_frequency)}` : ''}` : '—'}</td>
                          <td>{f.collateral_value === null ? '—' : fmtMoney(f.collateral_value, f.currency)}{f.collateral_description ? ` · ${f.collateral_description}` : ''}</td>
                          <td>{f.guarantee_value === null ? '—' : fmtMoney(f.guarantee_value, f.currency)}{f.guarantor ? ` · ${f.guarantor}` : ''}</td>
                          <td><span className={`rc-chip ${f.data_source === 'HYPOTHETICAL' ? 'warn' : 'muted'}`}>{f.data_source ? e(f.data_source) : '—'}</span></td>
                          <td>
                            <div className="mon-actions">
                              <button className="rc-btn" data-testid={`a6-fac-edit-${f.facility_id}`} onClick={() => startEdit(f)}><Pencil size={12} /> {t('Edit')}</button>
                              <button className="rc-btn" data-testid={`a6-fac-delete-${f.facility_id}`} onClick={() => { if (window.confirm(t('Delete facility {id}?', { id: f.facility_id }))) void run(() => agent6Api.deleteFacility(f.facility_id), t('Facility deleted.')) }}><Trash2 size={12} /> {t('Delete')}</button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
          </Section>

          <Section title={editingFac ? t('Edit facility {id}', { id: editingFac }) : t('Add Credit Facility')} testId="a6-fac-form"
            actions={editingFac ? <button className="rc-btn" onClick={() => { setEditingFac(null); setFac(EMPTY_FAC) }}><X size={13} /> {t('Cancel edit')}</button> : undefined}>
            <div className="a6-form-grid">
              <Field label={t('Facility type')}>
                <select data-testid="a6-fac-type" value={fac.facility_type} onChange={(ev) => setF('facility_type', ev.target.value)}>
                  {FACILITY_TYPES.map((ft) => <option key={ft} value={ft}>{e(ft)}</option>)}
                </select>
              </Field>
              <Field label={t('Status')}>
                <select data-testid="a6-fac-status" value={fac.status} onChange={(ev) => setF('status', ev.target.value)}>
                  {STATUSES.map((s) => <option key={s} value={s}>{e(s)}</option>)}
                </select>
              </Field>
              <Field label={t('Currency')}><input data-testid="a6-fac-currency" value={fac.currency} onChange={(ev) => setF('currency', ev.target.value)} /></Field>
              <Field label={t('Credit limit')}><input data-testid="a6-fac-limit" type="number" min={0} value={fac.limit_amount} onChange={(ev) => setF('limit_amount', ev.target.value)} /></Field>
              <Field label={t('Outstanding amount')}><input data-testid="a6-fac-outstanding" type="number" min={0} value={fac.outstanding_amount} onChange={(ev) => setF('outstanding_amount', ev.target.value)} /></Field>
              <Field label={t('Maturity date')}><input data-testid="a6-fac-maturity" type="date" value={fac.maturity_date} onChange={(ev) => setF('maturity_date', ev.target.value)} /></Field>
              <Field label={t('Next payment date')}><input data-testid="a6-fac-next-date" type="date" value={fac.next_payment_date} onChange={(ev) => setF('next_payment_date', ev.target.value)} /></Field>
              <Field label={t('Next payment amount')}><input data-testid="a6-fac-next-amount" type="number" min={0} value={fac.next_payment_amount} onChange={(ev) => setF('next_payment_amount', ev.target.value)} /></Field>
              <Field label={t('Repayment frequency')}>
                <select data-testid="a6-fac-repayment" value={fac.repayment_frequency} onChange={(ev) => setF('repayment_frequency', ev.target.value)}>
                  <option value="">{t('Not recorded')}</option>
                  {REPAYMENT_FREQUENCIES.map((rf) => <option key={rf} value={rf}>{e(rf)}</option>)}
                </select>
              </Field>
              <Field label={t('Collateral value')}><input data-testid="a6-fac-collateral" type="number" min={0} value={fac.collateral_value} onChange={(ev) => setF('collateral_value', ev.target.value)} /></Field>
              <Field label={t('Collateral description')}><input data-testid="a6-fac-collateral-desc" value={fac.collateral_description} onChange={(ev) => setF('collateral_description', ev.target.value)} /></Field>
              <Field label={t('Guarantee value')}><input data-testid="a6-fac-guarantee" type="number" min={0} value={fac.guarantee_value} onChange={(ev) => setF('guarantee_value', ev.target.value)} /></Field>
              <Field label={t('Guarantor')}><input data-testid="a6-fac-guarantor" value={fac.guarantor} onChange={(ev) => setF('guarantor', ev.target.value)} /></Field>
              <Field label={t('Notes')} wide><input data-testid="a6-fac-notes" value={fac.notes} onChange={(ev) => setF('notes', ev.target.value)} /></Field>
            </div>
            <div className="mon-actions a6-actions-row">
              <button className="rc-btn primary" data-testid="a6-fac-add" onClick={submitFac}><Plus size={13} /> {editingFac ? t('Save facility') : t('Add facility')}</button>
              <span className="muted rc-foot">{t('Leave a field empty when the value is not recorded — it is stored as missing, never as zero.')}</span>
            </div>
          </Section>

          <Section title={t('Transaction & Settlement Relationships ({n})', { n: ctx.transaction_relationships.length })} testId="a6-transactions"
            sub={t('Payments, trade finance and settlement relationships with the customer — recorded banking inputs.')}>
            {ctx.transaction_relationships.length === 0
              ? <div className="empty-note" data-testid="a6-tx-empty">{t('No transaction or settlement relationships are recorded for this entity.')}</div>
              : (
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-tx-table">
                    <thead><tr><th>{t('ID')}</th><th>{t('Type')}</th><th>{t('Criticality')}</th><th>{t('Description')}</th><th>{t('Monthly volume')}</th><th>{t('Data source')}</th><th /></tr></thead>
                    <tbody>
                      {ctx.transaction_relationships.map((x) => (
                        <tr key={x.relationship_id}>
                          <td><code>{x.relationship_id}</code></td>
                          <td>{e(x.relationship_type)}</td>
                          <td><span className={`rc-chip ${x.criticality === 'HIGH' ? 'err' : x.criticality === 'MEDIUM' ? 'warn' : 'muted'}`}>{e(x.criticality)}</span></td>
                          <td>{x.description || '—'}</td>
                          <td>{x.monthly_volume === null ? t('Not recorded') : fmtNum(x.monthly_volume, 0) + (x.currency ? ` ${x.currency}` : '')}</td>
                          <td><span className={`rc-chip ${x.data_source === 'HYPOTHETICAL' ? 'warn' : 'muted'}`}>{x.data_source ? e(x.data_source) : '—'}</span></td>
                          <td><button className="rc-btn" data-testid={`a6-tx-delete-${x.relationship_id}`} onClick={() => void run(() => agent6Api.deleteTransaction(x.relationship_id), t('Transaction relationship deleted.'))}><Trash2 size={12} /> {t('Delete')}</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            <div className="a6-form-grid a6-form-grid-tight">
              <Field label={t('Relationship type')}>
                <select data-testid="a6-tx-type" value={tx.relationship_type} onChange={(ev) => setT('relationship_type', ev.target.value)}>
                  {TRANSACTION_TYPES.map((tt) => <option key={tt} value={tt}>{e(tt)}</option>)}
                </select>
              </Field>
              <Field label={t('Criticality')}>
                <select data-testid="a6-tx-criticality" value={tx.criticality} onChange={(ev) => setT('criticality', ev.target.value)}>
                  {CRITICALITIES.map((c) => <option key={c} value={c}>{e(c)}</option>)}
                </select>
              </Field>
              <Field label={t('Monthly volume')}><input data-testid="a6-tx-volume" type="number" min={0} value={tx.monthly_volume} onChange={(ev) => setT('monthly_volume', ev.target.value)} /></Field>
              <Field label={t('Currency')}><input data-testid="a6-tx-currency" value={tx.currency} onChange={(ev) => setT('currency', ev.target.value)} /></Field>
              <Field label={t('Description')} wide><input data-testid="a6-tx-description" value={tx.description} onChange={(ev) => setT('description', ev.target.value)} /></Field>
            </div>
            <div className="mon-actions a6-actions-row">
              <button className="rc-btn primary" data-testid="a6-tx-add" onClick={submitTx}><Plus size={13} /> {t('Add transaction relationship')}</button>
            </div>
          </Section>
          </>
          )}
        </>
      )}

      {sub === 'network' && <RelationshipNetworkPanel entityId={entityId} tick={tick} view="network" />}
      {sub === 'relationships' && <RelationshipNetworkPanel entityId={entityId} tick={tick} view="relationships" />}
      {sub === 'exposure' && <RelationshipNetworkPanel entityId={entityId} tick={tick} view="exposure" />}
    </div>
  )
}
