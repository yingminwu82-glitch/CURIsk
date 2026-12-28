import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { BarChart3, CalendarClock, LayoutDashboard, PieChart, Play, RefreshCw, ShieldAlert } from 'lucide-react'
import { api } from '../../shared/services/api'
import { agent6Api } from './services/agent6Api'
import type { AssessmentSnapshot } from '../../shared/types'
import type { A6Impact, A6ListResponse } from './types/agent6'
import { useA6 } from './i18n'
import RiskContributionPanel, { type RiskContributionView } from './RiskContributionPanel'
import ModuleSubNav, { type A6SubTab } from './components/ModuleSubNav'
import { useA6Subtab } from './urlState'
import {
  ACTION_CATEGORY_LABELS, CATEGORY_LABELS, DataNatureChip, DIMENSION_LABELS, ErrorBox, fmtDateTime, fmtNum, LevelChip, Notice, RefBadge, Section, useLoader,
} from './shared'

type M02Tab = 'overview' | 'risk' | 'dimension' | 'event'
const M02_TABS: A6SubTab<M02Tab>[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, description: 'Risk contribution core metrics and direct/indirect contribution summary' },
  { id: 'risk', label: 'Risk Contribution', icon: BarChart3, description: 'Enterprise contribution ranking, exposure weight and risk-weighted impact' },
  { id: 'dimension', label: 'Dimension Breakdown', icon: PieChart, description: 'Six-dimension risk contribution decomposition' },
  { id: 'event', label: 'Event Contribution', icon: CalendarClock, description: 'Event contribution decomposition and provenance' },
]
const M02_TAB_IDS = M02_TABS.map((tab) => tab.id)

