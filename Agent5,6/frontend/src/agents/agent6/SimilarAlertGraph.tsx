import { useMemo } from 'react'
import { useA6 } from './i18n'
import type { A6RelationshipGraph, A6RelationshipGraphEdge, A6RelationshipGraphNode } from './types/agent6'
import { classificationLabel, signalLabel, signalMeta, signalShortLabel } from './similarityMeta'

const W = 760
const H = 440
const CENTER_X = W / 2
const CENTER_Y = H / 2
const RX = 285
const RY = 150
const SOURCE_R = 26
const RELATED_R = 19

const SEVERITY_STROKE: Record<string, string> = {
  CRITICAL: '#ff6b6f', HIGH: '#f3a35c', MEDIUM: '#6fb4e8', LOW: '#55d7b9', UNKNOWN: '#8fa2b3',
}

function truncate(value: string, max: number): string {
  const s = String(value ?? '')
  return s.length > max ? `${s.slice(0, max - 1)}…` : s
}

interface NodePos { x: number; y: number; r: number }

export default function SimilarAlertGraph({ graph, hiddenSignals, selectedAlertId, onSelectAlert, roleCaption }: {
  graph: A6RelationshipGraph
  hiddenSignals: string[]
  selectedAlertId: string | null
  onSelectAlert: (alertId: string) => void
  /** Optional additive caption hook (A6-03 cluster graph); defaults to the A6-02 similar-alert captions. */
  roleCaption?: (node: A6RelationshipGraphNode) => string | null | undefined
}) {
  const { t } = useA6()

  const layout = useMemo(() => {
    const source = graph.nodes.find((n) => n.role === 'SOURCE') || graph.nodes[0]
    const visibleEdges = graph.edges.filter((e) => !hiddenSignals.includes(e.signal))
    const connected = new Set(visibleEdges.map((e) => e.target_alert_id))
    const related = graph.nodes.filter((n) => n.role !== 'SOURCE' && connected.has(n.alert_id))
    const nodes = source ? [source, ...related] : related
    const positions: Record<string, NodePos> = {}
    if (source) positions[source.alert_id] = { x: CENTER_X, y: CENTER_Y, r: SOURCE_R }
    related.forEach((n, i) => {
      const total = related.length
      const angle = total === 1 ? 0 : -Math.PI / 2 + (2 * Math.PI * i) / total
      positions[n.alert_id] = {
        x: CENTER_X + Math.cos(angle) * RX,
        y: CENTER_Y + Math.sin(angle) * RY,
        r: RELATED_R,
      }
    })
    const edges = visibleEdges.filter((e) => positions[e.source_alert_id] && positions[e.target_alert_id])

    // Per-target signal offsets so multiple signals between the same pair remain distinguishable.
    const byTarget: Record<string, A6RelationshipGraphEdge[]> = {}
    for (const e of edges) (byTarget[e.target_alert_id] = byTarget[e.target_alert_id] || []).push(e)
    const edgeGeometry: { edge: A6RelationshipGraphEdge; d: string; lx: number; ly: number }[] = []
    for (const target of Object.keys(byTarget)) {
      const group = byTarget[target]
      group.forEach((edge, idx) => {
        const sp = positions[edge.source_alert_id]
        const tp = positions[edge.target_alert_id]
        const dx = tp.x - sp.x
        const dy = tp.y - sp.y
        const len = Math.hypot(dx, dy) || 1
        const ux = dx / len
        const uy = dy / len
        const px = -uy
        const py = ux
        const sx = sp.x + ux * (sp.r + 3)
        const sy = sp.y + uy * (sp.r + 3)
        const ex = tp.x - ux * (tp.r + 3)
        const ey = tp.y - uy * (tp.r + 3)
        const offset = (idx - (group.length - 1) / 2) * 16
        const cx = (sx + ex) / 2 + px * offset * 2
        const cy = (sy + ey) / 2 + py * offset * 2
        const lx = 0.25 * sx + 0.5 * cx + 0.25 * ex
        const ly = 0.25 * sy + 0.5 * cy + 0.25 * ey
        edgeGeometry.push({ edge, d: `M ${sx.toFixed(1)} ${sy.toFixed(1)} Q ${cx.toFixed(1)} ${cy.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`, lx, ly })
      })
    }
    return { source, nodes, edges, positions, edgeGeometry }
  }, [graph, hiddenSignals])

  if (!layout.source) return null

  const showEdgeLabels = layout.edgeGeometry.length <= 10

  const nodeLabel = (n: A6RelationshipGraphNode): string => {
    const cls = roleCaption?.(n) ?? (n.role === 'SOURCE' ? t('Selected alert') : classificationLabel(t, n.match_classification))
    return `${n.title || n.alert_id} · ${n.alert_id} · ${cls}`
  }

  const edgeTitle = (edge: A6RelationshipGraphEdge): string => {
    const label = signalLabel(t, edge.signal)
    const refs = (edge.references || []).map((r) => r.ref_id).join(', ')
    return refs ? t('{signal}: {refs}', { signal: label, refs }) : label
  }

  return (
    <div className="a6-sim-graph-scroll">
      <svg className="a6-sim-svg" viewBox={`0 0 ${W} ${H}`} data-testid="a6-similar-graph" role="group" aria-label={t('Alert relationship graph')}>
        {layout.edgeGeometry.map(({ edge, d, lx, ly }) => {
          const meta = signalMeta(edge.signal)
          const selectedEdge = selectedAlertId === edge.target_alert_id
          const dimmed = Boolean(selectedAlertId && !selectedEdge)
          return (
            <g
              key={edge.id}
              data-testid={`a6-similar-edge-${edge.target_alert_id}-${edge.signal}`}
              data-signal={edge.signal}
              data-contextual={edge.is_contextual ? 'true' : 'false'}
              className="a6-sim-edge"
              onClick={() => onSelectAlert(edge.target_alert_id)}
            >
              <title>{edgeTitle(edge)}</title>
              <path className="a6-sim-edge-hit" d={d} />
              <path
                className="a6-sim-edge-path"
                d={d}
                stroke={meta.color}
                strokeWidth={selectedEdge ? 3 : edge.is_contextual ? 1.4 : 2}
                strokeDasharray={meta.dash}
                opacity={dimmed ? 0.3 : 0.9}
              />
              {(showEdgeLabels || selectedEdge) && (
                <text className="a6-sim-edge-label" x={lx} y={ly - 3} textAnchor="middle">{signalShortLabel(t, edge.signal)}</text>
              )}
            </g>
          )
        })}

        {layout.nodes.map((n) => {
          const p = layout.positions[n.alert_id]
          if (!p) return null
          const selected = selectedAlertId === n.alert_id
          const stroke = SEVERITY_STROKE[String(n.severity || 'UNKNOWN').toUpperCase()] || SEVERITY_STROKE.UNKNOWN
          const isSource = n.role === 'SOURCE'
          const caption = roleCaption ? roleCaption(n) : (isSource ? t('Selected alert') : classificationLabel(t, n.match_classification))
          return (
            <g
              key={n.id}
              data-testid={`a6-similar-node-${n.alert_id}`}
              data-role={n.role}
              data-selected={selected ? 'true' : 'false'}
              data-severity={n.severity}
              className="a6-sim-node"
              transform={`translate(${p.x.toFixed(1)} ${p.y.toFixed(1)})`}
              role="button"
              tabIndex={0}
              aria-label={t('Inspect alert node: {label}', { label: nodeLabel(n) })}
              onClick={() => onSelectAlert(n.alert_id)}
              onKeyDown={(ev) => {
                if (ev.key === 'Enter' || ev.key === ' ') {
                  ev.preventDefault()
                  onSelectAlert(n.alert_id)
                }
              }}
            >
              <title>{nodeLabel(n)}</title>
              <circle className="a6-sim-node-ring" r={p.r + 5} fill="none" stroke={selected ? '#f3c58a' : 'transparent'} strokeWidth={selected ? 2.5 : 0} />
              <circle r={p.r} fill="#0e1d2b" stroke={stroke} strokeWidth={isSource ? 3 : 2} />
              <text className="a6-sim-node-priority" textAnchor="middle" dominantBaseline="central">{n.priority || '—'}</text>
              <text className="a6-sim-node-label" y={p.r + (isSource ? 19 : 15)} textAnchor="middle">{truncate(n.title || n.alert_id, isSource ? 34 : 26)}</text>
              {caption && <text className="a6-sim-node-role" y={isSource ? -p.r - 11 : -p.r - 9} textAnchor="middle">{caption}</text>}
            </g>
          )
        })}
      </svg>
    </div>
  )
}
