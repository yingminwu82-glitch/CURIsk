import { useEffect, useMemo, useState } from 'react'
import { Background, Controls, Handle, MarkerType, MiniMap, Position, ReactFlow, useEdgesState, useNodesState, type Edge, type Node, type NodeProps, type NodeTypes } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import type { CorporateAssessment } from '../../../../shared/types'
import type { DrillDetail } from '../../components/DetailDrawer'
import { buildRiskGraph, nodesForDimension, type GraphEdgeSpec } from './riskGraph'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

type RiskNodeData = {
  kind: 'entity' | 'dimension' | 'event' | 'evidence'
  label: string
  sub?: string
  dimId?: string
  refId?: string
  note?: string
}
type RiskFlowNode = Node<RiskNodeData, 'entity' | 'dimension' | 'event' | 'evidence'>

function EntityNode({ data }: NodeProps<RiskFlowNode>) {
  return <div className="rf-node rf-entity"><b>{data.label}</b><small>{data.sub}</small><Handle type="source" position={Position.Bottom} /></div>
}
function DimensionNode({ data }: NodeProps<RiskFlowNode>) {
  return <div className="rf-node rf-dimension"><b>{data.label}</b><small>{data.sub}</small><Handle type="target" position={Position.Top} /><Handle type="source" position={Position.Bottom} /></div>
}
function EventNode({ data }: NodeProps<RiskFlowNode>) {
  return <div className="rf-node rf-event"><b>{data.label}</b><small>{data.sub}</small><Handle type="target" position={Position.Top} /><Handle type="source" position={Position.Bottom} /></div>
}
function EvidenceNode({ data }: NodeProps<RiskFlowNode>) {
  return <div className="rf-node rf-evidence"><b>{data.label}</b><small>{data.sub}</small><Handle type="target" position={Position.Top} /></div>
}
const nodeTypes = { entity: EntityNode, dimension: DimensionNode, event: EventNode, evidence: EvidenceNode } as unknown as NodeTypes

function toFlowEdges(specs: GraphEdgeSpec[]): Edge[] {
  return specs.map((e) => {
    const inferred = e.status === 'INFERRED'
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      label: inferred ? tStatic('inferred') : e.label,
      data: { status: e.status, rationale: e.rationale ?? '' },
      animated: false,
      style: { stroke: inferred ? '#9b7bff' : '#4c6a85', strokeWidth: inferred ? 1.2 : 1, strokeDasharray: inferred ? '5 4' : undefined },
      labelStyle: { fill: inferred ? '#9b7bff' : '#7f92a4', fontSize: 9 },
      labelBgStyle: { fill: '#0b1927' },
      markerEnd: { type: MarkerType.ArrowClosed, color: inferred ? '#9b7bff' : '#4c6a85', width: 14, height: 14 },
    }
  })
}

export default function RiskGraphView({ assessment, onOpenDetail, onSelectDimension, filterDim, highlightEdges }: {
  assessment: CorporateAssessment
  onOpenDetail: (d: DrillDetail) => void
  onSelectDimension: (id: string) => void
  filterDim: string | null
  highlightEdges: string[]
}) {
  const { t, language } = useTranslation()
  // Rebuild node/edge labels when the language changes (labels are localized display strings).
  const graph = useMemo(() => buildRiskGraph(assessment), [assessment, language])
  const initialNodes = useMemo<RiskFlowNode[]>(
    () => graph.nodes.map((n) => ({
      id: n.id,
      type: n.kind,
      position: n.position,
      data: { kind: n.kind, label: n.label, sub: n.sub, dimId: n.dimId, refId: n.refId, note: n.note },
    })),
    [graph],
  )
  const initialEdges = useMemo<Edge[]>(() => toFlowEdges(graph.edges), [graph])
  const [nodes, setNodes, onNodesChange] = useNodesState<RiskFlowNode>(initialNodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(initialEdges)
  const [selectedEdge, setSelectedEdge] = useState<Edge | null>(null)

  useEffect(() => {
    setNodes(initialNodes)
    setEdges(initialEdges)
    setSelectedEdge(null)
  }, [initialNodes, initialEdges, setNodes, setEdges])

  useEffect(() => {
    const keep = filterDim ? nodesForDimension(graph, filterDim) : null
    setNodes((nds) => nds.map((n) => ({ ...n, hidden: keep ? !keep.has(n.id) : false })))
    setEdges((eds) => eds.map((e) => ({ ...e, hidden: keep ? !(keep.has(e.source) && keep.has(e.target)) : false })))
  }, [filterDim, graph, setNodes, setEdges])

  useEffect(() => {
    setEdges((eds) => eds.map((e) => {
      const hl = highlightEdges.includes(e.id)
      const inferred = (e.data as { status?: string } | undefined)?.status === 'INFERRED'
      return {
        ...e,
        animated: hl,
        style: {
          ...(e.style ?? {}),
          stroke: hl ? '#f5c542' : inferred ? '#9b7bff' : '#4c6a85',
          strokeWidth: hl ? 2.2 : inferred ? 1.2 : 1,
        },
      }
    }))
  }, [highlightEdges, setEdges])

  const handleNodeClick = (_: React.MouseEvent, node: RiskFlowNode) => {
    const d = node.data
    if (d.kind === 'dimension' && d.refId) onSelectDimension(d.refId)
    else if (d.kind === 'event' && d.refId) onOpenDetail({ type: 'event', eventId: d.refId })
    else if (d.kind === 'evidence') onOpenDetail({ type: 'evidence' })
    else if (d.kind === 'entity') onOpenDetail({ type: 'overview' })
  }

  const edgeData = selectedEdge?.data as { status?: string; rationale?: string } | undefined

  return (
    <div>
      <div className="rf-wrap">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          nodeTypes={nodeTypes}
          onNodeClick={handleNodeClick}
          onEdgeClick={(_, edge) => setSelectedEdge(edge)}
          fitView
          forceColorMode="dark"
          minZoom={0.3}
          maxZoom={1.8}
          nodesConnectable={false}
          elementsSelectable
        >
          <Background color="#1c2a3a" gap={18} />
          <Controls showInteractive={false} />
          <MiniMap pannable zoomable nodeColor="#2b4a5c" maskColor="#0b1927aa" />
        </ReactFlow>
      </div>
      <div className="rf-legend">
        <span><i className="rf-swatch" style={{ background: '#4c6a85' }} />{' '}{t("OBSERVED (from backend data)")}</span>
        <span><i className="rf-swatch rf-dash" style={{ background: '#9b7bff' }} />{' '}{t("INFERRED (modeled, not verified)")}</span>
        <span>{t("Click a node → detail · click an edge → relation basis · drag/zoom enabled")}</span>
      </div>
      {selectedEdge && (
        <div className="ev-note">
          <b>{t("Relation:")}</b> {String(selectedEdge.source)} → {String(selectedEdge.target)} · <b>{t(`tier.${edgeData?.status ?? 'OBSERVED'}`)}</b>
          {edgeData?.rationale ? <> · {t(edgeData.rationale)}</> : null}
          <button className="edge-close" onClick={() => setSelectedEdge(null)}>{t("clear")}</button>
        </div>
      )}
    </div>
  )
}
