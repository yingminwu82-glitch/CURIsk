import type { CSSProperties } from 'react'
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { NODE_KIND_LABEL } from './layout'
import { tStatic } from '../../i18n/runtime'

export type EpNodeData = {
  kind: string
  nodeId: string
  label: string
  sub?: string
  badge?: string
  badgeColor?: string
  statusColor?: string
  lines?: string[]
  dimmed?: boolean
  selected?: boolean
  related?: boolean
  hasChildren?: boolean
  collapsed?: boolean
  onToggle?: (id: string) => void
}

export type EpFlowNode = Node<EpNodeData, 'ep'>

export function EpNode({ data }: NodeProps<EpFlowNode>) {
  const cls = [
    'ep-node', `ep-node-${data.kind}`,
    data.selected ? 'selected' : '',
    data.dimmed ? 'dimmed' : '',
    data.related ? 'related' : '',
  ].filter(Boolean).join(' ')
  const style: CSSProperties | undefined = data.kind === 'evidence' && data.statusColor
    ? { borderLeftColor: data.statusColor, boxShadow: data.selected ? `0 0 0 2px ${data.statusColor}, 0 8px 22px rgba(0,0,0,.45)` : undefined }
    : undefined
  return (
    <div className={cls} style={style} data-kind={data.kind}>
      <Handle type="target" position={Position.Left} className="ep-handle" />
      <div className="ep-node-top">
        <span className="ep-node-kind">{NODE_KIND_LABEL[data.kind] ?? data.kind.toUpperCase()}</span>
        {data.badge && <span className="ep-node-badge" style={{ background: data.badgeColor ?? '#f2b134' }}>{data.badge}</span>}
      </div>
      <div className="ep-node-label">{data.label}</div>
      {data.sub && <div className="ep-node-sub">{data.sub}</div>}
      {data.lines?.map((l, i) => <div className="ep-node-line" key={i}>{l}</div>)}
      <Handle type="source" position={Position.Right} className="ep-handle" />
      {data.hasChildren && (
        <button
          className="ep-node-toggle"
          title={data.collapsed ? tStatic('Expand downstream nodes') : tStatic('Collapse downstream nodes')}
          onClick={(e) => { e.stopPropagation(); data.onToggle?.(data.nodeId) }}
        >
          {data.collapsed ? '+' : '−'}
        </button>
      )}
    </div>
  )
}

export const EP_NODE_TYPES = { ep: EpNode }
