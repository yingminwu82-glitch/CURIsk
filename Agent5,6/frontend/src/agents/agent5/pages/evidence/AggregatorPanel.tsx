import type { ClaimsResponse, EvidenceGraph, EvidenceGraphEdge, EvidenceGraphNode, RiskClaim } from '../../../../shared/types'
import { dimName, fmt, fmtSigned, ts } from '../change/helpers'
import { ClaimDetailBody, ClaimStatusChip, EvidenceExplanationBlock, Chip, evStatusMeta, claimStatusMeta, ROLE_META, TierChip, INDEPENDENCE_LABEL } from './shared'
import { useTranslation } from '../../i18n/useTranslation'

export type RightView = { kind: 'claim'; claimId: string } | { kind: 'node'; id: string } | { kind: 'edge'; id: string } | null

export function AggregatorPanel({ graph, rightView, claimsData, entityId, assessmentId, onFocusNode, onFocusClaim }: {
  graph: EvidenceGraph; rightView: RightView; claimsData: ClaimsResponse | null
  entityId: string; assessmentId: string | null
  onFocusNode: (id: string) => void; onFocusClaim: (claimId: string) => void
}) {
  const { t } = useTranslation()
  const nodeById = new Map(graph.nodes.map((n) => [n.id, n]))
  const edgeById = new Map(graph.edges.map((e) => [e.id, e]))

  if (!rightView) {
    const statusCounts = claimsData?.summary.by_status ?? {}
    return (
      <div className="ep-agg-empty">
        <h4>{t("Nothing selected")}</h4>
        <p>{t("Click a claim in the Claim Context panel, or any node / relationship in the graph, to see its evidence chain here.")}</p>
        <div className="ep-agg-section">
          <small>{t("Assessment")}</small>
          <div className="ep-kv"><span>{t("Entity")}</span><b>{graph.label}</b></div>
          <div className="ep-kv"><span>{t("Snapshot")}</span><b><code>{graph.assessment.snapshot_id}</code></b></div>
          <div className="ep-kv"><span>{t("Risk score")}</span><b>{fmt(graph.assessment.risk_score)} ({graph.assessment.risk_level})</b></div>
          <div className="ep-kv"><span>{t("Context")}</span><b>{graph.context_status === 'RECORDED_CONTEXT' ? t('Recorded snapshot context') : t('LEGACY · historical context unavailable')}</b></div>
          <div className="ep-kv"><span>{t("Evidence state basis")}</span><b><code>{graph.evidence_state_basis}</code></b></div>
        </div>
        <div className="ep-agg-section">
          <small>{t("Claims by verification status")}</small>
          {['SUPPORTED', 'PARTIALLY_SUPPORTED', 'PENDING_VERIFICATION', 'CONTRADICTED', 'INSUFFICIENT_EVIDENCE'].map((k) => (
            <div className="ep-kv" key={k}><span><ClaimStatusChip status={k} /></span><b>{statusCounts[k] ?? 0}</b></div>
          ))}
        </div>
        <div className="ep-agg-section">
          <small>{t("Node legend")}</small>
          <div className="ep-legend">
            <span><i style={{ background: '#f2b134' }} />{t("Assessment")}</span>
            <span><i style={{ background: '#b8862a' }} />{t("Risk Dimension")}</span>
            <span><i style={{ background: '#31465f' }} />{t("Risk Driver")}</span>
            <span><i style={{ background: '#1b4f66' }} />{t("Event")}</span>
            <span><i style={{ background: '#e05656' }} />{t("Evidence (by status)")}</span>
            <span><i style={{ background: '#4a5d75' }} />{t("Original Source")}</span>
          </div>
          <p className="muted ep-small">{t("Dashed edges are rule-based (INFERRED, e.g. event→dimension attribution); solid edges are recorded relations.")}</p>
        </div>
      </div>
    )
  }

  if (rightView.kind === 'claim') {
    const g = graph.claims.find((c) => c.claim_id === rightView.claimId)
    const full: RiskClaim | undefined = claimsData?.claims.find((c) => c.claim_id === rightView.claimId)
    const evIds = g ? [...g.supporting_evidence_ids, ...g.contradicting_evidence_ids, ...g.pending_evidence_ids] : []
    const evNodes = evIds.map((id) => nodeById.get(`evidence:${id}`)).filter(Boolean) as EvidenceGraphNode[]
    const sourceNodes = new Map<string, EvidenceGraphNode>()
    for (const ev of evNodes) {
      const srcId = ev.data.source_id as string | undefined
      if (srcId) {
        const sn = nodeById.get(`source:${srcId}`)
        if (sn) sourceNodes.set(sn.id, sn)
      }
    }
    return (
      <div className="ep-agg">
        <div className="ep-agg-title"><span className="ep-agg-kicker">{t("CLAIM")}</span><code>{rightView.claimId}</code></div>
        {full ? (
          <ClaimDetailBody claim={full} entityId={entityId} assessmentId={assessmentId} explanation={false}
            onEvidenceClick={(id) => onFocusNode(`evidence:${id}`)} onEventClick={(id) => onFocusNode(`event:${id}`)} />
        ) : g ? <p>{g.claim_text}</p> : <p className="muted">{t("Claim not found in this graph.")}</p>}
        {evIds.length > 0 && (
          <>
            <h5 className="ep-h5">{t("Evidence chain (current view)")}</h5>
            <div className="ep-agg-list">
              {evIds.map((id) => {
                const n = nodeById.get(`evidence:${id}`)
                const st = n?.data.verification_status as string | null | undefined
                const m = evStatusMeta(st)
                return (
                  <button key={id} className="ep-agg-item" onClick={() => onFocusNode(`evidence:${id}`)}>
                    <span className="ep-dot" style={{ background: m.color }} />
                    <span className="ep-agg-item-main"><b>{id}</b><small>{n?.data.source_name ?? t('unknown source')} · {m.label}</small></span>
                  </button>
                )
              })}
            </div>
          </>
        )}
        {g && g.related_event_ids.length > 0 && (
          <>
            <h5 className="ep-h5">{t("Connected events")}</h5>
            <div className="ep-agg-list">
              {g.related_event_ids.map((id) => {
                const n = nodeById.get(`event:${id}`)
                return (
                  <button key={id} className="ep-agg-item" onClick={() => onFocusNode(`event:${id}`)}>
                    <span className="ep-dot" style={{ background: '#3f8fb0' }} />
                    <span className="ep-agg-item-main"><b>{id}</b><small>{String(n?.data.event_type ?? '').replace(/_/g, ' ')} · {ts(n?.data.event_time as string | undefined)}</small></span>
                  </button>
                )
              })}
            </div>
          </>
        )}
        {sourceNodes.size > 0 && (
          <>
            <h5 className="ep-h5">{t("Upstream sources")}</h5>
            <div className="ep-agg-list">
              {[...sourceNodes.values()].map((n) => (
                <button key={n.id} className="ep-agg-item" onClick={() => onFocusNode(n.id)}>
                  <span className="ep-dot" style={{ background: '#5d738c' }} />
                  <span className="ep-agg-item-main"><b>{n.label}</b><small>{String(n.data.source_type ?? '')}</small></span>
                </button>
              ))}
            </div>
          </>
        )}
        {full && <EvidenceExplanationBlock entityId={entityId} assessmentId={assessmentId} claimId={full.claim_id} compact />}
      </div>
    )
  }

  if (rightView.kind === 'edge') {
    const e = edgeById.get(rightView.id)
    if (!e) return <p className="muted">{t("Relationship not found.")}</p>
    return <EdgeDetails edge={e} graph={graph} />
  }

  const n = nodeById.get(rightView.id)
  if (!n) return <p className="muted">{t("Node not found.")}</p>
  if (n.kind === 'evidence') {
    const claimId = n.data.claim_id as string | null
    const claim = claimId ? graph.claims.find((c) => c.claim_id === claimId) : null
    return <EvidenceNodeDetails node={n} graph={graph} claim={claim ?? null} onFocusNode={onFocusNode} />
  }
  return <NodeDetails node={n} graph={graph} onFocusNode={onFocusNode} onFocusClaim={onFocusClaim} />
}