export default function ImpactAssessmentPage({ entityId, tick }: { entityId: string; tick: number }) {
  const { t, e, language } = useA6()
  const [sub, setSub] = useA6Subtab<M02Tab>('impact', M02_TAB_IDS, 'overview')
  const { data, loading, error, reload } = useLoader<{ history: AssessmentSnapshot[]; impacts: A6ListResponse<A6Impact> }>(
    async () => {
      const [history, impacts] = await Promise.all([api.corporateHistory(entityId), agent6Api.impactAssessments(entityId)])
      return { history, impacts }
    }, [entityId, tick])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { setSelectedId(null); setErr('') }, [entityId])

  const history = data?.history ?? []
  const impacts = data?.impacts.items ?? []
  const latestSnapshot = history.length ? history[history.length - 1] : null
  const selected = useMemo(() => impacts.find((i) => i.impact_id === selectedId) ?? impacts[0] ?? null, [impacts, selectedId])

  const generate = async () => {
    setErr(''); setBusy(true)
    try {
      const created = await agent6Api.generateImpact(entityId, {})
      setSelectedId(created.impact_id)
      reload()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const ref = selected?.agent5_reference
  const snapConf = (latestSnapshot?.evidence_confidence_snapshot ?? null) as Record<string, any> | null

  return (
    <div className="corp-module a6-page" data-testid="a6-page-impact">
      <div className="ep-page-head">
        <div>
          <span className="a6-page-eyebrow">{t('AGENT 6 · MODULE 02 · IMPACT ASSESSMENT')}</span>
          <h2>{t('Banking Impact Assessment')}</h2>
          <p>{t('Agent 6’s own impact assessment of what Agent 5’s authoritative corporate risk result means for the bank, its credit exposure, customer relationships and operations. Every finding is linked to evidence, risk events or an explicit assumption.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={reload} disabled={loading}><RefreshCw size={13} /> {t('Refresh')}</button>
          <button className="rc-btn primary" data-testid="a6-impact-generate" onClick={generate} disabled={busy || !latestSnapshot} title={!latestSnapshot ? t('No Agent 5 assessment snapshot exists for this entity') : t('Generate a new Agent 6 impact assessment from the latest Agent 5 snapshot')}>
            <Play size={13} /> {busy ? t('Generating…') : t('Generate Impact Assessment')}
          </button>
        </div>
      </div>

      <ModuleSubNav moduleId="impact" tabs={M02_TABS} active={sub} onChange={setSub} />

      {error && <ErrorBox message={error} />}
      {err && <ErrorBox message={err} />}

      {!loading && data && !latestSnapshot && (
        <Notice tone="warn" testId="a6-no-snapshot-note">
          {t('No Agent 5 assessment snapshot exists for entity {id}. Agent 6 cannot generate a banking impact assessment without Agent 5’s authoritative corporate risk result, and does not fabricate corporate risk inputs. Run an Agent 5 corporate risk assessment first.', { id: entityId })}
        </Notice>
      )}

      {sub === 'overview' && selected && (
        <>
          <Section title={t('Impact Assessment Summary')} testId="a6-impact-summary"
            actions={<><DataNatureChip nature={selected.data_nature} /><span className="rc-chip muted">{selected.methodology_version}</span></>}>
            <div className="a6-kpi-grid">
              <div className="rc-kpi a6-kpi-level" data-testid="a6-impact-overall-level">
                <small>{t('Overall banking impact level')}</small>
                <b><LevelChip level={selected.overall_impact_level} /></b>
                <span className="a6-kpi-hint">{t('Agent 6 assessment — separate from Agent 5’s risk level')}</span>
              </div>
              <div className="rc-kpi" data-testid="a6-impact-overall-confidence">
                <small>{t('Overall confidence')}</small><b>{e(selected.overall_confidence)}</b>
                <span className="a6-kpi-hint">{t('Derived from Agent 5 evidence confidence + exposure data completeness')}</span>
              </div>
              <div className="rc-kpi" data-testid="a6-impact-overall-horizon">
                <small>{t('Time horizon')}</small><b>{e(selected.overall_time_horizon)}</b>
                <span className="a6-kpi-hint">{t('Shortest horizon among top-level findings')}</span>
              </div>
              <div className="rc-kpi">
                <small>{t('Impact assessment')}</small><b className="a6-small-mono">{selected.impact_id}</b>
                <span className="a6-kpi-hint">{fmtDateTime(selected.created_at, language)}{selected.created_by ? ` · ${selected.created_by}` : ''}</span>
              </div>
            </div>
            <p className="a6-summary-text" data-testid="a6-impact-summary-text">{t(selected.summary)}</p>
            <Notice tone="muted" testId="a6-impact-independence">{t(selected.independence_note)}</Notice>
          </Section>

          <Section title={t('Agent 5 Authoritative Reference (read-only)')} testId="a6-agent5-ref"
            sub={t('Copied from the Agent 5 assessment snapshot referenced by this impact assessment. Agent 6 never overwrites or recalculates the Agent 5 risk score, risk level, dimension scores or evidence confidence.')}>
            {ref ? (
              <>
                <dl className="a6-kv">
                  <div><dt>{t('Agent 5 snapshot')}</dt><dd><code>{ref.snapshot_id}</code></dd></div>
                  <div><dt>{t('Risk score (Agent 5 authoritative)')}</dt><dd><b data-testid="a6-ref-risk-score">{ref.risk_score ?? '—'}</b></dd></div>
                  <div><dt>{t('Risk level (Agent 5 authoritative)')}</dt><dd><span className="rc-chip info" data-testid="a6-ref-risk-level">{ref.risk_level ? e(ref.risk_level) : '—'}</span></dd></div>
                  <div><dt>{t('Evidence confidence score')}</dt><dd>{ref.evidence_confidence_score ?? snapConf?.confidence_score ?? '—'}</dd></div>
                  <div><dt>{t('Evidence state basis')}</dt><dd>{e(ref.evidence_state_basis)}</dd></div>
                  <div><dt>{t('Assessment recorded')}</dt><dd>{fmtDateTime(ref.created_at, language)}</dd></div>
                </dl>
                <div className="rc-table-wrap" style={{ marginTop: 10 }}>
                  <table className="rc-table" data-testid="a6-ref-dimensions">
                    <thead><tr><th>{t('Dimension')}</th><th>{t('Agent 5 dimension score')}</th><th>{t('Dimension')}</th><th>{t('Agent 5 dimension score')}</th></tr></thead>
                    <tbody>
                      {(() => {
                        const keys = Object.keys(DIMENSION_LABELS).filter((k) => k in (ref.dimension_scores ?? {}))
                        const rows: ReactNode[] = []
                        for (let i = 0; i < keys.length; i += 2) {
                          const a = keys[i], b = keys[i + 1]
                          rows.push(
                            <tr key={a}>
                              <td>{t(DIMENSION_LABELS[a] ?? a)}</td><td>{fmtNum(ref.dimension_scores[a])}</td>
                              <td>{b ? t(DIMENSION_LABELS[b] ?? b) : ''}</td><td>{b ? fmtNum(ref.dimension_scores[b]) : ''}</td>
                            </tr>,
                          )
                        }
                        return rows
                      })()}
                    </tbody>
                  </table>
                </div>
                {ref.authority_note && <p className="muted rc-foot">{t(ref.authority_note)}</p>}
              </>
            ) : <p className="muted">{t('No Agent 5 reference recorded.')}</p>}
          </Section>

          <Section title={t('Impact Findings ({n})', { n: selected.findings.length })} testId="a6-findings"
            sub={t('Eight impact categories. Each finding records its level, confidence, time horizon, data tier, rationale, linked evidence / events / snapshot / facilities, assumptions and data gaps.')}>
            <div className="a6-finding-grid">
              {selected.findings.map((f) => (
                <article key={f.finding_id} className="a6-finding" data-testid={`a6-finding-${f.category}`} data-level={f.impact_level}>
                  <header className="a6-finding-head">
                    <div>
                      <span className="a6-finding-cat">{t(CATEGORY_LABELS[f.category] ?? f.category)}</span>
                      <small className="muted">{f.finding_id}</small>
                    </div>
                    <LevelChip level={f.impact_level} />
                  </header>
                  <h4>{t(CATEGORY_LABELS[f.category] ?? f.category)}</h4>
                  <div className="a6-finding-meta">
                    <span className="rc-chip muted" title={t('Confidence')}>{t('Confidence: {value}', { value: e(f.confidence) })}</span>
                    <span className="rc-chip muted" title={t('Time horizon')}>{t('Horizon: {value}', { value: e(f.time_horizon) })}</span>
                    <span className="rc-chip info" title={t('Evidence tier')}>{e(f.finding_tier)}</span>
                  </div>
                  <p className="a6-finding-rationale">{t(f.rationale)}</p>
                  {f.linked_evidence.length > 0 && (
                    <div className="a6-finding-block">
                      <b>{t('Linked evidence')}</b>
                      <ul className="a6-ref-list">
                        {f.linked_evidence.map((r, i) => (
                          <li key={`${r.ref_type}-${r.ref_id}-${i}`}>
                            <code>{e(r.ref_type)}</code> <span>{r.ref_id}</span> <RefBadge tier={r.tier} />{r.note ? <small className="muted"> · {t(r.note)}</small> : null}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {f.assumptions.length > 0 && (
                    <div className="a6-finding-block" data-testid={`a6-finding-assumptions-${f.category}`}>
                      <b>{t('Assumptions')}</b>
                      <ul className="a6-list">{f.assumptions.map((a, i) => <li key={i}>{t(a)}</li>)}</ul>
                    </div>
                  )}
                  {f.data_gaps.length > 0 && (
                    <div className="a6-finding-block" data-testid={`a6-finding-gaps-${f.category}`}>
                      <b>{t('Data gaps')}</b>
                      <ul className="a6-list a6-list-warn">{f.data_gaps.map((g, i) => <li key={i}>{t(g)}</li>)}</ul>
                    </div>
                  )}
                </article>
              ))}
            </div>
          </Section>

          <div className="a6-two-col">
            <Section title={t('Assessment-wide Assumptions ({n})', { n: selected.assumptions.length })} testId="a6-impact-assumptions">
              {selected.assumptions.length === 0 ? <p className="muted">{t('No assessment-wide assumptions recorded.')}</p> : <ul className="a6-list">{selected.assumptions.map((a, i) => <li key={i}>{t(a)}</li>)}</ul>}
            </Section>
            <Section title={t('Evidence Gaps ({n})', { n: selected.evidence_gaps.length })} testId="a6-impact-gaps">
              {selected.evidence_gaps.length === 0 ? <p className="muted">{t('No evidence gaps recorded for the current recorded data.')}</p> : <ul className="a6-list a6-list-warn">{selected.evidence_gaps.map((g, i) => <li key={i}>{t(g)}</li>)}</ul>}
            </Section>
          </div>

          <Section title={t('Recommended Actions (summary)')} testId="a6-impact-actions-summary"
            sub={t('Advisory recommendations only. Full action intelligence is in Module 05 — Action Intelligence & Recommendations.')}
            actions={<span className="rc-chip warn"><ShieldAlert size={11} /> {t('Advisory only — no autonomous execution')}</span>}>
            {selected.recommended_actions.length === 0 ? <p className="muted">{t('No recommended actions for this impact assessment.')}</p> : (
              <div className="rc-table-wrap">
                <table className="rc-table">
                  <thead><tr><th>{t('Priority')}</th><th>{t('Category')}</th><th>{t('Action')}</th><th>{t('Owner')}</th><th>{t('Suggested deadline')}</th></tr></thead>
                  <tbody>
                    {selected.recommended_actions.map((a) => (
                      <tr key={a.action_id}>
                        <td><span className={`rc-chip ${a.priority === 'HIGH' ? 'err' : a.priority === 'MEDIUM' ? 'warn' : 'muted'}`}>{e(a.priority)}</span></td>
                        <td>{t(ACTION_CATEGORY_LABELS[a.category] ?? a.category)}</td><td><b>{t(a.title)}</b></td><td>{t(a.owner_role)}</td>
                        <td>{t('{n}d', { n: a.suggested_deadline_days })} · {a.suggested_deadline}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>
        </>
      )}

      <RiskContributionPanel entityId={entityId} tick={tick} view={(sub === 'overview' ? 'overview' : sub) as RiskContributionView} />

      {sub === 'overview' && data && !selected && latestSnapshot && !loading && (
        <div className="empty-note" data-testid="a6-impact-empty">{t('No Agent 6 impact assessment has been generated for this entity yet. Use “Generate Impact Assessment” to create one from Agent 5 snapshot {snapshot} (risk score {score}).', { snapshot: latestSnapshot.snapshot_id, score: latestSnapshot.risk_score ?? '—' })}</div>
      )}

      {sub === 'overview' && data && (
        <Section title={t('Impact Assessment History ({n})', { n: impacts.length })} testId="a6-impact-history"
          sub={t('Every generation is stored as a separate Agent 6 impact assessment; prior assessments are never overwritten.')}>
          {impacts.length === 0 ? <p className="muted">{t('No impact assessments recorded.')}</p> : (
            <div className="rc-table-wrap">
              <table className="rc-table" data-testid="a6-impact-history-table">
                <thead><tr><th>{t('Impact ID')}</th><th>{t('Agent 5 snapshot')}</th><th>{t('Overall level')}</th><th>{t('Confidence')}</th><th>{t('Horizon')}</th><th>{t('Data nature')}</th><th>{t('Created')}</th><th /></tr></thead>
                <tbody>
                  {impacts.map((i) => (
                    <tr key={i.impact_id} className={selected?.impact_id === i.impact_id ? 'm04-row-active' : ''}>
                      <td><code>{i.impact_id}</code></td>
                      <td><code>{i.assessment_snapshot_id}</code></td>
                      <td><LevelChip level={i.overall_impact_level} /></td>
                      <td>{e(i.overall_confidence)}</td>
                      <td>{e(i.overall_time_horizon)}</td>
                      <td><DataNatureChip nature={i.data_nature} /></td>
                      <td>{fmtDateTime(i.created_at, language)}</td>
                      <td><button className="rc-btn" data-testid={`a6-impact-view-${i.impact_id}`} onClick={() => setSelectedId(i.impact_id)}>{selected?.impact_id === i.impact_id ? t('Viewing') : t('View')}</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>
      )}
    </div>
  )
}
