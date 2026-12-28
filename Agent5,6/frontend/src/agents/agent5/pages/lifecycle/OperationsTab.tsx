import { useCallback, useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type {
  ChangeEntity, ClaimMatchReviewComparison, ClaimMatchReviewDetail, ClaimMatchReviewListResponse, ClaimMatchReviewRecord,
  ClaimResolutionRecordView, ClaimSyncStatusResponse, ClaimSyncTask, InactiveClaimsResponse, OperationsOverviewResponse,
  PendingResolutionResponse, PendingVerificationResponse, PersistentClaimDetail,
} from '../../../../shared/types'
import { dimName, fmt, ts } from '../change/helpers'
import { ClaimStatusChip, NatureBadge } from '../evidence/shared'
import { BasisChip, Chip, ChangeTypeChips, EvSnapshotChip, LifecycleChip, RESOLUTION_TYPE_LABELS, ResolutionStatusChip, SmallStat } from './shared'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

type ProvIntent = { entityId: string; assessmentId?: string; evidenceId?: string }

// ============================================================ small chips
export function SyncStatusChip({ status }: { status: string }) {
  const cls = status === 'COMPLETED' ? 'ok' : status === 'FAILED' ? 'err' : status === 'PROCESSING' ? 'info' : 'warn'
  return <span className={`rc-chip ${cls}`}>{status}</span>
}

export function ReviewStatusChip({ status }: { status: string }) {
  const { t } = useTranslation()
  const map: Record<string, { label: string; cls: string }> = {
    PENDING_REVIEW: { label: t('Pending review'), cls: 'warn' },
    CONFIRMED_MATCH: { label: t('Confirmed match'), cls: 'ok' },
    KEPT_SEPARATE: { label: t('Kept separate'), cls: 'muted' },
  }
  const m = map[status] ?? { label: status, cls: 'muted' }
  return <span className={`rc-chip ${m.cls}`} title={status}>{m.label}</span>
}

export function MatchResultChip({ result }: { result: string }) {
  const { t } = useTranslation()
  if (result === 'POSSIBLE_MATCH') return <Chip text={t('Possible match')} color="#8ad1f0" bg="rgba(120,180,220,.14)" title={t("POSSIBLE_MATCH")} />
  if (result === 'UNCERTAIN') return <Chip text={t('Uncertain')} color="#c4b1ff" bg="rgba(196,177,255,.14)" title={t("UNCERTAIN")} />
  return <Chip text={result} color="#9fb3ca" bg="rgba(159,179,202,.12)" title={result} />
}

// ============================================================ Operations Dashboard
export function OperationsTab({ entityId, scope, setScope, onOpenClaim, onOpenProvenance, onGoMatchReview, reloadToken, onChanged, focusSection }: {
  entityId: string
  scope: 'all' | 'entity'
  setScope: (s: 'all' | 'entity') => void
  onOpenClaim: (id: string) => void
  onOpenProvenance?: (i: ProvIntent) => void
  onGoMatchReview: (reviewId?: string) => void
  reloadToken: number
  onChanged: () => void
  focusSection?: string
}) {
  const { t } = useTranslation()
  const scopeId = scope === 'entity' ? entityId : undefined
  const [tick, setTick] = useState(0)
  const [ov, setOv] = useState<OperationsOverviewResponse | null>(null)
  const [pv, setPv] = useState<PendingVerificationResponse | null>(null)
  const [pr, setPr] = useState<PendingResolutionResponse | null>(null)
  const [inact, setInact] = useState<InactiveClaimsResponse | null>(null)
  const [sync, setSync] = useState<ClaimSyncStatusResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')
  const [notice, setNotice] = useState('')
  const [retrying, setRetrying] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true); setErr(''); setNotice('')
    Promise.all([
      api.claimOperationsOverview(scopeId), api.claimPendingVerification(scopeId), api.claimPendingResolution(scopeId),
      api.claimInactiveClaims(scopeId), api.claimSyncStatus(scopeId),
    ]).then(([o, v, r, i, s]) => {
      if (cancelled) return
      setOv(o); setPv(v); setPr(r); setInact(i); setSync(s)
    }).catch((e) => { if (!cancelled) setErr(e instanceof Error ? e.message : tStatic('Could not load operations data')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [scopeId, reloadToken, tick])

  const refresh = () => setTick((t) => t + 1)

  // Module 08 subpages (Synchronization Monitor / Resolution Management) focus an existing panel of this tab.
  const [focusDone, setFocusDone] = useState(false)
  useEffect(() => {
    if (!focusSection || !ov || ov.empty || focusDone) return
    const t = window.setTimeout(() => {
      const el = document.querySelector(`[data-testid="${focusSection}"]`) as HTMLElement | null
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' })
        el.classList.add('rc-focus-flash')
        window.setTimeout(() => el.classList.remove('rc-focus-flash'), 2600)
        setFocusDone(true)
      }
    }, 300)
    return () => window.clearTimeout(t)
  }, [focusSection, ov, focusDone])

  const retry = async (task: ClaimSyncTask) => {
    setRetrying(task.task_id); setErr(''); setNotice('')
    try {
      const t = await api.retryClaimSyncTask(task.task_id)
      setNotice(tStatic('Sync task {id} → {status} · observation_count {obs} · retry_count {retries}', { id: t.task_id, status: t.status, obs: t.observation_count, retries: t.retry_count }))
      refresh(); onChanged()
    } catch (e) { setErr(e instanceof Error ? e.message : tStatic('Retry failed')) }
    finally { setRetrying('') }
  }

  const k = ov?.kpis
  return (
    <>
      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t("Operations Overview")}</h3><p>{t("Operational state of persistent claims: verification queue, match reviews, resolutions, inactive claims and sync health. Every figure is read from the operations API — an empty queue is shown as empty, never filled with placeholder numbers.")}</p></div>
          <div className="ops-scope">
            <button className={`rc-btn ${scope === 'all' ? 'primary' : ''}`} onClick={() => setScope('all')}>{t("All entities")}</button>
            <button className={`rc-btn ${scope === 'entity' ? 'primary' : ''}`} onClick={() => setScope('entity')} disabled={!entityId}>{t("Only")}{' '}<code>{entityId || '—'}</code></button>
            <button className="rc-btn" onClick={() => { refresh() }} title={t("Reload operations data")}><RefreshCw size={13} />{' '}{t("Reload")}</button>
          </div>
        </div>
        {notice && <div className="rc-notice">{notice}</div>}
        {err && <div className="error-box">{err}</div>}
        {loading && !ov && <div className="empty-note">{t("Loading operations data…")}</div>}
        {ov && (
          <>
            {ov.empty ? (
              <div className="empty-note">{t("No persistent claims, resolutions, match reviews or sync tasks exist yet for this scope. Create an assessment (Risk Analysis) to populate operations — nothing is fabricated.")}</div>
            ) : (
              <div className="ops-kpi-grid">
                <SmallStat label={t("Pending verification")} value={k!.pending_verification} hint={t("latest status PENDING_VERIFICATION")} tone={k!.pending_verification ? 'up' : undefined} />
                <SmallStat label={t("Possible match reviews")} value={k!.possible_match_reviews} hint={t("PENDING_REVIEW · POSSIBLE_MATCH")} tone={k!.possible_match_reviews ? 'up' : undefined} />
                <SmallStat label={t("Uncertain matches")} value={k!.uncertain_matches} hint={t("PENDING_REVIEW · UNCERTAIN")} tone={k!.uncertain_matches ? 'up' : undefined} />
                <SmallStat label={t("Pending resolutions")} value={k!.pending_resolutions} hint={t("PENDING_EFFECTIVE · apply from next assessment")} tone={k!.pending_resolutions ? 'up' : undefined} />
                <SmallStat label={t("Inactive claims")} value={k!.inactive_claims} hint={t("SYSTEM_ANALYSIS_RULE · not resolved")} />
                <SmallStat label={t("Failed sync tasks")} value={k!.failed_sync_tasks} hint={t("isolated from assessments · retryable")} tone={k!.failed_sync_tasks ? 'up' : undefined} />
                <SmallStat label={t("Recent lifecycle changes")} value={ov.recent_lifecycle_changes.length} hint={t("latest recorded claim changes (max 10)")} />
                <SmallStat label={t("Completed sync tasks")} value={k!.completed_sync_tasks} hint={t('{pending} pending · {total} persistent claims', { pending: k!.pending_sync_tasks, total: k!.persistent_claims_total })} />
              </div>
            )}
            {!ov.empty && (
              <p className="muted rc-foot">{t("Scope:")}{' '}{ov.entity_id ?? t('all entities')}{' '}{t("· effective")}{' '}{k!.effective_resolutions}{' '}{t("· manual-verification")}{' '}{k!.manual_verification_resolutions}{' '}{t("· partially supported")}{' '}{k!.partially_supported}{' '}{t("· rules")}{' '}{ov.rules_version}. {t(ov.note)}</p>
            )}
          </>
        )}
      </section>

      {ov && !ov.empty && (
        <>
          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Pending Verification Queue (")}{pv?.total ?? 0})</h3><p>{t("Persistent claims whose latest observation is OBSERVED with verification status PENDING_VERIFICATION — evidence exists but is pending only.")}</p></div></div>
            {!pv || pv.total === 0 ? <div className="empty-note">{t("No claims are waiting for evidence verification in this scope.")}</div> : (
              <div className="rc-table-wrap">
                <table className="rc-table ep-click-table">
                  <thead><tr><th>{t("Claim")}</th><th>{t("Entity")}</th><th>{t("Dimension")}</th><th>{t("Lifecycle")}</th><th>{t("Pending evidence")}</th><th>{t("Latest assessment")}</th><th>{t("Last observed")}</th></tr></thead>
                  <tbody>
                    {pv.items.map((it) => (
                      <tr key={it.persistent_claim_id} className="clickable" onClick={() => onOpenClaim(it.persistent_claim_id)}>
                        <td><b>{it.claim ? (it.claim.length > 100 ? `${it.claim.slice(0, 100)}…` : it.claim) : it.persistent_claim_id}</b><br /><code>{it.persistent_claim_id}</code></td>
                        <td>{it.entity_id} <NatureBadge nature={it.data_nature} /></td>
                        <td>{it.risk_dimension ? dimName(it.risk_dimension, true) : '—'}</td>
                        <td><LifecycleChip status={it.lifecycle_status} /></td>
                        <td>
                          <span className="lc-chips">
                            {it.pending_evidence_ids.length === 0 && <span className="muted">{t("pending only")}</span>}
                            {it.pending_evidence_ids.map((eid) => (
                              <EvSnapshotChip key={eid} evidenceId={eid} status="pending" onClick={() => onOpenProvenance?.({ entityId: it.entity_id, assessmentId: it.latest_assessment_id, evidenceId: eid })} />
                            ))}
                          </span>
                        </td>
                        <td><code>{it.latest_assessment_id}</code></td>
                        <td>{ts(it.last_observed_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head">
              <div><h3>{t("Match Review Queue (")}{k!.pending_match_reviews})</h3><p>{t("POSSIBLE_MATCH / UNCERTAIN identity candidates waiting for a human decision. Nothing is merged automatically — open a review to compare both claims side by side.")}</p></div>
              <button className="rc-btn" onClick={() => onGoMatchReview()}>{t("Open Match Review →")}</button>
            </div>
            {!sync || k!.pending_match_reviews === 0 ? <div className="empty-note">{t("No pending match reviews in this scope.")}</div> : <PendingReviewList scopeId={scopeId} tick={tick} reloadToken={reloadToken} entityId={entityId} onOpenClaim={onOpenClaim} onGoMatchReview={onGoMatchReview} />}
          </section>

          <section className="panel module-panel rc-section" data-testid="resolution-queue">
            <div className="panel-head"><div><h3>{t("Resolution Queue")}</h3><p>{pr ? t('{pending} pending · {effective} effective · {manual} manual verification', { pending: pr.summary.pending, effective: pr.summary.effective, manual: pr.summary.manual_verification }) : t('Loading…')}</p></div></div>
            {!pr || (pr.pending.length === 0 && pr.effective.length === 0) ? <div className="empty-note">{t("No resolutions have been recorded in this scope. Open a persistent claim to record one.")}</div> : (
              <>
                <h5 className="ep-h5">{t("Pending resolutions (PENDING_EFFECTIVE — apply from the next assessment)")}</h5>
                {pr.pending.length === 0 ? <p className="muted ep-small">{t("No pending resolutions.")}</p> : <ResolutionQueueTable rows={pr.pending} onOpenClaim={onOpenClaim} onOpenProvenance={onOpenProvenance} />}
                <h5 className="ep-h5">{t("Effective resolutions")}</h5>
                {pr.effective.length === 0 ? <p className="muted ep-small">{t("No effective resolutions yet.")}</p> : <ResolutionQueueTable rows={pr.effective} onOpenClaim={onOpenClaim} onOpenProvenance={onOpenProvenance} />}
                {pr.manual_verification.length > 0 && (
                  <>
                    <h5 className="ep-h5">{t("Manual-verification resolutions (no evidence row — rely on recorded notes)")}</h5>
                    <ResolutionQueueTable rows={pr.manual_verification} onOpenClaim={onOpenClaim} onOpenProvenance={onOpenProvenance} />
                  </>
                )}
              </>
            )}
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Inactive Claims (")}{inact?.total ?? 0})</h3><p>{t(inact?.note ?? 'INACTIVE is a system analysis rule — it is NOT RESOLVED.')}</p></div></div>
            {!inact || inact.total === 0 ? <div className="empty-note">{t("No inactive claims in this scope.")}</div> : (
              <div className="rc-table-wrap">
                <table className="rc-table ep-click-table">
                  <thead><tr><th>{t("Claim")}</th><th>{t("Entity")}</th><th>{t("Lifecycle")}</th><th>{t("Rule")}</th><th>{t("Consecutive covered non-observations")}</th><th>{t("Last observed")}</th><th>{t("Historical evidence")}</th></tr></thead>
                  <tbody>
                    {inact.items.map((it) => (
                      <tr key={it.persistent_claim_id} className="clickable" onClick={() => onOpenClaim(it.persistent_claim_id)}>
                        <td><b>{it.claim ? (it.claim.length > 100 ? `${it.claim.slice(0, 100)}…` : it.claim) : it.persistent_claim_id}</b><br /><code>{it.persistent_claim_id}</code></td>
                        <td>{it.entity_id}</td>
                        <td><LifecycleChip status={it.current_lifecycle_status} /></td>
                        <td><Chip text="SYSTEM_ANALYSIS_RULE" color="#9aa7b5" bg="rgba(143,162,179,.14)" title={it.inactive_rule} /><br /><small className="muted">{t("not RESOLVED · does not mean the risk disappeared")}</small></td>
                        <td><b>{it.consecutive_covered_not_observed}</b>{' '}{t("· coverage")}{' '}{it.coverage_status ?? '—'}</td>
                        <td>{ts(it.last_observed_at)}{it.last_observed_verification_status && <><br /><ClaimStatusChip status={it.last_observed_verification_status} /></>}</td>
                        <td>
                          <span className="lc-chips">
                            {(it.historical_evidence || []).length === 0 && <span className="muted">—</span>}
                            {(it.historical_evidence || []).map((ev: any) => (
                              <EvSnapshotChip key={ev.evidence_id} evidenceId={ev.evidence_id} status={ev.evidence_status_at_observation ?? null} relationship={ev.evidence_relationship} onClick={() => onOpenProvenance?.({ entityId: it.entity_id, assessmentId: it.last_observed_assessment_id ?? undefined, evidenceId: ev.evidence_id })} />
                            ))}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="panel module-panel rc-section" data-testid="sync-monitor">
            <div className="panel-head">
              <div><h3>{t("Synchronization Monitor")}</h3><p>{t("Automatic Claim Observation Sync runs right after each Assessment snapshot commits. A failed sync never changes the assessment, risk score or evidence confidence; retry is manual on the failed task. Completed tasks are never re-run.")}</p></div>
              {sync && <span className="lc-chips">
                <span className="rc-chip ok">{t("COMPLETED")}{' '}{sync.summary.COMPLETED}</span>
                <span className="rc-chip warn">{t("PENDING")}{' '}{sync.summary.PENDING}</span>
                <span className="rc-chip info">{t("PROCESSING")}{' '}{sync.summary.PROCESSING}</span>
                <span className={`rc-chip ${sync.summary.FAILED ? 'err' : 'muted'}`}>{t("FAILED")}{' '}{sync.summary.FAILED}</span>
              </span>}
            </div>
            {sync?.last_success && (
              <p className="muted ep-small">{t("Last successful sync: task")}{' '}<code>{sync.last_success.task_id}</code>{' '}{t("· assessment")}{' '}<code>{sync.last_success.assessment_id}</code> · {ts(sync.last_success.completed_at)} · {sync.last_success.observation_count}{' '}{t("observation(s) · automatic retry limit")}{' '}{sync.auto_retry_limit}</p>
            )}
            {sync && sync.failed_tasks.length > 0 && (
              <>
                <h5 className="ep-h5">{t("Failed sync tasks (")}{sync.failed_tasks.length})</h5>
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="failed-sync-table">
                    <thead><tr><th>{t("Task")}</th><th>{t("Entity")}</th><th>{t("Assessment")}</th><th>{t("Status")}</th><th>{t("Auto retries")}</th><th>{t("Last error")}</th><th>{t("Updated")}</th><th>{t("Action")}</th></tr></thead>
                    <tbody>
                      {sync.failed_tasks.map((tk) => (
                        <tr key={tk.task_id}>
                          <td><code>{tk.task_id}</code> · {tk.trigger}</td>
                          <td>{tk.entity_id}</td>
                          <td><code>{tk.assessment_id}</code></td>
                          <td><SyncStatusChip status={tk.status} /></td>
                          <td>{tk.retry_count}</td>
                          <td className="ops-err-cell">{tk.last_error ?? '—'}</td>
                          <td>{ts(tk.updated_at)}</td>
                          <td><button className="rc-btn primary" data-testid={`retry-${tk.task_id}`} onClick={() => void retry(tk)} disabled={retrying === tk.task_id}>{retrying === tk.task_id ? t('Retrying…') : t('Retry')}</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {sync && sync.recent_tasks.length > 0 && (
              <>
                <h5 className="ep-h5">{t("Recent sync tasks (")}{sync.recent_tasks.length}{' '}{t("of")}{' '}{sync.summary.total})</h5>
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="sync-tasks-table">
                    <thead><tr><th>{t("Task")}</th><th>{t("Entity")}</th><th>{t("Assessment")}</th><th>{t("Trigger")}</th><th>{t("Status")}</th><th>{t("Observations")}</th><th>{t("Retries")}</th><th>{t("Started")}</th><th>{t("Completed")}</th><th>{t("Last error")}</th></tr></thead>
                    <tbody>
                      {sync.recent_tasks.map((t) => (
                        <tr key={t.task_id}>
                          <td><code>{t.task_id}</code></td>
                          <td>{t.entity_id}</td>
                          <td><code>{t.assessment_id}</code></td>
                          <td>{t.trigger}</td>
                          <td><SyncStatusChip status={t.status} /></td>
                          <td>{t.observation_count}</td>
                          <td>{t.retry_count}</td>
                          <td>{ts(t.started_at)}</td>
                          <td>{ts(t.completed_at)}</td>
                          <td className="ops-err-cell">{t.last_error ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {sync && sync.summary.total === 0 && <div className="empty-note">{t("No sync tasks recorded yet for this scope.")}</div>}
          </section>

          {ov.recent_lifecycle_changes.length > 0 && (
            <section className="panel module-panel rc-section">
              <div className="panel-head"><div><h3>{t("Recent Lifecycle Changes (")}{ov.recent_lifecycle_changes.length})</h3><p>{t("Latest recorded claim observation changes (including NOT_OBSERVED / INACTIVE transitions). Click a row to open the persistent claim.")}</p></div></div>
              <div className="rc-table-wrap">
                <table className="rc-table ep-click-table">
                  <thead><tr><th>{t("Claim")}</th><th>{t("Entity")}</th><th>{t("Assessment")}</th><th>{t("Lifecycle before → after")}</th><th>{t("Change types")}</th><th>{t("Observed")}</th></tr></thead>
                  <tbody>
                    {ov.recent_lifecycle_changes.map((c) => (
                      <tr key={c.observation_id} className="clickable" onClick={() => onOpenClaim(c.persistent_claim_id)}>
                        <td><b>{c.claim ? (c.claim.length > 90 ? `${c.claim.slice(0, 90)}…` : c.claim) : c.persistent_claim_id}</b><br /><code>{c.persistent_claim_id}</code></td>
                        <td>{c.entity_id}</td>
                        <td><code>{c.assessment_id}</code></td>
                        <td>{c.lifecycle_status_before ?? '—'} → <LifecycleChip status={c.lifecycle_status_after} /></td>
                        <td><ChangeTypeChips types={c.change_types} /></td>
                        <td>{ts(c.observed_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </>
  )
}

function PendingReviewList({ scopeId, entityId, tick, reloadToken, onOpenClaim, onGoMatchReview }: {
  scopeId: string | undefined; entityId: string; tick: number; reloadToken: number
  onOpenClaim: (id: string) => void; onGoMatchReview: (reviewId?: string) => void
}) {
  const { t } = useTranslation()
  const [rows, setRows] = useState<ClaimMatchReviewRecord[] | null>(null)
  useEffect(() => {
    let cancelled = false
    api.claimMatchReviews({ entity_id: scopeId, status: 'PENDING_REVIEW' })
      .then((r) => { if (!cancelled) setRows(r.items) })
      .catch(() => { if (!cancelled) setRows([]) })
    return () => { cancelled = true }
  }, [scopeId, tick, reloadToken, entityId])
  if (!rows) return <p className="muted ep-small">{t("Loading pending match reviews…")}</p>
  if (rows.length === 0) return <div className="empty-note">{t("No pending match reviews in this scope.")}</div>
  return (
    <div className="rc-table-wrap">
      <table className="rc-table">
        <thead><tr><th>{t("Review")}</th><th>{t("Entity")}</th><th>{t("Result")}</th><th>{t("Candidate claim")}</th><th>{t("Existing (target) claim")}</th><th>{t("Similarity")}</th><th>{t("Certainty")}</th><th>{t("Candidates")}</th><th>{t("Action")}</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.review_id}>
              <td><code>{r.review_id}</code><br /><small className="muted">{ts(r.created_at)}</small></td>
              <td>{r.entity_id} <NatureBadge nature={r.data_nature} /></td>
              <td><MatchResultChip result={r.match_result} /></td>
              <td><button className="rc-link-btn" onClick={() => onOpenClaim(r.candidate_persistent_claim_id)}>{r.candidate_claim ? (r.candidate_claim.length > 70 ? `${r.candidate_claim.slice(0, 70)}…` : r.candidate_claim) : r.candidate_persistent_claim_id}</button><br /><code>{r.candidate_persistent_claim_id}</code></td>
              <td>{r.target_claim ? (r.target_claim.length > 70 ? `${r.target_claim.slice(0, 70)}…` : r.target_claim) : r.target_persistent_claim_id}<br /><code>{r.target_persistent_claim_id}</code></td>
              <td>{fmt(r.proposition_similarity, 2)}</td>
              <td>{fmt(r.match_certainty, 2)}</td>
              <td>{r.candidate_persistent_claim_ids.length}</td>
              <td><button className="rc-btn primary" onClick={() => onGoMatchReview(r.review_id)}>{t("Review →")}</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ResolutionQueueTable({ rows, onOpenClaim, onOpenProvenance }: {
  rows: ClaimResolutionRecordView[]; onOpenClaim: (id: string) => void; onOpenProvenance?: (i: ProvIntent) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="rc-table-wrap">
      <table className="rc-table">
        <thead><tr><th>{t("Record")}</th><th>{t("Claim / entity")}</th><th>{t("Type")}</th><th>{t("Basis")}</th><th>{t("Status")}</th><th>{t("Effective from → applied at")}</th><th>{t("Resolution date")}</th><th>{t("Recorded by")}</th><th>{t("Supporting evidence")}</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.record_id}>
              <td><code>{r.record_id}</code><br /><small className="muted">{ts(r.recorded_at)}</small></td>
              <td><button className="rc-link-btn" onClick={() => onOpenClaim(r.persistent_claim_id)}>{r.claim ? (r.claim.length > 70 ? `${r.claim.slice(0, 70)}…` : r.claim) : r.persistent_claim_id}</button><br /><code>{r.entity_id}</code></td>
              <td>{RESOLUTION_TYPE_LABELS[r.resolution_type] ?? r.resolution_type}<br /><small className="muted">{r.resolution_reason}</small></td>
              <td><BasisChip basis={r.basis} /></td>
              <td><ResolutionStatusChip status={r.status} />{r.current_claim_lifecycle && <><br /><small className="muted">{t("claim lifecycle")}{' '}{r.current_claim_lifecycle}</small></>}</td>
              <td><code>{r.effective_from_assessment_id ?? t('next assessment')}</code> → <code>{r.effective_assessment_id ?? '—'}</code></td>
              <td>{r.resolution_date ? r.resolution_date.slice(0, 10) : '—'}</td>
              <td>{r.recorded_by ?? '—'}</td>
              <td>
                <span className="lc-chips">
                  {(r.supporting_evidence ?? []).length === 0 && <span className="muted">{t("none (manual verification)")}</span>}
                  {(r.supporting_evidence ?? []).map((e) => (
                    <EvSnapshotChip key={e.evidence_id} evidenceId={e.evidence_id} status={e.exists ? e.verification_status : t('not found')} onClick={() => onOpenProvenance?.({ entityId: r.entity_id, evidenceId: e.evidence_id })} />
                  ))}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ============================================================ Match Review workbench
export function MatchReviewTab({ entities, reviewId, setReviewId, onOpenClaim, onOpenProvenance, reloadToken, onChanged }: {
  entities: ChangeEntity[]
  reviewId: string
  setReviewId: (v: string) => void
  onOpenClaim: (id: string) => void
  onOpenProvenance?: (i: ProvIntent) => void
  reloadToken: number
  onChanged: () => void
}) {
  const { t } = useTranslation()
  const [statusFilter, setStatusFilter] = useState('PENDING_REVIEW')
  const [resultFilter, setResultFilter] = useState('')
  const [entityFilter, setEntityFilter] = useState('')
  const [list, setList] = useState<ClaimMatchReviewListResponse | null>(null)
  const [detail, setDetail] = useState<ClaimMatchReviewDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [detailLoading, setDetailLoading] = useState(false)
  const [err, setErr] = useState('')
  const [detailErr, setDetailErr] = useState('')
  const [tick, setTick] = useState(0)
  const [busy, setBusy] = useState(false)
  const [decisionErr, setDecisionErr] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true); setErr('')
    api.claimMatchReviews({ status: statusFilter || undefined, match_result: resultFilter || undefined, entity_id: entityFilter || undefined })
      .then((r) => { if (!cancelled) setList(r) })
      .catch((e) => { if (!cancelled) { setList(null); setErr(e instanceof Error ? e.message : tStatic('Could not load match reviews')) } })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [statusFilter, resultFilter, entityFilter, reloadToken, tick])

  useEffect(() => {
    if (!reviewId) { setDetail(null); setDetailErr(''); return }
    let cancelled = false
    setDetailLoading(true); setDetailErr(''); setDecisionErr(''); setNotice('')
    api.claimMatchReview(reviewId)
      .then((d) => { if (!cancelled) setDetail(d) })
      .catch((e) => { if (!cancelled) { setDetail(null); setDetailErr(e instanceof Error ? e.message : tStatic('Could not load the match review')) } })
      .finally(() => { if (!cancelled) setDetailLoading(false) })
    return () => { cancelled = true }
  }, [reviewId, reloadToken, tick])

  const refresh = useCallback(() => setTick((t) => t + 1), [])

  const decide = async (body: { decision: 'CONFIRM_MATCH' | 'KEEP_SEPARATE'; reason: string; target_persistent_claim_id?: string; reviewed_by?: string }) => {
    if (!detail) return
    setBusy(true); setDecisionErr(''); setNotice('')
    try {
      const updated = await api.decideClaimMatchReview(detail.review_id, body)
      setDetail(updated)
      setNotice(tStatic('Decision recorded: {status}. The review history now holds the decision, reason, reviewer and time.', { status: updated.status }))
      refresh(); onChanged()
    } catch (e) { setDecisionErr(e instanceof Error ? e.message : tStatic('Could not record the decision')) }
    finally { setBusy(false) }
  }

  return (
    <>
      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t("Possible Match Review")}</h3><p>{t("Review queue for POSSIBLE_MATCH / UNCERTAIN identity candidates. CONFIRM_MATCH records a canonical relationship only — the candidate persistent claim keeps its own id, observations and evidence history (nothing is merged, deleted or rewritten). KEEP_SEPARATE keeps the claims independent and is recorded.")}</p></div>
          <button className="rc-btn" onClick={() => refresh()} title={t("Reload match reviews")}><RefreshCw size={13} />{' '}{t("Reload")}</button>
        </div>
        <div className="mon-form lc-filter-row">
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label={t("Review status filter")} data-testid="mr-status-filter">
            <option value="">{t("All statuses")}</option>
            <option value="PENDING_REVIEW">{t("PENDING_REVIEW")}</option>
            <option value="CONFIRMED_MATCH">{t("CONFIRMED_MATCH")}</option>
            <option value="KEPT_SEPARATE">{t("KEPT_SEPARATE")}</option>
          </select>
          <select value={resultFilter} onChange={(e) => setResultFilter(e.target.value)} aria-label={t("Match result filter")} data-testid="mr-result-filter">
            <option value="">{t("All match results")}</option>
            <option value="POSSIBLE_MATCH">{t("POSSIBLE_MATCH")}</option>
            <option value="UNCERTAIN">{t("UNCERTAIN")}</option>
          </select>
          <select value={entityFilter} onChange={(e) => setEntityFilter(e.target.value)} aria-label={t("Entity filter")} data-testid="mr-entity-filter">
            <option value="">{t("All entities")}</option>
            {entities.map((e) => <option key={e.entity_id} value={e.entity_id}>{e.entity_id} · {e.data_nature}</option>)}
          </select>
          <span className="muted ep-small">{list ? t('{count} review(s)', { count: list.total }) : loading ? t('Loading…') : ''}</span>
        </div>
        {err && <div className="error-box">{err}</div>}
        {notice && <div className="rc-notice">{notice}</div>}
      </section>

      <section className="panel module-panel rc-section">
        <div className="panel-head"><div><h3>{t("Review queue")}{' '}{list ? `(${list.total})` : ''}</h3><p>{t("Click a row (or “Open review”) to load the side-by-side comparison.")}</p></div></div>
        {!list ? <div className="empty-note">{loading ? t('Loading match reviews…') : t('No match review data.')}</div> : list.total === 0 ? (
          <div className="empty-note">{t("No match reviews match the current filters. New POSSIBLE_MATCH / UNCERTAIN candidates appear here automatically after an assessment syncs.")}</div>
        ) : (
          <div className="rc-table-wrap">
            <table className="rc-table ep-click-table" data-testid="match-review-queue">
              <thead><tr><th>{t("Review")}</th><th>{t("Entity")}</th><th>{t("Result")}</th><th>{t("Candidate persistent claim")}</th><th>{t("Existing (target) claim")}</th><th>{t("Similarity")}</th><th>{t("Certainty")}</th><th>{t("Status")}</th><th>{t("Reviewer / decided")}</th><th></th></tr></thead>
              <tbody>
                {list.items.map((r) => (
                  <tr key={r.review_id} className={`clickable ${reviewId === r.review_id ? 'mr-row-active' : ''}`} onClick={() => setReviewId(r.review_id)} data-testid={`review-row-${r.review_id}`}>
                    <td><code>{r.review_id}</code><br /><small className="muted">{ts(r.created_at)}</small></td>
                    <td>{r.entity_id} <NatureBadge nature={r.data_nature} /></td>
                    <td><MatchResultChip result={r.match_result} /></td>
                    <td><b>{r.candidate_claim ? (r.candidate_claim.length > 70 ? `${r.candidate_claim.slice(0, 70)}…` : r.candidate_claim) : r.candidate_persistent_claim_id}</b><br /><code>{r.candidate_persistent_claim_id}</code> · {String(r.event_type ?? '').replace(/_/g, ' ')}</td>
                    <td>{r.target_claim ? (r.target_claim.length > 70 ? `${r.target_claim.slice(0, 70)}…` : r.target_claim) : r.target_persistent_claim_id}<br /><code>{r.target_persistent_claim_id}</code></td>
                    <td>{fmt(r.proposition_similarity, 2)}</td>
                    <td>{fmt(r.match_certainty, 2)}</td>
                    <td><ReviewStatusChip status={r.status} /></td>
                    <td>{r.reviewed_by ?? '—'}<br /><small className="muted">{r.reviewed_at ? ts(r.reviewed_at) : '—'}</small></td>
                    <td><button className="rc-btn" onClick={(e) => { e.stopPropagation(); setReviewId(r.review_id) }}>{reviewId === r.review_id ? t('Selected') : t('Open review')}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {reviewId && detailLoading && !detail && <section className="panel module-panel rc-section"><div className="empty-note">{t("Loading match review comparison…")}</div></section>}
      {detailErr && <div className="error-box">{detailErr}</div>}
      {detail && (
        <>
          <MatchReviewHeader review={detail} />
          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Side-by-side comparison")}</h3><p>{t("Candidate claim vs existing persistent claim. Both sides show their own stored observations and evidence snapshots — the candidate is not merged into the target.")}</p></div></div>
            <div className="mr-grid">
              <ClaimSide title={t("Candidate persistent claim")} pc={detail.comparison.candidate} onOpenClaim={onOpenClaim} onOpenProvenance={onOpenProvenance} />
              <ClaimSide title={t("Existing persistent claim (target)")} pc={detail.comparison.target} onOpenClaim={onOpenClaim} onOpenProvenance={onOpenProvenance} />
            </div>
          </section>

          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Match basis & comparison features")}</h3><p>{t("Deterministic identity features recorded when the observation was created. Event time is informational only — identity is never decided by the LLM.")}</p></div></div>
            <MatchFeatures cmp={detail.comparison} />
            {detail.comparison.features.feature_rows.length > 0 && (
              <div className="rc-table-wrap">
                <table className="rc-table lc-mini-table">
                  <thead><tr><th>{t("Candidate existing persistent claim")}</th><th>{t("Score")}</th><th>{t("Proposition similarity")}</th><th>{t("Event type match")}</th><th>{t("Dimension match")}</th><th>{t("Evidence overlap")}</th><th>{t("Event time match")}</th></tr></thead>
                  <tbody>
                    {detail.comparison.features.feature_rows.map((f) => (
                      <tr key={f.persistent_claim_id} className={f.persistent_claim_id === detail.target_persistent_claim_id ? 'mr-row-active' : ''}>
                        <td><code>{f.persistent_claim_id}</code>{f.persistent_claim_id === detail.target_persistent_claim_id && <span className="muted">{' '}{t("· selected target")}</span>}</td>
                        <td>{fmt(f.score, 2)}</td><td>{fmt(f.proposition_similarity, 2)}</td>
                        <td>{f.event_type_match ? t('yes') : t('no')}</td><td>{f.dimension_match ? t('yes') : t('no')}</td>
                        <td>{fmt(f.evidence_overlap, 2)}</td><td>{f.event_time_match ? t('yes') : t('no')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="muted rc-foot">{detail.comparison.note}</p>
          </section>

          {detail.status === 'PENDING_REVIEW'
            ? <DecisionForm detail={detail} busy={busy} err={decisionErr} onSubmit={(body) => void decide(body)} />
            : (
              <section className="panel module-panel rc-section" data-testid="review-decision-recorded">
                <div className="panel-head"><div><h3>{t("Review decision recorded")}</h3><p>{t("Decisions are final and traceable. Submitting the same decision again is idempotent; a different decision is rejected (409).")}</p></div><ReviewStatusChip status={detail.status} /></div>
                <div className="ep-kv"><span>{t("Review ID")}</span><b><code>{detail.review_id}</code></b></div>
                <div className="ep-kv"><span>{t("Decision")}</span><b>{detail.status === 'CONFIRMED_MATCH' ? 'CONFIRM_MATCH' : 'KEEP_SEPARATE'} · {detail.status}</b></div>
                <div className="ep-kv"><span>{t("Reason")}</span><b>{detail.decision_reason ?? '—'}</b></div>
                <div className="ep-kv"><span>{t("Reviewed by")}</span><b>{detail.reviewed_by ?? '—'}</b></div>
                <div className="ep-kv"><span>{t("Reviewed at")}</span><b>{ts(detail.reviewed_at)}</b></div>
                <div className="ep-kv"><span>{t("Match basis at review time")}</span><b>{detail.match_result}{' '}{t("· certainty")}{' '}{fmt(detail.match_certainty, 2)}{' '}{t("· similarity")}{' '}{fmt(detail.proposition_similarity, 2)}{' '}{t("· rules")}{' '}<code>{(detail.match_basis?.rules ?? []).join(', ') || '—'}</code></b></div>
                {detail.status === 'CONFIRMED_MATCH' && detail.canonical_link && (
                  <>
                    <h5 className="ep-h5">{t("Canonical relationship")}</h5>
                    <div className="ep-kv"><span>{t("Canonical persistent claim")}</span><b><code>{detail.canonical_link.canonical_persistent_claim_id}</code></b></div>
                    <div className="ep-kv"><span>{t("Linked persistent claim (kept separate record)")}</span><b><code>{detail.canonical_link.linked_persistent_claim_id}</code></b></div>
                    <div className="ep-kv"><span>{t("Link ID · review")}</span><b><code>{detail.canonical_link.link_id}</code> · <code>{detail.canonical_link.review_id}</code></b></div>
                    <div className="rc-notice">{t("No merge happened: both persistent claims keep their original IDs, observations, evidence snapshots and timelines. Future observations of the linked claim keep resolving to the canonical claim through this recorded relationship.")}</div>
                  </>
                )}
                {detail.status === 'KEPT_SEPARATE' && (
                  <div className="rc-notice warn">{t("KEPT_SEPARATE: the candidate claim stays an independent persistent claim. The decision is recorded and the candidate is not re-prompted unless new information produces a new candidate observation.")}</div>
                )}
                <div className="lc-prov-actions">
                  <button className="rc-btn" onClick={() => onOpenClaim(detail.candidate_persistent_claim_id)}>{t("Open candidate claim")}</button>
                  <button className="rc-btn" onClick={() => onOpenClaim(detail.target_persistent_claim_id)}>{t("Open target claim")}</button>
                </div>
              </section>
            )}
        </>
      )}
      {!reviewId && list && list.total > 0 && (
        <section className="panel module-panel rc-section"><div className="empty-note">{t("Select a review from the queue to compare the candidate claim with the existing persistent claim.")}</div></section>
      )}
    </>
  )
}

function MatchReviewHeader({ review }: { review: ClaimMatchReviewDetail }) {
  const { t } = useTranslation()
  const mb = review.match_basis || {}
  return (
    <section className="panel module-panel rc-section">
      <div className="panel-head">
        <div>
          <h3>{t("Match review")}{' '}<code>{review.review_id}</code></h3>
          <p>{review.entity_id} · {review.entity_label}{review.data_nature === 'HYPOTHETICAL' ? ` · ${t('HYPOTHETICAL scenario data')}` : ''}</p>
        </div>
        <div className="mon-actions"><NatureBadge nature={review.data_nature} /><MatchResultChip result={review.match_result} /><ReviewStatusChip status={review.status} /></div>
      </div>
      <div className="ops-kv-grid">
        <div className="ep-kv"><span>{t("Observation")}</span><b><code>{review.observation_id}</code></b></div>
        <div className="ep-kv"><span>{t("Match certainty")}</span><b>{fmt(review.match_certainty, 2)}</b></div>
        <div className="ep-kv"><span>{t("Proposition similarity")}</span><b>{fmt(review.proposition_similarity, 2)}</b></div>
        <div className="ep-kv"><span>{t("Dimension / event type")}</span><b>{review.risk_dimension ? dimName(review.risk_dimension, true) : '—'} · {String(review.event_type ?? '—').replace(/_/g, ' ')}</b></div>
        <div className="ep-kv"><span>{t("Candidate event ids")}</span><b>{review.candidate_event_ids.map((id) => <code key={id}>{id} </code>)}</b></div>
        <div className="ep-kv"><span>{t("Candidate evidence ids")}</span><b>{review.candidate_evidence_ids.map((id) => <code key={id}>{id} </code>)}</b></div>
      </div>
      <p className="ep-rules">{t("Rules:")}{' '}{(mb.rules ?? []).map((r: string) => <code key={r}>{r} </code>) || '—'}</p>
      {mb.note && <p className="ep-explain-text muted">{String(mb.note)}</p>}
    </section>
  )
}

function ClaimSide({ title, pc, onOpenClaim, onOpenProvenance }: {
  title: string; pc: PersistentClaimDetail | null; onOpenClaim: (id: string) => void; onOpenProvenance?: (i: ProvIntent) => void
}) {
  const { t } = useTranslation()
  if (!pc) return <div className="mr-side"><h5 className="ep-h5">{title}</h5><div className="empty-note">{t("Persistent claim not available.")}</div></div>
  const latest = pc.latest_observation
  return (
    <div className="mr-side" data-testid="mr-side">
      <h5 className="ep-h5">{title}</h5>
      <div className="ep-detail-status">
        <LifecycleChip status={pc.current_lifecycle_status} />
        {pc.latest_verification_status && <ClaimStatusChip status={pc.latest_verification_status} />}
        <NatureBadge nature={pc.data_nature} />
      </div>
      <div className="mr-claim-title">{pc.canonical_proposition}</div>
      <div className="ep-kv"><span>{t("Persistent claim ID")}</span><b><code>{pc.persistent_claim_id}</code></b></div>
      <div className="ep-kv"><span>{t("Event anchors")}</span><b>{pc.anchor_event_ids.map((id) => <code key={id}>{id} </code>)}</b></div>
      <div className="ep-kv"><span>{t("Evidence anchors")}</span><b>{pc.anchor_evidence_ids.map((id) => <code key={id}>{id} </code>)}</b></div>
      <div className="ep-kv"><span>{t("First observed")}</span><b>{ts(pc.first_observed_at)} · <code>{pc.first_assessment_id}</code></b></div>
      <div className="ep-kv"><span>{t("Last observed")}</span><b>{ts(pc.last_observed_at)} · <code>{pc.last_assessment_id}</code></b></div>
      <div className="ep-kv"><span>{t("Observations")}</span><b>{pc.observation_count}</b></div>
      {pc.canonical_persistent_claim_id && <div className="ep-kv"><span>{t("Canonical persistent claim")}</span><b><code>{pc.canonical_persistent_claim_id}</code></b></div>}
      {latest && latest.observation_result === 'OBSERVED' && (
        <>
          <h5 className="ep-h5">{t("Latest evidence snapshot (assessment")}{' '}<code>{latest.assessment_id}</code>)</h5>
          <div className="lc-ev-list">
            {(latest.evidence_snapshot ?? []).length === 0 && <span className="muted ep-small">{t("none recorded")}</span>}
            {(latest.evidence_snapshot ?? []).map((s) => (
              <EvSnapshotChip key={s.evidence_id} evidenceId={s.evidence_id} status={s.evidence_status_at_observation} relationship={s.evidence_relationship} onClick={() => onOpenProvenance?.({ entityId: pc.entity_id, assessmentId: latest.assessment_id, evidenceId: s.evidence_id })} />
            ))}
          </div>
        </>
      )}
      <h5 className="ep-h5">{t("Observation history (")}{pc.observations.length})</h5>
      <div className="lc-obs-list">
        {pc.observations.map((o) => (
          <div className="lc-obs" key={o.observation_id}>
            <div className="lc-obs-head"><span className="lc-obs-idx">#{o.assessment_index}</span><code>{o.assessment_id}</code><small className="muted">{ts(o.observed_at)}</small></div>
            <div className="lc-obs-status">
              {o.observation_result === 'OBSERVED' ? <ClaimStatusChip status={o.verification_status ?? ''} /> : <Chip text={o.observation_result} color="#c3cfdb" bg="rgba(159,179,202,.14)" />}
              <LifecycleChip status={o.lifecycle_status_after} />
              <ChangeTypeChips types={o.change_types || []} />
            </div>
            <div className="lc-obs-meta"><span>{t("match:")}{' '}<b>{o.match_result}{o.match_certainty !== null ? ` (${fmt(o.match_certainty, 2)})` : ''}</b></span>{o.resolution_applied && <span><Chip text="resolution applied" color="#7fd6ff" bg="rgba(80,170,220,.16)" /></span>}</div>
          </div>
        ))}
      </div>
      <h5 className="ep-h5">{t("Evidence history (")}{pc.evidence_evolution.length})</h5>
      {pc.evidence_evolution.length === 0 ? <p className="muted ep-small">{t("No evidence recorded.")}</p> : (
        <div className="lc-ev-list">
          {pc.evidence_evolution.map((e) => (
            <EvSnapshotChip key={e.evidence_id} evidenceId={e.evidence_id} status={e.current_status} onClick={() => onOpenProvenance?.({ entityId: pc.entity_id, assessmentId: e.last_observed_assessment_id ?? undefined, evidenceId: e.evidence_id })} />
          ))}
        </div>
      )}
      <div className="lc-prov-actions"><button className="rc-btn" onClick={() => onOpenClaim(pc.persistent_claim_id)}>{t("Open claim detail →")}</button></div>
    </div>
  )
}

function MatchFeatures({ cmp }: { cmp: ClaimMatchReviewComparison }) {
  const { t } = useTranslation()
  const f = cmp.features
  const row = (label: string, ok: boolean | null, text: string) => (
    <div className="mr-feature"><span>{label}</span><b className={ok === null ? undefined : ok ? 'rc-down' : 'rc-up'}>{ok === null ? '' : ok ? t('match') : t('no match')}</b><small className="muted">{text}</small></div>
  )
  return (
    <div className="ops-kv-grid mr-features">
      {row(t('Proposition similarity'), null, fmt(f.proposition_similarity, 2))}
      {row(t('Event type match'), f.event_type_match, `${String(cmp.candidate?.event_type ?? '—').replace(/_/g, ' ')} vs ${String(cmp.target?.event_type ?? '—').replace(/_/g, ' ')}`)}
      {row(t('Dimension match'), f.dimension_match, `${cmp.candidate?.risk_dimension ? dimName(cmp.candidate.risk_dimension, true) : '—'} vs ${cmp.target?.risk_dimension ? dimName(cmp.target.risk_dimension, true) : '—'}`)}
      {row(t('Evidence overlap'), null, fmt(f.evidence_overlap, 2))}
      {row(t('Time consistency · within 2 days'), f.time_consistency.within_2_days, t('candidate {candidate} · target {target}', { candidate: f.time_consistency.candidate_event_times.join(', ') || '—', target: f.time_consistency.target_event_times.join(', ') || '—' }))}
      {row(t('Same event time'), f.time_consistency.same_event_time, t('informational only'))}
      {row(t('Stable event ID match'), f.stable_event_id_match, t('stable event id would have produced MATCHED, not a review'))}
      {row(t('Review result'), null, `${f.rules.join(', ') || '—'}`)}
    </div>
  )
}

function DecisionForm({ detail, busy, err, onSubmit }: {
  detail: ClaimMatchReviewDetail; busy: boolean; err: string
  onSubmit: (body: { decision: 'CONFIRM_MATCH' | 'KEEP_SEPARATE'; reason: string; target_persistent_claim_id?: string; reviewed_by?: string }) => void
}) {
  const { t } = useTranslation()
  const cands = detail.candidate_persistent_claim_ids.filter((c) => c !== detail.candidate_persistent_claim_id)
  const [decision, setDecision] = useState<'CONFIRM_MATCH' | 'KEEP_SEPARATE'>('KEEP_SEPARATE')
  const [target, setTarget] = useState(cands.includes(detail.target_persistent_claim_id) ? detail.target_persistent_claim_id : (cands[0] ?? ''))
  const [reason, setReason] = useState('')
  const [reviewedBy, setReviewedBy] = useState('')
  const [localErr, setLocalErr] = useState('')
  useEffect(() => {
    setDecision('KEEP_SEPARATE')
    setTarget(cands.includes(detail.target_persistent_claim_id) ? detail.target_persistent_claim_id : (cands[0] ?? ''))
    setReason(''); setReviewedBy(''); setLocalErr('')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail.review_id])
  const submit = () => {
    setLocalErr('')
    if (reason.trim().length < 3) { setLocalErr(t('A decision reason is required (at least 3 characters).')); return }
    const body: { decision: 'CONFIRM_MATCH' | 'KEEP_SEPARATE'; reason: string; target_persistent_claim_id?: string; reviewed_by?: string } = { decision, reason: reason.trim() }
    if (decision === 'CONFIRM_MATCH') {
      if (!target) { setLocalErr(t('Select the target persistent claim for the canonical relationship.')); return }
      body.target_persistent_claim_id = target
    }
    if (reviewedBy.trim()) body.reviewed_by = reviewedBy.trim()
    onSubmit(body)
  }
  return (
    <section className="panel module-panel rc-section" data-testid="review-decision-form">
      <div className="panel-head"><div><h3>{t("Record review decision")}</h3><p>{t("The decision, reason, match basis at review time, reviewer and timestamp are stored in the review history. Decisions are final.")}</p></div></div>
      {(localErr || err) && <div className="error-box">{localErr || err}</div>}
      <div className="res-form">
        <div className="res-choice-row">
          <label className={`res-choice ${decision === 'KEEP_SEPARATE' ? 'on' : ''}`}>
            <input type="radio" name="mr-decision" value="KEEP_SEPARATE" checked={decision === 'KEEP_SEPARATE'} onChange={() => setDecision('KEEP_SEPARATE')} data-testid="mr-keep-separate" />
            <span><b>{t("KEEP_SEPARATE")}</b><small>{t("Keep the candidate as an independent persistent claim. The decision is recorded; the candidate is not re-prompted without new information.")}</small></span>
          </label>
          <label className={`res-choice ${decision === 'CONFIRM_MATCH' ? 'on' : ''}`}>
            <input type="radio" name="mr-decision" value="CONFIRM_MATCH" checked={decision === 'CONFIRM_MATCH'} onChange={() => setDecision('CONFIRM_MATCH')} disabled={cands.length === 0} data-testid="mr-confirm-match" />
            <span><b>{t("CONFIRM_MATCH")}</b><small>{t("Record a canonical relationship to an existing persistent claim. No merge, no deletion, no rewriting — both keep their IDs and history.")}</small></span>
          </label>
        </div>
        {decision === 'CONFIRM_MATCH' && (
          <label className="res-field">{t("Target persistent claim (canonical)")}{' '}<select value={target} onChange={(e) => setTarget(e.target.value)} data-testid="mr-target-select">
              {cands.map((c) => <option key={c} value={c}>{c}{c === detail.target_persistent_claim_id ? ` · ${t('suggested target')}` : ''}</option>)}
            </select>
            <small className="muted">{t("Candidate claim")}{' '}<code>{detail.candidate_persistent_claim_id}</code>{' '}{t("will be linked to this canonical persistent claim.")}</small>
          </label>
        )}
        <label className="res-field">{t("Reason for the decision (required)")}{' '}<textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t("Explain why the candidate is the same matter as the target, or why it is kept separate.")} data-testid="mr-reason" />
        </label>
        <label className="res-field">{t("Reviewed by (optional)")}{' '}<input type="text" value={reviewedBy} onChange={(e) => setReviewedBy(e.target.value)} placeholder={t("Analyst name or id")} data-testid="mr-reviewed-by" />
        </label>
        <div className="res-actions">
          <button className="rc-btn primary" onClick={submit} disabled={busy} data-testid="mr-submit">{busy ? t('Recording…') : decision === 'CONFIRM_MATCH' ? t('Confirm match') : t('Keep separate')}</button>
          <span className="muted ep-small">{t("Deterministic identity matching proposed this candidate; the human decision is recorded as the authority.")}</span>
        </div>
      </div>
    </section>
  )
}