function EdgeDetails({ edge, graph }: { edge: EvidenceGraphEdge; graph: EvidenceGraph }) {
  const { t } = useTranslation()
  const src = graph.nodes.find((n) => n.id === edge.source)
  const tgt = graph.nodes.find((n) => n.id === edge.target)
  const d = edge.data ?? {}
  const skip = new Set(['relation', 'basis', 'tier', 'id', 'label'])
  return (
    <div className="ep-agg">
      <div className="ep-agg-title"><span className="ep-agg-kicker">{t("RELATIONSHIP")}</span><code>{edge.relation}</code></div>
      <div className="ep-kv"><span>{t("From")}</span><b>{src?.label ?? edge.source}<br /><code>{edge.source}</code></b></div>
      <div className="ep-kv"><span>{t("To")}</span><b>{tgt?.label ?? edge.target}<br /><code>{edge.target}</code></b></div>
      <div className="ep-kv"><span>{t("Label")}</span><b>{edge.label ?? '—'}</b></div>
      <div className="ep-kv"><span>{t("Tier")}</span><b><TierChip tier={d.tier ?? 'OBSERVED'} /></b></div>
      <h5 className="ep-h5">{t("Relationship basis")}</h5>
      <p className="ep-explain-text">{d.basis ?? '—'}</p>
      {Object.entries(d).filter(([k]) => !skip.has(k)).map(([k, v]) => (
        <div className="ep-kv" key={k}><span>{k.replace(/_/g, ' ')}</span><b>{v === null || v === undefined ? '—' : String(v)}</b></div>
      ))}
      {d.tier === 'INFERRED' && <p className="muted ep-small">{t("This relation is rule-based (derived from the event-type taxonomy), not a recorded direct link. It is shown as a dashed edge.")}</p>}
    </div>
  )
}

