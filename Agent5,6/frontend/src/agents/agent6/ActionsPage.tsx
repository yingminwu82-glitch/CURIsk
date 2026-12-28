import { useEffect, useMemo, useState } from 'react'
import { RefreshCw, ShieldAlert } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6Action, A6Finding, A6Impact, A6ListResponse } from './types/agent6'
import { useA6 } from './i18n'
import {
  ACTION_CATEGORY_LABELS, CATEGORY_LABELS, DataNatureChip, ErrorBox, fmtDateTime, Kpi, LevelChip, Notice, RefBadge, Section, useLoader,
} from './shared'

const PRIORITY_TONE: Record<string, string> = { HIGH: 'err', MEDIUM: 'warn', LOW: 'muted' }
const PRIORITY_ORDER: Record<string, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 }

export default function ActionsPage({ entityId, tick }: { entityId: string; tick: number }) {
  const { t, e, language } = useA6()
  const { data, loading, error, reload } = useLoader<A6ListResponse<A6Impact>>(() => agent6Api.impactAssessments(entityId), [entityId, tick])
  const [impactId, setImpactId] = useState('')
  useEffect(() => { setImpactId('') }, [entityId])

  const impacts = data?.items ?? []
  const impact = impacts.find((i) => i.impact_id === impactId) ?? impacts[0] ?? null
  const findingById = useMemo(() => {
    const m = new Map<string, A6Finding>()
    for (const f of impact?.findings ?? []) m.set(f.finding_id, f)
    return m
  }, [impact])
  const actions: A6Action[] = useMemo(() => (impact ? [...impact.recommended_actions].sort((a, b) => (PRIORITY_ORDER[a.priority] ?? 9) - (PRIORITY_ORDER[b.priority] ?? 9)) : []), [impact])
  const count = (p: string) => actions.filter((a) => a.priority === p).length
  const autonomyNote = actions[0]?.autonomy_note ?? 'Advisory recommendation only. Agent 6 does not execute credit decisions, freeze funds or modify lending facilities; any action requires a separately authorised human workflow.'

  return (
    <div className="corp-module a6-page" data-testid="a6-page-actions">
      <div className="ep-page-head">
        <div>
          <h2>{t('Action Intelligence & Recommendations')}</h2>
          <p>{t('Recommended actions, relationship manager guidance, credit review, enhanced monitoring, repayment & exposure review, collateral review and escalation — with supporting reasons, priorities and suggested deadlines.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={reload} disabled={loading}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      {error && <ErrorBox message={error} />}

      <Notice tone="warn" testId="a6-actions-note">
        <b><ShieldAlert size={12} /> {t('Advisory only — human decision required.')}</b> {t(autonomyNote)} {t('Recommended actions are suggestions for a human officer; Agent 6 does not autonomously execute credit decisions, freeze funds or modify lending facilities.')}
      </Notice>

      {data && impacts.length === 0 && !loading && (
        <div className="empty-note" data-testid="a6-actions-empty">{t('No impact assessment exists for this entity yet. Generate one in Module 02 — Banking Impact Assessment — to obtain recommended actions.')}</div>
      )}

      {impact && (
        <>
          <Section title={t('Recommendation Source')} testId="a6-actions-source">
            <div className="a6-filters">
              <label className="a6-filter a6-filter-wide"><span>{t('Impact assessment')}</span>
                <select data-testid="a6-actions-impact-select" value={impact.impact_id} onChange={(ev) => setImpactId(ev.target.value)}>
                  {impacts.map((i) => <option key={i.impact_id} value={i.impact_id}>{i.impact_id} · {e(i.overall_impact_level)} · {fmtDateTime(i.created_at, language)}</option>)}
                </select>
              </label>
              <span className="rc-chip muted">{t('Overall impact')} <LevelChip level={impact.overall_impact_level} /></span>
              <span className="rc-chip muted">{t('Confidence {value}', { value: e(impact.overall_confidence) })}</span>
              <span className="rc-chip muted">{t('Horizon {value}', { value: e(impact.overall_time_horizon) })}</span>
              <DataNatureChip nature={impact.data_nature} />
              <span className="rc-chip muted">{t('Agent 5 snapshot {id}', { id: impact.assessment_snapshot_id })}</span>
            </div>
            <div className="a6-kpi-grid a6-kpi-grid-4">
              <Kpi testId="a6-actions-kpi-total" label={t('Recommended actions')} value={actions.length} hint={impact.impact_id} />
              <Kpi testId="a6-actions-kpi-high" label={t('High priority')} value={count('HIGH')} tone={count('HIGH') ? 'err' : undefined} hint={t('Suggested deadline in days: 1–3')} />
              <Kpi testId="a6-actions-kpi-medium" label={t('Medium priority')} value={count('MEDIUM')} tone={count('MEDIUM') ? 'warn' : undefined} hint={t('Suggested deadline in days: 7')} />
              <Kpi testId="a6-actions-kpi-low" label={t('Low priority')} value={count('LOW')} hint={t('Suggested deadline in days: 14+')} />
            </div>
          </Section>

          <Section title={t('Recommended Actions ({n})', { n: actions.length })} testId="a6-actions-table"
            sub={t('Each action explains its supporting reason, the findings it is linked to, the owning role and a suggested deadline. Every action is advisory only.')}>
            {actions.length === 0
              ? <div className="empty-note" data-testid="a6-actions-none">{t('No recommended actions recorded on this impact assessment.')}</div>
              : (
                <div className="a6-action-list">
                  {actions.map((a) => (
                    <article key={a.action_id} className="a6-action-card" data-testid={`a6-action-${a.action_id}`} data-category={a.category} data-priority={a.priority}>
                      <header className="a6-finding-head">
                        <div>
                          <span className={`rc-chip ${PRIORITY_TONE[a.priority] ?? 'muted'}`}>{t('{priority} PRIORITY', { priority: e(a.priority) })}</span>{' '}
                          <span className="rc-chip info">{t(ACTION_CATEGORY_LABELS[a.category] ?? a.category)}</span>{' '}
                          <small className="muted">{a.action_id}</small>
                          <h4>{t(a.title)}</h4>
                        </div>
                        <span className="rc-chip warn" title={t(a.autonomy_note)}>{t('ADVISORY ONLY')}</span>
                      </header>
                      <p className="a6-finding-rationale">{t(a.description)}</p>
                      <div className="a6-action-meta">
                        <div><b>{t('Supporting reason')}</b><p>{t(a.rationale)}</p></div>
                        <div><b>{t('Owner role')}</b><p>{t(a.owner_role)}</p></div>
                        <div><b>{t('Suggested deadline')}</b><p>{t('{n} day(s) · {date}', { n: a.suggested_deadline_days, date: a.suggested_deadline })}</p></div>
                      </div>
                      <div className="a6-finding-block">
                        <b>{t('Linked findings')}</b>
                        <div className="a6-chip-row">
                          {a.linked_finding_ids.map((fid) => {
                            const f = findingById.get(fid)
                            return <span key={fid} className="rc-chip muted" title={fid}>{f ? `${t(CATEGORY_LABELS[f.category] ?? f.category)} · ${e(f.impact_level)}` : fid}</span>
                          })}
                        </div>
                      </div>
                      {a.linked_evidence.length > 0 && (
                        <div className="a6-finding-block">
                          <b>{t('Linked evidence')}</b>
                          <ul className="a6-ref-list">
                            {a.linked_evidence.map((r, i) => (
                              <li key={`${r.ref_type}-${r.ref_id}-${i}`}><code>{e(r.ref_type)}</code> <span>{r.ref_id}</span> <RefBadge tier={r.tier} />{r.note ? <small className="muted"> · {t(r.note)}</small> : null}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                      <p className="muted rc-foot">{t(a.autonomy_note)}</p>
                    </article>
                  ))}
                </div>
              )}
          </Section>
        </>
      )}
      {loading && !data && <div className="empty-note">{t('Loading recommended actions…')}</div>}
    </div>
  )
}
