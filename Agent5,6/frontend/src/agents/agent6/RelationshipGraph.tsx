import { useEffect, useMemo, useRef } from 'react'
import cytoscape, { type Core } from 'cytoscape'
import { Maximize2, Minus, Plus, RotateCcw } from 'lucide-react'
import { useA6 } from './i18n'
import type { A6EntityGraphNode, A6EntityRelationshipGraph } from './types/agent6'
import { relationshipShortLabel } from './relationshipMeta'
import { BASIS_COLORS, LAYER_COLORS, REL_TYPE_COLORS, RISK_LEVEL_COLORS, TEXT_COLORS, relTypeColor, riskLevelColor } from './chartTheme'

interface RingPos { x: number; y: number }

/** Deterministic concentric layout by relationship depth (no random positions). */
function layoutPositions(nodes: A6EntityGraphNode[]): Record<string, RingPos> {
  const positions: Record<string, RingPos> = {}
  const origin = nodes.find((n) => n.depth === 0) ?? nodes[0]
  if (!origin) return positions
  positions[origin.entity_id] = { x: 0, y: 0 }
  const levels = Array.from(new Set(nodes.filter((n) => n.entity_id !== origin.entity_id).map((n) => n.depth))).sort((a, b) => a - b)
  levels.forEach((depth) => {
    const group = nodes.filter((n) => n.depth === depth && n.entity_id !== origin.entity_id)
    const radius = 190 + (depth - 1) * 165
    const offset = depth % 2 === 0 ? Math.PI / Math.max(2, group.length) : -Math.PI / 2
    group.forEach((n, i) => {
      const angle = offset + (2 * Math.PI * i) / Math.max(1, group.length)
      positions[n.entity_id] = { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius }
    })
  })
  return positions
}

/** Node size has an explicit data basis: Agent 5 risk score (read-only, 0–100); base size when no snapshot exists. */
function nodeSize(score: number | null | undefined): number {
  if (score === null || score === undefined || Number.isNaN(Number(score))) return 26
  return Math.round(26 + Math.max(0, Math.min(100, Number(score))) * 0.34)
}

