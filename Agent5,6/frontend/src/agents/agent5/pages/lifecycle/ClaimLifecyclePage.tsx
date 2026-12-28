import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type {
  AuditTrailListItem, ChangeEntity, ClaimCompareChange, ClaimCompareResponse, ClaimLongitudinalResponse,
  LifecycleOverviewResponse, PersistentClaimDetail, PersistentClaimListResponse, PersistentClaimSummary,
} from '../../../../shared/types'
import { dimName, fmt, fmtSigned, ts } from '../change/helpers'
import { ClaimStatusChip, NatureBadge, evStatusMeta } from '../evidence/shared'
import { DIM_ORDER } from '../evidence/shared'
import {
  AiEvolutionBlock, CHANGE_TYPE_META, ChangeTypeChip, ChangeTypeChips, Chip, ClaimLifecycleDrawer,
  EvSnapshotChip, LIFECYCLE_META, LIFECYCLE_ORDER, LifecycleChip, SmallStat, TimelineList,
} from './shared'
import { MatchReviewTab, OperationsTab } from './OperationsTab'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

const TABS: { id: string; label: string }[] = [
  { id: 'overview', label: 'Lifecycle Overview' },
  { id: 'operations', label: 'Operations' },
  { id: 'changes', label: 'Claim Changes' },
  { id: 'claims', label: 'Persistent Claims' },
  { id: 'match-review', label: 'Match Review' },
  { id: 'compare', label: 'Compare Assessments' },
  { id: 'longitudinal', label: 'Longitudinal Tracking' },
  { id: 'timeline', label: 'Timeline & Evidence' },
]
const CHANGE_FILTERS = ['NEW_CLAIM', 'STATUS_UPGRADED', 'STATUS_DOWNGRADED', 'CONTRADICTION_ADDED', 'CONTRADICTION_REMOVED', 'CONFLICT_RESOLVED', 'RESOLVED', 'INACTIVE', 'NOT_OBSERVED', 'UNCERTAIN_MATCH', 'EVIDENCE_CHANGED', 'CONTINUING_CLAIM']

function pickDefaultEntity(list: ChangeEntity[]): string {
  const preferred = list.find((e) => e.entity_id === 'HYPOTHETICAL-CLAIM-DEMO')
    ?? list.find((e) => e.data_nature === 'REAL' && e.has_comparison)
    ?? list[0]
  return preferred?.entity_id ?? ''
}

