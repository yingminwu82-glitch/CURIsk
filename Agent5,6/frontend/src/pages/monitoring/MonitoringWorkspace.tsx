import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, HelpCircle, RefreshCw } from 'lucide-react'
import { api } from '../../shared/services/api'
import type { MonitorAlert, MonitorDocument, MonitorEvent, MonitorEvidence, MonitorFeed, MonitorRule, MonitorRunSummary, MonitorStatus, MonitorTarget } from '../../shared/types'
import { useTranslation } from '../../agents/agent5/i18n/useTranslation'
import { tStatic } from '../../agents/agent5/i18n/runtime'
import SystemLanguageSwitcher from '../../shared/i18n/SystemLanguageSwitcher'
import { useSystemLanguage, systemPriorityLabel, systemStatusLabel } from '../../shared/i18n/systemLanguage'
import GuidedTour from '../../shared/onboarding/GuidedTour'
import { TOURS } from '../../shared/onboarding/tours'
import { useGuidedTour } from '../../shared/onboarding/useGuidedTour'

const TABS: [string, string][] = [
  ['monitoring', 'Monitoring Center'],
  ['entities', 'Entities'],
  ['events', 'Event Intelligence'],
  ['evidence', 'Evidence Verification'],
  ['alerts', 'Alert Center'],
]
const DIM_LABEL: Record<string, string> = {
  financial_risk: 'Financial Risk', legal_regulatory_risk: 'Legal & Regulatory Risk', reputation_risk: 'Reputation Risk',
  operational_risk: 'Operational Risk', transaction_risk: 'Transaction Risk', cyber_network_risk: 'Cyber & Network Risk',
}

function Badge({ v }: { v: string }) {
  const language = useSystemLanguage()
  return <span className={`mon-badge ${v.toLowerCase()}`}>{systemStatusLabel(language, v)}</span>
}

