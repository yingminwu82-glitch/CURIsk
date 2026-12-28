import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Background, Controls, MarkerType, ReactFlow, type Edge, type ReactFlowInstance } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Download, Filter, Maximize2, Minimize2, RefreshCw, Search } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { AuditTrailListItem, ChangeEntity, ClaimsResponse, EvidenceGraph, EvidenceGraphEdge, EvidenceGraphNode } from '../../../../shared/types'
import { dimName, fmt, fmtSigned, natureClass, natureLabel, ts } from '../change/helpers'
import { AggregatorPanel, type RightView } from './AggregatorPanel'
import { computeLayout } from './layout'
import { EP_NODE_TYPES, type EpFlowNode, type EpNodeData } from './visualiserNodes'
import { buildProvenanceSvg, downloadBlob, svgToPngBlob } from './provenanceExport'
import { ClaimStatusChip, DIM_ORDER, NatureBadge, EVIDENCE_STATUS_META, claimStatusMeta, evStatusMeta } from './shared'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

const EDGE_COLORS: Record<string, string> = {
  ASSESSES_DIMENSION: '#a8822f',
  HAS_RISK_DRIVER: '#c9962f',
  ATTRIBUTED_EVENT: '#6f8398',
  SUPPORTED_BY: '#3fbf8f',
  CONTRADICTED_BY: '#e05656',
  PENDING_EVIDENCE: '#7b8ea8',
  EVIDENCE_STATUS_UNKNOWN: '#7b8ea8',
  FROM_SOURCE: '#5d738c',
}

const SHORT_STATUS: Record<string, string> = {
  SUPPORTED: 'supported', PARTIALLY_SUPPORTED: 'partial', PENDING_VERIFICATION: 'pending', CONTRADICTED: 'contradicted', INSUFFICIENT_EVIDENCE: 'insufficient',
}
void SHORT_STATUS

function edgeColor(e: EvidenceGraphEdge): string {
  if (e.relation === 'ASSESSES_DIMENSION' && e.data?.availability === 'unavailable') return '#34455a'
  return EDGE_COLORS[e.relation] ?? '#5d738c'
}

function buildNodeData(n: EvidenceGraphNode, opts: { selected: boolean; dimmed: boolean; related: boolean; collapsed: boolean; hasChildren: boolean; onToggle: (id: string) => void }): EpNodeData {
  const d = n.data ?? {}
  const base: EpNodeData = { kind: n.kind, nodeId: n.id, label: n.label, sub: n.sub, selected: opts.selected, dimmed: opts.dimmed, related: opts.related, collapsed: opts.collapsed, hasChildren: opts.hasChildren, onToggle: opts.onToggle }
  if (n.kind === 'assessment') {
    return {
      ...base, label: String(d.entity_label ?? n.label), sub: tStatic('Assessment · recorded snapshot'),
      badge: d.risk_score !== null && d.risk_score !== undefined ? tStatic('score {score}', { score: d.risk_score }) : tStatic('no score'),
      lines: [d.context_status === 'RECORDED_CONTEXT' ? tStatic('context recorded · {time}', { time: ts(d.assessment_time) }) : tStatic('legacy · historical context unavailable · {time}', { time: ts(d.assessment_time) })],
    }
  }
  if (n.kind === 'dimension') {
    const avail = d.availability === 'available'
    const dimLabel = d.dimension_id ? tStatic(`dim.${String(d.dimension_id)}`) : n.label
    return { ...base, label: dimLabel.startsWith('dim.') ? n.label : dimLabel, sub: avail ? tStatic('score {score} · ew {ew}', { score: d.dimension_score, ew: fmt(d.effective_weight, 3) }) : tStatic('no data (excluded, not zero)'), badge: avail ? tStatic('contrib {value}', { value: fmt(d.weighted_contribution, 1) }) : '—' }
  }
  if (n.kind === 'driver') {
    return { ...base, label: tStatic('Driver · {dim}', { dim: dimName(d.related_dimension, true) }), sub: String(d.driver_id), badge: tStatic('tier.OBSERVED'), lines: [`${String(d.impact_direction).replace(/_/g, ' ')}${d.impact_value !== null && d.impact_value !== undefined ? ` ${fmtSigned(d.impact_value, 1)}` : ''}`] }
  }
  if (n.kind === 'event') {
    const cm = claimStatusMeta(d.claim_id ? (d.event_status as string) : null)
    return { ...base, label: String(d.event_type ?? tStatic('event')).replace(/_/g, ' '), sub: String(d.event_id), badge: SHORT_STATUS[String(d.event_status)] ? tStatic(SHORT_STATUS[String(d.event_status)]) : tStatic('event'), badgeColor: cm.color, lines: [ts(d.event_time)] }
  }
  if (n.kind === 'evidence') {
    const m = evStatusMeta((d.verification_status ?? null) as string | null)
    return { ...base, label: String(d.evidence_id), sub: `${d.source_name ?? tStatic('unknown source')}`, badge: m.label, badgeColor: m.color, statusColor: m.color, lines: [tStatic('published {time}', { time: ts(d.published_at) })] }
  }
  return { ...base, label: String(d.source_name ?? n.label), sub: String(d.source_type ?? tStatic('source')), badge: tStatic('source'), lines: [String(d.traceability_status ?? '').replace(/_/g, ' ')] }
}

