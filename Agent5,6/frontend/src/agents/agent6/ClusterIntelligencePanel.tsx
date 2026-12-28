import { useEffect, useMemo, useState } from 'react'
import {
  ArrowLeft, ChevronLeft, ChevronRight, ExternalLink, Play, RefreshCw, Save, ShieldAlert, X,
} from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6AlertClusterDetail, A6AlertClusterMember, A6AlertClusterSummary, A6ClusterListResponse, A6ClusterRule, A6ClusterRulesResponse, A6ClusterEscalationResult, A6ClusterEvaluationResult } from './types/agent6'
import { useA6, type A6Language } from './i18n'
import { ErrorBox, Field, Notice, PriorityChip, Section, StatusChip, LevelChip, useLoader } from './shared'
import ClusterRulesPanel, { GROUP_BY_LABEL_KEYS } from './ClusterRulesPanel'
import SimilarAlertGraph from './SimilarAlertGraph'
import './agent6-similarity.css'
import './agent6-clusters.css'

const CLUSTER_STATUSES = ['OPEN', 'ACTIVE', 'ESCALATED', 'CLOSED']
const SEVERITIES = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']
const PAGE_SIZE = 10
const SORT_OPTIONS = [
  { value: 'latest_desc', key: 'Latest alert first' },
  { value: 'first_asc', key: 'First alert oldest first' },
  { value: 'severity_desc', key: 'Highest severity first' },
  { value: 'member_count_desc', key: 'Most members first' },
  { value: 'updated_desc', key: 'Recently updated first' },
]
const STATUS_LABEL_KEYS: Record<string, string> = {
  OPEN: 'Cluster status OPEN', ACTIVE: 'Cluster status ACTIVE', ESCALATED: 'Cluster status ESCALATED', CLOSED: 'Cluster status CLOSED',
}
const TIMELINE_LABEL_KEYS: Record<string, string> = {
  CLUSTER_CREATED: 'Cluster created',
  ALERT_JOINED: 'Alert joined',
  CLUSTER_ESCALATED: 'Cluster escalated to investigation case',
  CLUSTER_CLOSED: 'Cluster closed',
}

function parseUtc(iso: string): Date {
  const hasZone = /[zZ]$|[+-]\d{2}:\d{2}$/.test(iso)
  return new Date(hasZone ? iso : `${iso}Z`)
}

function fmtUtc(iso: string | null | undefined, language: A6Language): string {
  if (!iso) return '—'
  const d = parseUtc(iso)
  if (Number.isNaN(d.getTime())) return String(iso)
  const loc = language === 'zh-CN' ? 'zh-CN' : language === 'zh-TW' ? 'zh-TW' : 'en-US'
  return d.toLocaleString(loc, { timeZone: 'UTC' })
}

function groupLabel(t: (key: string, vars?: Record<string, string | number>) => string, field: string): string {
  return t(GROUP_BY_LABEL_KEYS[field] || field)
}

function formatFields(t: (key: string, vars?: Record<string, string | number>) => string, fields: Record<string, string[]> | undefined): string {
  const entries = Object.entries(fields || {})
  if (!entries.length) return '—'
  return entries.map(([field, values]) => `${groupLabel(t, field)}=${(values || []).join(', ')}`).join('; ')
}

function ClusterStatusChip({ status, testId }: { status: string; testId?: string }) {
  const { t } = useA6()
  const tone = status === 'ACTIVE' ? 'ok' : status === 'ESCALATED' ? 'err' : status === 'CLOSED' ? 'muted' : 'info'
  return <span className={`rc-chip ${tone}`} data-testid={testId} data-status={status}>{t(STATUS_LABEL_KEYS[status] || status)}</span>
}

function SeverityBars({ dist }: { dist: Record<string, number> }) {
  const { e } = useA6()
  const total = Math.max(1, Object.values(dist || {}).reduce((a, b) => a + (b || 0), 0))
  const entries = Object.entries(dist || {}).filter(([, n]) => n > 0)
  if (!entries.length) return <span className="muted">—</span>
  return (
    <div className="a6-cls-sev-bars">
      {entries.map(([sev, n]) => (
        <span key={sev} className="a6-cls-sev-row" title={`${e(sev)}: ${n}`}>
          <span className="a6-cls-sev-name">{e(sev)}</span>
          <span className="a6-cls-sev-track"><span className={`a6-cls-sev-fill sev-${sev}`} style={{ width: `${Math.round((n / total) * 100)}%` }} /></span>
          <b>{n}</b>
        </span>
      ))}
    </div>
  )
}