export default function ClaimLifecyclePage({ onOpenProvenance, initialTab, focusSection }: {
  onOpenProvenance?: (intent: { entityId: string; assessmentId?: string; evidenceId?: string }) => void
  initialTab?: string
  focusSection?: string
}) {
  const { t } = useTranslation()
  // Deep-link support: ?lc_tab=operations&lc_entity=HYPOTHETICAL-MATCH-DEMO&lc_review=cmrev-…&lc_claim=pclaim-…
  const initialParams = useMemo(() => new URLSearchParams(window.location.search), [])
  const [tab, setTab] = useState(() => {
    // Module 07 / 08 subpages select an existing tab; a legacy `lc_tab` query parameter is still honoured.
    if (initialTab && TABS.some((x) => x.id === initialTab)) return initialTab
    const t = initialParams.get('lc_tab') ?? ''
    return TABS.some((x) => x.id === t) ? t : 'overview'
  })
  const [opsScope, setOpsScope] = useState<'all' | 'entity'>(() => (initialParams.get('lc_scope') === 'entity' ? 'entity' : 'all'))
  const [reviewId, setReviewId] = useState(() => initialParams.get('lc_review') ?? '')
  const [pendingClaim, setPendingClaim] = useState(() => initialParams.get('lc_claim') ?? '')
  const drawerClaimRef = useRef('')
  const [entities, setEntities] = useState<ChangeEntity[]>([])
  const [entityId, setEntityId] = useState('')
  const [trails, setTrails] = useState<AuditTrailListItem[]>([])
  const [trailsEntityId, setTrailsEntityId] = useState('')
  const [assessmentId, setAssessmentId] = useState<string | null>(null)
  const [prevId, setPrevId] = useState<string | null>(null)
  const [currId, setCurrId] = useState<string | null>(null)
  const [overview, setOverview] = useState<LifecycleOverviewResponse | null>(null)
  const [changes, setChanges] = useState<ClaimCompareResponse | null>(null)
  const [claims, setClaims] = useState<PersistentClaimListResponse | null>(null)
  const [compare, setCompare] = useState<ClaimCompareResponse | null>(null)
  const [longitudinal, setLongitudinal] = useState<ClaimLongitudinalResponse | null>(null)
  const [longClaimFilter, setLongClaimFilter] = useState('')
  const [selectedClaimId, setSelectedClaimId] = useState('')
  const [claimDetail, setClaimDetail] = useState<PersistentClaimDetail | null>(null)
  const [drawer, setDrawer] = useState<{ detail: PersistentClaimDetail | null; loading: boolean } | null>(null)
  const [loading, setLoading] = useState(false)
  const [seeding, setSeeding] = useState(false)
  const [reloadToken, setReloadToken] = useState(0)
  const [error, setError] = useState('')

  const loadEntities = useCallback(async () => {
    const list = await api.corporateEntities()
    setEntities(list)
    return list
  }, [])

  useEffect(() => {
    void (async () => {
      try {
        const list = await loadEntities()
        const wanted = initialParams.get('lc_entity') ?? ''
        setEntityId((cur) => cur || (wanted && list.some((e) => e.entity_id === wanted) ? wanted : pickDefaultEntity(list)))
      } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not load entities')) }
    })()
  }, [loadEntities, initialParams])

  // trails + default assessment pair whenever the entity changes
  useEffect(() => {
    if (!entityId) return
    let cancelled = false
    setTrails([]); setTrailsEntityId(''); setAssessmentId(null); setPrevId(null); setCurrId(null)
    setOverview(null); setChanges(null); setClaims(null); setCompare(null); setLongitudinal(null)
    setSelectedClaimId(''); setClaimDetail(null); setLongClaimFilter(''); setError('')
    void (async () => {
      try {
        const res = await api.auditTrails(entityId)
        if (cancelled) return
        setTrails(res.trails)
        setTrailsEntityId(entityId)
        const latest = res.trails[res.trails.length - 1]
        setAssessmentId(latest?.snapshot_id ?? null)
        if (res.trails.length >= 2) {
          setPrevId(res.trails[res.trails.length - 2].snapshot_id)
          setCurrId(latest.snapshot_id)
        }
      } catch (e) { if (!cancelled) setError(e instanceof Error ? e.message : tStatic('Could not load assessments')) }
    })()
    return () => { cancelled = true }
  }, [entityId, reloadToken])

  const ready = !!entityId && trailsEntityId === entityId

  // tab-scoped loads
  useEffect(() => {
    if (tab !== 'overview' || !ready || !assessmentId) return
    let cancelled = false
    setLoading(true)
    api.claimLifecycleOverview(entityId, assessmentId)
      .then((res) => { if (!cancelled) { setOverview(res); setError('') } })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : tStatic('Could not load lifecycle overview')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tab, ready, entityId, assessmentId])

  useEffect(() => {
    if (tab !== 'changes' || !ready || !assessmentId) return
    let cancelled = false
    setLoading(true)
    api.claimChanges(entityId, assessmentId)
      .then((res) => { if (!cancelled) { setChanges(res); setError('') } })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : tStatic('Could not load claim changes')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tab, ready, entityId, assessmentId])

  useEffect(() => {
    if ((tab !== 'claims' && tab !== 'timeline' && tab !== 'longitudinal') || !entityId) return
    let cancelled = false
    api.persistentClaims({ entity_id: entityId })
      .then((res) => { if (!cancelled) setClaims(res) })
      .catch(() => { if (!cancelled) setClaims(null) })
    return () => { cancelled = true }
  }, [tab, entityId])

  useEffect(() => {
    if (tab !== 'compare' || !entityId || !prevId || !currId) return
    let cancelled = false
    setLoading(true)
    api.claimCompare(entityId, prevId, currId)
      .then((res) => { if (!cancelled) { setCompare(res); setError('') } })
      .catch((e) => { if (!cancelled) { setCompare(null); setError(e instanceof Error ? e.message : tStatic('Could not compare the assessments')) } })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tab, entityId, prevId, currId])

  useEffect(() => {
    if (tab !== 'longitudinal' || !entityId) return
    let cancelled = false
    setLoading(true)
    api.claimLongitudinal(entityId, longClaimFilter || undefined)
      .then((res) => { if (!cancelled) { setLongitudinal(res); setError('') } })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : tStatic('Could not load longitudinal history')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tab, entityId, longClaimFilter])

  useEffect(() => {
    if (tab !== 'timeline' || !selectedClaimId) { setClaimDetail(null); return }
    let cancelled = false
    setLoading(true)
    api.persistentClaimDetail(selectedClaimId)
      .then((res) => { if (!cancelled) { setClaimDetail(res); setError('') } })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : tStatic('Could not load the persistent claim')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tab, selectedClaimId])

  const openClaim = useCallback(async (claimId: string) => {
    drawerClaimRef.current = claimId
    setDrawer({ detail: null, loading: true })
    try {
      const detail = await api.persistentClaimDetail(claimId)
      setDrawer({ detail, loading: false })
    } catch (e) { setDrawer(null); setError(e instanceof Error ? e.message : tStatic('Could not load the persistent claim')) }
  }, [])

  // Deep link: open the pending claim once the entity is ready.
  useEffect(() => {
    if (!ready || !pendingClaim) return
    const id = pendingClaim
    setPendingClaim('')
    void openClaim(id)
  }, [ready, pendingClaim, openClaim])

  // Refresh the open drawer + all tabs after a mutation (resolution recorded, review decided, sync retried).
  const reloadDrawer = useCallback(async () => {
    const id = drawerClaimRef.current
    if (id) {
      try {
        const d = await api.persistentClaimDetail(id)
        setDrawer((cur) => (cur && cur.detail?.persistent_claim_id === id ? { detail: d, loading: false } : cur))
      } catch { /* the stale detail stays visible until the next explicit open */ }
    }
    setReloadToken((t) => t + 1)
  }, [])

  const goMatchReview = useCallback((rid?: string) => {
    if (rid) setReviewId(rid)
    setTab('match-review')
  }, [])

  // Keep the URL in sync so operations / review / claim views are deep-linkable.
  useEffect(() => {
    const q = new URLSearchParams(window.location.search)
    q.set('lc_tab', tab)
    if (entityId) q.set('lc_entity', entityId); else q.delete('lc_entity')
    if (opsScope === 'entity') q.set('lc_scope', 'entity'); else q.delete('lc_scope')
    if (tab === 'match-review' && reviewId) q.set('lc_review', reviewId); else q.delete('lc_review')
    if (drawer?.detail?.persistent_claim_id) q.set('lc_claim', drawer.detail.persistent_claim_id); else q.delete('lc_claim')
    window.history.replaceState(null, '', `${window.location.pathname}?${q.toString()}${window.location.hash}`)
  }, [tab, entityId, opsScope, reviewId, drawer?.detail?.persistent_claim_id])

  const seed = async () => {
    setSeeding(true); setError('')
    try {
      await api.seedHypotheticalClaims()
      await api.seedHypotheticalOperations()
      const list = await loadEntities()
      const keep = entityId.startsWith('HYPOTHETICAL-') ? entityId : ''
      const target = list.find((e) => e.entity_id === (keep || 'HYPOTHETICAL-CLAIM-DEMO'))
      if (target && target.entity_id !== entityId) setEntityId(target.entity_id)
      else setReloadToken((t) => t + 1)
    } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not seed the hypothetical claim demos')) }
    finally { setSeeding(false) }
  }

  const idxOf = (id: string | null) => trails.find((t) => t.snapshot_id === id)?.index ?? 0
  const changePrev = (id: string) => { setPrevId(id); if (idxOf(id) >= idxOf(currId)) { const n = trails.find((t) => t.index > idxOf(id)); if (n) setCurrId(n.snapshot_id) } }
  const changeCurr = (id: string) => { setCurrId(id); if (idxOf(id) <= idxOf(prevId)) { const p = [...trails].reverse().find((t) => t.index < idxOf(id)); if (p) setPrevId(p.snapshot_id) } }

  const currentEntity = entities.find((e) => e.entity_id === entityId)
  const dataNature = overview?.data_nature ?? compare?.data_nature ?? claims?.items[0]?.data_nature ?? currentEntity?.data_nature ?? 'REAL'
  const entityLabel = overview?.label ?? compare?.label ?? currentEntity?.label ?? entityId
  const claimsItems = claims?.items ?? []

  const historyLabel = useCallback((id: string) => {
    const t = trails.find((x) => x.snapshot_id === id)
    return t ? `#${t.index} · ${ts(t.created_at)}` : id
  }, [trails])

  return (
    <div className="corp-module lc-page">
      <div className="ep-page-head">
        <div>
          <h2>{t("Claim Lifecycle Intelligence")}</h2>
          <p>{t("Risk Score tells how much risk is assessed. Persistent Claims tell what risk propositions remain, emerge, evolve or resolve. Evidence Evolution tells why the understanding changes.")}</p>
        </div>
        <div className="ep-tabs" role="tablist">
          {TABS.map((tb) => <button key={tb.id} role="tab" aria-selected={tab === tb.id} className={`ep-tab-btn ${tab === tb.id ? 'active' : ''}`} onClick={() => setTab(tb.id)}>{t(tb.label)}</button>)}
        </div>
      </div>

      {/* Scope bar: entity / assessment */}
      <section className="panel module-panel rc-section ep-scopebar">
        <div className="rc-control-row">
          <label>{t("Entity")}{' '}<select value={entityId} onChange={(e) => setEntityId(e.target.value)}>
              {entities.map((e) => <option key={e.entity_id} value={e.entity_id}>{e.entity_id}{e.label !== e.entity_id ? ` · ${e.label}` : ''} · {t(e.data_nature)}</option>)}
            </select>
          </label>
          {(tab === 'overview' || tab === 'changes') && (
            <label>{t("Assessment")}{' '}<select value={assessmentId ?? ''} onChange={(e) => setAssessmentId(e.target.value)} disabled={trails.length === 0}>
                {trails.map((tr) => <option key={tr.snapshot_id} value={tr.snapshot_id}>#{tr.index}{' '}{t("· score")}{' '}{fmt(tr.risk_score)} · {tr.context_status === 'RECORDED_CONTEXT' ? 'recorded' : 'legacy'} · {ts(tr.created_at)}</option>)}
              </select>
            </label>
          )}
          {tab === 'compare' && (
            <>
              <label>{t("Previous assessment")}{' '}<select value={prevId ?? ''} onChange={(e) => changePrev(e.target.value)} disabled={trails.length < 2}>
                  {trails.map((tr) => <option key={tr.snapshot_id} value={tr.snapshot_id} disabled={tr.snapshot_id === currId}>#{tr.index}{' '}{t("· score")}{' '}{fmt(tr.risk_score)} · {ts(tr.created_at)}</option>)}
                </select>
              </label>
              <label>{t("Current assessment")}{' '}<select value={currId ?? ''} onChange={(e) => changeCurr(e.target.value)} disabled={trails.length < 2}>
                  {trails.map((tr) => <option key={tr.snapshot_id} value={tr.snapshot_id} disabled={tr.snapshot_id === prevId}>#{tr.index}{' '}{t("· score")}{' '}{fmt(tr.risk_score)} · {ts(tr.created_at)}</option>)}
                </select>
              </label>
            </>
          )}
          <button className="rc-btn" onClick={() => void seed()} disabled={seeding} title={t("Create the clearly-labelled HYPOTHETICAL claim-lifecycle, match-review and resolution demo scenarios")}>
            {seeding ? t('Seeding…') : t('Seed HYPOTHETICAL demo scenarios')}
          </button>
          <button className="rc-btn" onClick={() => setReloadToken((t) => t + 1)} title={t("Reload")}><RefreshCw size={13} />{' '}{t("Reload")}</button>
          <NatureBadge nature={dataNature} />
          <span className="ep-scope-label">{entityLabel}</span>
        </div>
        {dataNature === 'HYPOTHETICAL' && (
          <div className="rc-notice" style={{ marginBottom: 0 }}>
            <b>{t("HYPOTHETICAL scenario data — not observed company history.")}</b>{' '}{t("Entity")}{' '}<code>{entityId}</code>{' '}{t("is a clearly-labelled synthetic scenario. Real entities are listed separately and never mix with hypothetical history.")}{' '}</div>
        )}
      </section>

      {error && <div className="error-box">{error}</div>}
      {loading && tab !== 'operations' && tab !== 'match-review' && !overview && !changes && !claims && !compare && !longitudinal && !claimDetail && <div className="panel module-panel rc-section"><div className="empty-note">{t("Loading claim lifecycle data…")}</div></div>}

      {tab === 'overview' && <OverviewTab overview={overview} entityId={entityId} hasTrails={trails.length >= 2 && ready} />}
      {tab === 'operations' && <OperationsTab entityId={entityId} scope={opsScope} setScope={setOpsScope} onOpenClaim={openClaim} onOpenProvenance={onOpenProvenance} onGoMatchReview={goMatchReview} reloadToken={reloadToken} onChanged={() => setReloadToken((t) => t + 1)} focusSection={focusSection} />}
      {tab === 'match-review' && <MatchReviewTab entities={entities} reviewId={reviewId} setReviewId={setReviewId} onOpenClaim={openClaim} onOpenProvenance={onOpenProvenance} reloadToken={reloadToken} onChanged={() => setReloadToken((t) => t + 1)} />}
      {tab === 'changes' && <ChangesTab cmp={changes} loading={loading} onOpenClaim={openClaim} onOpenProvenance={onOpenProvenance} entityId={entityId} />}
      {tab === 'claims' && <ClaimsListTab claims={claimsItems} onOpenClaim={openClaim} />}
      {tab === 'compare' && (prevId && currId
        ? <CompareTab cmp={compare} entityId={entityId} prevId={prevId} currId={currId} onOpenClaim={openClaim} onOpenProvenance={onOpenProvenance} hasPair={trails.length >= 2} />
        : <section className="panel module-panel rc-section"><div className="empty-note">{t("This entity has fewer than two assessments; pairwise comparison needs at least two recorded assessments.")}</div></section>)}
      {tab === 'longitudinal' && <LongitudinalTab data={longitudinal} claims={claimsItems} claimFilter={longClaimFilter} setClaimFilter={setLongClaimFilter} onOpenClaim={openClaim} />}
      {tab === 'timeline' && (
        <TimelineTab claims={claimsItems} selectedClaimId={selectedClaimId} setSelectedClaimId={setSelectedClaimId} detail={claimDetail} loading={loading}
          onOpenClaim={openClaim} onOpenProvenance={onOpenProvenance} historyLabel={historyLabel} />
      )}

      <ClaimLifecycleDrawer detail={drawer?.detail ?? null} loading={drawer?.loading} onClose={() => { drawerClaimRef.current = ''; setDrawer(null) }} onOpenProvenance={onOpenProvenance} onMutated={() => void reloadDrawer()} onOpenClaim={openClaim} />
    </div>
  )
}

// ============================== Overview =====================================================
function OverviewTab({ overview, entityId, hasTrails }: { overview: LifecycleOverviewResponse | null; entityId: string; hasTrails: boolean }) {
  const { t } = useTranslation()
  if (!overview) return <section className="panel module-panel rc-section"><div className="empty-note">{t("Loading lifecycle overview…")}</div></section>
  const s = overview.summary
  if (overview.empty) {
    return (
      <section className="panel module-panel rc-section">
        <div className="panel-head"><div><h3>{t("Lifecycle Overview")}</h3><p>{t("No persistent claims recorded for this entity yet.")}</p></div><NatureBadge nature={overview.data_nature} /></div>
        <div className="empty-note">{t("No Claim Observations exist for")}{' '}{entityId}{t(". Create an assessment (or select another entity) to populate persistent claims — nothing is fabricated.")}</div>
      </section>
    )
  }
  const ctx = overview.assessment.context_status ?? ''
  return (
    <>
      <div className="lc-kpi-grid">
        <SmallStat label={t("Total persistent claims")} value={s.total_persistent_claims} hint={t("long-running risk propositions")} />
        <SmallStat label={t("New claims")} value={s.new_claims} hint={t("first observed at this assessment")} tone={s.new_claims ? 'up' : undefined} />
        <SmallStat label={t("Continuing claims")} value={s.continuing_claims} hint={t("observed again")} />
        <SmallStat label={t("Claims with status changes")} value={s.status_changes} hint={t("verification changed")} />
        <SmallStat label={t("Newly supported")} value={s.newly_supported} tone="down" hint={t("not SUPPORTED before → SUPPORTED now")} />
        <SmallStat label={t("Newly contradicted")} value={s.newly_contradicted} tone="up" hint={t("not CONTRADICTED before → CONTRADICTED now")} />
        <SmallStat label={t("Resolved claims")} value={s.resolved} hint={t("explicit resolution recorded at this assessment")} />
        <SmallStat label={t("Inactive claims")} value={s.inactive} hint={t("2 consecutive covered non-observations")} />
        <SmallStat label={t("Uncertain / insufficient coverage")} value={s.uncertain_or_insufficient_coverage} hint={t("UNCERTAIN or not observed without coverage")} />
        <SmallStat label={t("Conflict resolved")} value={s.conflict_resolved} tone="down" hint={t("explicit re-verification of contradicting evidence")} />
      </div>
      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t("Lifecycle Overview · assessment")}{' '}<code>{overview.assessment.snapshot_id}</code></h3><p>{ts(overview.assessment.created_at)}{' '}{t("· risk score")}{' '}{fmt(overview.assessment.risk_score)} · {s.observed_now}{' '}{t("observed /")}{' '}{s.not_observed_now}{' '}{t("not observed")}</p></div>
          <span className={`rc-chip ${ctx === 'RECORDED_CONTEXT' ? 'ok' : 'warn'}`}>{ctx === 'RECORDED_CONTEXT' ? t('RECORDED CONTEXT') : t('LEGACY SNAPSHOT')}</span>
        </div>
        {!overview.has_comparison && <div className="rc-notice">{t("First assessment of this entity — there is no previous assessment, so change-based counts (status changes, newly supported, resolved, inactive…) are zero unless a single assessment already records them.")}</div>}
        {(s.contradiction_added > 0 || s.uncertain_matches > 0 || s.evidence_changed_claims > 0) && (
          <div className="lc-mini-stats">
            {s.contradiction_added > 0 && <span><ChangeTypeChip type="CONTRADICTION_ADDED" /> <b>{s.contradiction_added}</b></span>}
            {s.uncertain_matches > 0 && <span><ChangeTypeChip type="UNCERTAIN_MATCH" /> <b>{s.uncertain_matches}</b></span>}
            {s.evidence_changed_claims > 0 && <span><ChangeTypeChip type="EVIDENCE_CHANGED" /> <b>{s.evidence_changed_claims}</b></span>}
          </div>
        )}
        <div className="lc-dist">
          <div>
            <h5 className="ep-h5">{t("By current lifecycle")}</h5>
            <div className="lc-chips">
              {LIFECYCLE_ORDER.filter((k) => (s.by_lifecycle[k] ?? 0) > 0).map((k) => (
                <span key={k} className="lc-dist-item"><LifecycleChip status={k} /><b>{s.by_lifecycle[k]}</b></span>
              ))}
              {Object.keys(s.by_lifecycle).length === 0 && <span className="muted ep-small">{t("No lifecycle status recorded.")}</span>}
            </div>
          </div>
          <div>
            <h5 className="ep-h5">{t("By verification status (observed)")}</h5>
            <div className="lc-chips">
              {Object.entries(s.by_verification).map(([k, v]) => <span key={k} className="lc-dist-item"><ClaimStatusChip status={k} /><b>{v}</b></span>)}
              {Object.keys(s.by_verification).length === 0 && <span className="muted ep-small">{t("No claim observed at this assessment.")}</span>}
            </div>
          </div>
        </div>
        <p className="muted rc-foot">{overview.independence_note}{' '}{t("· rules")}{' '}{overview.rules_version}</p>
        {hasTrails && overview.previous_assessment_id && (
          <AiEvolutionBlock entityId={entityId} previousAssessmentId={overview.previous_assessment_id} currentAssessmentId={overview.assessment.snapshot_id} />
        )}
      </section>
    </>
  )
}

// ============================== Change table (shared by ChangeExplorer / Compare) =================
function ChangeTable({ changes, onOpenClaim }: { changes: ClaimCompareChange[]; onOpenClaim: (id: string) => void }) {
  const { t } = useTranslation()
  if (changes.length === 0) return <p className="muted ep-small">{t("No persistent-claim changes were recorded in this scope.")}</p>
  return (
    <div className="rc-table-wrap">
      <table className="rc-table ep-click-table">
        <thead><tr><th>{t("Claim")}</th><th>{t("Dimension")}</th><th>{t("Previous status")}</th><th>{t("Current status")}</th><th>{t("Change type")}</th><th>{t("Evidence change")}</th><th>{t("Match")}</th><th>{t("Coverage")}</th><th>{t("Last observed")}</th></tr></thead>
        <tbody>
          {changes.map((c) => {
            const evc = c.evidence_changes
            return (
              <tr key={c.persistent_claim_id} className="clickable" onClick={() => onOpenClaim(c.persistent_claim_id)}>
                <td><b>{c.claim.length > 110 ? `${c.claim.slice(0, 110)}…` : c.claim}</b><br /><code>{c.persistent_claim_id}</code> · {String(c.event_type ?? '').replace(/_/g, ' ')}</td>
                <td>{c.dimension ? dimName(c.dimension, true) : '—'}</td>
                <td>{c.previous_status ? <ClaimStatusChip status={c.previous_status} /> : <span className="muted">{t("not observed")}</span>}{c.previous_lifecycle && <><br /><small className="muted">{t("lifecycle")}{' '}{c.previous_lifecycle}</small></>}</td>
                <td>{c.current_status ? <ClaimStatusChip status={c.current_status} /> : <span className="muted">{t("not observed")}</span>}{c.current_lifecycle && <><br /><small className="muted">{t("lifecycle")}{' '}{c.current_lifecycle}</small></>}</td>
                <td><ChangeTypeChips types={c.change_types} /></td>
                <td>
                  {c.new_evidence_ids.length === 0 && c.removed_evidence_ids.length === 0 && evc.status_changed.length === 0
                    ? <span className="muted">—</span>
                    : <small>
                      {c.new_evidence_ids.length > 0 && <span>+ {c.new_evidence_ids.join(', ')}<br /></span>}
                      {c.removed_evidence_ids.length > 0 && <span>− {c.removed_evidence_ids.join(', ')}<br /></span>}
                      {evc.status_changed.map((x) => <span key={x.evidence_id}>{x.evidence_id}: {x.from} → {x.to}<br /></span>)}
                    </small>}
                </td>
                <td>{c.match_result}{c.match_certainty !== null ? <><br /><small className="muted">{fmt(c.match_certainty, 2)}</small></> : null}</td>
                <td><span className={`rc-chip ${c.coverage_status === 'COVERED' ? 'ok' : 'warn'}`}>{c.coverage_status.replace(/_/g, ' ')}</span></td>
                <td>{ts(c.last_observed_at)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function SummaryChips({ cmp }: { cmp: ClaimCompareResponse }) {
  const { t } = useTranslation()
  const s = cmp.claims_summary
  const items: [string, number, string][] = [
    ['NEW_CLAIM', s.new_claims ?? 0, 'new claims'], ['CONTINUING_CLAIM', s.continuing_claims ?? 0, 'continuing'],
    ['STATUS_UPGRADED', s.status_changed ?? 0, 'status changes'], ['CONTRADICTION_ADDED', s.contradiction_added ?? 0, 'contradiction added'],
    ['CONTRADICTION_REMOVED', s.contradiction_removed ?? 0, 'contradiction removed'], ['CONFLICT_RESOLVED', s.conflict_resolved ?? 0, 'conflict resolved'],
    ['RESOLVED', s.resolved ?? 0, 'resolved'], ['INACTIVE', s.inactive ?? 0, 'inactive'], ['NOT_OBSERVED', s.not_observed ?? 0, 'not observed'],
    ['UNCERTAIN_MATCH', s.uncertain_matches ?? 0, 'uncertain matches'], ['EVIDENCE_CHANGED', s.evidence_changed ?? 0, 'evidence changed'],
  ]
  return (
    <div className="lc-chips lc-summary-chips">
      {items.map(([k, v]) => (
        <span key={k} className={`lc-sum-item ${v > 0 ? 'on' : 'off'}`} title={CHANGE_TYPE_META[k]?.label ?? k}>
          <ChangeTypeChip type={k} /> <b>{v}</b> <small className="muted">{t(items.find((i) => i[0] === k)?.[2] ?? '')}</small>
        </span>
      ))}
    </div>
  )
}

function RiskScorePanel({ cmp }: { cmp: ClaimCompareResponse }) {
  const { t } = useTranslation()
  const rc = cmp.risk_change
  const changed = rc.change_direction !== 'UNCHANGED'
  return (
    <div className="lc-risk-panel">
      <div className="lc-risk-main">
        <small>{t("RISK SCORE (RISK ENGINE · INDEPENDENT)")}</small>
        <div className="lc-risk-values">
          <b>{fmt(rc.previous_score)}</b><span>→</span><b>{fmt(rc.current_score)}</b>
          <Chip text={`${rc.change_direction}${rc.absolute_change !== null ? ` ${fmtSigned(rc.absolute_change, 2)}` : ''}`} color={changed ? (rc.absolute_change && rc.absolute_change > 0 ? '#ff7a80' : '#5fe0b8') : '#c3cfdb'} bg={changed ? 'rgba(240,182,84,.12)' : 'rgba(159,179,202,.12)'} />
        </div>
        <p className="muted ep-small">{rc.basis}</p>
      </div>
      <div className="lc-risk-flags">
        {cmp.risk_score_unchanged_but_claims_changed && (
          <div className="rc-notice"><b>{t("Risk score UNCHANGED — claim verification / evidence CHANGED.")}</b>{' '}{t("The claim & evidence evolution is substantive intelligence change without a risk score change; the score is not altered by claim lifecycle.")}</div>
        )}
        {!cmp.substantive_intelligence_change && <div className="lc-muted-box">{t("No claim or evidence changes were recorded between these two assessments.")}</div>}
        {rc.risk_score_changed && cmp.substantive_intelligence_change && <div className="lc-muted-box">{t("Risk score changed (")}{rc.change_direction}{t(") and claims/evidence changed — both are reported independently.")}</div>}
      </div>
    </div>
  )
}

function EvidenceSummaryBlock({ cmp, entityId, assessmentId, onOpenProvenance }: { cmp: ClaimCompareResponse; entityId: string; assessmentId: string | null; onOpenProvenance?: (i: { entityId: string; assessmentId?: string; evidenceId?: string }) => void }) {
  const { t } = useTranslation()
  const es = cmp.evidence_summary
  const openEv = (id: string) => onOpenProvenance?.({ entityId, assessmentId: assessmentId ?? undefined, evidenceId: id })
  const chip = (id: string, kind: string) => <EvSnapshotChip key={`${kind}-${id}`} evidenceId={id} status={null} onClick={() => openEv(id)} />
  const none = <span className="muted ep-small">{t("none")}</span>
  return (
    <section className="panel module-panel rc-section">
      <div className="panel-head"><div><h3>{t("Evidence summary between the two assessments")}</h3><p>{t("Aggregated from the recorded observation evidence snapshots (not from current evidence rows). Click an evidence item to open it in the Evidence Provenance Visualiser.")}</p></div></div>
      <div className="lc-ev-groups">
        <div className="lc-ev-group"><small>{t("Evidence added")}</small><div className="lc-ev-list">{es.new.length ? es.new.map((x) => chip(typeof x === 'string' ? x : x.evidence_id, 'new')) : none}</div></div>
        <div className="lc-ev-group"><small>{t("Evidence no longer associated (not revoked)")}</small><div className="lc-ev-list">{es.removed.length ? es.removed.map((x) => chip(x, 'rem')) : none}</div></div>
        <div className="lc-ev-group"><small>{t("Evidence status changed")}</small><div className="lc-ev-list">{es.status_changed.length ? es.status_changed.map((x) => <button key={x.evidence_id} className="lc-ev-chip" onClick={() => openEv(x.evidence_id)}><b>{x.evidence_id}</b><small>{x.from} → {x.to}</small></button>) : none}</div></div>
        <div className="lc-ev-group"><small>{t("Contradiction added")}</small><div className="lc-ev-list">{es.contradiction_added.length ? es.contradiction_added.map((x) => chip(x, 'ca')) : none}</div></div>
        <div className="lc-ev-group"><small>{t("Contradiction removed (not resolved)")}</small><div className="lc-ev-list">{es.contradiction_removed.length ? es.contradiction_removed.map((x) => chip(x, 'cr')) : none}</div></div>
        <div className="lc-ev-group"><small>{t("Conflict resolved")}</small><div className="lc-ev-list">{es.conflict_resolved.length ? es.conflict_resolved.map((x) => chip(x, 'fr')) : none}</div></div>
      </div>
    </section>
  )
}

// ============================== Claim Changes tab =================================================
function ChangesTab({ cmp, loading, onOpenClaim, onOpenProvenance, entityId }: { cmp: ClaimCompareResponse | null; loading: boolean; onOpenClaim: (id: string) => void; onOpenProvenance?: (i: { entityId: string; assessmentId?: string; evidenceId?: string }) => void; entityId: string }) {
  const { t } = useTranslation()
  const [lifecycleFilter, setLifecycleFilter] = useState('')
  const [dimFilter, setDimFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  useEffect(() => { setLifecycleFilter(''); setDimFilter(''); setTypeFilter('') }, [cmp?.previous_assessment?.snapshot_id, cmp?.current_assessment?.snapshot_id])
  if (!cmp) return <section className="panel module-panel rc-section"><div className="empty-note">{loading ? t('Loading claim changes…') : t('No claim change data.')}</div></section>
  if (cmp.no_previous_assessment) {
    return (
      <section className="panel module-panel rc-section">
        <div className="panel-head"><div><h3>{t("Claim Changes · assessment")}{' '}<code>{cmp.assessment?.snapshot_id}</code></h3><p>{t("First assessment — no previous assessment to compare against.")}</p></div></div>
        <div className="empty-note">{cmp.message}</div>
      </section>
    )
  }
  const filtered = cmp.changes.filter((c) =>
    (!lifecycleFilter || c.current_lifecycle === lifecycleFilter || c.previous_lifecycle === lifecycleFilter)
    && (!dimFilter || c.dimension === dimFilter) && (!typeFilter || c.change_types.includes(typeFilter)))
  const curr = cmp.current_assessment.snapshot_id
  return (
    <>
      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t("Claim Changes ·")}{' '}<code>{cmp.previous_assessment.snapshot_id}</code> → <code>{curr}</code></h3><p>{ts(cmp.previous_assessment.created_at)} → {ts(cmp.current_assessment.created_at)} · {cmp.changes.length}{' '}{t("persistent-claim change record(s)")}</p></div>
          <button className="rc-btn" onClick={() => onOpenProvenance?.({ entityId, assessmentId: curr })}>{t("Open Evidence Provenance →")}</button>
        </div>
        <RiskScorePanel cmp={cmp} />
        <SummaryChips cmp={cmp} />
        <div className="mon-form lc-filter-row">
          <select value={dimFilter} onChange={(e) => setDimFilter(e.target.value)}>
            <option value="">{t("All dimensions")}</option>
            {DIM_ORDER.map((d) => <option key={d} value={d}>{dimName(d)}</option>)}
          </select>
          <select value={lifecycleFilter} onChange={(e) => setLifecycleFilter(e.target.value)}>
            <option value="">{t("All lifecycle statuses")}</option>
            {LIFECYCLE_ORDER.map((s) => <option key={s} value={s}>{LIFECYCLE_META[s]?.label ?? s}</option>)}
          </select>
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="">{t("All change types")}</option>
            {CHANGE_FILTERS.map((t) => <option key={t} value={t}>{CHANGE_TYPE_META[t]?.label ?? t}</option>)}
          </select>
          <span className="muted ep-small">{filtered.length}{' '}{t("of")}{' '}{cmp.changes.length}</span>
        </div>
        <ChangeTable changes={filtered} onOpenClaim={onOpenClaim} />
        {cmp.limitations.length > 0 && <ul className="ep-limits" style={{ marginTop: 8 }}>{cmp.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>}
      </section>
      <EvidenceSummaryBlock cmp={cmp} entityId={entityId} assessmentId={curr} onOpenProvenance={onOpenProvenance} />
      <section className="panel module-panel rc-section">
        <AiEvolutionBlock entityId={entityId} previousAssessmentId={cmp.previous_assessment.snapshot_id} currentAssessmentId={curr} />
      </section>
    </>
  )
}

// ============================== Persistent Claims list =============================================
function ClaimsListTab({ claims, onOpenClaim }: { claims: PersistentClaimSummary[]; onOpenClaim: (id: string) => void }) {
  const { t } = useTranslation()
  const [lifecycleFilter, setLifecycleFilter] = useState('')
  const [dimFilter, setDimFilter] = useState('')
  const [changeFilter, setChangeFilter] = useState('')
  const filtered = claims.filter((c) =>
    (!lifecycleFilter || c.current_lifecycle_status === lifecycleFilter)
    && (!dimFilter || c.risk_dimension === dimFilter)
    && (!changeFilter || (c.change_types_latest ?? []).includes(changeFilter)))
  return (
    <section className="panel module-panel rc-section">
      <div className="panel-head"><div><h3>{t("Persistent Risk Claims (")}{claims.length})</h3><p>{t("Long-running risk-proposition identities across assessments. Click a row for the full detail (observations, evidence evolution, timeline, AI explanation).")}</p></div></div>
      {claims.length === 0 ? <div className="empty-note">{t("No persistent claims recorded for this entity.")}</div> : (
        <>
          <div className="mon-form lc-filter-row">
            <select value={lifecycleFilter} onChange={(e) => setLifecycleFilter(e.target.value)}>
              <option value="">{t("All lifecycle statuses")}</option>
              {LIFECYCLE_ORDER.map((s) => <option key={s} value={s}>{LIFECYCLE_META[s]?.label ?? s}</option>)}
            </select>
            <select value={dimFilter} onChange={(e) => setDimFilter(e.target.value)}>
              <option value="">{t("All dimensions")}</option>
              {DIM_ORDER.map((d) => <option key={d} value={d}>{dimName(d)}</option>)}
            </select>
            <select value={changeFilter} onChange={(e) => setChangeFilter(e.target.value)}>
              <option value="">{t("All latest change types")}</option>
              {CHANGE_FILTERS.map((t) => <option key={t} value={t}>{CHANGE_TYPE_META[t]?.label ?? t}</option>)}
            </select>
            <span className="muted ep-small">{filtered.length}{' '}{t("of")}{' '}{claims.length}</span>
          </div>
          <div className="rc-table-wrap">
            <table className="rc-table ep-click-table">
              <thead><tr><th>{t("Persistent claim")}</th><th>{t("Dimension")}</th><th>{t("Lifecycle")}</th><th>{t("Latest verification")}</th><th>{t("Latest change")}</th><th>{t("First observed")}</th><th>{t("Last observed")}</th><th>{t("Match certainty")}</th><th>{t("Obs.")}</th></tr></thead>
              <tbody>
                {filtered.map((c) => (
                  <tr key={c.persistent_claim_id} className="clickable" onClick={() => onOpenClaim(c.persistent_claim_id)}>
                    <td><b>{c.canonical_proposition.length > 120 ? `${c.canonical_proposition.slice(0, 120)}…` : c.canonical_proposition}</b><br /><code>{c.persistent_claim_id}</code> · {String(c.event_type ?? '').replace(/_/g, ' ')}</td>
                    <td>{c.risk_dimension ? dimName(c.risk_dimension, true) : '—'}</td>
                    <td><LifecycleChip status={c.current_lifecycle_status} /></td>
                    <td>{c.latest_verification_status ? <ClaimStatusChip status={c.latest_verification_status} /> : <span className="muted">—</span>}</td>
                    <td><ChangeTypeChips types={c.change_types_latest ?? []} /></td>
                    <td>{ts(c.first_observed_at)}</td>
                    <td>{ts(c.last_observed_at)}</td>
                    <td>{fmt(c.match_certainty, 2)}</td>
                    <td>{c.observation_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}

// ============================== Compare tab ==========================================================
function CompareTab({ cmp, entityId, prevId, currId, onOpenClaim, onOpenProvenance, hasPair }: {
  cmp: ClaimCompareResponse | null; entityId: string; prevId: string | null; currId: string | null
  onOpenClaim: (id: string) => void; onOpenProvenance?: (i: { entityId: string; assessmentId?: string; evidenceId?: string }) => void; hasPair: boolean
}) {
  const { t } = useTranslation()
  if (!cmp) return <section className="panel module-panel rc-section"><div className="empty-note">{hasPair ? t('Loading pairwise comparison…') : t('Select two assessments.')}</div></section>
  const ctxChip = (s: string | undefined) => <span className={`rc-chip ${s === 'RECORDED_CONTEXT' ? 'ok' : 'warn'}`}>{s === 'RECORDED_CONTEXT' ? t('recorded context') : t('legacy snapshot')}</span>
  return (
    <>
      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t("Pairwise Assessment Comparison")}</h3><p><code>{cmp.previous_assessment.snapshot_id}</code> {ctxChip(cmp.previous_assessment.context_status)} → <code>{cmp.current_assessment.snapshot_id}</code> {ctxChip(cmp.current_assessment.context_status)}</p></div>
          <button className="rc-btn" onClick={() => onOpenProvenance?.({ entityId, assessmentId: currId ?? undefined })}>{t("Open Evidence Provenance Visualiser →")}</button>
        </div>
        <RiskScorePanel cmp={cmp} />
        <SummaryChips cmp={cmp} />
        <ChangeTable changes={cmp.changes} onOpenClaim={onOpenClaim} />
      </section>
      <EvidenceSummaryBlock cmp={cmp} entityId={entityId} assessmentId={currId} onOpenProvenance={onOpenProvenance} />
      <section className="panel module-panel rc-section">
        <div className="panel-head"><div><h3>{t("Coverage comparison")}</h3></div></div>
        <div className="lc-dist">
          <div><h5 className="ep-h5">{t("Previous assessment")}</h5><div className="ep-kv"><span>{t("Context")}</span><b>{cmp.coverage.previous.context_status}</b></div><div className="ep-kv"><span>{t("Evidence state basis")}</span><b><code>{cmp.coverage.previous.evidence_state_basis}</code></b></div></div>
          <div><h5 className="ep-h5">{t("Current assessment")}</h5><div className="ep-kv"><span>{t("Context")}</span><b>{cmp.coverage.current.context_status}</b></div><div className="ep-kv"><span>{t("Evidence state basis")}</span><b><code>{cmp.coverage.current.evidence_state_basis}</code></b></div></div>
        </div>
        {cmp.coverage.differences.length > 0 && <div className="rc-notice warn">{cmp.coverage.differences.join(' ')}</div>}
        <p className="muted rc-foot">{cmp.independence_note}</p>
        {cmp.limitations.length > 0 && <ul className="ep-limits">{cmp.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>}
      </section>
      <section className="panel module-panel rc-section">
        <AiEvolutionBlock entityId={entityId} previousAssessmentId={prevId} currentAssessmentId={currId} />
      </section>
    </>
  )
}

// ============================== Longitudinal tab =====================================================
function LongitudinalTab({ data, claims, claimFilter, setClaimFilter, onOpenClaim }: {
  data: ClaimLongitudinalResponse | null; claims: PersistentClaimSummary[]; claimFilter: string; setClaimFilter: (v: string) => void; onOpenClaim: (id: string) => void
}) {
  const { t } = useTranslation()
  if (!data) return <section className="panel module-panel rc-section"><div className="empty-note">{t("Loading longitudinal history…")}</div></section>
  const propById = new Map(claims.map((c) => [c.persistent_claim_id, c]))
  return (
    <>
      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t("Longitudinal Tracking ·")}{' '}{data.label}</h3><p>{t("Every assessment in chronological order with its claim observations (verification status, lifecycle transition, evidence snapshot, change explanation).")}</p></div>
          <select value={claimFilter} onChange={(e) => setClaimFilter(e.target.value)}>
            <option value="">{t("All persistent claims")}</option>
            {claims.map((c) => <option key={c.persistent_claim_id} value={c.persistent_claim_id}>{c.persistent_claim_id} · {String(c.event_type ?? '').replace(/_/g, ' ')}</option>)}
          </select>
        </div>
        {data.assessments.length === 0 && <div className="empty-note">{t("No assessments recorded for this entity.")}</div>}
      </section>
      {data.assessments.map((a) => (
        <section className="panel module-panel rc-section lc-long-assess" key={a.assessment_id}>
          <div className="panel-head">
            <div><h3>{t("Assessment #")}{a.index} · <code>{a.assessment_id}</code></h3><p>{t("risk score")}{' '}{fmt(a.risk_score)} · {ts(a.created_at)} · {a.observation_count}{' '}{t("observation(s)")}</p></div>
            <span className={`rc-chip ${a.context_status === 'RECORDED_CONTEXT' ? 'ok' : 'warn'}`}>{a.context_status === 'RECORDED_CONTEXT' ? t('recorded context') : t('legacy · context unavailable')}</span>
          </div>
          {a.observations.length === 0 ? <p className="muted ep-small">{t("No persistent-claim observation at this assessment.")}</p> : (
            <div className="lc-long-obs">
              {a.observations.map((o) => {
                const prop = propById.get(o.persistent_claim_id)
                return (
                  <button key={o.observation_id} className={`lc-long-row ${o.observation_result === 'NOT_OBSERVED' ? 'not-observed' : ''}`} onClick={() => onOpenClaim(o.persistent_claim_id)}>
                    <span className="lc-long-main">
                      <b>{prop ? (prop.canonical_proposition.length > 90 ? `${prop.canonical_proposition.slice(0, 90)}…` : prop.canonical_proposition) : o.persistent_claim_id}</b>
                      <small className="muted"><code>{o.persistent_claim_id}</code>{prop?.risk_dimension ? ` · ${dimName(prop.risk_dimension, true)}` : ''}</small>
                    </span>
                    <span className="lc-long-status">
                      {o.observation_result === 'OBSERVED'
                        ? <ClaimStatusChip status={o.verification_status ?? ''} />
                        : <Chip text={o.observation_result} color="#c3cfdb" bg="rgba(159,179,202,.14)" />}
                      <LifecycleChip status={o.lifecycle_status_after} />
                      <ChangeTypeChips types={o.change_types || []} />
                    </span>
                    <small className="lc-long-explain muted">{o.change_explanation}</small>
                  </button>
                )
              })}
            </div>
          )}
        </section>
      ))}
    </>
  )
}

// ============================== Timeline & Evidence tab ================================================
function TimelineTab({ claims, selectedClaimId, setSelectedClaimId, detail, loading, onOpenClaim, onOpenProvenance, historyLabel }: {
  claims: PersistentClaimSummary[]; selectedClaimId: string; setSelectedClaimId: (v: string) => void
  detail: PersistentClaimDetail | null; loading: boolean; onOpenClaim: (id: string) => void
  onOpenProvenance?: (i: { entityId: string; assessmentId?: string; evidenceId?: string }) => void; historyLabel: (id: string) => string
}) {
  const { t } = useTranslation()
  return (
    <>
      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t("Timeline & Evidence Evolution")}</h3><p>{t("Pick a persistent claim to see its complete history from first observation to now. Every node is backed by a stored observation / evidence snapshot. Evidence detail is reused from the Evidence Provenance Visualiser (Phase 13B).")}</p></div>
          <select value={selectedClaimId} onChange={(e) => setSelectedClaimId(e.target.value)} style={{ maxWidth: 420 }}>
            <option value="">{t("Select a persistent claim…")}</option>
            {claims.map((c) => <option key={c.persistent_claim_id} value={c.persistent_claim_id}>{c.persistent_claim_id} · {String(c.event_type ?? '').replace(/_/g, ' ')} · {c.current_lifecycle_status}</option>)}
          </select>
        </div>
        {!selectedClaimId && <div className="empty-note">{claims.length === 0 ? 'No persistent claims for this entity.' : 'Select a persistent claim above (or click any claim in another tab) to open its detail drawer.'}</div>}
        {selectedClaimId && loading && !detail && <div className="empty-note">{t("Loading claim history…")}</div>}
      </section>
      {detail && (
        <>
          <section className="panel module-panel rc-section">
            <div className="panel-head">
              <div><h3>{detail.canonical_proposition}</h3><p><code>{detail.persistent_claim_id}</code> · {detail.observation_count}{' '}{t("observations · first observed")}{' '}{ts(detail.first_observed_at)}{' '}{t("· last observed")}{' '}{ts(detail.last_observed_at)}</p></div>
              <div className="mon-actions"><LifecycleChip status={detail.current_lifecycle_status} /><button className="rc-btn primary" onClick={() => onOpenClaim(detail.persistent_claim_id)}>{t("Open claim detail")}</button></div>
            </div>
            <div className="ep-kv"><span>{t("Entity")}</span><b>{detail.entity_id} · {detail.data_nature}</b></div>
            <div className="ep-kv"><span>{t("Dimension / event type")}</span><b>{dimName(detail.risk_dimension)} · {String(detail.event_type ?? '').replace(/_/g, ' ')}</b></div>
          </section>
          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Temporal timeline (")}{detail.timeline.length}{' '}{t("events)")}</h3><p>{t("Claim created · verification pending · new evidence · evidence verified · status upgraded · contradiction added/removed · conflict resolved · resolved · inactive · not observed.")}</p></div></div>
            <TimelineList events={detail.timeline} assessmentLabel={historyLabel} />
          </section>
          <section className="panel module-panel rc-section">
            <div className="panel-head"><div><h3>{t("Evidence evolution (")}{detail.evidence_evolution.length}{' '}{t("evidence items)")}</h3><p>{t("Evidence status across observations (recorded snapshots — never re-read from current rows).")}</p></div></div>
            {detail.evidence_evolution.length === 0 ? <p className="muted ep-small">{t("No evidence recorded for this claim.")}</p> : detail.evidence_evolution.map((e) => (
              <div className="lc-evo-item" key={e.evidence_id}>
                <div className="lc-evo-head">
                  <EvSnapshotChip evidenceId={e.evidence_id} status={e.current_status} onClick={() => onOpenProvenance?.({ entityId: detail.entity_id, assessmentId: e.last_observed_assessment_id ?? undefined, evidenceId: e.evidence_id })} />
                  <small className="muted">{e.source_name ?? 'unknown source'}{e.source_url ? <> · <a href={e.source_url} target="_blank" rel="noreferrer">{t("source ↗")}</a></> : null}</small>
                  <button className="rc-btn" onClick={() => onOpenProvenance?.({ entityId: detail.entity_id, assessmentId: e.last_observed_assessment_id ?? undefined, evidenceId: e.evidence_id })}>{t("Open in Evidence Provenance ↗")}</button>
                </div>
                <div className="lc-evo-track">
                  {e.observations.map((o) => (
                    <span key={o.observation_id} className="lc-evo-step"><small className="muted">{historyLabel(o.assessment_id)}</small><Chip text={`${o.status ?? '—'} · ${o.relationship.toLowerCase()}`} color={evStatusMeta(o.status).color} bg={evStatusMeta(o.status).bg} /></span>
                  ))}
                  {e.no_longer_associated_at && <span className="lc-evo-gone">{t("no longer associated at")}{' '}<code>{historyLabel(e.no_longer_associated_at)}</code>{' '}{t("(not revoked)")}</span>}
                </div>
                {e.status_changes.length > 0 && <p className="ep-rules">{t("Status changes:")}{' '}{e.status_changes.map((s, i) => <span key={i}><code>{s.from} → {s.to}</code>{' '}{t("at")}{' '}<code>{historyLabel(s.at_assessment_id)}</code> </span>)}</p>}
              </div>
            ))}
          </section>
          <section className="panel module-panel rc-section">
            <AiEvolutionBlock entityId={detail.entity_id} persistentClaimId={detail.persistent_claim_id} />
          </section>
        </>
      )}
    </>
  )
}