export default function MonitoringWorkspace({ initialTab, onBack }: { initialTab: string; onBack: () => void }) {
  const { t } = useTranslation()
  const language = useSystemLanguage()
  const tour = useGuidedTour('monitoring')
  const [tab, setTab] = useState(TABS.some((t) => t[0] === initialTab) ? initialTab : 'monitoring')
  const [status, setStatus] = useState<MonitorStatus | null>(null)
  const [targets, setTargets] = useState<MonitorTarget[]>([])
  const [feeds, setFeeds] = useState<MonitorFeed[]>([])
  const [docs, setDocs] = useState<MonitorDocument[]>([])
  const [events, setEvents] = useState<MonitorEvent[]>([])
  const [evidence, setEvidence] = useState<MonitorEvidence[]>([])
  const [alerts, setAlerts] = useState<MonitorAlert[]>([])
  const [rules, setRules] = useState<MonitorRule[]>([])
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState('')
  const [run, setRun] = useState<MonitorRunSummary | null>(null)
  const [entityFilter, setEntityFilter] = useState('')
  const [form, setForm] = useState({ company_name: '', aliases: '', keywords: '', industry: '' })
  const [ruleForm, setRuleForm] = useState({ name: '', rule_type: 'dimension_threshold', threshold: '70' })

  const refresh = useCallback(async () => {
    try {
      const [st, tg, fd, dc, ev, ed, al, rl] = await Promise.all([
        api.monitorStatus(), api.monitorTargets(), api.monitorFeeds(), api.monitorDocuments(),
        api.monitorEvents(), api.monitorEvidence(), api.monitorAlerts(), api.monitorRules(),
      ])
      setStatus(st); setTargets(tg); setFeeds(fd); setDocs(dc); setEvents(ev); setEvidence(ed); setAlerts(al); setRules(rl)
    } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not load monitoring data')) }
  }, [])

  useEffect(() => { void refresh() }, [refresh])

  const createTarget = async () => {
    if (!form.company_name.trim()) return
    setError('')
    try {
      await api.createTarget({
        company_name: form.company_name.trim(),
        aliases: form.aliases.split(',').map((s) => s.trim()).filter(Boolean),
        keywords: form.keywords.split(',').map((s) => s.trim()).filter(Boolean),
        industry: form.industry.trim() || undefined,
      })
      setForm({ company_name: '', aliases: '', keywords: '', industry: '' })
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not create target')) }
  }

  const runTarget = async (entityId: string) => {
    setBusyId(entityId); setError('')
    try { setRun(await api.runTarget(entityId)); await refresh() }
    catch (e) { setError(e instanceof Error ? e.message : tStatic('Run failed')) }
    finally { setBusyId('') }
  }

  const deleteTarget = async (entityId: string) => { await api.deleteTarget(entityId); await refresh() }
  const setMatch = async (docId: string, m: string) => { await api.updateDocumentMatch(docId, m); await refresh() }
  const setAlertStatus = async (id: string, s: string) => { await api.updateAlert(id, s); await refresh() }
  const addRule = async () => {
    if (!ruleForm.name.trim()) return
    await api.createRule({ name: ruleForm.name.trim(), rule_type: ruleForm.rule_type, threshold: ruleForm.rule_type === 'new_verified_event' ? null : Number(ruleForm.threshold) })
    setRuleForm({ name: '', rule_type: 'dimension_threshold', threshold: '70' })
    await refresh()
  }
  const toggleRule = async (r: MonitorRule) => { await api.toggleRule(r.rule_id, !r.enabled); await refresh() }

  const fDocs = entityFilter ? docs.filter((d) => d.entity_id === entityFilter) : docs
  const fEvents = entityFilter ? events.filter((e) => e.entity_id === entityFilter) : events
  const fEvidence = entityFilter ? evidence.filter((ev) => events.some((e) => e.event_id === ev.event_id && e.entity_id === entityFilter)) : evidence

  const entitySelect = (
    <select value={entityFilter} onChange={(e) => setEntityFilter(e.target.value)}>
      <option value="">{t("All entities")}</option>
      {targets.map((t) => <option key={t.entity_id} value={t.entity_id}>{t.company_name}</option>)}
    </select>
  )

  return (
    <div className="mon-workspace">
      <div className="mon-top" data-tour="mon-top">
        <div><div className="eyebrow">{t("CURISK · AUTONOMOUS MONITORING")}</div><h1>{t("Agent 1–4 & 6 · Monitoring & Alerting")}</h1></div>
        <div className="mon-actions">
          <SystemLanguageSwitcher />
          <button className="mon-btn" onClick={tour.start} data-testid="monitoring-guide-button"><HelpCircle size={13} /> {t("Guide")}</button>
          <button className="mon-btn" onClick={onBack}><ArrowLeft size={13} />{' '}{t("Main Dashboard")}</button>
          <button className="mon-btn" onClick={() => void refresh()}><RefreshCw size={13} />{' '}{t("Refresh")}</button>
        </div>
      </div>
      <div className="mon-tabs" data-tour="mon-tabs">{TABS.map(([id, label]) => <button key={id} className={`mon-tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>{t(label)}</button>)}</div>
      {error && <div className="error-box">{error}</div>}

      {tab === 'monitoring' && <>
        <div className="mon-cards">
          <div className="mon-card"><small>{t("Monitored companies")}</small><b>{status?.targets ?? '—'}</b></div>
          <div className="mon-card"><small>{t("Documents")}</small><b>{status?.documents ?? '—'}</b></div>
          <div className="mon-card"><small>{t("Matched")}</small><b>{status?.documents_matched ?? '—'}</b></div>
          <div className="mon-card"><small>{t("Events")}</small><b>{status?.events ?? '—'}</b></div>
          <div className="mon-card"><small>{t("Unread alerts")}</small><b>{status?.alerts_unread ?? '—'}</b></div>
        </div>
        <section className="panel module-panel mon-section">
          <div className="panel-head"><div><h3>{t("Monitored companies")}</h3><p>{t("Create a monitoring target (name, aliases, keywords) and run Agent 1–6.")}</p></div></div>
          <div className="mon-form">
            <input placeholder={t("Company name")} value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} />
            <input placeholder={t("Aliases (comma)")} value={form.aliases} onChange={(e) => setForm({ ...form, aliases: e.target.value })} />
            <input placeholder={t("Keywords (comma)")} value={form.keywords} onChange={(e) => setForm({ ...form, keywords: e.target.value })} />
            <input placeholder={t("Industry")} value={form.industry} onChange={(e) => setForm({ ...form, industry: e.target.value })} />
            <button className="mon-btn primary" onClick={() => void createTarget()}>{t("Add company")}</button>
          </div>
          {targets.length === 0 ? <p className="muted">{t("No monitored companies yet.")}</p> : (
            <table className="mon-table"><thead><tr><th>{t("Company")}</th><th>{t("Entity ID")}</th><th>{t("Aliases")}</th><th>{t("Keywords")}</th><th /></tr></thead>
              <tbody>{targets.map((tr) => <tr key={tr.entity_id}>
                <td>{tr.company_name}</td><td><code>{tr.entity_id}</code></td><td>{tr.aliases.join(', ') || '—'}</td><td>{tr.keywords.join(', ') || '—'}</td>
                <td className="mon-actions">
                  <button className="mon-btn primary" disabled={busyId === tr.entity_id} onClick={() => void runTarget(tr.entity_id)}>{busyId === tr.entity_id ? t('Running…') : t('Run now')}</button>
                  <button className="mon-btn" onClick={() => void deleteTarget(tr.entity_id)}>{t("Delete")}</button>
                </td>
              </tr>)}</tbody></table>
          )}
        </section>

        <section className="panel module-panel mon-section">
          <div className="panel-head"><div><h3>{t("Data sources (Agent 1)")}</h3><p>{t("RSS feeds and last collection status. A failed source does not stop the others.")}</p></div></div>
          <table className="mon-table"><thead><tr><th>{t("Source")}</th><th>{t("Status")}</th><th>{t("Last fetched")}</th><th>{t("Items")}</th><th>{t("Error")}</th></tr></thead>
            <tbody>{feeds.map((f) => <tr key={f.name}>
              <td>{f.name}<br /><small className="muted">{f.url}</small></td>
              <td>{f.last_status ? <Badge v={f.last_status === 'ok' ? 'ok' : 'err'} /> : <span className="mon-badge muted">{t("not run")}</span>}</td>
              <td>{f.last_fetched_at ? new Date(f.last_fetched_at).toLocaleString() : '—'}</td>
              <td>{f.last_item_count}</td><td>{f.last_error ?? '—'}</td>
            </tr>)}</tbody></table>
        </section>

        {run && <section className="panel module-panel mon-section">
          <div className="panel-head"><div><h3>{t("Last run ·")}{' '}{run.entity_id}</h3><p>{t("status")}{' '}{systemStatusLabel(language, run.status)}{' '}{t("· fetched")}{' '}{run.documents_fetched}{' '}{t("· matched")}{' '}{run.documents_matched}{' '}{t("· events")}{' '}{run.events_created}{' '}{t("· evidence")}{' '}{run.evidence_created}</p></div></div>
          <p className="muted">{t("Sources:")}{' '}{run.sources.map((s) => `${s.source}: ${s.status}`).join(' · ')}</p>
          <p className="muted">{t("Provisional dimension scores (severity mapping PENDING_APPROVAL):")}{' '}{run.dimension_scores.filter((d) => d.score !== null).map((d) => `${t(d.dimension_name)} ${Math.round(d.score as number)}`).join(' · ') || t('none')}</p>
          <p>{t("Risk score:")}{' '}<b>{run.risk_score ?? 'N/A'}</b> ({t(run.risk_level)}{t(") · completeness")}{' '}{t(run.completeness)}{' '}{t("· previous")}{' '}{run.previous_score ?? 'N/A'}</p>
          {run.alerts_created.length > 0 && <p className="muted">{t("Alerts created:")}{' '}{run.alerts_created.map((a) => `${systemPriorityLabel(language, a.priority)}: ${a.title}`).join(' · ')}</p>}
        </section>}

        <section className="panel module-panel mon-section">
          <div className="panel-head"><div><h3>{t("Collected documents")}</h3><p>{docs.length}{' '}{t("document(s) — real collected items from the RSS sources.")}</p></div></div>
          {docs.length === 0 ? <p className="muted">{t("No documents collected yet.")}</p> : (
            <table className="mon-table"><thead><tr><th>{t("Title")}</th><th>{t("Source")}</th><th>{t("Published")}</th><th>{t("Match")}</th><th>{t("Conf.")}</th></tr></thead>
              <tbody>{docs.slice(0, 40).map((d) => <tr key={d.document_id}>
                <td>{d.title}<br /><small className="muted">{d.excerpt.slice(0, 110)}</small></td>
                <td>{d.source_name}</td><td>{d.published_at ? new Date(d.published_at).toLocaleDateString() : '—'}</td>
                <td><Badge v={d.match_status} />{d.matched_on && <small className="muted"> {d.matched_on}</small>}</td>
                <td>{d.match_confidence}</td>
              </tr>)}</tbody></table>
          )}
        </section>
      </>}

      {tab === 'entities' && <section className="panel module-panel mon-section">
        <div className="panel-head"><div><h3>{t("Entity Intelligence (Agent 2)")}</h3><p>{t("Name/alias matching + disambiguation. Ambiguous matches stay needs_review for human confirmation.")}</p></div>{entitySelect}</div>
        {fDocs.length === 0 ? <p className="muted">{t("No matched documents yet.")}</p> : (
          <table className="mon-table"><thead><tr><th>{t("Document")}</th><th>{t("Source")}</th><th>{t("Match status")}</th><th>{t("Confidence")}</th><th>{t("Matched on")}</th><th>{t("Human confirmation")}</th></tr></thead>
            <tbody>{fDocs.filter((d) => d.entity_id).map((d) => <tr key={d.document_id}>
              <td>{d.title}</td><td>{d.source_name}</td><td><Badge v={d.match_status} /></td><td>{d.match_confidence}</td><td>{d.matched_on ?? '—'}</td>
              <td className="mon-actions">
                <button className="mon-btn" onClick={() => void setMatch(d.document_id, 'matched')}>{t("Confirm matched")}</button>
                <button className="mon-btn" onClick={() => void setMatch(d.document_id, 'needs_review')}>{t("Needs review")}</button>
                <button className="mon-btn" onClick={() => void setMatch(d.document_id, 'unmatched')}>{t("Reject")}</button>
              </td>
            </tr>)}</tbody></table>
        )}
      </section>}

      {tab === 'events' && <section className="panel module-panel mon-section">
        <div className="panel-head"><div><h3>{t("Event Intelligence (Agent 3)")}</h3><p>{t("Risk events extracted from matched documents; clustered and de-duplicated.")}</p></div>{entitySelect}</div>
        {fEvents.length === 0 ? <p className="muted">{t("No events extracted yet.")}</p> : (
          <table className="mon-table"><thead><tr><th>{t("Event")}</th><th>{t("Dimension")}</th><th>{t("Event time (reported)")}</th><th>{t("Verification")}</th><th>{t("Cluster")}</th><th>{t("Report")}</th><th>{t("Source")}</th></tr></thead>
            <tbody>{fEvents.map((e) => {
              const m = (e.structured_attributes as { monitoring?: { is_duplicate_report?: boolean; source_name?: string } } | undefined)?.monitoring ?? {}
              return <tr key={e.event_id}>
                <td><b>{e.event_type.replace(/_/g, ' ')}</b><br /><small className="muted">{e.description}</small></td>
                <td>{e.dimension_id ? t(DIM_LABEL[e.dimension_id] ?? e.dimension_id) : '—'}</td>
                <td>{new Date(e.event_time).toLocaleString()}</td>
                <td><Badge v={e.verification_status} /></td>
                <td><code>{e.event_cluster_id ?? '—'}</code></td>
                <td>{m.is_duplicate_report ? <span className="mon-badge muted">{t("duplicate report")}</span> : <span className="mon-badge ok">{t("new")}</span>}</td>
                <td>{e.source_url ? <a href={e.source_url} target="_blank" rel="noreferrer">{t("source link")}</a> : (m.source_name ?? '—')}</td>
              </tr>
            })}</tbody></table>
        )}
      </section>}

      {tab === 'evidence' && <section className="panel module-panel mon-section">
        <div className="panel-head"><div><h3>{t("Evidence Verification (Agent 4)")}</h3><p>{t("Cross-source verification, reprint detection and provenance. Reprints are not independent sources.")}</p></div>{entitySelect}</div>
        {fEvidence.length === 0 ? <p className="muted">{t("No evidence yet.")}</p> : (
          <table className="mon-table"><thead><tr><th>{t("Evidence")}</th><th>{t("Event")}</th><th>{t("Status")}</th><th>{t("Source")}</th><th>{t("Reliability")}</th><th>{t("Published")}</th><th>{t("Provenance")}</th></tr></thead>
            <tbody>{fEvidence.map((ev) => <tr key={ev.evidence_id}>
              <td><code>{ev.evidence_id}</code></td>
              <td>{ev.event_type?.replace(/_/g, ' ') ?? '—'}</td>
              <td><Badge v={ev.verification_status} /></td>
              <td>{ev.provenance.source_name ?? '—'}<br /><a href={ev.source_url} target="_blank" rel="noreferrer">{t("original url")}</a></td>
              <td>{ev.source_reliability}</td>
              <td>{new Date(ev.published_at).toLocaleString()}</td>
              <td><small className="muted">{ev.verification_notes}</small></td>
            </tr>)}</tbody></table>
        )}
      </section>}

      {tab === 'alerts' && <>
        <section className="panel module-panel mon-section">
          <div className="panel-head"><div><h3>{t("Alert rules (Agent 6)")}</h3><p>{t("User-defined rules, evaluated on every monitoring run.")}</p></div></div>
          <div className="mon-form">
            <input placeholder={t("Rule name")} value={ruleForm.name} onChange={(e) => setRuleForm({ ...ruleForm, name: e.target.value })} />
            <select value={ruleForm.rule_type} onChange={(e) => setRuleForm({ ...ruleForm, rule_type: e.target.value })}>
              <option value="new_verified_event">{t("new verified event")}</option>
              <option value="score_increase">{t("score increase ≥ threshold")}</option>
              <option value="dimension_threshold">{t("dimension score ≥ threshold")}</option>
            </select>
            <input type="number" placeholder={t("threshold")} value={ruleForm.threshold} disabled={ruleForm.rule_type === 'new_verified_event'} onChange={(e) => setRuleForm({ ...ruleForm, threshold: e.target.value })} />
            <button className="mon-btn primary" onClick={() => void addRule()}>{t("Add rule")}</button>
          </div>
          <table className="mon-table"><thead><tr><th>{t("Rule")}</th><th>{t("Type")}</th><th>{t("Threshold")}</th><th>{t("Enabled")}</th><th /></tr></thead>
            <tbody>{rules.map((r) => <tr key={r.rule_id}>
              <td>{r.name}</td><td><code>{r.rule_type}</code></td><td>{r.threshold ?? '—'}</td>
              <td>{r.enabled ? <Badge v="ok" /> : <Badge v="muted" />}</td>
              <td><button className="mon-btn" onClick={() => void toggleRule(r)}>{r.enabled ? t('Disable') : t('Enable')}</button></td>
            </tr>)}</tbody></table>
        </section>
        <section className="panel module-panel mon-section">
          <div className="panel-head"><div><h3>{t("Alert Inbox")}</h3><p>{alerts.length}{' '}{t("alert(s) ·")}{' '}{status?.alerts_unread ?? 0}{' '}{t("unread · triggered by real monitoring runs")}</p></div></div>
          {alerts.length === 0 ? <p className="muted">{t("No alerts yet. Add an alert rule and run monitoring.")}</p> : alerts.map((a) => (
            <div className="mon-alert" key={a.alert_id}>
              <div className="mon-alert-head"><span className={`mon-badge ${a.priority.toLowerCase()}`}>{systemPriorityLabel(language, a.priority)}</span> <b>{a.title}</b> <span className={`mon-badge ${a.status}`}>{systemStatusLabel(language, a.status)}</span></div>
              <p>{a.message}</p>
              <p className="muted">{t("Impact:")}{' '}{a.impact_analysis}</p>
              {a.recommended_actions.length > 0 && <p className="muted">{t("Actions:")}{' '}{a.recommended_actions.join(' · ')}</p>}
              {a.related_event_ids.length > 0 && <p className="muted">{t("Events:")}{' '}{a.related_event_ids.join(', ')}</p>}
              <div className="mon-actions">{['unread', 'read', 'pending', 'closed'].map((s) => <button key={s} className="mon-btn" disabled={a.status === s} onClick={() => void setAlertStatus(a.alert_id, s)}>{s}</button>)}</div>
            </div>
          ))}
        </section>
      </>}
      <GuidedTour tour={TOURS.monitoring} controller={tour} />
    </div>
  )
}