function newIdempotencyKey(clusterId: string): string {
  let rnd = ''
  try {
    const c: any = typeof crypto !== 'undefined' ? crypto : null
    rnd = c && typeof c.randomUUID === 'function' ? c.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`
  } catch { rnd = `${Date.now()}-${Math.random().toString(16).slice(2)}` }
  return `esc-${clusterId}-${rnd}`.replace(/[^A-Za-z0-9._:-]/g, '-').slice(0, 120)
}

export default function ClusterIntelligencePanel({ entityId, tick, onOpenCase, onOpenAlert }: {
  entityId: string
  tick: number
  onOpenCase?: (caseId: string) => void
  onOpenAlert?: (alertId: string) => void
}) {
  const { t, e, language } = useA6()
  const [refreshKey, setRefreshKey] = useState(0)
  const [selectedClusterId, setSelectedClusterId] = useState<string | null>(null)
  const [showRules, setShowRules] = useState(false)
  const [busy, setBusy] = useState(false)
  const [evalErr, setEvalErr] = useState('')
  const [evalResult, setEvalResult] = useState<A6ClusterEvaluationResult | null>(null)

  const [fQuery, setFQuery] = useState('')
  const [fStatus, setFStatus] = useState('')
  const [fRuleId, setFRuleId] = useState('')
  const [fSeverity, setFSeverity] = useState('')
  const [fFrom, setFFrom] = useState('')
  const [fTo, setFTo] = useState('')
  const [fSort, setFSort] = useState('latest_desc')
  const [page, setPage] = useState(0)

  useEffect(() => {
    setSelectedClusterId(null); setShowRules(false); setEvalResult(null); setEvalErr('')
    setFQuery(''); setFStatus(''); setFRuleId(''); setFSeverity(''); setFFrom(''); setFTo(''); setFSort('latest_desc'); setPage(0)
  }, [entityId])
  useEffect(() => { setPage(0) }, [fQuery, fStatus, fRuleId, fSeverity, fFrom, fTo, fSort])

  const { data: rulesData, loading: rulesLoading, reload: reloadRules } = useLoader<A6ClusterRulesResponse>(
    () => agent6Api.clusterRules(), [entityId, tick, refreshKey],
  )
  const { data: clusters, loading, error, reload } = useLoader<A6ClusterListResponse>(
    () => agent6Api.clusters({
      entity_id: entityId,
      status: fStatus || undefined,
      rule_id: fRuleId || undefined,
      severity: fSeverity || undefined,
      q: fQuery.trim() || undefined,
      from_date: fFrom || undefined,
      to_date: fTo || undefined,
      sort: fSort,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }), [entityId, tick, refreshKey, fQuery, fStatus, fRuleId, fSeverity, fFrom, fTo, fSort, page],
  )

  const rules: A6ClusterRule[] = rulesData?.items ?? []
  const items = clusters?.items ?? []
  const total = clusters?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  const refreshAll = () => { setRefreshKey((k) => k + 1) }
  const reloadListAndRules = () => { reload(); reloadRules() }

  const evaluate = async () => {
    setEvalErr(''); setEvalResult(null); setBusy(true)
    try {
      const res = await agent6Api.evaluateClusters(entityId, {})
      setEvalResult(res)
      refreshAll()
    } catch (error) { setEvalErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const clearFilters = () => {
    setFQuery(''); setFStatus(''); setFRuleId(''); setFSeverity(''); setFFrom(''); setFTo(''); setFSort('latest_desc')
  }

  if (selectedClusterId) {
    return (
      <ClusterDetail
        key={selectedClusterId}
        clusterId={selectedClusterId}
        onBack={() => { setSelectedClusterId(null); refreshAll() }}
        onOpenCluster={(id) => setSelectedClusterId(id)}
        onChanged={refreshAll}
        onOpenCase={onOpenCase}
        onOpenAlert={onOpenAlert}
      />
    )
  }

  return (
    <div className="a6-cls" data-testid="a6-cluster-panel">
      <div className="a6-cls-toolbar">
        <div>
          <b>{t('Alert Clusters for {entity}', { entity: entityId })}</b>
          <p className="muted rc-foot">{t('Deterministic clusters aggregate related alerts for triage and investigation case escalation. Original alerts remain independent and are never deleted or automatically status-changed by clustering.')}</p>
        </div>
        <div className="mon-actions">
          <button type="button" className="rc-btn" data-testid="a6-cluster-refresh" onClick={reloadListAndRules} disabled={loading || rulesLoading}><RefreshCw size={12} /> {t('Refresh')}</button>
          <button type="button" className={`rc-btn ${showRules ? 'primary' : ''}`} data-testid="a6-cluster-rules-toggle" onClick={() => setShowRules((v) => !v)}><Save size={12} /> {t('Cluster rules')}</button>
          <button type="button" className="rc-btn primary" data-testid="a6-cluster-evaluate" onClick={evaluate} disabled={busy}><Play size={12} /> {busy ? t('Evaluating…') : t('Evaluate Cluster Rules')}</button>
        </div>
      </div>

      {evalErr && <ErrorBox message={evalErr} />}
      {evalResult && (
        <Notice tone="info" testId="a6-cluster-eval-result">
          <b>{t('Cluster evaluation complete: {clusters} cluster(s) created, {memberships} membership(s) added.', { clusters: evalResult.clusters_created, memberships: evalResult.memberships_added })}</b>
          <span className="muted rc-foot">{t('{n} rule(s) evaluated · {s} alert(s) skipped (not matched or already clustered).', { n: evalResult.rules_evaluated.length, s: evalResult.skipped.length })}</span>
          <div className="a6-chip-row">
            {evalResult.rules_evaluated.map((r) => (
              <span key={r.rule_id} className="rc-chip muted">{t(r.rule_name)}: {t('{m} matched · {c} new cluster(s)', { m: r.matched_alerts, c: r.clusters_created })}</span>
            ))}
          </div>
        </Notice>
      )}

      {showRules && rulesData && (
        <ClusterRulesPanel entityId={entityId} rules={rules} loading={rulesLoading} reload={reloadRules} onClustersChanged={refreshAll} />
      )}

      <Section title={t('Alert Clusters ({n})', { n: total })} testId="a6-clusters"
        sub={t('Clusters are persisted deterministic groupings of alerts by whitelisted shared fields and fixed UTC time windows. Select a cluster to inspect explainability, members, graph, timeline and case escalation.')}>
        <div className="a6-cls-status-row" data-testid="a6-cluster-status-counts">
          <button type="button" className={`rc-chip ${!fStatus ? 'info' : 'muted'} a6-cls-chip-btn`} data-testid="a6-cluster-status-chip-all" onClick={() => setFStatus('')}>{t('All')} · {clusters?.status_counts ? Object.values(clusters.status_counts).reduce((a, b) => a + b, 0) : 0}</button>
          {CLUSTER_STATUSES.map((st) => (
            <button key={st} type="button" className={`rc-chip ${fStatus === st ? 'info' : 'muted'} a6-cls-chip-btn`} data-testid={`a6-cluster-status-chip-${st}`} onClick={() => setFStatus(fStatus === st ? '' : st)}>
              {t(STATUS_LABEL_KEYS[st])} · {clusters?.status_counts?.[st] ?? 0}
            </button>
          ))}
        </div>

        <div className="a6-filters a6-cls-filters">
          <label className="a6-filter a6-filter-wide"><span>{t('Search')}</span>
            <input data-testid="a6-cluster-search" placeholder={t('Cluster ID, rule, group value, alert ID or title…')} value={fQuery} onChange={(ev) => setFQuery(ev.target.value)} />
          </label>
          <label className="a6-filter"><span>{t('Status')}</span>
            <select data-testid="a6-cluster-filter-status" value={fStatus} onChange={(ev) => setFStatus(ev.target.value)}>
              <option value="">{t('All statuses')}</option>
              {CLUSTER_STATUSES.map((st) => <option key={st} value={st}>{t(STATUS_LABEL_KEYS[st])}</option>)}
            </select>
          </label>
          <label className="a6-filter"><span>{t('Rule')}</span>
            <select data-testid="a6-cluster-filter-rule" value={fRuleId} onChange={(ev) => setFRuleId(ev.target.value)}>
              <option value="">{t('All rules')}</option>
              {rules.map((r) => <option key={r.rule_id} value={r.rule_id}>{t(r.name)}</option>)}
            </select>
          </label>
          <label className="a6-filter"><span>{t('Severity')}</span>
            <select data-testid="a6-cluster-filter-severity" value={fSeverity} onChange={(ev) => setFSeverity(ev.target.value)}>
              <option value="">{t('All severities')}</option>
              {SEVERITIES.map((s) => <option key={s} value={s}>{e(s)}</option>)}
            </select>
          </label>
          <label className="a6-filter"><span>{t('First alert from (UTC date)')}</span>
            <input type="date" data-testid="a6-cluster-filter-from" value={fFrom} onChange={(ev) => setFFrom(ev.target.value)} />
          </label>
          <label className="a6-filter"><span>{t('Last alert to (UTC date)')}</span>
            <input type="date" data-testid="a6-cluster-filter-to" value={fTo} onChange={(ev) => setFTo(ev.target.value)} />
          </label>
          <label className="a6-filter"><span>{t('Sort')}</span>
            <select data-testid="a6-cluster-sort" value={fSort} onChange={(ev) => setFSort(ev.target.value)}>
              {SORT_OPTIONS.map((opt) => <option key={opt.value} value={opt.value}>{t(opt.key)}</option>)}
            </select>
          </label>
          <button type="button" className="rc-btn" data-testid="a6-cluster-filter-clear" onClick={clearFilters}>{t('Clear filters')}</button>
        </div>

        {error && <ErrorBox message={error} />}
        {loading && !clusters && <div className="empty-note">{t('Loading alert clusters…')}</div>}
        {clusters && items.length === 0 && (
          <div className="empty-note" data-testid="a6-clusters-empty">
            {Object.values(clusters.status_counts).some((n) => n > 0)
              ? t('No alert clusters match the current filters.')
              : t('No alert clusters exist for this enterprise yet. Configure or review cluster rules, then use “Evaluate Cluster Rules” to cluster existing alerts.')}
          </div>
        )}
        {items.length > 0 && (
          <div className="rc-table-wrap">
            <table className="rc-table" data-testid="a6-clusters-table">
              <thead><tr><th>{t('Cluster')}</th><th>{t('Status')}</th><th>{t('Rule')}</th><th>{t('Members')}</th><th>{t('Severity distribution')}</th><th>{t('Priority')}</th><th>{t('First alert')}</th><th>{t('Latest alert')}</th><th>{t('Case')}</th><th /></tr></thead>
              <tbody>
                {items.map((c) => (
                  <ClusterRow key={c.cluster_id} c={c} language={language} onOpen={() => setSelectedClusterId(c.cluster_id)} onOpenCase={onOpenCase} />
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="a6-cls-pagination">
          <button type="button" className="rc-btn" data-testid="a6-cluster-page-prev" onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page <= 0}><ChevronLeft size={12} /> {t('Previous')}</button>
          <span className="muted rc-foot" data-testid="a6-cluster-page-info">{t('Page {page} of {pages} · {total} cluster(s)', { page: page + 1, pages: totalPages, total })}</span>
          <button type="button" className="rc-btn" data-testid="a6-cluster-page-next" onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))} disabled={!clusters?.has_more}>{t('Next')} <ChevronRight size={12} /></button>
        </div>
      </Section>
    </div>
  )
}

function ClusterRow({ c, language, onOpen, onOpenCase }: {
  c: A6AlertClusterSummary
  language: A6Language
  onOpen: () => void
  onOpenCase?: (caseId: string) => void
}) {
  const { t } = useA6()
  return (
    <tr data-testid={`a6-cluster-row-${c.cluster_id}`} className="ep-click-table-row" onClick={onOpen}>
      <td>
        <b>{c.cluster_id}</b>
        <div className="muted rc-foot">{t('{rule} · {group}', { rule: t(c.rule_name), group: c.group_key })}</div>
        <div className="muted rc-foot">{t('Window {start} → {end} (UTC)', { start: fmtUtc(c.time_bucket_start, language), end: fmtUtc(c.time_bucket_end, language) })}</div>
      </td>
      <td><ClusterStatusChip status={c.status} /></td>
      <td>{t(c.rule_name)}<div className="muted rc-foot"><code>{c.rule_id}</code></div></td>
      <td><b>{c.member_count}</b></td>
      <td><SeverityBars dist={c.severity_distribution} /></td>
      <td>{c.priority_summary.highest_priority ? <PriorityChip priority={c.priority_summary.highest_priority} /> : '—'}</td>
      <td>{fmtUtc(c.first_alert_at, language)}</td>
      <td>{fmtUtc(c.latest_alert_at, language)}</td>
      <td>
        {c.associated_case_id ? (
          <span className="a6-cls-case-cell">
            <code>{c.associated_case_id}</code>
            {c.associated_case_status && <StatusChip status={c.associated_case_status} />}
            {onOpenCase && (
              <button type="button" className="rc-btn" data-testid={`a6-cluster-case-open-${c.cluster_id}`} onClick={(ev) => { ev.stopPropagation(); onOpenCase(c.associated_case_id as string) }}>{t('Open case')}</button>
            )}
          </span>
        ) : <span className="muted">—</span>}
      </td>
      <td>
        <button type="button" className="rc-btn" data-testid={`a6-cluster-open-${c.cluster_id}`} onClick={(ev) => { ev.stopPropagation(); onOpen() }}>{t('Inspect')}</button>
      </td>
    </tr>
  )
}

function ClusterDetail({ clusterId, onBack, onOpenCluster, onChanged, onOpenCase, onOpenAlert }: {
  clusterId: string
  onBack: () => void
  onOpenCluster?: (clusterId: string) => void
  onChanged: () => void
  onOpenCase?: (caseId: string) => void
  onOpenAlert?: (alertId: string) => void
}) {
  const { t, e, language } = useA6()
  const [detailTick, setDetailTick] = useState(0)
  const { data: detail, loading, error } = useLoader<A6AlertClusterDetail>(
    () => agent6Api.clusterDetail(clusterId), [clusterId, detailTick],
  )
  const [selectedMemberId, setSelectedMemberId] = useState<string | null>(null)
  const [showEscalation, setShowEscalation] = useState(false)
  const [escalationKey, setEscalationKey] = useState('')
  const [selectedAlertIds, setSelectedAlertIds] = useState<string[]>([])
  const [escReason, setEscReason] = useState('')
  const [escTitle, setEscTitle] = useState('')
  const [escAssignee, setEscAssignee] = useState('')
  const [escActor, setEscActor] = useState('')
  const [escBusy, setEscBusy] = useState(false)
  const [escErr, setEscErr] = useState('')
  const [escResult, setEscResult] = useState<A6ClusterEscalationResult | null>(null)
  const [closeForm, setCloseForm] = useState(false)
  const [closeReason, setCloseReason] = useState('')
  const [closeErr, setCloseErr] = useState('')
  const [closeBusy, setCloseBusy] = useState(false)

  const reloadAll = () => { setDetailTick((x) => x + 1); onChanged() }

  const memberById = useMemo(() => {
    const map: Record<string, A6AlertClusterMember> = {}
    for (const m of detail?.members ?? []) map[m.alert_id] = m
    return map
  }, [detail])

  const selectedMember = selectedMemberId ? memberById[selectedMemberId] ?? null : null
  const ca = detail?.case_association
  const escalated = Boolean(ca?.escalated)
  const closed = detail?.status === 'CLOSED'
  const canClose = Boolean(detail && !closed && (
    detail.status === 'OPEN' || detail.status === 'ACTIVE'
    || (detail.status === 'ESCALATED' && (ca?.case_status === 'COMPLETED' || ca?.case_status === 'CANCELLED'))
  ))
  const canEscalate = Boolean(detail && !escalated && (detail.status === 'OPEN' || detail.status === 'ACTIVE'))
  const hasFailedAttempt = Boolean(ca?.latest_attempt && ca.latest_attempt.outcome === 'FAILED')

  const openEscalation = () => {
    if (!detail) return
    setEscErr(''); setEscResult(null); setEscReason(''); setEscTitle(''); setEscAssignee(''); setEscActor('')
    setSelectedAlertIds(detail.members.filter((m) => !m.alert_missing).map((m) => m.alert_id))
    setEscalationKey(newIdempotencyKey(clusterId))
    setShowEscalation(true)
  }
  const closeEscalation = () => {
    if (escBusy) return
    setShowEscalation(false); setEscalationKey(''); setEscErr('')
  }
  const toggleSelectedAlert = (aid: string) => setSelectedAlertIds((prev) => prev.includes(aid) ? prev.filter((x) => x !== aid) : [...prev, aid])

  const submitEscalation = async () => {
    if (!detail || escBusy) return
    setEscErr('')
    if (!escReason.trim()) { setEscErr(t('Escalation reason is required.')); return }
    const orderedSelected = detail.members.map((m) => m.alert_id).filter((aid) => selectedAlertIds.includes(aid))
    if (!orderedSelected.length) { setEscErr(t('Select at least one member alert to include in the investigation case.')); return }
    setEscBusy(true)
    try {
      const body: Record<string, unknown> = {
        reason: escReason.trim(), alert_ids: orderedSelected, idempotency_key: escalationKey,
        ...(escTitle.trim() ? { title: escTitle.trim() } : {}),
        ...(escAssignee.trim() ? { assigned_to: escAssignee.trim() } : {}),
        ...(escActor.trim() ? { actor: escActor.trim() } : {}),
      }
      const res = await agent6Api.escalateCluster(clusterId, body)
      setEscResult(res)
      setShowEscalation(false)
      setEscalationKey('')
      reloadAll()
    } catch (error) {
      const raw = error instanceof Error ? error.message : String(error)
      if (/already escalated|already have an active investigation case/i.test(raw)) {
        setEscErr(t('Escalation conflict: {error}', { error: raw }))
        setDetailTick((x) => x + 1)
        onChanged()
      } else {
        setEscErr(t('Escalation failed: {error}', { error: raw }))
      }
    } finally { setEscBusy(false) }
  }

  const confirmClose = async () => {
    if (closeBusy) return
    setCloseErr(''); setCloseBusy(true)
    try {
      await agent6Api.closeCluster(clusterId, { reason: closeReason.trim() || null, actor: null })
      setCloseForm(false); setCloseReason('')
      reloadAll()
    } catch (error) { setCloseErr(error instanceof Error ? error.message : String(error)) } finally { setCloseBusy(false) }
  }

  if (loading && !detail) return <div className="empty-note">{t('Loading alert cluster…')}</div>
  if (error && !detail) return <div><ErrorBox message={error} /><button type="button" className="rc-btn" onClick={onBack}><ArrowLeft size={12} /> {t('Back to clusters')}</button></div>
  if (!detail) return null

  const primarySelectedId = detail.members.map((m) => m.alert_id).filter((aid) => selectedAlertIds.includes(aid))[0] ?? null
  const ruleFingerprint = detail.rule.rule_fingerprint || detail.explainability.matched_rule.rule_fingerprint || ''
  const ruleVersionShort = ruleFingerprint ? ruleFingerprint.slice(0, 8) : '—'
  const currentRule = detail.rule.current_rule ?? null
  const currentVersionShort = currentRule?.rule_fingerprint ? currentRule.rule_fingerprint.slice(0, 8) : '—'
  const ruleChanged = Boolean(detail.rule.rule_changed_since_creation ?? detail.explainability.matched_rule.rule_changed_since_creation)

  return (
    <div className="a6-cls" data-testid="a6-cluster-detail">
      <div className="a6-cls-toolbar">
        <div>
          <button type="button" className="rc-btn" data-testid="a6-cluster-back" onClick={onBack}><ArrowLeft size={12} /> {t('Back to clusters')}</button>
          <div className="a6-chip-row a6-cls-title-row">
            <h3>{t('Alert Cluster {id}', { id: detail.cluster_id })}</h3>
            <ClusterStatusChip status={detail.status} testId="a6-cluster-status" />
            <span className="rc-chip muted">{detail.entity_label} · <code>{detail.entity_id}</code></span>
            <span className="rc-chip info">{t('{n} member alert(s)', { n: detail.member_count })}</span>
            <span className="rc-chip muted">{t('Rule')}: <code>{detail.rule.rule_id}</code></span>
          </div>
          <p className="muted rc-foot">{t('Cluster title: {title}', { title: detail.cluster.title || detail.group_key })}</p>
        </div>
        <div className="mon-actions">
          <button type="button" className="rc-btn" data-testid="a6-cluster-detail-refresh" onClick={reloadAll} disabled={loading}><RefreshCw size={12} /> {t('Refresh')}</button>
          {canEscalate && (
            <button type="button" className="rc-btn primary" data-testid="a6-cluster-escalate-open" onClick={openEscalation}><ShieldAlert size={12} /> {t('Escalate to Investigation Case')}</button>
          )}
          {escalated && ca?.case_id && onOpenCase && (
            <button type="button" className="rc-btn primary" data-testid="a6-cluster-open-case" onClick={() => onOpenCase(ca.case_id as string)}><ExternalLink size={12} /> {t('Open case {id}', { id: ca.case_id })}</button>
          )}
          {canClose && (
            <button type="button" className="rc-btn" data-testid="a6-cluster-close" onClick={() => { setCloseForm(true); setCloseErr(''); setCloseReason('') }}>{t('Close cluster')}</button>
          )}
        </div>
      </div>

      {error && detail && <ErrorBox message={error} />}
      {escResult && (
        <Notice tone="info" testId="a6-escalation-success">
          <b>{t('Investigation case created from cluster: {case}', { case: escResult.case_id ?? '—' })}</b>
          <div className="a6-chip-row">
            {escResult.case && <StatusChip status={escResult.case.status} testId="a6-escalation-success-case-status" />}
            <span className="rc-chip muted">{t('Escalated at {at} (UTC)', { at: fmtUtc(escResult.escalation.escalated_at, language) })}</span>
            <span className="rc-chip muted">{t('{n} selected alert(s)', { n: escResult.selected_alert_count })}</span>
            {escResult.idempotent_replay && <span className="rc-chip warn">{t('Existing escalation returned (idempotent replay)')}</span>}
          </div>
          {escResult.case_id && onOpenCase && (
            <div className="mon-actions a6-actions-row">
              <button type="button" className="rc-btn primary" data-testid="a6-escalation-open-case" onClick={() => onOpenCase(escResult.case_id as string)}><ExternalLink size={12} /> {t('Open investigation case')}</button>
            </div>
          )}
        </Notice>
      )}

      {closeForm && (
        <div className="a6-cls-close-form" data-testid="a6-cluster-close-form">
          <b>{t('Close cluster {id}?', { id: detail.cluster_id })}</b>
          <p className="muted rc-foot">{t('Closed clusters are frozen: they accept no new members and cannot be escalated. New alerts in the same rule/time bucket create a follow-on cluster instead. This does not modify any original alert.')}</p>
          <Field label={t('Close reason (optional)')} wide>
            <input data-testid="a6-cluster-close-reason" value={closeReason} onChange={(ev) => setCloseReason(ev.target.value)} />
          </Field>
          {closeErr && <ErrorBox message={closeErr} />}
          <div className="mon-actions">
            <button type="button" className="rc-btn primary" data-testid="a6-cluster-close-confirm" onClick={confirmClose} disabled={closeBusy}>{closeBusy ? t('Closing…') : t('Confirm close')}</button>
            <button type="button" className="rc-btn" data-testid="a6-cluster-close-cancel" onClick={() => setCloseForm(false)} disabled={closeBusy}>{t('Cancel')}</button>
          </div>
        </div>
      )}

      {hasFailedAttempt && !escalated && ca?.latest_attempt && (
        <Notice tone="warn" testId="a6-cluster-last-failure">
          <b>{t('Last escalation attempt failed.')}</b>{' '}
          <span className="muted rc-foot">{fmtUtc(ca.latest_attempt.created_at, language)} · {ca.latest_attempt.failure_reason ?? ''}</span>
        </Notice>
      )}

      <Section title={t('Cluster Overview')} testId="a6-cluster-overview">
        <div className="a6-kpi-grid a6-kpi-grid-4">
          <div className="rc-kpi"><small>{t('Enterprise')}</small><b>{detail.entity_label}</b><span className="a6-kpi-hint"><code>{detail.entity_id}</code></span></div>
          <div className="rc-kpi"><small>{t('Matched rule')}</small><b>{t(detail.rule.rule_name)}</b><span className="a6-kpi-hint"><code>{detail.rule.rule_id}</code> · <span data-testid="a6-cluster-rule-version-kpi">{t('Config version {v}', { v: ruleVersionShort })}</span></span></div>
          <div className="rc-kpi"><small>{t('Member alerts')}</small><b>{detail.member_count}</b><span className="a6-kpi-hint">{t('Original alerts are preserved')}</span></div>
          <div className="rc-kpi"><small>{t('Highest priority')}</small><b>{detail.priority_summary.highest_priority ? <PriorityChip priority={detail.priority_summary.highest_priority} /> : '—'}</b><span className="a6-kpi-hint">{PRIORITY_COUNTS_TEXT(t, detail.priority_summary.counts)}</span></div>
        </div>
        <div className="a6-cls-overview-grid">
          <div>
            <b className="a6-block-title">{t('Shared matching fields')}</b>
            <div className="a6-chip-row" data-testid="a6-cluster-shared-fields">
              {Object.entries(detail.matching_values).map(([field, values]) => (
                <span key={field} className="rc-chip info" data-field={field}>{groupLabel(t, field)}: {values.join(', ')}</span>
              ))}
            </div>
          </div>
          <div>
            <b className="a6-block-title">{t('Time window (UTC)')}</b>
            <p className="muted rc-foot" data-testid="a6-cluster-window">{t('{h} hour(s) · {start} → {end}', { h: detail.time_window.hours, start: fmtUtc(detail.time_window.start, language), end: fmtUtc(detail.time_window.end, language) })} (UTC)</p>
          </div>
          <div>
            <b className="a6-block-title">{t('Severity distribution')}</b>
            <SeverityBars dist={detail.severity_distribution} />
          </div>
          <div>
            <b className="a6-block-title">{t('Cluster metadata')}</b>
            <dl className="a6-cls-kv">
              <div><dt>{t('First alert')}</dt><dd>{fmtUtc(detail.cluster.first_alert_at, language)}</dd></div>
              <div><dt>{t('Latest alert')}</dt><dd>{fmtUtc(detail.cluster.latest_alert_at, language)}</dd></div>
              <div><dt>{t('Created')}</dt><dd>{fmtUtc(detail.cluster.created_at, language)}</dd></div>
              <div><dt>{t('Updated')}</dt><dd>{fmtUtc(detail.cluster.updated_at, language)}</dd></div>
              <div><dt>{t('Dedupe key')}</dt><dd><code>{detail.dedupe_key}</code></dd></div>
              {detail.previous_cluster_id && (
                <div>
                  <dt>{t('Follow-on of cluster')}</dt>
                  <dd>
                    {onOpenCluster ? (
                      <button type="button" className="a6-link-btn" data-testid="a6-cluster-previous-open" onClick={() => onOpenCluster(detail.previous_cluster_id as string)}><code>{detail.previous_cluster_id}</code></button>
                    ) : <code>{detail.previous_cluster_id}</code>}
                  </dd>
                </div>
              )}
            </dl>
          </div>
        </div>
        <p className="muted rc-foot" data-testid="a6-cluster-basis">{t(detail.basis)}</p>
      </Section>

      <Section title={t('Matching Explanation & Explainability')} testId="a6-cluster-explainability">
        <div className="a6-cls-explain" data-testid="a6-cluster-explanation">
          <b>{t('Why these alerts are in the same cluster')}</b>
          <p>{t('All member alerts satisfy rule {rule}, share identical group-by values ({fields}), use validated same-enterprise references, and were created inside the UTC time window {start} → {end}. Membership is stored and explainable per alert; no AI or causal inference is used.', {
            rule: detail.rule.rule_id, fields: formatFields(t, detail.matching_values),
            start: fmtUtc(detail.time_window.start, language), end: fmtUtc(detail.time_window.end, language),
          })}</p>
          <div className="a6-chip-row">
            <span className="rc-chip ok">{t('Rule-based deterministic clustering')}</span>
            <span className="rc-chip muted">{t('No LLM used')}</span>
            <span className="rc-chip muted">{t('No causal claims')}</span>
            {detail.explainability.matched_rule.severity_filter?.length ? <span className="rc-chip warn">{t('Severity filter: {values}', { values: detail.explainability.matched_rule.severity_filter.map((s) => e(s)).join(', ') })}</span> : null}
            {Object.keys(detail.explainability.matched_rule.match_criteria || {}).length ? <span className="rc-chip muted">{t('Match criteria: {values}', { values: JSON.stringify(detail.explainability.matched_rule.match_criteria) })}</span> : null}
          </div>
          <div className="a6-chip-row" data-testid="a6-cluster-rule-version">
            <span className="rc-chip muted" data-testid="a6-cluster-rule-fingerprint">{t('Rule config version at cluster creation: {v}', { v: ruleVersionShort })}</span>
            {ruleChanged ? (
              <span className="rc-chip warn" data-testid="a6-cluster-rule-version-warning">
                {t('Current rule configuration differs (version {v}). New alerts matching it form a new cluster version instead of joining this cluster.', { v: currentVersionShort })}
              </span>
            ) : (
              <span className="rc-chip ok" data-testid="a6-cluster-rule-version-current">{t('Matches the current rule configuration')}</span>
            )}
          </div>
          {ruleChanged && (
            <p className="muted rc-foot" data-testid="a6-cluster-rule-version-detail">
              {t('Cluster creation snapshot: {snap}; current rule: {current}. This cluster keeps its creation-time rule snapshot and membership.', {
                snap: String(detail.rule.rule_snapshot?.name || detail.rule.rule_name || '—'),
                current: currentRule?.rule_name || '—',
              })}
            </p>
          )}
          <b className="a6-block-title">{t('Per-alert inclusion reasons')}</b>
          <ul className="a6-list" data-testid="a6-cluster-explain-members">
            {detail.explainability.memberships.map((m) => (
              <li key={m.alert_id} data-testid={`a6-cluster-explain-${m.alert_id}`}>
                <code>{m.alert_id}</code> · {t('joined {joined} · alert created {created}', { joined: fmtUtc(m.joined_at, language), created: fmtUtc(m.alert_created_at, language) })} · {formatFields(t, m.matched_fields)}
                {' · '}
                <span data-testid={`a6-cluster-explain-version-${m.alert_id}`}>
                  {t('rule version {v}', { v: m.rule_fingerprint ? m.rule_fingerprint.slice(0, 8) : '—' })}
                  {m.rule_version_matches_cluster === false ? ` (${t('differs from cluster snapshot')})` : ''}
                </span>
              </li>
            ))}
          </ul>
          <p className="muted rc-foot">{t(detail.explainability.basis)}</p>
        </div>
      </Section>

      <Section title={t('Cluster Relationship Graph')} testId="a6-cluster-graph-section"
        sub={t('Graph nodes are actual member alerts of this cluster; each edge represents a persisted cluster membership from the anchor alert and carries the matched rule/group fields. No inferred or decorative edges are added.')}>
        {detail.graph && detail.graph.nodes.length > 0 ? (
          <>
            <div className="a6-sim-legend" data-testid="a6-cluster-graph-legend">
              <span className="a6-sim-legend-item" aria-pressed="true">
                <span className="a6-sim-legend-line" style={{ borderTopColor: '#55d7b9', borderTopStyle: 'solid' }} />
                {t('Cluster membership')} · {detail.graph.edges.length} {t('edge(s)')}
              </span>
            </div>
            <SimilarAlertGraph
              graph={detail.graph}
              hiddenSignals={[]}
              selectedAlertId={selectedMemberId}
              onSelectAlert={(id) => setSelectedMemberId(id)}
              roleCaption={(node) => node.role === 'SOURCE' ? t('Cluster anchor alert') : t('Cluster member')}
            />
            <div className="a6-cls-graph-detail" data-testid="a6-cluster-graph-detail">
              {selectedMember ? (
                <>
                  <div className="a6-chip-row">
                    <b>{t(selectedMember.title || selectedMember.alert_id)}</b>
                    <code>{selectedMember.alert_id}</code>
                    <LevelChip level={selectedMember.severity} />
                    <StatusChip status={selectedMember.status} />
                    <PriorityChip priority={selectedMember.priority} />
                  </div>
                  <span className="muted rc-foot">{t('Matched: {fields}', { fields: formatFields(t, selectedMember.matched_fields) })} · {t('Joined {date}', { date: fmtUtc(selectedMember.joined_at, language) })}</span>
                  {onOpenAlert && (
                    <div className="mon-actions">
                      <button type="button" className="rc-btn primary" data-testid="a6-cluster-graph-open-alert" onClick={() => onOpenAlert(selectedMember.alert_id)}><ExternalLink size={12} /> {t('Open alert detail')}</button>
                    </div>
                  )}
                </>
              ) : (
                <span className="muted a6-sim-hint">{t('Click a node in the cluster graph to inspect the member alert and its inclusion reason.')}</span>
              )}
            </div>
          </>
        ) : <div className="empty-note" data-testid="a6-cluster-graph-empty">{t('No present member alerts to display in the graph.')}</div>}
      </Section>

      <Section title={t('Member Alerts ({n})', { n: detail.members.length })} testId="a6-cluster-members"
        sub={t('Every member is an original Agent 6 alert. Clustering never deletes alerts or modifies their lifecycle, risk scores or evidence. Click an alert to open its existing detail drawer.')}>
        <div className="rc-table-wrap">
          <table className="rc-table" data-testid="a6-cluster-members-table">
            <thead><tr><th>{t('Alert')}</th><th>{t('Severity')}</th><th>{t('Priority')}</th><th>{t('Status')}</th><th>{t('Created (UTC)')}</th><th>{t('Joined membership (UTC)')}</th><th>{t('Why included')}</th><th /></tr></thead>
            <tbody>
              {detail.members.map((m) => (
                <tr key={m.alert_id} data-testid={`a6-cluster-member-row-${m.alert_id}`} className={selectedMemberId === m.alert_id ? 'm04-row-active' : ''}>
                  <td>
                    <b>{t(m.title || m.alert_id)}</b>
                    <div className="muted rc-foot"><code>{m.alert_id}</code>{m.alert_missing && <span className="rc-chip err"> {t('Alert record missing')}</span>}</div>
                  </td>
                  <td>{m.severity ? <LevelChip level={m.severity} /> : '—'}</td>
                  <td>{m.priority ? <PriorityChip priority={m.priority} /> : '—'}</td>
                  <td>{m.status ? <StatusChip status={m.status} /> : '—'}</td>
                  <td>{fmtUtc(m.alert_created_at, language)}</td>
                  <td>{fmtUtc(m.joined_at, language)}</td>
                  <td>
                    <span className="a6-cls-matched">{formatFields(t, m.matched_fields)}</span>
                    <div className="muted rc-foot">{t('Rule {rule} · matched {n} group-by field(s)', { rule: m.rule_id, n: Object.keys(m.matched_fields || {}).length })}</div>
                  </td>
                  <td>
                    <div className="mon-actions">
                      <button type="button" className="rc-btn" data-testid={`a6-cluster-member-select-${m.alert_id}`} onClick={() => setSelectedMemberId(m.alert_id)}>{t('Inspect')}</button>
                      {onOpenAlert && (
                        <button type="button" className="rc-btn" data-testid={`a6-cluster-member-open-${m.alert_id}`} onClick={() => onOpenAlert(m.alert_id)}><ExternalLink size={12} /> {t('Open alert')}</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title={t('Cluster Timeline')} testId="a6-cluster-timeline">
        {detail.timeline.length === 0 ? <p className="muted">{t('No timeline events recorded.')}</p> : (
          <ol className="a6-timeline" data-testid="a6-cluster-timeline-list">
            {detail.timeline.map((ev, i) => (
              <li key={`${ev.event_type}-${ev.at}-${i}`} data-event-type={ev.event_type} data-testid={`a6-cluster-timeline-${ev.event_type}`}>
                <div>
                  <b>{t(TIMELINE_LABEL_KEYS[ev.event_type] || ev.event_type)}</b>
                  <span className="muted"> · {fmtUtc(ev.at, language)}</span>
                  <div className="muted rc-foot">
                    {ev.event_type === 'ALERT_JOINED' && <>{t('Alert {id} joined the cluster · matched {fields}', { id: ev.alert_id ?? '—', fields: formatFields(t, ev.matched_fields) })}</>}
                    {ev.event_type === 'CLUSTER_CREATED' && <>{t('Rule {rule} · cluster {id}', { rule: `${ev.rule_name ? t(ev.rule_name) : ''}${ev.rule_id ? ` (${ev.rule_id})` : ''}` || '—', id: ev.cluster_id || '—' })}</>}
                    {ev.event_type === 'CLUSTER_ESCALATED' && <>{t('Investigation case {case} created · {n} selected alert(s)', { case: ev.case_id ?? '—', n: (ev.selected_alert_ids || []).length })}</>}
                    {ev.event_type === 'CLUSTER_CLOSED' && <>{ev.reason ? t('Close reason: {reason}', { reason: ev.reason }) : t('Cluster closed')}</>}
                    {ev.actor ? ` · ${t('actor: {actor}', { actor: ev.actor })}` : ''}
                  </div>
                </div>
              </li>
            ))}
          </ol>
        )}
      </Section>

      <Section title={t('Case Association & Escalation')} testId="a6-cluster-case-association">
        {!escalated ? (
          <>
            <div className="empty-note" data-testid="a6-cluster-not-escalated">{t('This cluster has not been escalated to an investigation case. Escalation requires explicit human confirmation; clustering itself never creates cases or changes alert status.')}</div>
            <div className="mon-actions a6-actions-row">
              {canEscalate && <button type="button" className="rc-btn primary" data-testid="a6-cluster-escalate-open-2" onClick={openEscalation}><ShieldAlert size={12} /> {t('Escalate to Investigation Case')}</button>}
            </div>
          </>
        ) : (
          <div className="a6-cls-case-panel" data-testid="a6-cluster-escalated">
            <div className="a6-chip-row">
              <span className="rc-chip ok">{t('Escalated')}</span>
              <code>{ca?.case_id}</code>
              {ca?.case_status && <StatusChip status={ca.case_status} testId="a6-cluster-case-status" />}
              <span className="rc-chip muted">{t('Escalated at {at} (UTC)', { at: fmtUtc(ca?.escalated_at, language) })}</span>
              <span className="rc-chip muted">{t('{n} selected alert(s)', { n: ca?.selected_alert_count ?? 0 })}</span>
            </div>
            <dl className="a6-cls-kv">
              <div><dt>{t('Investigation case')}</dt><dd><code>{ca?.case_id}</code>{ca?.case_title ? ` · ${t(ca.case_title)}` : ''}</dd></div>
              <div><dt>{t('Reason')}</dt><dd>{ca?.reason ?? '—'}</dd></div>
              <div><dt>{t('Actor')}</dt><dd>{ca?.actor ?? t('Not recorded')}</dd></div>
              <div><dt>{t('Idempotency reference')}</dt><dd><code>{ca?.idempotency_key}</code></dd></div>
              <div><dt>{t('Rule')}</dt><dd><code>{ca?.rule_id ?? detail.rule.rule_id}</code></dd></div>
              <div><dt>{t('Selected alert IDs')}</dt><dd><code>{(ca?.selected_alert_ids || []).join(', ') || '—'}</code></dd></div>
              {ca?.case_assigned_to && <div><dt>{t('Assigned to')}</dt><dd>{ca.case_assigned_to}</dd></div>}
              {ca?.case_due_date && <div><dt>{t('Due date')}</dt><dd>{ca.case_due_date}</dd></div>}
              {ca?.case_outcome && <div><dt>{t('Case outcome')}</dt><dd>{e(ca.case_outcome)}</dd></div>}
            </dl>
            <b className="a6-block-title">{t('Cluster member snapshot at escalation ({n})', { n: (ca?.cluster_member_snapshot || []).length })}</b>
            <div className="rc-table-wrap">
              <table className="rc-table" data-testid="a6-cluster-escalation-snapshot">
                <thead><tr><th>{t('Alert')}</th><th>{t('Severity')}</th><th>{t('Priority')}</th><th>{t('Status at escalation')}</th><th>{t('Selected')}</th><th>{t('Matched')}</th></tr></thead>
                <tbody>
                  {(ca?.cluster_member_snapshot || []).map((m) => (
                    <tr key={m.alert_id} data-testid={`a6-cluster-snapshot-row-${m.alert_id}`}>
                      <td><b>{t(m.title || m.alert_id)}</b><div className="muted rc-foot"><code>{m.alert_id}</code></div></td>
                      <td>{m.severity ? <LevelChip level={m.severity} /> : '—'}</td>
                      <td>{m.priority ? <PriorityChip priority={m.priority} /> : '—'}</td>
                      <td>{m.status ? <StatusChip status={m.status} /> : '—'}</td>
                      <td>{(ca?.selected_alert_ids || []).includes(m.alert_id) ? <span className="rc-chip ok">{t('Selected')}</span> : <span className="muted">—</span>}</td>
                      <td>{formatFields(t, m.matched_fields)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <b className="a6-block-title">{t('Source evidence references')}</b>
            <div className="a6-chip-row" data-testid="a6-cluster-source-refs">
              {Object.entries(ca?.source_evidence_refs || {}).map(([key, val]) => (
                Array.isArray(val) && val.length ? <span key={key} className="rc-chip muted">{key}: {val.join(', ')}</span> : null
              ))}
            </div>
            <div className="mon-actions a6-actions-row">
              {ca?.case_id && onOpenCase && <button type="button" className="rc-btn primary" data-testid="a6-cluster-open-case-2" onClick={() => onOpenCase(ca.case_id as string)}><ExternalLink size={12} /> {t('Open investigation case')}</button>}
            </div>
          </div>
        )}
      </Section>

      {showEscalation && (
        <div className="a6-cls-modal-overlay" data-testid="a6-cluster-escalation-overlay" onMouseDown={(ev) => { if (ev.target === ev.currentTarget) closeEscalation() }}>
          <div className="a6-cls-modal" data-testid="a6-cluster-escalation-dialog" role="dialog" aria-modal="true" aria-label={t('Escalate to Investigation Case')}>
            <div className="a6-cls-form-head">
              <b>{t('Escalate to Investigation Case')}</b>
              <button type="button" className="rc-btn" data-testid="a6-escalation-cancel-x" onClick={closeEscalation} disabled={escBusy}><X size={12} /> {t('Close')}</button>
            </div>
            <p className="muted rc-foot">{t('Confirming creates one Investigation Case through the existing Module 06 lifecycle. The first selected member alert (earliest joined) becomes the case anchor alert; all selected alert IDs and the full member snapshot are recorded in the escalation audit trail. Duplicate submissions with the same idempotency reference return the existing case and never create a second case.')}</p>
            <b className="a6-block-title">{t('Select member alerts to include ({n} selected)', { n: selectedAlertIds.length })}</b>
            <div className="a6-chip-row a6-cls-modal-actions">
              <button type="button" className="rc-btn" data-testid="a6-escalation-select-all" onClick={() => setSelectedAlertIds(detail.members.filter((m) => !m.alert_missing).map((m) => m.alert_id))}>{t('Select all')}</button>
              <button type="button" className="rc-btn" data-testid="a6-escalation-select-none" onClick={() => setSelectedAlertIds([])}>{t('Clear selection')}</button>
              {primarySelectedId && <span className="rc-chip info">{t('Primary (anchor) alert: {id}', { id: primarySelectedId })}</span>}
            </div>
            <ul className="a6-cls-select-list" data-testid="a6-escalation-alert-list">
              {detail.members.map((m) => (
                <li key={m.alert_id}>
                  <label className="a6-check">
                    <input type="checkbox" data-testid={`a6-escalation-alert-${m.alert_id}`} checked={selectedAlertIds.includes(m.alert_id)} disabled={m.alert_missing} onChange={() => toggleSelectedAlert(m.alert_id)} />
                    <span><b>{t(m.title || m.alert_id)}</b> <code>{m.alert_id}</code></span>
                  </label>
                  <div className="a6-chip-row">
                    {m.severity ? <LevelChip level={m.severity} /> : null}
                    {m.status ? <StatusChip status={m.status} /> : null}
                    {m.priority ? <PriorityChip priority={m.priority} /> : null}
                    <span className="muted rc-foot">{formatFields(t, m.matched_fields)}</span>
                  </div>
                </li>
              ))}
            </ul>
            <div className="a6-form-grid">
              <Field label={t('Escalation reason (required)')} wide>
                <textarea rows={2} data-testid="a6-escalation-reason" value={escReason} onChange={(ev) => setEscReason(ev.target.value)} placeholder={t('Why should this cluster become an investigation case?')} />
              </Field>
              <Field label={t('Case title (optional)')} wide>
                <input data-testid="a6-escalation-title" value={escTitle} onChange={(ev) => setEscTitle(ev.target.value)} placeholder={t('Defaults to “Investigation: alert cluster {id}”', { id: clusterId })} />
              </Field>
              <Field label={t('Assign to (optional)')}>
                <input data-testid="a6-escalation-assignee" value={escAssignee} onChange={(ev) => setEscAssignee(ev.target.value)} placeholder={t('e.g. officer@bank')} />
              </Field>
              <Field label={t('Acting operator / officer (optional)')}>
                <input data-testid="a6-escalation-actor" value={escActor} onChange={(ev) => setEscActor(ev.target.value)} placeholder={t('e.g. head.credit')} />
              </Field>
            </div>
            {escErr && <div data-testid="a6-escalation-error"><ErrorBox message={escErr} /></div>}
            {escBusy && <div className="empty-note" data-testid="a6-escalation-submitting">{t('Creating investigation case…')}</div>}
            <div className="mon-actions a6-actions-row">
              <button type="button" className="rc-btn primary" data-testid="a6-escalation-confirm" onClick={submitEscalation} disabled={escBusy}><ShieldAlert size={12} /> {escBusy ? t('Creating case…') : t('Confirm escalation')}</button>
              <button type="button" className="rc-btn" data-testid="a6-escalation-cancel" onClick={closeEscalation} disabled={escBusy}>{t('Cancel')}</button>
              <span className="muted rc-foot"><code>{escalationKey}</code></span>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function PRIORITY_COUNTS_TEXT(t: (key: string, vars?: Record<string, string | number>) => string, counts: Record<string, number>): string {
  const parts = ['P1', 'P2', 'P3', 'P4'].filter((p) => (counts?.[p] ?? 0) > 0).map((p) => `${p}: ${counts[p]}`)
  return parts.length ? parts.join(' · ') : t('No priorities recorded')
}
