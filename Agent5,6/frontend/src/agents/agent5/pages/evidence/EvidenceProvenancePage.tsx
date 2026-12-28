import { useCallback, useEffect, useState } from 'react'
import { api } from '../../../../shared/services/api'
import type { AuditTrailListItem, ChangeEntity, ClaimsResponse } from '../../../../shared/types'
import AuditTrailTab from './AuditTrailTab'
import ClaimsTab from './ClaimsTab'
import GapsTab from './GapsTab'
import ProvenanceVisualiser from './ProvenanceVisualiser'
import QualityTab from './QualityTab'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

const TABS: { id: string; label: string }[] = [
  { id: 'visualiser', label: 'Provenance Visualiser' },
  { id: 'claims', label: 'Claim Verification' },
  { id: 'quality', label: 'Evidence Quality' },
  { id: 'gaps', label: 'Evidence Gaps' },
  { id: 'audit', label: 'Assessment Audit Trail' },
]

function pickDefaultEntity(list: ChangeEntity[]): string {
  const real = list.filter((e) => e.data_nature === 'REAL')
  const preferred = real.find((e) => e.entity_id === 'mon-servicenow-inc')
    ?? real.find((e) => e.has_comparison)
    ?? real[0]
  return (preferred ?? list[0])?.entity_id ?? ''
}

