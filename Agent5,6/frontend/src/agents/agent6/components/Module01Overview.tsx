import { Building2, GitBranch, ShieldAlert, TriangleAlert, ArrowRight } from 'lucide-react'
import type { A6EntityRelationshipGraph, A6ExposureContext, A6ExposureNetwork } from '../types/agent6'
import { useA6 } from '../i18n'
import { fmtNum, fmtPct } from '../shared'
import MetricCard from './MetricCard'
import ChartCard from './ChartCard'
import { ConfirmedInferredChart, DirectIndirectExposureChart, ExposureCurrencyDonut, RiskAssociationChart } from './Module01Charts'
import { riskLevelColor } from '../chartTheme'

export default function Module01Overview({ ctx, network, graph, networkLoading, networkError, graphError, onNavigate }: {
  ctx: A6ExposureContext
  network: A6ExposureNetwork | null
  graph: A6EntityRelationshipGraph | null
  networkLoading: boolean
  networkError: string
  graphError: string
  onNavigate: (tab: 'network' | 'relationships' | 'exposure') => void
}) {
  const { t, e } = useA6()
  const riskNodes = network?.risk_nodes ?? []
  const gaps = Array.from(new Set([...(ctx.data_gaps ?? []), ...(network?.gaps ?? [])]))
  const nodeCount = graph?.node_count ?? network?.node_count ?? null
  const edgeCount = graph?.edge_count ?? network?.edge_count ?? null
  const confirmed = network?.confirmed_edge_count ?? (graph ? graph.edges.filter((x) => x.relation_basis === 'CONFIRMED').length : null)
  const inferred = network?.inferred_edge_count ?? (graph ? graph.edges.filter((x) => x.relation_basis === 'INFERRED').length : null)
  const directCount = network?.direct_exposure?.length ?? null
  const indirectCount = network?.indirect_exposure?.length ?? null
  const completeness = ctx.completeness?.score

  return (
    <div className="a6-m01-overview" data-testid="a6-m01-overview">
      <div className="a6-metric-grid" data-testid="a6-m01-overview-metrics">
        <MetricCard label="Enterprises in relationship network" value={nodeCount === null ? '—' : nodeCount} icon={Building2} tone="blue"
          hint={network ? t('{direct} direct · {indirect} indirect', { direct: directCount ?? 0, indirect: indirectCount ?? 0 }) : t('Loading relationship network…')} testId="a6-m01-metric-nodes" />
        <MetricCard label="Recorded relationship edges" value={edgeCount === null ? '—' : edgeCount} icon={GitBranch} tone="purple"
          hint={confirmed !== null && inferred !== null ? t('{c} CONFIRMED · {i} INFERRED', { c: confirmed, i: inferred }) : t('No relationships recorded within depth 2')} testId="a6-m01-metric-edges" />
        <MetricCard label="Risk-associated enterprises" value={networkLoading ? '…' : riskNodes.length} icon={ShieldAlert} tone="amber"
          hint={nodeCount ? t('{n} of {total} network enterprises have an Agent 5 snapshot', { n: riskNodes.length, total: nodeCount }) : t('Agent 5 snapshots are read-only')} testId="a6-m01-metric-risk" />
        <MetricCard label="Exposure data completeness" value={completeness === null || completeness === undefined ? '—' : fmtPct(completeness, 0)} icon={TriangleAlert} tone={gaps.length > 0 ? 'amber' : 'green'}
          hint={t('{n} data gap(s) recorded · {f} active facility(ies)', { n: gaps.length, f: ctx.facilities.filter((f) => f.status === 'ACTIVE').length })} testId="a6-m01-metric-gaps" />
      </div>

      <div className="a6-overview-grid">
        <ExposureCurrencyDonut ctx={ctx} loading={false} error="" />
        <DirectIndirectExposureChart network={network} loading={networkLoading} error={networkError} />
        <ConfirmedInferredChart network={network} loading={networkLoading} error={networkError} />
        <RiskAssociationChart network={network} loading={networkLoading} error={networkError} />
      </div>

      <div className="a6-two-col">
        <ChartCard title="Risk association summary (read-only Agent 5)" tag="READ-ONLY Agent 5" testId="a6-m01-risk-summary"
          subtitle="Enterprises reachable within depth 2 with an Agent 5 snapshot. Risk score/level are copied read-only; no risk is propagated along relationships."
          loading={networkLoading} error={networkError || graphError}
          empty={riskNodes.length === 0} emptyText="No Agent 5 assessment snapshots are available for enterprises in this network.">
          <div className="rc-table-wrap">
            <table className="rc-table" data-testid="a6-m01-risk-table">
              <thead><tr><th>{t('Enterprise')}</th><th>{t('Role / depth')}</th><th>{t('Agent 5 risk score')}</th><th>{t('Agent 5 level')}</th></tr></thead>
              <tbody>
                {riskNodes.slice(0, 8).map((r: any) => (
                  <tr key={r.entity_id}>
                    <td><b>{r.entity_label}</b><div className="muted rc-foot"><code>{r.entity_id}</code></div></td>
                    <td>{t(r.role === 'ORIGIN' ? 'Origin enterprise' : r.role === 'DIRECT' ? 'Direct relationship' : 'Indirect relationship')}<div className="muted rc-foot">{t('depth {n}', { n: r.depth })}</div></td>
                    <td>{fmtNum(r.agent5_risk_score)}</td>
                    <td><span className="rc-chip" style={{ borderColor: riskLevelColor(r.agent5_risk_level), color: riskLevelColor(r.agent5_risk_level) }}>{r.agent5_risk_level ? e(r.agent5_risk_level) : '—'}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mon-actions a6-actions-row">
            <button type="button" className="rc-btn" data-testid="a6-m01-goto-network" onClick={() => onNavigate('network')}>{t('Open relationship network')} <ArrowRight size={12} /></button>
            <button type="button" className="rc-btn" data-testid="a6-m01-goto-relationships" onClick={() => onNavigate('relationships')}>{t('Manage entity relationships')} <ArrowRight size={12} /></button>
          </div>
        </ChartCard>

        <ChartCard title="Data gaps and next steps" tag="RECORDED completeness" testId="a6-m01-gaps-summary"
          subtitle="Missing exposure, risk snapshot or relationship data is reported as unavailable and never zero-filled."
          empty={gaps.length === 0} emptyText="No exposure or network data gaps recorded for the current depth-2 profile.">
          <ul className="a6-list a6-list-warn" data-testid="a6-m01-gap-list">
            {gaps.map((g, i) => <li key={i}>{t(g)}</li>)}
          </ul>
          <div className="mon-actions a6-actions-row">
            <button type="button" className="rc-btn" data-testid="a6-m01-goto-exposure" onClick={() => onNavigate('exposure')}>{t('Open exposure analysis')} <ArrowRight size={12} /></button>
          </div>
        </ChartCard>
      </div>
    </div>
  )
}
