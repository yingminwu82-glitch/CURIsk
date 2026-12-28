import { useMemo, useState } from 'react'
import { Play, RefreshCw, Save, X } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6ClusterBackfillResult, A6ClusterDryRunResult, A6ClusterRule } from './types/agent6'
import { useA6, type A6Language } from './i18n'
import { ErrorBox, Field, Notice, Section } from './shared'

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

export const GROUP_BY_LABEL_KEYS: Record<string, string> = {
  event_id: 'Linked event ID',
  evidence_id: 'Linked evidence ID',
  facility_id: 'Linked facility ID',
  impact_id: 'Impact assessment ID',
  assessment_snapshot_id: 'Assessment snapshot ID',
  trigger_rule_id: 'Alert trigger rule ID',
  trigger_rule_type: 'Alert trigger rule type',
  severity: 'Severity',
  priority: 'Priority',
  impact_level: 'Impact level',
  risk_dimension: 'Risk dimension',
}

const GROUP_BY_FIELDS = Object.keys(GROUP_BY_LABEL_KEYS)
const SEVERITIES = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']
const WINDOW_PRESETS = [1, 6, 24, 168]

interface RuleFormState {
  rule_id: string
  name: string
  description: string
  priority: string
  time_window_hours: string
  group_by: string[]
  severity_filter: string[]
  enabled: boolean
}

const EMPTY_FORM: RuleFormState = {
  rule_id: '', name: '', description: '', priority: '100', time_window_hours: '24',
  group_by: ['event_id'], severity_filter: [], enabled: true,
}