export default function EvidenceProvenancePage({ intent, onIntentConsumed, initialTab }: { intent?: { entityId: string; assessmentId?: string; evidenceId?: string; claimId?: string } | null; onIntentConsumed?: () => void; initialTab?: string } = {}) {
  const { t } = useTranslation()
  // Module 06 subpages open this page on an existing tab (visualiser / claims / quality / audit); internal tabs remain unchanged.
  const [tab, setTab] = useState(() => (initialTab && TABS.some((t) => t.id === initialTab) ? initialTab : 'visualiser'))
  const [entities, setEntities] = useState<ChangeEntity[]>([])
  const [entityId, setEntityIdState] = useState('')
  const [trails, setTrails] = useState<AuditTrailListItem[]>([])
  const [trailsEntityId, setTrailsEntityId] = useState('')
  const [assessmentId, setAssessmentId] = useState<string | null>(null)
  const [claimsData, setClaimsData] = useState<ClaimsResponse | null>(null)
  const [pendingClaimFocus, setPendingClaimFocus] = useState<string | null>(null)
  const [pendingNodeFocus, setPendingNodeFocus] = useState<string | null>(null)
  const [refreshToken] = useState(0)
  const [error, setError] = useState('')

  useEffect(() => {
    void (async () => {
      try {
        const list = await api.corporateEntities()
        setEntities(list)
        setEntityIdState(pickDefaultEntity(list))
      } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not load assessed entities')) }
    })()
  }, [])

  // trails + default assessment whenever the entity changes
  useEffect(() => {
    if (!entityId) return
    let cancelled = false
    setTrails([]); setAssessmentId(null); setClaimsData(null); setPendingClaimFocus(null)
    void (async () => {
      try {
        const res = await api.auditTrails(entityId)
        if (cancelled) return
        setTrails(res.trails)
        setTrailsEntityId(entityId)
        const recorded = [...res.trails].reverse().find((t) => t.context_status === 'RECORDED_CONTEXT')
        const chosen = recorded ?? res.trails[res.trails.length - 1]
        setAssessmentId(chosen?.snapshot_id ?? null)
      } catch (e) { if (!cancelled) setError(e instanceof Error ? e.message : tStatic('Could not load assessments')) }
    })()
    return () => { cancelled = true }
  }, [entityId, refreshToken])

  // claims for the selected assessment (shared by the visualiser and the claims tab)
  useEffect(() => {
    if (!entityId || !assessmentId || trailsEntityId !== entityId || !trails.some((t) => t.snapshot_id === assessmentId)) return
    let cancelled = false
    void api.corporateClaims(entityId, assessmentId)
      .then((res) => { if (!cancelled) setClaimsData(res) })
      .catch(() => { if (!cancelled) setClaimsData(null) })
    return () => { cancelled = true }
  }, [entityId, assessmentId, trails, trailsEntityId, refreshToken])

  // deep-link intent (e.g. from Claim Lifecycle): select entity + assessment, open the visualiser and focus the evidence node
  useEffect(() => {
    if (!intent) return
    if (intent.entityId && intent.entityId !== entityId) { setEntityIdState(intent.entityId); return }
    if (trailsEntityId !== entityId || trails.length === 0) return
    if (intent.assessmentId && assessmentId !== intent.assessmentId) {
      if (trails.some((t) => t.snapshot_id === intent.assessmentId)) setAssessmentId(intent.assessmentId)
      return
    }
    setTab('visualiser')
    if (intent.evidenceId) setPendingNodeFocus(`evidence:${intent.evidenceId}`)
    if (intent.claimId) setPendingClaimFocus(intent.claimId)
    onIntentConsumed?.()
  }, [intent, entityId, trails, trailsEntityId, assessmentId, onIntentConsumed])

  const setEntityId = useCallback((id: string) => { setEntityIdState(id); setError('') }, [])
  const current = entities.find((e) => e.entity_id === entityId)
  const entityLabel = claimsData?.label ?? current?.label ?? entityId
  const dataNature = claimsData?.data_nature ?? current?.data_nature ?? 'REAL'
  const openClaimInVisualiser = (claimId: string) => { setPendingClaimFocus(claimId); setTab('visualiser') }

  const tabProps = {
    entityId, assessmentId, entities, setEntityId, trails, trailsEntityId, setAssessmentId, refreshToken,
  }

  return (
    <div className={`corp-module ep-page ${tab === 'visualiser' ? 'ep-page-vis' : ''}`}>
      <div className="ep-page-head">
        {tab !== 'visualiser' && (
          <div>
            <h2>{t("Evidence Provenance & Verification")}</h2>
            <p>{t("Trace every risk judgment from assessment → dimension → driver → event → evidence → original source, verify the claims and find what is still missing.")}</p>
          </div>
        )}
        <div className="ep-tabs" role="tablist">
          {TABS.map((tb) => <button key={tb.id} role="tab" aria-selected={tab === tb.id} className={`ep-tab-btn ${tab === tb.id ? 'active' : ''}`} onClick={() => setTab(tb.id)}>{t(tb.label)}</button>)}
        </div>
      </div>
      {error && <div className="error-box">{error}</div>}

      {tab === 'visualiser' && (
        <ProvenanceVisualiser
          entities={entities} entityId={entityId} onSelectEntity={setEntityId}
          entityLabel={entityLabel} dataNature={dataNature}
          trails={trails} trailsEntityId={trailsEntityId} assessmentId={assessmentId} onSelectAssessment={setAssessmentId}
          claimsData={claimsData}
          pendingClaimFocus={pendingClaimFocus} onConsumeClaimFocus={() => setPendingClaimFocus(null)}
          pendingNodeFocus={pendingNodeFocus} onConsumeNodeFocus={() => setPendingNodeFocus(null)}
          refreshToken={refreshToken}
        />
      )}
      {tab === 'claims' && <ClaimsTab {...tabProps} claimsData={claimsData} onOpenVisualiserClaim={openClaimInVisualiser} />}
      {tab === 'quality' && <QualityTab {...tabProps} />}
      {tab === 'gaps' && <GapsTab {...tabProps} />}
      {tab === 'audit' && <AuditTrailTab {...tabProps} />}
      {tab === 'visualiser' && !assessmentId && !error && (
        <div className="panel module-panel rc-section"><div className="empty-note">{entities.length === 0 ? t('No assessed entities available.') : t('Loading assessment context…')}</div></div>
      )}
    </div>
  )
}