/** Cytoscape.js relationship graph: deterministic layout, evidence/type styling, path highlight, zoom/pan and node/edge selection. */
export default function RelationshipGraph({ graph, selectedEntityId, onSelectEntity, selectedEdgeId, onSelectEdge }: {
  graph: A6EntityRelationshipGraph
  selectedEntityId: string | null
  onSelectEntity: (entityId: string) => void
  selectedEdgeId?: string | null
  onSelectEdge?: (edgeId: string | null) => void
}) {
  const { t, language } = useA6()
  const containerRef = useRef<HTMLDivElement | null>(null)
  const cyRef = useRef<Core | null>(null)
  const selectEntityRef = useRef(onSelectEntity)
  const selectEdgeRef = useRef(onSelectEdge)
  selectEntityRef.current = onSelectEntity
  selectEdgeRef.current = onSelectEdge

  const showEdgeLabels = (graph.edges?.length ?? 0) <= 14

  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    const nodes = graph.nodes || []
    const positions = layoutPositions(nodes)
    const nodeIds = new Set(nodes.map((n) => n.entity_id))
    const realEdges = (graph.edges || []).filter((e) => nodeIds.has(e.source_entity_id) && nodeIds.has(e.target_entity_id))
    const elements: any[] = [
      ...nodes.map((n) => ({
        group: 'nodes',
        data: {
          id: n.entity_id,
          label: n.entity_label || n.entity_id,
          role: n.role,
          depth: n.depth,
          riskScore: n.agent5_risk?.risk_score ?? null,
          riskLevel: n.agent5_risk?.risk_level ?? 'UNKNOWN',
          hasRisk: Boolean(n.agent5_risk?.available),
          dataNature: n.data_nature,
          size: nodeSize(n.agent5_risk?.risk_score),
        },
        position: positions[n.entity_id] ?? { x: 0, y: 0 },
      })),
      ...realEdges.map((e) => ({
        group: 'edges',
        data: {
          id: e.edge_id,
          source: e.source_entity_id,
          target: e.target_entity_id,
          relationshipId: e.relationship_id,
          relationshipType: e.relationship_type,
          relationBasis: e.relation_basis,
          confidence: e.confidence,
          confidenceWeight: e.confidence_weight,
          basisWeight: e.basis_weight,
          direction: e.direction,
          label: showEdgeLabels ? relationshipShortLabel(t, language, e.relationship_type) : '',
        },
      })),
    ]

    const cy = cytoscape({
      container,
      elements,
      layout: { name: 'preset', fit: true, padding: 52 },
      minZoom: 0.35,
      maxZoom: 2.5,
      wheelSensitivity: 0.2,
      boxSelectionEnabled: false,
      selectionType: 'single',
      style: [
        {
          selector: 'node',
          style: {
            'width': 'data(size)',
            'height': 'data(size)',
            'background-color': (ele: any) => (ele.data('hasRisk') ? riskLevelColor(ele.data('riskLevel')) : '#31465c'),
            'border-width': (ele: any) => (ele.data('role') === 'ORIGIN' ? 3.5 : 2),
            'border-color': (ele: any) => (ele.data('role') === 'ORIGIN' ? '#f3c58a' : ele.data('role') === 'DIRECT' ? '#6fb4e8' : '#8fa2b3'),
            'shape': (ele: any) => (ele.data('role') === 'ORIGIN' ? 'hexagon' : ele.data('role') === 'DIRECT' ? 'ellipse' : 'diamond'),
            'label': 'data(label)',
            'font-size': 10,
            'font-weight': 600,
            'color': TEXT_COLORS.primary,
            'text-valign': 'bottom',
            'text-halign': 'center',
            'text-margin-y': 8,
            'text-wrap': 'wrap',
            'text-max-width': 132,
            'text-background-color': 'rgba(8,21,34,0.82)',
            'text-background-opacity': 1,
            'text-background-padding': 2,
            'overlay-padding': 6,
          },
        },
        { selector: 'node[role = "ORIGIN"]', style: { 'font-size': 12, 'text-margin-y': 10 } },
        {
          selector: 'edge',
          style: {
            'curve-style': 'bezier',
            'control-point-step-size': 46,
            'width': (ele: any) => 1.4 + 2.2 * Number(ele.data('confidenceWeight') || 0.25),
            'line-color': (ele: any) => relTypeColor(ele.data('relationshipType')),
            'line-style': (ele: any) => (ele.data('relationBasis') === 'INFERRED' ? 'dashed' : 'solid'),
            'line-dash-pattern': [5, 4],
            'target-arrow-shape': (ele: any) => (ele.data('direction') === 'BIDIRECTIONAL' ? 'none' : 'triangle'),
            'target-arrow-color': (ele: any) => relTypeColor(ele.data('relationshipType')),
            'arrow-scale': 0.8,
            'label': 'data(label)',
            'font-size': 8,
            'color': TEXT_COLORS.secondary,
            'text-rotation': 'autorotate',
            'text-background-color': 'rgba(8,21,34,0.78)',
            'text-background-opacity': 1,
            'text-background-padding': 1,
            'overlay-padding': 4,
          },
        },
        { selector: 'node.selected', style: { 'border-color': '#f3c58a', 'border-width': 4.5, 'underlay-color': '#f3c58a', 'underlay-opacity': 0.16, 'underlay-padding': 8 } },
        { selector: 'node.on-path', style: { 'underlay-color': '#55d7b9', 'underlay-opacity': 0.2, 'underlay-padding': 7 } },
        { selector: 'edge.path', style: { 'overlay-color': '#55d7b9', 'overlay-opacity': 0.22, 'overlay-padding': 6 } },
        { selector: 'edge.selected-edge', style: { 'overlay-color': '#f3c58a', 'overlay-opacity': 0.3, 'overlay-padding': 7 } },
      ] as any,
    })
    cyRef.current = cy

    cy.on('tap', 'node', (evt) => {
      selectEntityRef.current(evt.target.id())
    })
    cy.on('tap', 'edge', (evt) => {
      selectEdgeRef.current?.(evt.target.id())
    })
    cy.on('tap', (evt) => {
      if (evt.target === cy) selectEdgeRef.current?.(null)
    })
    return () => {
      if (cyRef.current === cy) cyRef.current = null
      cy.destroy()
    }
  }, [graph, showEdgeLabels, language, t])

  // Selection + path highlight classes are applied without rebuilding the graph.
  useEffect(() => {
    const cy = cyRef.current
    if (!cy) return
    cy.nodes().removeClass('selected on-path')
    cy.edges().removeClass('path selected-edge')
    const selectedNode = selectedEntityId ? cy.getElementById(selectedEntityId) : null
    if (selectedNode && selectedNode.length > 0) {
      selectedNode.addClass('selected')
      const pathEdges: string[] = graph.nodes.find((n) => n.entity_id === selectedEntityId)?.path?.edge_ids ?? []
      const pathNodes: string[] = graph.nodes.find((n) => n.entity_id === selectedEntityId)?.path?.entity_ids ?? []
      pathEdges.forEach((id) => { const e = cy.getElementById(id); if (e.length > 0) e.addClass('path') })
      pathNodes.forEach((id) => { const n = cy.getElementById(id); if (n.length > 0) n.addClass('on-path') })
    }
    if (selectedEdgeId) {
      const edge = cy.getElementById(selectedEdgeId)
      if (edge.length > 0) edge.addClass('selected-edge')
    }
  }, [graph, selectedEntityId, selectedEdgeId])

  const legend = useMemo(() => (
    <div className="a6-relgraph-legend" data-testid="a6-relgraph-legend">
      <div className="a6-relgraph-legend-group">
        <span className="a6-relgraph-legend-title">{t('Node colour = Agent 5 risk level')}</span>
        {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'UNKNOWN'] as const).map((level) => (
          <span key={level} className="a6-relgraph-legend-item">
            <i className="a6-legend-dot" style={{ background: RISK_LEVEL_COLORS[level] }} />{t(level)}
          </span>
        ))}
      </div>
      <div className="a6-relgraph-legend-group">
        <span className="a6-relgraph-legend-title">{t('Node shape / outline = network role')}</span>
        <span className="a6-relgraph-legend-item"><i className="a6-legend-shape hex" style={{ borderColor: '#f3c58a' }} />{t('Origin (size = Agent 5 score)')}</span>
        <span className="a6-relgraph-legend-item"><i className="a6-legend-shape round" style={{ borderColor: LAYER_COLORS.direct }} />{t('Direct')}</span>
        <span className="a6-relgraph-legend-item"><i className="a6-legend-shape diamond" style={{ borderColor: '#8fa2b3' }} />{t('Indirect')}</span>
      </div>
      <div className="a6-relgraph-legend-group">
        <span className="a6-relgraph-legend-title">{t('Edge colour = relationship type · dashed = INFERRED · width = confidence weight')}</span>
        <span className="a6-relgraph-legend-item"><i className="a6-legend-line" style={{ borderColor: BASIS_COLORS.CONFIRMED }} />{t('CONFIRMED')}</span>
        <span className="a6-relgraph-legend-item"><i className="a6-legend-line dashed" style={{ borderColor: BASIS_COLORS.INFERRED }} />{t('INFERRED')}</span>
        {Object.entries(REL_TYPE_COLORS).slice(0, 5).map(([type, color]) => (
          <span key={type} className="a6-relgraph-legend-item"><i className="a6-legend-line" style={{ borderColor: color }} />{relationshipShortLabel(t, language, type)}</span>
        ))}
      </div>
    </div>
  ), [t, language])

  if (!graph.nodes || graph.nodes.length === 0) return null

  const zoomBy = (factor: number) => {
    const cy = cyRef.current
    if (!cy) return
    cy.zoom({ level: Math.max(0.35, Math.min(2.5, cy.zoom() * factor)), renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } })
  }
  const fit = () => { try { cyRef.current?.fit(undefined, 52) } catch { /* ignore */ } }
  const reset = () => {
    const cy = cyRef.current
    if (!cy) return
    cy.elements().removeClass('selected on-path path selected-edge')
    fit()
  }

  return (
    <div className="a6-cy-block">
      <div className="a6-cy-toolbar" data-testid="a6-relgraph-toolbar">
        <div className="a6-cy-toolbar-actions">
          <button type="button" className="rc-btn" data-testid="a6-relgraph-zoom-in" onClick={() => zoomBy(1.25)} title={t('Zoom in')}><Plus size={12} /></button>
          <button type="button" className="rc-btn" data-testid="a6-relgraph-zoom-out" onClick={() => zoomBy(0.8)} title={t('Zoom out')}><Minus size={12} /></button>
          <button type="button" className="rc-btn" data-testid="a6-relgraph-fit" onClick={fit}><Maximize2 size={12} /> {t('Fit view')}</button>
          <button type="button" className="rc-btn" data-testid="a6-relgraph-reset" onClick={reset}><RotateCcw size={12} /> {t('Reset layout')}</button>
        </div>
        <span className="muted rc-foot">{t('Layout: deterministic concentric rings by relationship depth (origin centre, depth 1 inner ring, depth ≥ 2 outer rings). Node size = Agent 5 risk score (base size when unavailable).')}</span>
      </div>
      <div className="a6-cy-canvas-wrap" data-testid="a6-relgraph-svg">
        <div
          ref={containerRef}
          className="a6-cy-canvas"
          data-testid="a6-relgraph-cy"
          role="group"
          aria-label={t('Interactive related-entity relationship graph rendered with Cytoscape.js')}
        />
      </div>
      {legend}
    </div>
  )
}
