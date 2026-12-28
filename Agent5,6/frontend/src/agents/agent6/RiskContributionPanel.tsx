import { useState } from 'react'
import { Activity, Layers, PieChart, RefreshCw, Users, WalletCards } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6RiskContribution } from './types/agent6'
import { useA6 } from './i18n'
import { DIMENSION_LABELS, ErrorBox, fmtMoney, fmtNum, fmtPct, Notice, Section, useLoader } from './shared'
import { relationshipTypeLabel } from './relationshipMeta'
import MetricCard from './components/MetricCard'
import {
  ContributionTreemap, DimensionBar, DimensionRadar, DirectIndirectContributionChart, EventContributionBar,
  EventDimensionDonut, ExposureRiskScatter, ExposureShareDonut, TopContributorBar,
} from './components/Module02Charts'

const BASIS_OPTIONS = ['', 'CONFIRMED', 'INFERRED']
export type RiskContributionView = 'overview' | 'risk' | 'dimension' | 'event' | 'all'

export default function RiskContributionPanel({ entityId, tick, view = 'all' }: { entityId: string; tick: number; view?: RiskContributionView }) {
  const { t, e, language } = useA6()
  const [depth, setDepth] = useState(2)
  const [basis, setBasis] = useState('')
  const [eventWindowDays, setEventWindowDays] = useState('')
  const [eventTypes, setEventTypes] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const ewd = eventWindowDays.trim() === '' ? undefined : Number(eventWindowDays)
  const et = eventTypes.trim() === '' ? undefined : eventTypes.trim()
  const { data, loading, error, reload } = useLoader<A6RiskContribution>(
    () => agent6Api.riskContribution(entityId, { depth, basis: basis || undefined, eventWindowDays: ewd, eventTypes: et }),
    [entityId, tick, depth, basis, eventWindowDays, eventTypes, refreshKey],
  )
  const show = (v: Exclude<RiskContributionView, 'all'>) => view === 'all' || view === v
  const showRelationFilters = show('overview') || show('risk') || show('dimension')
  const showEventFilters = show('event')

  const title = view === 'overview' ? t('Risk Contribution Overview')
    : view === 'risk' ? t('Risk Contribution & Ranking')
      : view === 'dimension' ? t('Dimension Breakdown (six Agent 5 dimensions)')
        : view === 'event' ? t('Event Contribution')
          : t('Risk Contribution & Decomposition')

  const coverage = data ? {
    total: data.entity_contributions?.length ?? 0,
    withRisk: (data.entity_contributions ?? []).filter((r: any) => r.agent5_risk_available).length,
  } : { total: 0, withRisk: 0 }

  return (
    <Section title={title} testId="a6-risk-contribution"
      sub={t('Deterministic linear weighted component contribution over recorded exposure, read-only Agent 5 risk scores and the recorded relationship network. Risk Score, Impact, Exposure and Confidence are distinct concepts; contribution shares are prioritisation indicators, not probabilities, expected losses or causal transmission estimates.')}
      actions={(
        <>
          {showRelationFilters && (
            <>
              <label className="a6-filter"><span>{t('Depth')}</span>
                <select data-testid="a6-rc-depth" value={depth} onChange={(ev) => setDepth(Number(ev.target.value))}>
                  {[1, 2, 3].map((d) => <option key={d} value={d}>{t('{n} hop(s)', { n: d })}</option>)}
                </select>
              </label>
              <label className="a6-filter"><span>{t('Basis')}</span>
                <select data-testid="a6-rc-basis" value={basis} onChange={(ev) => setBasis(ev.target.value)}>
                  {BASIS_OPTIONS.map((b) => <option key={b || 'all'} value={b}>{b ? e(b) : t('All bases')}</option>)}
                </select>
              </label>
            </>
          )}
          {showEventFilters && (
            <>
              <label className="a6-filter"><span>{t('Event types')}</span>
                <input data-testid="a6-rc-event-types" value={eventTypes} placeholder={t('e.g. lawsuit, financial_distress')} onChange={(ev) => setEventTypes(ev.target.value)} style={{ minWidth: 170 }} />
              </label>
              <label className="a6-filter"><span>{t('Event window (days)')}</span>
                <input data-testid="a6-rc-event-window-days" type="number" min={1} max={3650} placeholder={t('no window filter')} value={eventWindowDays} onChange={(ev) => setEventWindowDays(ev.target.value)} style={{ width: 110 }} />
              </label>
            </>
          )}
          <button type="button" className="rc-btn" data-testid="a6-rc-refresh" onClick={() => { setRefreshKey((k) => k + 1); reload() }} disabled={loading}><RefreshCw size={12} /> {t('Refresh')}</button>
        </>
      )}>
      {error && <ErrorBox message={error} />}
      {loading && !data && <div className="empty-note">{t('Loading risk contribution…')}</div>}
      {data && (
        <>
          <div className="a6-chip-row" data-testid="a6-rc-meta">
            <span className="rc-chip muted">{data.methodology_version}</span>
            <span className="rc-chip muted">{t('{n} enterprise(s) · {m} relationship(s) in network', { n: data.graph.node_count, m: data.graph.edge_count })}</span>
            {data.graph.truncated && <span className="rc-chip err">{t('Graph truncated at max node limit')}</span>}
            {data.has_recorded_exposure === false && <span className="rc-chip warn">{t('SCORE_ONLY_NO_EXPOSURE')} · {t('no exposure-weighted contribution')}</span>}
            {data.dimension_decomposition && <span className="rc-chip muted">{t('Dimension mode')}: {e(data.dimension_decomposition.mode)}</span>}
          </div>
          <Notice tone="muted" testId="a6-rc-concepts">
            <b>{t('Concept separation:')}</b>
            <ul className="a6-list">
              {Object.entries(data.concepts).map(([k, v]) => <li key={k}><b>{t(k)}</b>: {t(v)}</li>)}
            </ul>
          </Notice>
          {data.causation_note && <Notice tone="warn" testId="a6-rc-causation">{t(data.causation_note)}</Notice>}
          {data.gaps.map((g, i) => <p key={i} className="muted rc-foot" data-testid={`a6-rc-gap-${i}`}>{t(g)}</p>)}

          {show('overview') && (
            <div className="a6-rc-overview" data-testid="a6-rc-overview">
              {data.by_currency.length === 0 && (
                <div className="empty-note" data-testid="a6-rc-empty">{t('No recorded credit facility exposure exists in this network — exposure and risk-weighted contributions are unavailable and are not invented.')}</div>
              )}
              {data.by_currency.map((b) => {
                const topExposure = b.exposure_contribution[0]
                const di = b.direct_indirect as any
                return (
                  <div key={b.currency} className="a6-rc-currency-block" data-testid={`a6-rc-overview-currency-${b.currency}`}>
                    <b className="a6-block-title">{t('Currency {currency}', { currency: b.currency })} · {t('overview')}</b>
                    <div className="a6-metric-grid a6-metric-grid-6">
                      <MetricCard label="Risk-weighted impact" value={b.totals.risk_weighted_impact === null ? t('Not available') : fmtMoney(b.totals.risk_weighted_impact, b.currency)}
                        hint={t('DERIVED linear weighted · not expected loss')} icon={Activity} tone="blue" tag="DERIVED" testId={`a6-rc-overview-weighted-${b.currency}`} />
                      <MetricCard label="Recorded outstanding exposure" value={b.totals.recorded_outstanding_exposure === null ? t('Not recorded') : fmtMoney(b.totals.recorded_outstanding_exposure, b.currency)}
                        hint={t('{n} enterprise(s) with recorded exposure · {m} missing', { n: b.totals.entities_with_recorded_outstanding, m: b.totals.entities_missing_recorded_outstanding })} icon={WalletCards} tone="green" tag="RECORDED" testId={`a6-rc-overview-exposure-${b.currency}`} />
                      <MetricCard label="Top exposure share" value={topExposure?.exposure_share === null || topExposure?.exposure_share === undefined ? '—' : fmtPct(topExposure.exposure_share)}
                        hint={topExposure ? t('Top entity: {id}', { id: topExposure.entity_id }) : t('No exposure share available')} icon={PieChart} tone="purple" testId={`a6-rc-overview-share-${b.currency}`} />
                      <MetricCard label="Direct contribution" value={di?.direct_layer?.risk_weighted_impact === null || di?.direct_layer?.risk_weighted_impact === undefined ? '—' : fmtMoney(di.direct_layer.risk_weighted_impact, b.currency)}
                        hint={t('Origin + depth 1 weighted impact')} icon={Layers} tone="blue" testId={`a6-rc-overview-direct-${b.currency}`} />
                      <MetricCard label="Indirect contribution" value={di?.indirect_layer?.risk_weighted_impact === null || di?.indirect_layer?.risk_weighted_impact === undefined ? '—' : fmtMoney(di.indirect_layer.risk_weighted_impact, b.currency)}
                        hint={t('Depth ≥ 2 weighted impact')} icon={Layers} tone="purple" testId={`a6-rc-overview-indirect-${b.currency}`} />
                      <MetricCard label="Agent 5 coverage" value={coverage.total > 0 ? `${coverage.withRisk}/${coverage.total}` : '—'}
                        hint={t('Network enterprises with an Agent 5 risk snapshot')} icon={Users} tone={coverage.withRisk === coverage.total && coverage.total > 0 ? 'green' : 'amber'} tag="READ-ONLY Agent 5" testId={`a6-rc-overview-coverage-${b.currency}`} />
                    </div>
                    <div className="a6-chart-grid a6-chart-grid-2">
                      <TopContributorBar currency={b.currency} rows={b.risk_weighted_contribution} loading={loading} error={error} />
                      <ExposureShareDonut currency={b.currency} rows={b.exposure_contribution} loading={loading} error={error} />
                    </div>
                  </div>
                )
              })}
              {data.by_currency.length > 0 && (
                <DirectIndirectContributionChart byCurrency={data.by_currency} loading={loading} error={error} />
              )}
              {data.dimension_decomposition && data.by_currency.length === 0 && (
                <div data-testid="a6-rc-dimension-fallback">
                  <b className="a6-block-title">{t('Dimension decomposition')} <span className="muted">· {t('Score-only (no exposure to weight)')}</span></b>
                  <div className="a6-chip-row" data-testid="a6-rc-dimension-fallback-flags">
                    <span className="rc-chip muted">{t('Recorded exposure available')}: {t('No')}</span>
                    <span className="rc-chip muted">{t('Exposure-weighted contribution')}: {t('Unavailable')}</span>
                    <span className="rc-chip muted">{t('Not expected loss / not actual economic loss')}</span>
                  </div>
                  {data.dimension_decomposition.rows.length > 0 ? (
                    <div className="rc-table-wrap">
                      <table className="rc-table" data-testid="a6-rc-dimension-fallback-table">
                        <thead><tr><th>{t('Dimension')}</th><th>{t('Agent 5 dimension score')}</th><th>{t('Score share')}</th><th style={{ width: '34%' }}>{t('Contribution')}</th></tr></thead>
                        <tbody>
                          {data.dimension_decomposition.rows.map((r: any) => (
                            <tr key={r.dimension} data-testid={`a6-rc-dimension-fallback-row-${r.dimension}`}>
                              <td>{t(DIMENSION_LABELS[r.dimension] ?? r.dimension)}</td>
                              <td>{fmtNum(r.weighted_score)}</td>
                              <td>{r.contribution_pct === null ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}</td>
                              <td><span className="a6-cls-sev-track" title={`${r.dimension}: ${r.contribution_pct ?? 0}%`}><span className="a6-cls-sev-fill sev-HIGH" style={{ width: `${Math.max(0, Math.min(100, Number(r.contribution_pct) || 0))}%` }} /></span></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : <p className="muted" data-testid="a6-rc-dimension-fallback-empty">{t('No Agent 5 dimension scores are available for the origin enterprise.')}</p>}
                  <p className="muted rc-foot" data-testid="a6-rc-dimension-fallback-note">{t(data.dimension_decomposition.note)}</p>
                  <p className="muted rc-foot">{t(data.dimension_decomposition.basis)}</p>
                </div>
              )}
            </div>
          )}

          {show('risk') && (
            <div className="a6-rc-risk-view" data-testid="a6-rc-risk-view">
              {data.by_currency.length === 0 && (
                <div className="empty-note" data-testid="a6-rc-empty">{t('No recorded credit facility exposure exists in this network — exposure and risk-weighted contributions are unavailable and are not invented.')}</div>
              )}
              {data.by_currency.map((b) => (
                <div key={b.currency} data-testid={`a6-rc-currency-${b.currency}`}>
                  <b className="a6-block-title">{t('Currency {currency}', { currency: b.currency })}</b>
                  <div className="a6-kpi-grid">
                    <div className="rc-kpi" data-testid={`a6-rc-total-exposure-${b.currency}`}><small>{t('Recorded outstanding exposure (network)')}</small><b>{b.totals.recorded_outstanding_exposure === null ? t('Not recorded') : fmtNum(b.totals.recorded_outstanding_exposure)}</b><span className="a6-kpi-hint">{t('{n} enterprise(s) with recorded exposure · {m} missing', { n: b.totals.entities_with_recorded_outstanding, m: b.totals.entities_missing_recorded_outstanding })}</span></div>
                    <div className="rc-kpi" data-testid={`a6-rc-total-weighted-${b.currency}`}><small>{t('Risk-weighted impact (DERIVED)')}</small><b>{b.totals.risk_weighted_impact === null ? t('Not available') : fmtNum(b.totals.risk_weighted_impact)}</b><span className="a6-kpi-hint">{t('Recorded exposure × Agent 5 risk score / 100 × path weight')}</span></div>
                    <div className="rc-kpi" data-testid={`a6-rc-direct-layer-${b.currency}`}><small>{t('Direct layer exposure')}</small><b>{b.direct_indirect.direct_layer.recorded_outstanding_exposure === null ? t('Not recorded') : fmtNum(b.direct_indirect.direct_layer.recorded_outstanding_exposure)}</b><span className="a6-kpi-hint">{t('Origin + depth-1 enterprises')}</span></div>
                    <div className="rc-kpi" data-testid={`a6-rc-indirect-layer-${b.currency}`}><small>{t('Indirect layer exposure')}</small><b>{b.direct_indirect.indirect_layer.recorded_outstanding_exposure === null ? t('Not recorded') : fmtNum(b.direct_indirect.indirect_layer.recorded_outstanding_exposure)}</b><span className="a6-kpi-hint">{t('Depth ≥ 2 enterprises')}</span></div>
                  </div>

                  <div className="a6-chart-grid a6-chart-grid-2">
                    <TopContributorBar currency={b.currency} rows={b.risk_weighted_contribution} loading={loading} error={error} />
                    <ExposureRiskScatter currency={b.currency} rows={b.risk_weighted_contribution} loading={loading} error={error} />
                    <ContributionTreemap currency={b.currency} rows={b.risk_weighted_contribution} loading={loading} error={error} />
                    <ExposureShareDonut currency={b.currency} rows={b.exposure_contribution} loading={loading} error={error} />
                  </div>

                  <div className="a6-two-col">
                    <div>
                      <b className="a6-block-title">{t('Exposure contribution by enterprise')}</b>
                      <div className="rc-table-wrap">
                        <table className="rc-table" data-testid={`a6-rc-exposure-table-${b.currency}`}>
                          <thead><tr><th>{t('Enterprise')}</th><th>{t('Layer')}</th><th>{t('Recorded outstanding')}</th><th>{t('Exposure share')}</th></tr></thead>
                          <tbody>
                            {b.exposure_contribution.map((r) => (
                              <tr key={r.entity_id} data-testid={`a6-rc-exposure-row-${r.entity_id}`}>
                                <td><b>{r.entity_label}</b><div className="muted rc-foot"><code>{r.entity_id}</code></div></td>
                                <td>{t(r.impact_layer)} <span className="muted">· {t('depth {n}', { n: r.depth })}</span></td>
                                <td>{r.outstanding === null ? <span className="muted">{t('Not recorded')}</span> : fmtNum(r.outstanding)}</td>
                                <td>{r.exposure_share === null ? '—' : `${fmtNum(r.exposure_share * 100, 2)}%`}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                    <div>
                      <b className="a6-block-title">{t('Risk-weighted impact contribution by enterprise')}</b>
                      <div className="rc-table-wrap">
                        <table className="rc-table" data-testid={`a6-rc-weighted-table-${b.currency}`}>
                          <thead><tr><th>{t('Enterprise')}</th><th>{t('Agent 5 score')}</th><th>{t('Path weight')}</th><th>{t('Weighted impact')}</th><th>{t('Share')}</th></tr></thead>
                          <tbody>
                            {b.risk_weighted_contribution.map((r) => (
                              <tr key={r.entity_id} data-testid={`a6-rc-weighted-row-${r.entity_id}`}>
                                <td><b>{r.entity_label}</b><div className="muted rc-foot"><code>{r.entity_id}</code></div></td>
                                <td>{fmtNum(r.agent5_risk_score)}</td>
                                <td>{fmtNum(r.path_weight, 3)}</td>
                                <td>{r.risk_weighted_impact === null ? <span className="muted">{t('Unavailable')}</span> : fmtNum(r.risk_weighted_impact)}</td>
                                <td>{r.risk_weighted_share === null ? '—' : `${fmtNum(r.risk_weighted_share * 100, 2)}%`}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>

                  <div className="a6-two-col">
                    <div>
                      <b className="a6-block-title">{t('Contribution by relationship type')}</b>
                      {b.by_relationship_type.length === 0 ? <p className="muted">{t('No related-entity weighted impact in this currency.')}</p> : (
                        <div className="rc-table-wrap">
                          <table className="rc-table" data-testid={`a6-rc-reltype-table-${b.currency}`}>
                            <thead><tr><th>{t('Relationship type')}</th><th>{t('Related enterprises')}</th><th>{t('Recorded outstanding')}</th><th>{t('Weighted impact')}</th><th>{t('Share')}</th></tr></thead>
                            <tbody>
                              {b.by_relationship_type.map((r) => (
                                <tr key={r.relationship_type} data-testid={`a6-rc-reltype-row-${r.relationship_type}`}>
                                  <td>{relationshipTypeLabel(t, language, r.relationship_type)}</td>
                                  <td>{r.entities}</td>
                                  <td>{r.outstanding === null ? t('Not recorded') : fmtNum(r.outstanding)}</td>
                                  <td>{r.risk_weighted_impact === null ? '—' : fmtNum(r.risk_weighted_impact)}</td>
                                  <td>{r.contribution_pct === null ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                    <div>
                      <b className="a6-block-title">{t('Contribution by business relationship')}</b>
                      {b.by_relationship.length === 0 ? <p className="muted">{t('No related-entity weighted impact in this currency.')}</p> : (
                        <div className="rc-table-wrap">
                          <table className="rc-table" data-testid={`a6-rc-relationship-table-${b.currency}`}>
                            <thead><tr><th>{t('Enterprise')}</th><th>{t('Relationship')}</th><th>{t('Basis / confidence')}</th><th>{t('Weighted impact')}</th><th>{t('Share')}</th></tr></thead>
                            <tbody>
                              {b.by_relationship.map((r) => (
                                <tr key={r.entity_id} data-testid={`a6-rc-relationship-row-${r.entity_id}`}>
                                  <td><code>{r.entity_id}</code> <span className="muted">· {t('depth {n}', { n: r.depth })}</span></td>
                                  <td>{relationshipTypeLabel(t, language, r.relationship_type)}<div className="muted rc-foot"><code>{r.relationship_id}</code></div></td>
                                  <td>{e(r.relation_basis ?? '')} · {e(r.confidence ?? '')}</td>
                                  <td>{r.risk_weighted_impact === null ? '—' : fmtNum(r.risk_weighted_impact)}</td>
                                  <td>{r.contribution_pct === null ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  </div>
                  <p className="muted rc-foot">{t(b.direct_indirect.basis)}</p>
                </div>
              ))}
            </div>
          )}

          {show('dimension') && (
            <div className="a6-rc-dimension-view" data-testid="a6-rc-dimension-view">
              {data.dimension_decomposition && (
                <div data-testid="a6-rc-dimension-fallback">
                  <b className="a6-block-title">{t('Dimension decomposition')} <span className="muted">· {data.dimension_decomposition.mode === 'SCORE_ONLY_NO_EXPOSURE' ? t('Score-only (no exposure to weight)') : t('Exposure-weighted per currency')}</span></b>
                  <div className="a6-chip-row" data-testid="a6-rc-dimension-fallback-flags">
                    <span className={`rc-chip ${data.dimension_decomposition.has_recorded_exposure ? 'ok' : 'muted'}`}>{t('Recorded exposure available')}: {data.dimension_decomposition.has_recorded_exposure ? t('Yes') : t('No')}</span>
                    <span className={`rc-chip ${data.dimension_decomposition.has_exposure_weighted_contribution ? 'ok' : 'muted'}`}>{t('Exposure-weighted contribution')}: {data.dimension_decomposition.has_exposure_weighted_contribution ? t('Available') : t('Unavailable')}</span>
                    <span className="rc-chip muted">{t('Not expected loss / not actual economic loss')}</span>
                  </div>
                  {data.dimension_decomposition.rows.length > 0 && (
                    <div className="rc-table-wrap">
                      <table className="rc-table" data-testid="a6-rc-dimension-fallback-table">
                        <thead><tr><th>{t('Dimension')}</th><th>{t('Agent 5 dimension score')}</th><th>{t('Score share')}</th><th style={{ width: '34%' }}>{t('Contribution')}</th></tr></thead>
                        <tbody>
                          {data.dimension_decomposition.rows.map((r: any) => (
                            <tr key={r.dimension} data-testid={`a6-rc-dimension-fallback-row-${r.dimension}`}>
                              <td>{t(DIMENSION_LABELS[r.dimension] ?? r.dimension)}</td>
                              <td>{fmtNum(r.weighted_score)}</td>
                              <td>{r.contribution_pct === null ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}</td>
                              <td><span className="a6-cls-sev-track" title={`${r.dimension}: ${r.contribution_pct ?? 0}%`}><span className="a6-cls-sev-fill sev-HIGH" style={{ width: `${Math.max(0, Math.min(100, Number(r.contribution_pct) || 0))}%` }} /></span></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  <p className="muted rc-foot" data-testid="a6-rc-dimension-fallback-note">{t(data.dimension_decomposition.note)}</p>
                  <p className="muted rc-foot">{t(data.dimension_decomposition.basis)}</p>
                </div>
              )}
              {data.by_currency.length === 0 && data.dimension_decomposition && data.dimension_decomposition.rows.length > 0 && (
                <div className="a6-chart-grid a6-chart-grid-2">
                  <DimensionBar currency={data.dimension_decomposition.mode} rows={data.dimension_decomposition.rows} mode="SCORE_ONLY_NO_EXPOSURE" loading={loading} error={error} />
                </div>
              )}
              {data.by_currency.map((b) => (
                <div key={b.currency} data-testid={`a6-rc-dimension-currency-${b.currency}`}>
                  <b className="a6-block-title">{t('Currency {currency}', { currency: b.currency })} · {t('six-dimension decomposition')}</b>
                  <div className="a6-chart-grid a6-chart-grid-2">
                    <DimensionBar currency={b.currency} rows={b.by_dimension.rows} mode={b.by_dimension.mode} loading={loading} error={error} />
                    <DimensionRadar currency={b.currency} rows={b.by_dimension.rows} loading={loading} error={error} />
                  </div>
                  {b.by_dimension.rows.length === 0 ? <p className="muted" data-testid={`a6-rc-dimension-empty-${b.currency}`}>{t('No dimension scores are available to decompose.')}</p> : (
                    <div className="rc-table-wrap">
                      <table className="rc-table" data-testid={`a6-rc-dimension-table-${b.currency}`}>
                        <thead><tr><th>{t('Dimension')}</th><th>{t('Weighted score')}</th><th>{t('Contribution share')}</th><th style={{ width: '34%' }}>{t('Contribution')}</th></tr></thead>
                        <tbody>
                          {b.by_dimension.rows.map((r) => (
                            <tr key={r.dimension} data-testid={`a6-rc-dimension-row-${r.dimension}`}>
                              <td>{t(DIMENSION_LABELS[r.dimension] ?? r.dimension)}</td>
                              <td>{fmtNum(r.weighted_score)}</td>
                              <td>{r.contribution_pct === null ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}</td>
                              <td>
                                <span className="a6-cls-sev-track" title={`${r.dimension}: ${r.contribution_pct ?? 0}%`}>
                                  <span className="a6-cls-sev-fill sev-HIGH" data-testid={`a6-rc-dim-bar-${r.dimension}`} style={{ width: `${Math.max(0, Math.min(100, Number(r.contribution_pct) || 0))}%` }} />
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  <p className="muted rc-foot">{t(b.by_dimension.basis)}</p>
                </div>
              ))}
            </div>
          )}

          {show('event') && (
            <div className="a6-rc-event-view" data-testid="a6-rc-event-view">
              <b className="a6-block-title">{t('Risk event contribution (Agent 5 snapshot events, dimension-score weighted)')}</b>
              {data.by_event.filter && (
                <div className="a6-chip-row" data-testid="a6-rc-event-filter">
                  <span className="rc-chip muted">{t('Event types')}: {(data.by_event.filter.event_types || []).length ? (data.by_event.filter.event_types || []).join(', ') : t('All')}</span>
                  <span className="rc-chip muted">{t('Event window')}: {data.by_event.filter.event_window_days ? t('{n} day(s)', { n: data.by_event.filter.event_window_days }) : t('no window filter')}</span>
                  {data.by_event.filter.window_applied && <span className="rc-chip info">{t('UTC inclusive [{start} → {end}]', { start: data.by_event.filter.window_start ?? '—', end: data.by_event.filter.window_end ?? '—' })}</span>}
                  <span className="rc-chip ok">{t('Included')}: {data.by_event.filter.events_included ?? data.by_event.rows.length}</span>
                  <span className="rc-chip muted">{t('Excluded by type')}: {data.by_event.filter.events_excluded_by_type ?? 0}</span>
                  <span className="rc-chip muted">{t('Excluded by window')}: {data.by_event.filter.events_excluded_by_time_window ?? 0}</span>
                  <span className="rc-chip muted">{t('Excluded missing time')}: {data.by_event.filter.events_excluded_missing_time ?? 0}</span>
                </div>
              )}
              <div className="a6-chart-grid a6-chart-grid-2">
                <EventContributionBar rows={data.by_event.rows} loading={loading} error={error} />
                <EventDimensionDonut rows={data.by_event.rows} loading={loading} error={error} />
              </div>
              {data.by_event.rows.length === 0 ? <p className="muted" data-testid="a6-rc-events-empty">{t('No Agent 5 risk events are available to decompose.')}</p> : (
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-rc-events-table">
                    <thead><tr><th>{t('Event')}</th><th>{t('Type')}</th><th>{t('Dimension')}</th><th>{t('Dimension score')}</th><th>{t('Share')}</th><th>{t('Evidence')}</th></tr></thead>
                    <tbody>
                      {data.by_event.rows.map((r) => (
                        <tr key={r.event_id} data-testid={`a6-rc-event-row-${r.event_id}`}>
                          <td><code>{r.event_id}</code><div className="muted rc-foot">{r.description}</div></td>
                          <td>{e(r.event_type ?? '')}</td>
                          <td>{r.dimension ? t(DIMENSION_LABELS[r.dimension] ?? r.dimension) : '—'}</td>
                          <td>{fmtNum(r.dimension_score)}</td>
                          <td>{r.contribution_pct === null ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}</td>
                          <td>{r.evidence_count} <span className="muted">({r.verified_evidence_count} {t('verified')})</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className="muted rc-foot">{t(data.by_event.basis)}</p>
            </div>
          )}

          <p className="muted rc-foot" data-testid="a6-rc-basis">{t(data.basis)}</p>
        </>
      )}
    </Section>
  )
}