function EvidenceNodeDetails({ node, graph, claim, onFocusNode }: { node: EvidenceGraphNode; graph: EvidenceGraph; claim: EvidenceGraph['claims'][number] | null; onFocusNode: (id: string) => void }) {
  const { t } = useTranslation()
  const d = node.data
  const status = (d.verification_status ?? null) as string | null
  const meta = evStatusMeta(status)
  const evEdges = graph.edges.filter((e) => e.target === node.id && e.source.startsWith('event:'))
  const srcEdges = graph.edges.filter((e) => e.source === node.id && e.target.startsWith('source:'))
  return (
    <div className="ep-agg">
      <div className="ep-agg-title"><span className="ep-agg-kicker">{t("EVIDENCE")}</span><code>{d.evidence_id}</code></div>
      <div className="ep-detail-status"><Chip text={meta.label} color={meta.color} bg={meta.bg} /><span className="muted ep-small">· {ROLE_META[String(d.role)]?.label ?? d.role}</span></div>
      <div className="ep-kv"><span>{t("Evidence status")}</span><b><code>{status ?? 'NOT_RECORDED'}</code>{d.status_basis === 'CURRENT_RECORDED_STATE' ? ` ${t('(current recorded state)')}` : ''}</b></div>
      <div className="ep-kv"><span>{t("Evidence type")}</span><b>{String(d.role ?? 'UNKNOWN').toLowerCase()}{' '}{t("evidence ·")}{' '}{status ?? t('status not recorded')}</b></div>
      <div className="ep-kv"><span>{t("Source name")}</span><b>{d.source_name ?? t('Unknown')}</b></div>
      <div className="ep-kv"><span>{t("Source type")}</span><b>{d.source_type ?? '—'}</b></div>
      <div className="ep-kv"><span>{t("Original source URL")}</span><b>{d.source_url ? <a href={d.source_url} target="_blank" rel="noreferrer">{t("open original source ↗")}</a> : t('not recorded')}</b></div>
      <div className="ep-kv"><span>{t("Published")}</span><b>{ts(d.published_at)}</b></div>
      <div className="ep-kv"><span>{t("Collected")}</span><b>{ts(d.collected_at)}</b></div>
      <div className="ep-kv"><span>{t("Source reliability (recorded)")}</span><b>{String(d.source_reliability_display ?? t('Unknown'))}</b></div>
      <div className="ep-kv"><span>{t("Independent sources")}</span><b>{Array.isArray(d.independent_sources) ? (d.independent_sources as string[]).join(', ') : t('Unknown (no metadata)')}</b></div>
      <div className="ep-kv"><span>{t("Independence status")}</span><b>{INDEPENDENCE_LABEL[String(d.independence_status)] ?? d.independence_status}</b></div>
      <div className="ep-kv"><span>{t("Reprint")}</span><b>{d.is_reprint === null || d.is_reprint === undefined ? t('Unknown') : d.is_reprint ? t('Yes — not independent') : t('No')}</b></div>
      <div className="ep-kv"><span>{t("Traceability")}</span><b>{String(d.traceability_status ?? '—')}</b></div>
      {d.contradiction_group_id && <div className="ep-kv"><span>{t("Contradiction group")}</span><b><code>{String(d.contradiction_group_id)}</code></b></div>}
      {evEdges.length > 0 && (
        <>
          <h5 className="ep-h5">{t("Related events")}</h5>
          <div className="ep-agg-list">{evEdges.map((e) => {
            const n = graph.nodes.find((x) => x.id === e.source)
            return <button key={e.id} className="ep-agg-item" onClick={() => onFocusNode(e.source)}><span className="ep-dot" style={{ background: '#3f8fb0' }} /><span className="ep-agg-item-main"><b>{n?.data.event_id}</b><small>{String(n?.data.event_type ?? '').replace(/_/g, ' ')} · {e.label}</small></span></button>
          })}</div>
        </>
      )}
      {srcEdges.length > 0 && (
        <>
          <h5 className="ep-h5">{t("Original source")}</h5>
          <div className="ep-agg-list">{srcEdges.map((e) => {
            const n = graph.nodes.find((x) => x.id === e.target)
            return <button key={e.id} className="ep-agg-item" onClick={() => onFocusNode(e.target)}><span className="ep-dot" style={{ background: '#5d738c' }} /><span className="ep-agg-item-main"><b>{n?.label}</b><small>{String(n?.data.source_type ?? '')}</small></span></button>
          })}</div>
        </>
      )}
      {claim && (
        <>
          <h5 className="ep-h5">{t("Related claim")}</h5>
          <button className="ep-agg-item" onClick={() => onFocusNode(`event:${claim.related_event_id}`)}>
            <span className="ep-dot" style={{ background: claimStatusMeta(claim.verification_status).color }} />
            <span className="ep-agg-item-main"><b>{claim.claim_id}</b><small>{claim.claim_text}</small></span>
          </button>
        </>
      )}
      {d.verification_notes && <><h5 className="ep-h5">{t("Recorded provenance notes")}</h5><p className="muted ep-small">{String(d.verification_notes)}</p></>}
    </div>
  )
}