export default function ClusterRulesPanel({ entityId, rules, loading, reload, onClustersChanged }: {
  entityId: string
  rules: A6ClusterRule[]
  loading: boolean
  reload: () => void
  onClustersChanged: () => void
}) {
  const { t, e, language } = useA6()
  const [form, setForm] = useState<RuleFormState>(EMPTY_FORM)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [showForm, setShowForm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [dryRuns, setDryRuns] = useState<Record<string, A6ClusterDryRunResult>>({})
  const [backfillResult, setBackfillResult] = useState<A6ClusterBackfillResult | null>(null)

  const sorted = useMemo(
    () => [...rules].sort((a, b) => (a.priority - b.priority) || a.rule_id.localeCompare(b.rule_id)),
    [rules],
  )

  const resetForm = () => { setForm(EMPTY_FORM); setEditingId(null); setShowForm(false) }

  const startCreate = () => { setErr(''); setMsg(''); setBackfillResult(null); setEditingId(null); setForm(EMPTY_FORM); setShowForm(true) }
  const startEdit = (r: A6ClusterRule) => {
    setErr(''); setMsg(''); setBackfillResult(null); setEditingId(r.rule_id)
    setForm({
      rule_id: r.rule_id, name: r.name, description: r.description || '', priority: String(r.priority),
      time_window_hours: String(r.time_window_hours), group_by: [...(r.group_by || [])],
      severity_filter: [...(r.severity_filter || [])], enabled: Boolean(r.enabled),
    })
    setShowForm(true)
  }

  const toggleField = (field: string) => setForm((f) => ({
    ...f, group_by: f.group_by.includes(field) ? f.group_by.filter((x) => x !== field) : [...f.group_by, field],
  }))
  const toggleSeverity = (sev: string) => setForm((f) => ({
    ...f, severity_filter: f.severity_filter.includes(sev) ? f.severity_filter.filter((x) => x !== sev) : [...f.severity_filter, sev],
  }))

  const validateForm = (): string => {
    if (!form.name.trim()) return t('Rule name is required.')
    if (!form.group_by.length) return t('Select at least one group-by field.')
    if (form.group_by.length === 1 && form.group_by[0] === 'entity_id') return t('Grouping by enterprise alone is not allowed.')
    const win = Number(form.time_window_hours)
    if (!Number.isInteger(win) || win < 1 || win > 720) return t('Time window must be between 1 and 720 hours.')
    const prio = Number(form.priority)
    if (!Number.isInteger(prio) || prio < 1 || prio > 1000) return t('Priority must be between 1 and 1000.')
    return ''
  }

  const save = async () => {
    setErr(''); setMsg('')
    const validation = validateForm()
    if (validation) { setErr(validation); return }
    setBusy(true)
    try {
      const body: Record<string, unknown> = {
        name: form.name.trim(), description: form.description.trim(), enabled: form.enabled,
        priority: Number(form.priority), group_by: form.group_by,
        severity_filter: form.severity_filter, time_window_hours: Number(form.time_window_hours),
      }
      if (editingId) {
        await agent6Api.updateClusterRule(editingId, body)
        setMsg(t('Cluster rule {id} updated. Changes apply to future evaluations; existing clusters keep their rule snapshot, and new alerts matching the updated configuration form a new cluster version.', { id: editingId }))
      } else {
        if (form.rule_id.trim()) body.rule_id = form.rule_id.trim()
        const created = await agent6Api.createClusterRule(body)
        setMsg(t('Cluster rule {id} created.', { id: created.rule_id }))
      }
      resetForm()
      reload()
      onClustersChanged()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const toggleRule = async (r: A6ClusterRule) => {
    setErr(''); setMsg('')
    try {
      await agent6Api.updateClusterRule(r.rule_id, { enabled: !r.enabled })
      setMsg(t('Cluster rule {id} {state}.', { id: r.rule_id, state: t(r.enabled ? 'disabled' : 'enabled') }))
      reload()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) }
  }

  const dryRun = async (r: A6ClusterRule) => {
    setErr(''); setMsg(''); setBackfillResult(null)
    try {
      const res = await agent6Api.dryRunClusterRule(r.rule_id, { entity_id: entityId, limit: 50 })
      setDryRuns((prev) => ({ ...prev, [r.rule_id]: res }))
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) }
  }

  const backfill = async (r: A6ClusterRule) => {
    setErr(''); setMsg(''); setBackfillResult(null)
    try {
      const res = await agent6Api.backfillClusterRule(r.rule_id, { entity_id: entityId })
      setBackfillResult(res)
      setMsg(t('Backfill completed for {id}: {attached} alert(s) attached, {created} cluster(s) created.', { id: r.rule_id, attached: res.attached, created: res.clusters_created }))
      onClustersChanged()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) }
  }

  const groupLabel = (field: string): string => t(GROUP_BY_LABEL_KEYS[field] || field)

  return (
    <Section title={t('Cluster Rules ({n})', { n: rules.length })} testId="a6-cluster-rules"
      sub={t('Deterministic rule configuration stored in Agent 6. Group-by fields are whitelisted alert attributes; each rule uses fixed UTC time windows derived from alert creation time. Changes affect future evaluations only.')}
      actions={(
        <>
          <button type="button" className="rc-btn" data-testid="a6-crule-refresh" onClick={reload} disabled={loading}><RefreshCw size={12} /> {t('Refresh')}</button>
          <button type="button" className="rc-btn primary" data-testid="a6-crule-new" onClick={startCreate}><Play size={12} /> {t('New cluster rule')}</button>
        </>
      )}>
      {err && <ErrorBox message={err} />}
      {msg && <Notice tone="info" testId="a6-crule-msg">{msg}</Notice>}

      {showForm && (
        <div className="a6-cls-rule-form" data-testid="a6-crule-form">
          <div className="a6-cls-form-head">
            <b>{editingId ? t('Edit cluster rule {id}', { id: editingId }) : t('New cluster rule')}</b>
            <button type="button" className="rc-btn" onClick={resetForm}><X size={12} /> {t('Cancel')}</button>
          </div>
          <div className="a6-form-grid">
            {!editingId && (
              <Field label={t('Rule ID (optional, auto-generated if blank)')}>
                <input data-testid="a6-crule-id" value={form.rule_id} placeholder="a6-crule-…" onChange={(ev) => setForm((f) => ({ ...f, rule_id: ev.target.value }))} />
              </Field>
            )}
            <Field label={t('Rule name (required)')}>
              <input data-testid="a6-crule-name" value={form.name} onChange={(ev) => setForm((f) => ({ ...f, name: ev.target.value }))} />
            </Field>
            <Field label={t('Priority (lower evaluates first)')}>
              <input data-testid="a6-crule-priority" type="number" min={1} max={1000} value={form.priority} onChange={(ev) => setForm((f) => ({ ...f, priority: ev.target.value }))} />
            </Field>
            <Field label={t('Time window (hours, 1–720)')}>
              <input data-testid="a6-crule-window" type="number" min={1} max={720} value={form.time_window_hours} onChange={(ev) => setForm((f) => ({ ...f, time_window_hours: ev.target.value }))} />
            </Field>
            <Field label={t('Description')} wide>
              <input data-testid="a6-crule-description" value={form.description} onChange={(ev) => setForm((f) => ({ ...f, description: ev.target.value }))} />
            </Field>
          </div>
          <div className="a6-chip-row">
            {WINDOW_PRESETS.map((h) => (
              <button key={h} type="button" className={`rc-btn ${Number(form.time_window_hours) === h ? 'primary' : ''}`} data-testid={`a6-crule-window-preset-${h}`} onClick={() => setForm((f) => ({ ...f, time_window_hours: String(h) }))}>
                {t('{h}h', { h })}
              </button>
            ))}
          </div>
          <b className="a6-block-title">{t('Group-by fields (shared values define the cluster)')}</b>
          <div className="a6-cls-check-grid" data-testid="a6-crule-groupby">
            {GROUP_BY_FIELDS.map((field) => (
              <label key={field} className="a6-check">
                <input type="checkbox" data-testid={`a6-crule-field-${field}`} checked={form.group_by.includes(field)} onChange={() => toggleField(field)} />
                <span>{groupLabel(field)}</span>
              </label>
            ))}
          </div>
          <b className="a6-block-title">{t('Severity filter (optional)')}</b>
          <div className="a6-chip-row" data-testid="a6-crule-severity-filter">
            {SEVERITIES.map((sev) => (
              <label key={sev} className="a6-check">
                <input type="checkbox" data-testid={`a6-crule-sev-${sev}`} checked={form.severity_filter.includes(sev)} onChange={() => toggleSeverity(sev)} />
                <span>{e(sev)}</span>
              </label>
            ))}
          </div>
          <label className="a6-check">
            <input type="checkbox" data-testid="a6-crule-enabled" checked={form.enabled} onChange={(ev) => setForm((f) => ({ ...f, enabled: ev.target.checked }))} />
            <span>{t('Enabled (evaluated by cluster evaluation and backfill)')}</span>
          </label>
          <div className="mon-actions a6-actions-row">
            <button type="button" className="rc-btn primary" data-testid="a6-crule-save" onClick={save} disabled={busy}><Save size={12} /> {editingId ? t('Save changes') : t('Create rule')}</button>
            <button type="button" className="rc-btn" onClick={resetForm} disabled={busy}>{t('Cancel')}</button>
          </div>
        </div>
      )}

      {sorted.length === 0 ? <p className="muted">{t('No cluster rules configured.')}</p> : (
        <div className="rc-table-wrap">
          <table className="rc-table" data-testid="a6-cluster-rules-table">
            <thead><tr><th>{t('Rule')}</th><th>{t('Priority')}</th><th>{t('Group by')}</th><th>{t('Time window')}</th><th>{t('Severity filter')}</th><th>{t('Status')}</th><th /></tr></thead>
            <tbody>
              {sorted.map((r) => (
                <tr key={r.rule_id} data-testid={`a6-crule-row-${r.rule_id}`}>
                  <td>
                    <b>{t(r.name)}</b><br /><code>{r.rule_id}</code>
                    <div className="muted rc-foot" data-testid={`a6-crule-version-${r.rule_id}`}>
                      {t('Config version {v}', { v: r.rule_fingerprint ? r.rule_fingerprint.slice(0, 8) : '—' })}
                      {r.updated_at ? ` · ${t('Updated {at} (UTC)', { at: fmtUtc(r.updated_at, language) })}` : ''}
                    </div>
                    <div className="muted rc-foot">{t(r.description)}</div>
                  </td>
                  <td>{r.priority}</td>
                  <td>{r.group_by.map((f) => <span key={f} className="rc-chip info">{groupLabel(f)}</span>)}</td>
                  <td>{t('{h} hour(s) UTC', { h: r.time_window_hours })}</td>
                  <td>{r.severity_filter.length ? r.severity_filter.map((s) => <span key={s} className="rc-chip warn">{e(s)}</span>) : <span className="muted">—</span>}</td>
                  <td><span className={`rc-chip ${r.enabled ? 'ok' : 'muted'}`}>{t(r.enabled ? 'Enabled' : 'Disabled')}</span></td>
                  <td>
                    <div className="mon-actions">
                      <button type="button" className="rc-btn" data-testid={`a6-crule-toggle-${r.rule_id}`} onClick={() => void toggleRule(r)}>{r.enabled ? t('Disable') : t('Enable')}</button>
                      <button type="button" className="rc-btn" data-testid={`a6-crule-edit-${r.rule_id}`} onClick={() => startEdit(r)}>{t('Edit')}</button>
                      <button type="button" className="rc-btn" data-testid={`a6-crule-dryrun-${r.rule_id}`} onClick={() => void dryRun(r)}>{t('Dry run')}</button>
                      <button type="button" className="rc-btn" data-testid={`a6-crule-backfill-${r.rule_id}`} onClick={() => void backfill(r)} disabled={!r.enabled} title={!r.enabled ? t('Enable the rule before backfill') : undefined}>{t('Backfill')}</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {Object.values(dryRuns).map((dr) => (
        <div key={dr.rule_id} className="a6-cls-result" data-testid={`a6-crule-dryrun-result-${dr.rule_id}`}>
          <b>{t('Dry-run preview — {rule} (read-only, no clusters written)', { rule: dr.rule_name })}</b>
          <div className="a6-chip-row">
            <span className="rc-chip info">{t('Matched {n} alert(s)', { n: dr.total_matched })}</span>
            {dr.truncated && (
              <span className="rc-chip warn" data-testid={`a6-crule-dryrun-truncated-${dr.rule_id}`}>
                {t('Preview truncated: showing {returned} of {total} matched alert(s)', { returned: dr.returned_count, total: dr.total_matched })}
              </span>
            )}
            <span className="rc-chip ok">{t('Would create {n} cluster(s)', { n: dr.would_create_clusters })}</span>
            {dr.total_groups !== undefined && (
              <span className="rc-chip muted" data-testid={`a6-crule-dryrun-total-groups-${dr.rule_id}`}>{t('Total matched groups: {n}', { n: dr.total_groups })}</span>
            )}
            <span className="rc-chip muted">{t('Already clustered: {n}', { n: dr.already_clustered_count ?? dr.already_clustered_alert_ids.length })}</span>
            <span className="rc-chip muted">{t('Skipped: {n}', { n: dr.skipped_count ?? dr.skipped.length })}</span>
          </div>
          {dr.truncated && (
            <p className="muted rc-foot" data-testid={`a6-crule-dryrun-truncated-note-${dr.rule_id}`}>
              {t('Matched, skipped and group totals cover every candidate alert; alert IDs and groups below are limited to the preview limit of {limit}.', { limit: dr.limit })}
            </p>
          )}
          {dr.groups.length === 0 ? <p className="muted">{t('No alerts match this rule for the selected entity.')}</p> : (
            <ul className="a6-list">
              {dr.groups.map((g) => (
                <li key={g.dedupe_key} data-testid={`a6-crule-dryrun-group-${g.dedupe_key}`}>
                  <code>{g.group_key}</code> · {t('window {start} → {end} (UTC)', { start: g.time_bucket_start ?? '—', end: g.time_bucket_end ?? '—' })} · {t('{n} alert(s): {ids}', { n: g.alert_ids.length, ids: g.alert_ids.join(', ') })} · {g.would_create_cluster ? t('new cluster') : t('joins existing open cluster {id}', { id: g.existing_open_cluster_id ?? '—' })}
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
      {backfillResult && (
        <div className="a6-cls-result" data-testid="a6-crule-backfill-result">
          <b>{t('Backfill result — {rule}', { rule: backfillResult.rule_name })}</b>
          <div className="a6-chip-row">
            <span className="rc-chip ok">{t('Attached {n}', { n: backfillResult.attached })}</span>
            <span className="rc-chip info">{t('Clusters created {n}', { n: backfillResult.clusters_created })}</span>
            <span className="rc-chip muted">{t('Already clustered {n}', { n: backfillResult.skipped_already_in_cluster })}</span>
          </div>
        </div>
      )}
    </Section>
  )
}