function bfs(start: string, adj: Map<string, string[]>, out: Set<string>) {
  const queue = [start]
  const seen = new Set<string>([start])
  while (queue.length) {
    const cur = queue.shift() as string
    for (const nxt of adj.get(cur) ?? []) {
      if (!seen.has(nxt)) { seen.add(nxt); out.add(nxt); queue.push(nxt) }
    }
  }
}

export default function ProvenanceVisualiser({ entities, entityId, onSelectEntity, entityLabel, dataNature, trails, trailsEntityId, assessmentId, onSelectAssessment, claimsData, pendingClaimFocus, onConsumeClaimFocus, pendingNodeFocus, onConsumeNodeFocus, refreshToken }: {
  entities: ChangeEntity[]; entityId: string; onSelectEntity: (id: string) => void
  entityLabel: string; dataNature: string
  trails: AuditTrailListItem[]; trailsEntityId: string; assessmentId: string | null; onSelectAssessment: (id: string) => void
  claimsData: ClaimsResponse | null
  pendingClaimFocus: string | null; onConsumeClaimFocus: () => void
  pendingNodeFocus: string | null; onConsumeNodeFocus: () => void
  refreshToken: number
}) {
  const { t, language } = useTranslation()
  const [graph, setGraph] = useState<EvidenceGraph | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [dimensionFilter, setDimensionFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [claimFocusId, setClaimFocusId] = useState<string | null>(null)
  const [rightView, setRightView] = useState<RightView>(null)
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const [dragOffsets, setDragOffsets] = useState<Record<string, { x: number; y: number }>>({})
  const [pendingFocus, setPendingFocus] = useState<{ id: string; nonce: number } | null>(null)
  const [pendingFit, setPendingFit] = useState<{ ids: string[]; nonce: number } | null>(null)
  const [search, setSearch] = useState('')
  const [searchMiss, setSearchMiss] = useState(false)
  const [filterOpen, setFilterOpen] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const [reloadTick, setReloadTick] = useState(0)
  const rfRef = useRef<ReactFlowInstance<EpFlowNode, Edge> | null>(null)
  const wrapRef = useRef<HTMLDivElement | null>(null)
  const lastFitKey = useRef('')

  // reset view state when scope changes
  useEffect(() => {
    setDimensionFilter(''); setStatusFilter(''); setClaimFocusId(null); setRightView(null)
    setCollapsed(new Set()); setDragOffsets({}); setSearch(''); setSearchMiss(false)
  }, [entityId, assessmentId])

  // load graph (only when the selected assessment belongs to the selected entity - avoids stale-entity requests)
  useEffect(() => {
    if (!entityId || !assessmentId || trailsEntityId !== entityId || !trails.some((t) => t.snapshot_id === assessmentId)) { setGraph(null); return }
    let cancelled = false
    setLoading(true); setError('')
    api.evidenceGraph(entityId, { assessment_id: assessmentId })
      .then((g) => {
        if (cancelled) return
        setGraph(g)
        // default view: evidence/source stay collapsed behind their event until the event is expanded (on-demand expansion)
        setCollapsed(new Set(g.nodes.filter((n) => n.kind === 'event').map((n) => n.id)))
      })
      .catch((e) => { if (!cancelled) { setGraph(null); setError(e instanceof Error ? e.message : tStatic('Could not load the evidence graph')) } })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [entityId, assessmentId, trails, trailsEntityId, refreshToken, reloadTick])

  const nodeMap = useMemo(() => new Map((graph?.nodes ?? []).map((n) => [n.id, n])), [graph])
  const claimMap = useMemo(() => new Map((graph?.claims ?? []).map((c) => [c.claim_id, c])), [graph])

  // adjacency
  const { adjOut, adjIn } = useMemo(() => {
    const out = new Map<string, string[]>()
    const inc = new Map<string, string[]>()
    for (const e of graph?.edges ?? []) {
      out.set(e.source, [...(out.get(e.source) ?? []), e.target])
      inc.set(e.target, [...(inc.get(e.target) ?? []), e.source])
    }
    return { adjOut: out, adjIn: inc }
  }, [graph])

  // visible subgraph (claim focus ∩ dimension filter ∩ evidence-status filter, then collapse)
  const visible = useMemo(() => {
    if (!graph) return { nodes: [] as EvidenceGraphNode[], edges: [] as EvidenceGraphEdge[] }
    let ids = new Set(graph.nodes.map((n) => n.id))
    if (claimFocusId) {
      const claim = claimMap.get(claimFocusId)
      const keep = new Set<string>()
      if (claim) {
        const seeds = graph.nodes.filter((n) => (n.kind === 'event' || n.kind === 'evidence') && n.data.claim_id === claimFocusId).map((n) => n.id)
        for (const s of seeds) { keep.add(s); bfs(s, adjOut, keep); bfs(s, adjIn, keep) }
      }
      ids = new Set([...ids].filter((id) => keep.has(id)))
    }
    if (dimensionFilter) {
      const seed = `dimension:${dimensionFilter}`
      const keep = new Set<string>()
      if (ids.has(seed) || graph.nodes.some((n) => n.id === seed)) { keep.add(seed); bfs(seed, adjOut, keep); bfs(seed, adjIn, keep) }
      ids = new Set([...ids].filter((id) => keep.has(id)))
    }
    if (statusFilter) {
      const matching = new Set(graph.nodes.filter((n) => n.kind === 'evidence' && ((n.data.verification_status ?? 'NOT_RECORDED') as string) === statusFilter).map((n) => n.id))
      const eventsWith = new Set(graph.edges.filter((e) => matching.has(e.target)).map((e) => e.source))
      const sources = new Set(graph.edges.filter((e) => e.relation === 'FROM_SOURCE' && matching.has(e.source)).map((e) => e.target))
      ids = new Set([...ids].filter((id) => {
        const n = nodeMap.get(id)
        if (!n) return false
        if (n.kind === 'evidence') return matching.has(id)
        if (n.kind === 'event') return eventsWith.has(id)
        if (n.kind === 'source') return sources.has(id)
        return true
      }))
    }
    const hidden = new Set<string>()
    for (const cid of collapsed) {
      if (!ids.has(cid)) continue
      const desc = new Set<string>()
      bfs(cid, adjOut, desc)
      desc.delete(cid)
      for (const x of desc) hidden.add(x)
    }
    // a node shared by an expanded sibling (e.g. one source used by two events) stays visible
    let changed = true
    while (changed) {
      changed = false
      for (const id of [...hidden]) {
        if (graph.edges.some((e) => e.target === id && ids.has(e.source) && !hidden.has(e.source) && !collapsed.has(e.source))) {
          hidden.delete(id)
          changed = true
        }
      }
    }
    const nodes = graph.nodes.filter((n) => ids.has(n.id) && !hidden.has(n.id))
    const kept = new Set(nodes.map((n) => n.id))
    const edges = graph.edges.filter((e) => kept.has(e.source) && kept.has(e.target))
    return { nodes, edges }
  }, [graph, claimFocusId, dimensionFilter, statusFilter, collapsed, adjOut, adjIn, nodeMap, claimMap])

  const layout = useMemo(() => computeLayout(visible.nodes, visible.edges), [visible.nodes, visible.edges])

  // nodes related to the selected node (ancestors + descendants) for highlighting
  const relatedIds = useMemo<Set<string> | null>(() => {
    if (!rightView || rightView.kind !== 'node') return null
    const keep = new Set<string>([rightView.id])
    bfs(rightView.id, adjOut, keep); bfs(rightView.id, adjIn, keep)
    return keep
  }, [rightView, adjOut, adjIn])

  const toggleCollapse = useCallback((id: string) => {
    setCollapsed((prev) => { const next = new Set(prev); if (next.has(id)) next.delete(id); else next.add(id); return next })
  }, [])

  const flowNodes: EpFlowNode[] = useMemo(() => visible.nodes.map((n) => {
    const pos = layout[n.id]
    const drag = dragOffsets[n.id]
    const hasChildren = visible.edges.some((e) => e.source === n.id)
    const data = buildNodeData(n, {
      selected: rightView?.kind === 'node' && rightView.id === n.id,
      dimmed: relatedIds ? !relatedIds.has(n.id) : false,
      related: relatedIds ? relatedIds.has(n.id) && !(rightView?.kind === 'node' && rightView.id === n.id) : false,
      collapsed: collapsed.has(n.id), hasChildren, onToggle: toggleCollapse,
    })
    return { id: n.id, type: 'ep', position: drag ?? { x: pos?.x ?? 0, y: pos?.y ?? 0 }, data, style: { width: pos?.w ?? 210 }, draggable: true, selectable: false }
  }), [visible, layout, dragOffsets, rightView, relatedIds, collapsed, toggleCollapse, language])

  const flowEdges: Edge[] = useMemo(() => visible.edges.map((e) => {
    const selected = rightView?.kind === 'edge' && rightView.id === e.id
    const dim = relatedIds ? !(relatedIds.has(e.source) && relatedIds.has(e.target)) : false
    const color = selected ? '#f2b134' : edgeColor(e)
    const inferred = e.data?.tier === 'INFERRED'
    const structural = e.relation === 'HAS_RISK_DRIVER' || e.relation === 'ATTRIBUTED_EVENT' || e.relation === 'FROM_SOURCE'
    const unavailableDim = e.relation === 'ASSESSES_DIMENSION' && e.data?.availability === 'unavailable'
    const rawLabel = e.label ?? ''
    const scoreMatch = /^score (.+)$/.exec(rawLabel)
    const label = structural || unavailableDim ? '' : scoreMatch ? tStatic('score {value}', { value: scoreMatch[1] }) : tStatic(rawLabel)
    return {
      id: e.id, source: e.source, target: e.target, type: 'default', label, data: { edge: e },
      style: { stroke: color, strokeWidth: selected ? 2.6 : 1.6, opacity: dim ? 0.18 : 0.92, strokeDasharray: inferred ? '5 4' : undefined },
      labelStyle: { fill: selected ? '#f2b134' : '#c3cfdb', fontSize: 9, fontWeight: 600 },
      labelBgStyle: { fill: '#0b1420', fillOpacity: 0.92 }, labelBgPadding: [4, 2] as [number, number], labelBgBorderRadius: 3,
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 14, height: 14 },
      interactionWidth: 24,
    } as Edge
  }), [visible.edges, rightView, relatedIds, language])

  // fit the canvas whenever the visible graph changes
  const fitKey = `${graph?.assessment.snapshot_id ?? ''}|${claimFocusId ?? ''}|${dimensionFilter}|${statusFilter}|${reloadTick}|${refreshToken}`
  useEffect(() => {
    if (!graph || loading) return
    if (lastFitKey.current === fitKey) return
    lastFitKey.current = fitKey
    const timer = window.setTimeout(() => { rfRef.current?.fitView({ padding: 0.14, duration: 320, maxZoom: 1.05 }) }, 90)
    return () => window.clearTimeout(timer)
  }, [fitKey, graph, loading])

  // center a node on request
  useEffect(() => {
    if (!pendingFocus || !rfRef.current) return
    const flow = flowNodes.find((n) => n.id === pendingFocus.id)
    const pos = layout[pendingFocus.id]
    if (!flow || !pos) return
    const x = flow.position.x + pos.w / 2
    const y = flow.position.y + 34
    rfRef.current.setCenter(x, y, { zoom: 1.08, duration: 360 })
    setPendingFocus(null)
  }, [pendingFocus, flowNodes, layout])

  // fit a specific set of nodes (e.g. an expanded event's evidence chain) into view
  useEffect(() => {
    if (!pendingFit || !rfRef.current) return
    if (!pendingFit.ids.every((id) => flowNodes.some((n) => n.id === id))) return
    rfRef.current.fitView({ nodes: pendingFit.ids.map((id) => ({ id })), padding: 0.22, duration: 380, maxZoom: 1.05 })
    setPendingFit(null)
  }, [pendingFit, flowNodes])

  const ancestorsOf = useCallback((id: string): string[] => {
    const res: string[] = []
    const queue = [id]
    const seen = new Set<string>([id])
    while (queue.length) {
      const cur = queue.shift() as string
      for (const p of adjIn.get(cur) ?? []) {
        if (!seen.has(p)) { seen.add(p); res.push(p); queue.push(p) }
      }
    }
    return res
  }, [adjIn])

  const focusNode = useCallback((id: string) => {
    if (!graph || !nodeMap.has(id)) return
    const visibleNow = flowNodes.some((n) => n.id === id)
    if (!visibleNow) {
      setClaimFocusId(null); setDimensionFilter(''); setStatusFilter('')
    }
    const ancestors = ancestorsOf(id)
    const toExpand = ancestors.filter((a) => collapsed.has(a))
    if (toExpand.length) {
      setCollapsed((prev) => { const next = new Set(prev); toExpand.forEach((a) => next.delete(a)); return next })
    }
    setRightView({ kind: 'node', id })
    setPendingFocus({ id, nonce: Date.now() })
  }, [graph, nodeMap, flowNodes, ancestorsOf, collapsed])

  const selectClaim = useCallback((claimId: string) => {
    setClaimFocusId(claimId); setDimensionFilter(''); setStatusFilter('')
    setCollapsed(new Set()) // show the full evidence chain of the focused claim
    setRightView({ kind: 'claim', claimId })
  }, [])

  const handleNodeClick = useCallback((_: unknown, node: { id: string }) => {
    const n = nodeMap.get(node.id)
    setRightView({ kind: 'node', id: node.id })
    if (n?.kind === 'event' && collapsed.has(node.id)) {
      // reveal this event's evidence + source and fit the whole chain into view
      setCollapsed((prev) => { const next = new Set(prev); next.delete(node.id); return next })
      const desc = new Set<string>([node.id])
      bfs(node.id, adjOut, desc)
      setPendingFit({ ids: [...desc], nonce: Date.now() })
    }
  }, [nodeMap, collapsed, adjOut])

  // pending node focus (deep link, e.g. from Claim Lifecycle → evidence)
  useEffect(() => {
    if (!pendingNodeFocus || !graph || loading) return
    if (trailsEntityId !== entityId) return
    if (!nodeMap.has(pendingNodeFocus)) { onConsumeNodeFocus(); return }
    focusNode(pendingNodeFocus)
    onConsumeNodeFocus()
  }, [pendingNodeFocus, graph, loading, nodeMap, focusNode, onConsumeNodeFocus, trailsEntityId, entityId])

  // pending claim focus (e.g. jump from the Claims tab)
  useEffect(() => {
    if (!pendingClaimFocus || !graph) return
    if (!claimMap.has(pendingClaimFocus)) return
    selectClaim(pendingClaimFocus)
    onConsumeClaimFocus()
  }, [pendingClaimFocus, graph, claimMap, selectClaim, onConsumeClaimFocus])

  const clearSelection = () => {
    setClaimFocusId(null); setDimensionFilter(''); setStatusFilter(''); setRightView(null); setSearchMiss(false)
    if (graph) setCollapsed(new Set(graph.nodes.filter((n) => n.kind === 'event').map((n) => n.id)))
    window.setTimeout(() => rfRef.current?.fitView({ padding: 0.14, duration: 320 }), 80)
  }

  const runSearch = () => {
    const q = search.trim().toLowerCase()
    if (!q || !graph) return
    const claim = graph.claims.find((c) => c.claim_id.toLowerCase() === q)
    if (claim) { selectClaim(claim.claim_id); setSearchMiss(false); return }
    const claimPart = graph.claims.find((c) => c.claim_id.toLowerCase().includes(q))
    const nodes = graph.nodes
    const exact = nodes.find((n) => n.data_id.toLowerCase() === q || n.id.toLowerCase() === q)
    const partial = exact ?? nodes.find((n) => n.id.toLowerCase().includes(q) || n.data_id.toLowerCase().includes(q) || n.label.toLowerCase().includes(q))
    if (partial) { setSearchMiss(false); focusNode(partial.id) }
    else if (claimPart) { setSearchMiss(false); selectClaim(claimPart.claim_id) }
    else { setSearchMiss(true) }
  }

  const exportJson = () => {
    if (!graph) return
    const payload = {
      exported_at: new Date().toISOString(), entity_id: graph.entity_id, entity_label: graph.label, data_nature: graph.data_nature,
      assessment_id: graph.assessment.snapshot_id, context_status: graph.context_status, evidence_state_basis: graph.evidence_state_basis,
      counts: graph.counts, nodes: graph.nodes, edges: graph.edges, claims: graph.claims,
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = `provenance-${graph.entity_id}-${graph.assessment.snapshot_id}.json`
    document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url)
  }

  const exportSvgString = (): string => {
    if (!graph) return ''
    const items = flowNodes.map((n) => {
      const node = nodeMap.get(n.id)
      const l = layout[n.id]
      return node ? { node, x: n.position.x, y: n.position.y, w: l?.w ?? 210, h: l?.h ?? 64 } : null
    }).filter(Boolean) as { node: EvidenceGraphNode; x: number; y: number; w: number; h: number }[]
    return buildProvenanceSvg(items, visible.edges, { title: t('Evidence Provenance · {label} · {snapshot}', { label: graph.label, snapshot: graph.assessment.snapshot_id }) })
  }
  const exportSvg = () => {
    const svg = exportSvgString()
    if (!svg || !graph) return
    downloadBlob(new Blob([svg], { type: 'image/svg+xml;charset=utf-8' }), `provenance-${graph.entity_id}-${graph.assessment.snapshot_id}.svg`)
  }
  const exportPng = async () => {
    const svg = exportSvgString()
    if (!svg || !graph) return
    try { downloadBlob(await svgToPngBlob(svg, 2), `provenance-${graph.entity_id}-${graph.assessment.snapshot_id}.png`) }
    catch (e) { setError(e instanceof Error ? e.message : tStatic('PNG export failed')) }
  }

  const toggleFullscreen = () => {
    setFullscreen((v) => {
      const next = !v
      window.setTimeout(() => rfRef.current?.fitView({ padding: 0.14, duration: 320 }), 140)
      return next
    })
  }

  const claims = graph?.claims ?? []
  const filteredClaims = dimensionFilter ? claims.filter((c) => c.related_dimension === dimensionFilter) : claims
  const focusClaim = claimFocusId ? claimMap.get(claimFocusId) ?? null : null
  const evidenceStatusOptions = ['verified', 'partially_supported', 'pending', 'contradicted', 'NOT_RECORDED']
  const entityChipLabel = (e: ChangeEntity) => e.label !== e.entity_id ? e.label : e.entity_id

  return (
    <div className={`ep-vis ${fullscreen ? 'fullscreen' : ''}`} ref={wrapRef}>
      {/* Top toolbar */}
      <div className="ep-toolbar">
        <div className="ep-title">{t("Evidence Provenance Visualiser")}</div>
        <div className="ep-toolbar-right">
          <div className={`ep-search ${searchMiss ? 'miss' : ''}`}>
            <Search size={14} />
            <input
              placeholder={t("Search nodes... (event / evidence / claim / source ID)")}
              value={search}
              onChange={(e) => { setSearch(e.target.value); setSearchMiss(false) }}
              onKeyDown={(e) => { if (e.key === 'Enter') runSearch() }}
              aria-label={t("Search nodes")}
            />
          </div>
          <button className={`ep-icon-btn ${filterOpen ? 'active' : ''}`} title={t("Filter")} onClick={() => setFilterOpen((v) => !v)}><Filter size={15} /></button>
          <button className="ep-icon-btn" title={t("Export graph JSON")} onClick={exportJson} disabled={!graph}><Download size={15} /></button>
          <button className="ep-icon-btn ep-export-txt" title={t("Export graph as SVG")} onClick={exportSvg} disabled={!graph || flowNodes.length === 0}>{t("SVG")}</button>
          <button className="ep-icon-btn ep-export-txt" title={t("Export graph as PNG")} onClick={() => void exportPng()} disabled={!graph || flowNodes.length === 0}>{t("PNG")}</button>
          <button className="ep-icon-btn" title={fullscreen ? t('Exit fullscreen') : t('Fullscreen')} onClick={toggleFullscreen}>{fullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}</button>
          <button className="ep-icon-btn" title={t("Reload graph")} onClick={() => setReloadTick((t) => t + 1)}><RefreshCw size={15} /></button>
        </div>
      </div>
      {filterOpen && (
        <div className="ep-filterbar">
          <label>{t("Risk dimension")}{' '}<select value={dimensionFilter} onChange={(e) => { setDimensionFilter(e.target.value); setClaimFocusId(null); if (rightView?.kind === 'claim') setRightView(null) }}>
              <option value="">{t("All dimensions")}</option>
              {DIM_ORDER.map((k) => <option key={k} value={k}>{dimName(k)}</option>)}
            </select>
          </label>
          <label>{t("Evidence status")}{' '}<select value={statusFilter} onChange={(e) => { const v = e.target.value; setStatusFilter(v); if (v) setCollapsed(new Set()) }}>
              <option value="">{t("All statuses")}</option>
              {evidenceStatusOptions.map((s) => <option key={s} value={s}>{evStatusMeta(s === 'NOT_RECORDED' ? null : s).label}</option>)}
            </select>
          </label>
          <label>{t("Claim focus")}{' '}<select value={claimFocusId ?? ''} onChange={(e) => e.target.value ? selectClaim(e.target.value) : setClaimFocusId(null)}>
              <option value="">{t("No claim focus")}</option>
              {claims.map((c) => <option key={c.claim_id} value={c.claim_id}>{c.claim_id} · {claimStatusMeta(c.verification_status).label} · {dimName(c.related_dimension, true)}</option>)}
            </select>
          </label>
          <button className="rc-btn" onClick={clearSelection}>{t("Reset filters")}</button>
        </div>
      )}

      {/* Three-column body */}
      <div className="ep-body">
        {/* Left: Claim Context */}
        <aside className="ep-left">
          <div className="ep-panel-title">
            <h3>{t("Claim Context")}</h3>
            <p>{t("Risk claim & evidence chain for this assessment")}</p>
          </div>
          <div className="ep-left-entity">
            <NatureBadge nature={dataNature} />
            <b>{entityLabel}</b>
            <small>{entityId}</small>
          </div>
          <label className="ep-field">{t("Assessment")}{' '}<select value={assessmentId ?? ''} onChange={(e) => onSelectAssessment(e.target.value)} disabled={trails.length === 0}>
              {trails.map((tr) => (
                <option key={tr.snapshot_id} value={tr.snapshot_id}>
                  #{tr.index}{' '}{t("· score")}{' '}{fmt(tr.risk_score)} · {tr.context_status === 'RECORDED_CONTEXT' ? t('recorded') : t('legacy')} · {ts(tr.created_at)}
                </option>
              ))}
            </select>
          </label>
          <label className="ep-field">{t("Risk dimension")}{' '}<select value={dimensionFilter} onChange={(e) => { setDimensionFilter(e.target.value); setClaimFocusId(null); if (rightView?.kind === 'claim') setRightView(null) }}>
              <option value="">{t("All dimensions")}</option>
              {DIM_ORDER.map((k) => <option key={k} value={k}>{dimName(k)}</option>)}
            </select>
          </label>
          {graph?.context_status === 'LEGACY_CONTEXT_UNAVAILABLE' && (
            <div className="ep-legacy-note">{t("LEGACY snapshot — evidence status at assessment time was not recorded. Graph/claims use the CURRENT recorded evidence state (labelled).")}</div>
          )}
          <div className="ep-claims-title">{t("Claims in this assessment")}{' '}<span>{filteredClaims.length}</span></div>
          <div className="ep-claim-list">
            {filteredClaims.length === 0 && <p className="muted ep-small">{graph ? t('No claims for the current filter.') : t('Loading…')}</p>}
            {filteredClaims.map((c) => {
              const m = claimStatusMeta(c.verification_status)
              return (
                <button key={c.claim_id} className={`ep-claim-card ${claimFocusId === c.claim_id ? 'active' : ''}`} onClick={() => selectClaim(c.claim_id)} style={claimFocusId === c.claim_id ? { borderColor: m.color } : undefined}>
                  <div className="ep-claim-card-top">
                    <ClaimStatusChip status={c.verification_status} />
                    <span className="ep-claim-dim">{dimName(c.related_dimension, true)}</span>
                  </div>
                  <p>{c.claim_text}</p>
                  <div className="ep-claim-counts">
                    <span className="sup">✓ {c.supporting_count}{' '}{t("supporting")}</span>
                    <span className="con">✗ {c.contradicting_count}{' '}{t("contradicting")}</span>
                    {c.pending_count > 0 && <span className="pen">… {c.pending_count}{' '}{t("pending")}</span>}
                  </div>
                </button>
              )
            })}
          </div>
          {focusClaim && (
            <div className="ep-selected-claim">
              <div className="ep-panel-sub">{t("Selected claim")}</div>
              <div className="ep-detail-status"><ClaimStatusChip status={focusClaim.verification_status} /></div>
              <p className="ep-claim-text">{focusClaim.claim_text}</p>
              <div className="ep-kv"><span>{t("Risk dimension")}</span><b>{dimName(focusClaim.related_dimension)}</b></div>
              <div className="ep-kv"><span>{t("Supporting evidence")}</span><b>{focusClaim.supporting_count}</b></div>
              <div className="ep-kv"><span>{t("Contradicting evidence")}</span><b>{focusClaim.contradicting_count}</b></div>
              <div className="ep-kv"><span>{t("Pending evidence")}</span><b>{focusClaim.pending_count}</b></div>
              <div className="ep-kv"><span>{t("Claim ID")}</span><b><code>{focusClaim.claim_id}</code></b></div>
            </div>
          )}
        </aside>

        {/* Center: graph */}
        <div className="ep-center">
          {error && <div className="ep-error">{error}</div>}
          {loading && !graph && <div className="ep-overlay">{t("Loading provenance graph…")}</div>}
          {graph && (
            <ReactFlow
              nodes={flowNodes}
              edges={flowEdges}
              nodeTypes={EP_NODE_TYPES}
              onInit={(inst) => { rfRef.current = inst }}
              onNodeClick={handleNodeClick}
              onEdgeClick={(_, edge) => setRightView({ kind: 'edge', id: edge.id })}
              onPaneClick={() => setRightView(null)}
              onNodeDragStop={(_, node) => setDragOffsets((prev) => ({ ...prev, [node.id]: { x: node.position.x, y: node.position.y } }))}
              fitView
              fitViewOptions={{ padding: 0.14, maxZoom: 1.05 }}
              minZoom={0.25}
              maxZoom={1.8}
              nodesDraggable
              nodesConnectable={false}
              elementsSelectable={false}
              proOptions={{ hideAttribution: true }}
              className="ep-canvas"
            >
              <Background color="#1b2b42" gap={22} size={1.2} />
              <Controls showInteractive={false} position="bottom-left" />
            </ReactFlow>
          )}
          {graph && (
            <div className="ep-canvas-legend">
              <span><i style={{ background: EVIDENCE_STATUS_META.verified.color }} />{t("verified")}</span>
              <span><i style={{ background: EVIDENCE_STATUS_META.partially_supported.color }} />{t("partially supported")}</span>
              <span><i style={{ background: EVIDENCE_STATUS_META.pending.color }} />{t("pending")}</span>
              <span><i style={{ background: EVIDENCE_STATUS_META.contradicted.color }} />{t("contradicted")}</span>
              <span className="dash"><i />{t("inferred relation")}</span>
              <span className="muted">{t("· click an event or its + to expand evidence → source")}</span>
            </div>
          )}
          {graph && (
            <div className="ep-canvas-meta">
              <span className={`rc-nature ${natureClass(graph.data_nature)}`}>{graph.data_nature}</span>
              <span>{graph.label}</span>
              <code>{graph.assessment.snapshot_id}</code>
              <span className="muted">{flowNodes.length}{' '}{t("nodes shown ·")}{' '}{flowEdges.length}{' '}{t("edges")}{flowNodes.length < graph.counts.nodes ? ` (${t('of {count} in this assessment', { count: graph.counts.nodes })})` : ''}</span>
            </div>
          )}
        </div>

        {/* Right: Aggregator */}
        <aside className="ep-right">
          <div className="ep-panel-title">
            <h3>{t("Aggregator")}</h3>
            <p>{t("Source & evidence details for the selected node, edge or claim")}</p>
          </div>
          {graph ? (
            <AggregatorPanel graph={graph} rightView={rightView} claimsData={claimsData} entityId={entityId} assessmentId={assessmentId} onFocusNode={focusNode} onFocusClaim={selectClaim} />
          ) : <p className="muted ep-small">{t("No graph loaded.")}</p>}
        </aside>
      </div>

      {/* Bottom: Assets */}
      <div className="ep-assets">
        <span className="ep-assets-label">{t("Assets:")}</span>
        <div className="ep-asset-chips">
          {entities.map((e) => (
            <button key={e.entity_id} className={`ep-asset-chip ${e.entity_id === entityId ? 'active' : ''} ${natureClass(e.data_nature)}`} onClick={() => onSelectEntity(e.entity_id)} title={`${natureLabel(e.data_nature)} · ${t('{count} snapshot(s)', { count: e.snapshot_count })}`}>
              <i className={`ep-dot ${natureClass(e.data_nature)}`} />
              <b>{entityChipLabel(e)}</b>
              <small>{e.data_nature === 'REAL' ? e.entity_id : e.data_nature}</small>
            </button>
          ))}
        </div>
        {graph && (
          <div className="ep-asset-stats">
            <span className="ep-asset-stat"><small>{t("Assessment")}</small><code>{graph.assessment.snapshot_id}</code></span>
            <span className="ep-asset-stat"><small>{t("Dimensions")}</small><b>{graph.counts.by_kind?.dimension ?? 6}</b></span>
            <span className="ep-asset-stat"><small>{t("Claims")}</small><b>{claims.length}</b></span>
            <span className="ep-asset-stat"><small>{t("Events")}</small><b>{graph.counts.by_kind?.event ?? 0}</b></span>
            <span className="ep-asset-stat"><small>{t("Evidence")}</small><b>{graph.counts.by_kind?.evidence ?? 0}</b></span>
          </div>
        )}
        <button className="ep-clear-btn" onClick={clearSelection}>{t("Clear Selection")}</button>
      </div>
    </div>
  )
}