function NodeDetails({ node, graph, onFocusNode, onFocusClaim }: {
  node: EvidenceGraphNode; graph: EvidenceGraph; onFocusNode: (id: string) => void; onFocusClaim: (id: string) => void
}) {
  const { t } = useTranslation()
  const d = node.data ?? {}
  const childrenOf = (id: string) => graph.edges.filter((e) => e.source === id).map((e) => e.target)
  const names = (ids: string[]) => ids.map((id) => graph.nodes.find((n) => n.id === id)).filter(Boolean) as EvidenceGraphNode[]

  if (node.kind === 'assessment') {
    const dims = graph.nodes.filter((n) => n.kind === 'dimension')
    return (
      <div className="ep-agg">
        <div className="ep-agg-title"><span className="ep-agg-kicker">{t("ASSESSMENT")}</span><code>{d.snapshot_id}</code></div>
        <div className="ep-kv"><span>{t("Entity")}</span><b>{d.entity_label} <small className="muted">({d.entity_id})</small></b></div>
        <div className="ep-kv"><span>{t("Risk score")}</span><b>{fmt(d.risk_score)} · {d.risk_level}</b></div>
        <div className="ep-kv"><span>{t("Assessment time")}</span><b>{ts(d.assessment_time)}</b></div>
        <div className="ep-kv"><span>{t("Model version")}</span><b>{d.model_version ?? '—'}</b></div>
        <div className="ep-kv"><span>{t("Completeness")}</span><b>{d.completeness_status} {Array.isArray(d.missing_dimensions) && (d.missing_dimensions as string[]).length ? `· ${t('missing:')} ${(d.missing_dimensions as string[]).map((x) => dimName(x)).join(', ')}` : ''}</b></div>
        <div className="ep-kv"><span>{t("Evidence state basis")}</span><b><code>{d.evidence_state_basis}</code></b></div>
        <h5 className="ep-h5">{t("Risk dimensions (")}{dims.length})</h5>
        <div className="ep-agg-list">
          {dims.map((dn) => {
            const x = dn.data
            const avail = x.availability === 'available'
            return (
              <button key={dn.id} className="ep-agg-item" onClick={() => onFocusNode(dn.id)}>
                <span className="ep-dot" style={{ background: avail ? '#f2b134' : '#3b4a5e' }} />
                <span className="ep-agg-item-main"><b>{dn.label}</b><small>{avail ? t('score {score} · ew {ew} · contribution {contribution}', { score: x.dimension_score, ew: x.effective_weight, contribution: fmt(x.weighted_contribution, 2) }) : t('unavailable (no data — not zero)')}</small></span>
              </button>
            )
          })}
        </div>
      </div>
    )
  }

  if (node.kind === 'dimension') {
    const kids = names(childrenOf(node.id))
    const events = kids.filter((k) => k.kind === 'event')
    const claims = (d.claim_ids as string[] | undefined) ?? []
    const avail = d.availability === 'available'
    return (
      <div className="ep-agg">
        <div className="ep-agg-title"><span className="ep-agg-kicker">{t("RISK DIMENSION")}</span><code>{d.dimension_id}</code></div>
        <h3 className="ep-agg-h3">{node.label}</h3>
        <div className="ep-kv"><span>{t("Dimension score")}</span><b>{avail ? `${d.dimension_score} / 100` : t('Unavailable (no data)')}</b></div>
        <div className="ep-kv"><span>{t("Effective weight")}</span><b>{avail ? fmt(d.effective_weight, 4) : '—'}</b></div>
        <div className="ep-kv"><span>{t("Weighted contribution")}</span><b>{avail ? fmt(d.weighted_contribution, 4) : '—'}</b></div>
        <div className="ep-kv"><span>{t("Availability")}</span><b>{avail ? t('available') : t('unavailable — excluded from the score (never zero)')}</b></div>
        <div className="ep-kv"><span>{t("High-attention dimension")}</span><b>{d.high_risk_dimension ? t('Yes') : t('No')}</b></div>
        {claims.length > 0 && (
          <>
            <h5 className="ep-h5">{t("Risk claims (")}{claims.length})</h5>
            <div className="ep-agg-list">
              {claims.map((cid) => {
                const c = graph.claims.find((x) => x.claim_id === cid)
                if (!c) return null
                const m = claimStatusMeta(c.verification_status)
                return <button key={cid} className="ep-agg-item" onClick={() => onFocusClaim(cid)}><span className="ep-dot" style={{ background: m.color }} /><span className="ep-agg-item-main"><b>{cid}</b><small>{c.verification_status_label} · {c.claim_text}</small></span></button>
              })}
            </div>
          </>
        )}
        <h5 className="ep-h5">{t("Events (")}{events.length})</h5>
        {events.length === 0 ? <p className="muted ep-small">{t("No event is linked to this dimension in this assessment.")}</p> : (
          <div className="ep-agg-list">
            {events.map((e) => (
              <button key={e.id} className="ep-agg-item" onClick={() => onFocusNode(e.id)}>
                <span className="ep-dot" style={{ background: '#3f8fb0' }} />
                <span className="ep-agg-item-main"><b>{e.data.event_id}</b><small>{String(e.data.event_type).replace(/_/g, ' ')} · {ts(e.data.event_time)}</small></span>
              </button>
            ))}
          </div>
        )}
      </div>
    )
  }

  if (node.kind === 'driver') {
    const events = names(childrenOf(node.id)).filter((k) => k.kind === 'event')
    return (
      <div className="ep-agg">
        <div className="ep-agg-title"><span className="ep-agg-kicker">{t("RISK DRIVER")}</span><code>{d.driver_id}</code></div>
        <h3 className="ep-agg-h3">{node.label}</h3>
        <div className="ep-kv"><span>{t("Driver type")}</span><b>{String(d.driver_type).replace(/_/g, ' ')}</b></div>
        <div className="ep-kv"><span>{t("Related dimension")}</span><b>{dimName(d.related_dimension)}</b></div>
        <div className="ep-kv"><span>{t("Attribution tier")}</span><b><TierChip tier={d.attribution_tier ?? 'OBSERVED'} /> <span className="muted ep-small">{t("event links are INFERRED")}</span></b></div>
        <div className="ep-kv"><span>{t("Impact direction")}</span><b>{String(d.impact_direction).replace(/_/g, ' ')}</b></div>
        <div className="ep-kv"><span>{t("Weighted contribution")}</span><b>{d.weighted_contribution !== null && d.weighted_contribution !== undefined ? `${fmtSigned(d.weighted_contribution, 4)} pts` : '—'}</b></div>
        <div className="ep-kv"><span>{t("Evidence tier")}</span><b><TierChip tier={d.evidence_tier ?? 'OBSERVED'} /></b></div>
        <p className="ep-explain-text muted">{d.basis}</p>
        <h5 className="ep-h5">{t("Events (")}{events.length})</h5>
        {events.length === 0 ? <p className="muted ep-small">{t("No event in this dimension.")}</p> : (
          <div className="ep-agg-list">
            {events.map((e) => (
              <button key={e.id} className="ep-agg-item" onClick={() => onFocusNode(e.id)}>
                <span className="ep-dot" style={{ background: '#3f8fb0' }} />
                <span className="ep-agg-item-main"><b>{e.data.event_id}</b><small>{String(e.data.event_type).replace(/_/g, ' ')} · {ts(e.data.event_time)}</small></span>
              </button>
            ))}
          </div>
        )}
      </div>
    )
  }

  if (node.kind === 'event') {
    const out = graph.edges.filter((e) => e.source === node.id)
    const evByRel = (rels: string[]) => names(out.filter((e) => rels.includes(e.relation)).map((e) => e.target))
    const supporting = evByRel(['SUPPORTED_BY'])
    const contradicting = evByRel(['CONTRADICTED_BY'])
    const pending = evByRel(['PENDING_EVIDENCE', 'EVIDENCE_STATUS_UNKNOWN'])
    const claimId = d.claim_id as string | null
    const claim = claimId ? graph.claims.find((c) => c.claim_id === claimId) : null
    const evRow = (e: EvidenceGraphNode) => {
      const m = evStatusMeta(e.data.verification_status as string | null | undefined)
      return (
        <button key={e.id} className="ep-agg-item" onClick={() => onFocusNode(e.id)}>
          <span className="ep-dot" style={{ background: m.color }} />
          <span className="ep-agg-item-main"><b>{e.data.evidence_id}</b><small>{e.data.source_name ?? t('unknown source')} · {m.label}{e.data.status_basis === 'CURRENT_RECORDED_STATE' ? ` ${t('(current state)')}` : ''}</small></span>
        </button>
      )
    }
    return (
      <div className="ep-agg">
        <div className="ep-agg-title"><span className="ep-agg-kicker">{t("EVENT")}</span><code>{d.event_id}</code></div>
        <h3 className="ep-agg-h3">{String(d.event_type ?? '').replace(/_/g, ' ')}</h3>
        {d.title && <p className="ep-explain-text">{String(d.title)}</p>}
        <div className="ep-kv"><span>{t("Event type")}</span><b>{String(d.event_type ?? '').replace(/_/g, ' ')}</b></div>
        <div className="ep-kv"><span>{t("Event date")}</span><b>{ts(d.event_time)}</b></div>
        <div className="ep-kv"><span>{t("Related risk dimension")}</span><b>{dimName(d.dimension_id)} <small className="muted">{t("(classification INFERRED)")}</small></b></div>
        {claim && <div className="ep-kv"><span>{t("Claim verification")}</span><b><button className="ep-id-btn" onClick={() => onFocusClaim(claim.claim_id)}><ClaimStatusChip status={claim.verification_status} label={claim.verification_status_label} /> {claim.claim_id}</button></b></div>}
        <div className="ep-kv"><span>{t("Presence basis")}</span><b><code>{d.presence_basis}</code></b></div>
        <h5 className="ep-h5">{t("Supporting evidence (")}{supporting.length})</h5>
        {supporting.length === 0 ? <p className="muted ep-small">{t("None.")}</p> : <div className="ep-agg-list">{supporting.map(evRow)}</div>}
        <h5 className="ep-h5">{t("Contradicting evidence (")}{contradicting.length})</h5>
        {contradicting.length === 0 ? <p className="muted ep-small">{t("None.")}</p> : <div className="ep-agg-list">{contradicting.map(evRow)}</div>}
        <h5 className="ep-h5">{t("Pending evidence (")}{pending.length})</h5>
        {pending.length === 0 ? <p className="muted ep-small">{t("None.")}</p> : <div className="ep-agg-list">{pending.map(evRow)}</div>}
      </div>
    )
  }

  // source
  const evs = names(graph.edges.filter((e) => e.target === node.id && e.source.startsWith('evidence:')).map((e) => e.source))
  return (
    <div className="ep-agg">
      <div className="ep-agg-title"><span className="ep-agg-kicker">{t("ORIGINAL SOURCE")}</span><code>{d.source_id}</code></div>
      <h3 className="ep-agg-h3">{node.label}</h3>
      <div className="ep-kv"><span>{t("Source name")}</span><b>{d.source_name ?? t('Unknown')}</b></div>
      <div className="ep-kv"><span>{t("Source type")}</span><b>{d.source_type ?? 'UNKNOWN'} <small className="muted">{t("· heuristic")}</small></b></div>
      <div className="ep-kv"><span>{t("Original URL")}</span><b>{d.source_url ? <a href={d.source_url} target="_blank" rel="noreferrer">{t("open original source ↗")}</a> : t('not recorded')}</b></div>
      <div className="ep-kv"><span>{t("Publication time")}</span><b>{ts(d.publication_time)}</b></div>
      <div className="ep-kv"><span>{t("Traceability status")}</span><b>{String(d.traceability_status ?? '—')}</b></div>
      <h5 className="ep-h5">{t("Related evidence (")}{evs.length})</h5>
      {evs.length === 0 ? <p className="muted ep-small">{t("None.")}</p> : (
        <div className="ep-agg-list">
          {evs.map((e) => {
            const m = evStatusMeta(e.data.verification_status as string | null | undefined)
            return (
              <button key={e.id} className="ep-agg-item" onClick={() => onFocusNode(e.id)}>
                <span className="ep-dot" style={{ background: m.color }} />
                <span className="ep-agg-item-main"><b>{e.data.evidence_id}</b><small>{m.label} · {e.data.event_id}</small></span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
