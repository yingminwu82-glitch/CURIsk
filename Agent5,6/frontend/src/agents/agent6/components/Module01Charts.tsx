import type { EChartsOption } from 'echarts'
import type { A6ExposureContext, A6ExposureNetwork } from '../types/agent6'
import { useA6 } from '../i18n'
import { fmtMoney, fmtNum, fmtPct } from '../shared'
import { LAYER_COLORS, TEXT_COLORS, riskLevelColor, tooltipStyle } from '../chartTheme'
import ChartCard from './ChartCard'
import EChart from './EChart'

const AXIS_LABEL = { color: TEXT_COLORS.muted, fontSize: 10 }
const SPLIT_LINE = { lineStyle: { color: TEXT_COLORS.grid } }

/** Per-currency recorded exposure donut (outstanding vs undrawn within one currency — never mixed across currencies). */
export function ExposureCurrencyDonut({ ctx, loading, error }: {
  ctx: A6ExposureContext | null
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const byCurrency = ctx?.exposure?.by_currency ?? {}
  const rows = Object.values(byCurrency)
    .filter((row: any) => row && (row.outstanding !== null || row.credit_limit !== null))
    .map((row: any) => ({
      currency: String(row.currency),
      outstanding: row.outstanding === null || row.outstanding === undefined ? null : Number(row.outstanding),
      undrawn: row.undrawn === null || row.undrawn === undefined ? null : Number(row.undrawn),
      limit: row.credit_limit === null || row.credit_limit === undefined ? null : Number(row.credit_limit),
      coverage: row.collateral_guarantee_coverage_ratio ?? null,
      facilities: row.facilities ?? null,
    }))
  const multi = rows.length > 1
  if (loading || error) {
    return (
      <ChartCard title="Recorded exposure by currency" tag="RECORDED" testId="a6-m01-chart-currency"
        loading={loading} error={error}>
        <div />
      </ChartCard>
    )
  }
  if (rows.length === 0) {
    return (
      <ChartCard title="Recorded exposure by currency" tag="RECORDED" testId="a6-m01-chart-currency"
        empty emptyText="No active recorded credit facility exposure exists for this entity.">
        <div />
      </ChartCard>
    )
  }
  return (
    <div className={multi ? 'a6-chart-grid' : ''} data-testid="a6-m01-chart-currency">
      {rows.map((r) => {
        const hasPositive = (r.outstanding ?? 0) > 0 || (r.undrawn ?? 0) > 0
        const data = [
          { name: t('Recorded outstanding'), value: r.outstanding === null ? null : Math.max(0, r.outstanding) },
          { name: t('Recorded undrawn'), value: r.undrawn === null ? null : Math.max(0, r.undrawn) },
        ].filter((x): x is { name: string; value: number } => x.value !== null)
        const option: EChartsOption = {
          color: [LAYER_COLORS.direct, '#8fa2b3'],
          tooltip: {
            trigger: 'item', ...tooltipStyle,
            formatter: (p: any) => `${p.name}: ${fmtMoney(p.value, r.currency)}`,
          },
          legend: { show: false },
          series: [{
            type: 'pie', radius: ['54%', '76%'], center: ['50%', '52%'],
            itemStyle: { borderColor: TEXT_COLORS.surface, borderWidth: 2 },
            label: { show: false },
            data,
          }],
          graphic: [{
            type: 'text', left: 'center', top: '43%',
            style: {
              text: r.outstanding === null ? t('Not recorded') : fmtMoney(r.outstanding, r.currency),
              fill: TEXT_COLORS.primary, fontSize: 12, fontWeight: 600, align: 'center',
            },
          }, {
            type: 'text', left: 'center', top: '55%',
            style: { text: `${t('outstanding')} · ${r.currency}`, fill: TEXT_COLORS.muted, fontSize: 10, align: 'center' },
          }],
        }
        return (
          <ChartCard key={r.currency} title={t('Recorded exposure for {currency}', { currency: r.currency })} tag="RECORDED" testId={`a6-m01-chart-currency-${r.currency}`}
            subtitle={`${t('Credit limit')}: ${fmtMoney(r.limit, r.currency, { notRecorded: t('Not recorded') })} · ${t('Undrawn')}: ${fmtMoney(r.undrawn, r.currency, { notRecorded: t('Not recorded') })}${r.facilities !== null ? ` · ${t('{n} facility(ies)', { n: r.facilities })}` : ''}`}
            legend={[
              { label: `Recorded outstanding · ${fmtMoney(r.outstanding, r.currency, { notRecorded: t('Not recorded') })}`, color: LAYER_COLORS.direct },
              { label: `Recorded undrawn · ${fmtMoney(r.undrawn, r.currency, { notRecorded: t('Not recorded') })}`, color: '#8fa2b3' },
            ]}
            empty={!hasPositive} emptyText="No positive recorded outstanding or undrawn amount exists in this currency.">
            <EChart option={option} height={220} testId={`a6-m01-echart-currency-${r.currency}`} ariaLabel={t('Recorded exposure for {currency}', { currency: r.currency })} />
          </ChartCard>
        )
      })}
    </div>
  )
}

/** Direct (depth 1) vs indirect (depth ≥ 2) related-enterprise recorded exposure per currency. */
export function DirectIndirectExposureChart({ network, loading, error }: {
  network: A6ExposureNetwork | null
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const rows = network?.direct_indirect ?? []
  const hasData = rows.some((r) => r.direct_recorded_outstanding !== null || r.indirect_recorded_outstanding !== null)
  const option: EChartsOption = {
    color: [LAYER_COLORS.direct, LAYER_COLORS.indirect],
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const list = Array.isArray(params) ? params : [params]
        const cur = list[0]?.axisValue ?? ''
        const lines = list.map((p: any) => `${p.marker}${p.seriesName}: ${fmtMoney(p.value, cur, { notRecorded: t('Not recorded') })}`)
        return `${cur}<br/>${lines.join('<br/>')}`
      },
    },
    grid: { left: 54, right: 16, top: 18, bottom: 26 },
    xAxis: { type: 'category', data: rows.map((r) => r.currency), axisLabel: AXIS_LABEL, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
    series: [
      { name: t('Direct exposure (depth 1)'), type: 'bar', barMaxWidth: 28, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: rows.map((r) => r.direct_recorded_outstanding) },
      { name: t('Indirect exposure (depth ≥ 2)'), type: 'bar', barMaxWidth: 28, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: rows.map((r) => r.indirect_recorded_outstanding) },
    ],
  }
  return (
    <ChartCard title="Direct vs indirect recorded exposure" tag="RECORDED · DERIVED split" testId="a6-m01-chart-direct-indirect"
      subtitle="Related-enterprise recorded outstanding split by relationship depth, per currency. Missing values stay unavailable (never zero-filled)."
      legend={[{ label: 'Direct exposure (depth 1)', color: LAYER_COLORS.direct }, { label: 'Indirect exposure (depth ≥ 2)', color: LAYER_COLORS.indirect }]}
      loading={loading} error={error} empty={!hasData}
      emptyText="No recorded exposure is available for related enterprises in this network.">
      <EChart option={option} testId="a6-m01-echart-direct-indirect" ariaLabel={t('Direct vs indirect recorded exposure')} />
    </ChartCard>
  )
}

/** Top recorded exposure entities per currency (horizontal bars) — one chart per currency. */
export function TopExposureEntitiesCharts({ network, loading, error }: {
  network: A6ExposureNetwork | null
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const concentration = network?.concentration ?? []
  if (loading || error) {
    return (
      <ChartCard title="Top recorded exposure entities" tag="RECORDED" testId="a6-m01-chart-top-entities"
        loading={loading} error={error} empty={false}>
        <div />
      </ChartCard>
    )
  }
  if (concentration.length === 0) {
    return (
      <ChartCard title="Top recorded exposure entities" tag="RECORDED" testId="a6-m01-chart-top-entities"
        empty emptyText="No recorded outstanding exposure exists in this network.">
        <div />
      </ChartCard>
    )
  }
  return (
    <div className="a6-chart-grid" data-testid="a6-m01-chart-top-entities">
      {concentration.map((c) => {
        const rows = [...(c.top_nodes ?? [])].slice().reverse()
        const option: EChartsOption = {
          color: [LAYER_COLORS.direct],
          tooltip: {
            trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
            formatter: (params: any) => {
              const p = Array.isArray(params) ? params[0] : params
              const row = rows[p.dataIndex]
              return `${p.name}<br/>${t('Recorded outstanding')}: ${fmtMoney(row?.outstanding, c.currency)}<br/>${t('Share')}: ${row ? fmtPct(row.share) : '—'} · ${t('depth {n}', { n: row?.depth ?? '—' })}`
            },
          },
          grid: { left: 10, right: 42, top: 8, bottom: 8, containLabel: true },
          xAxis: { type: 'value', axisLabel: { ...AXIS_LABEL, formatter: (v: number) => fmtNum(v, 0) }, splitLine: SPLIT_LINE },
          yAxis: { type: 'category', data: rows.map((r) => r.entity_id), axisLabel: { ...AXIS_LABEL, color: TEXT_COLORS.secondary }, axisLine: { show: false }, axisTick: { show: false } },
          series: [{
            type: 'bar', barMaxWidth: 20, itemStyle: { borderRadius: [0, 4, 4, 0] },
            data: rows.map((r) => r.outstanding),
            label: { show: true, position: 'right', color: TEXT_COLORS.secondary, fontSize: 10, formatter: (p: any) => `${fmtNum(p.value, 0)}` },
          }],
        }
        return (
          <ChartCard key={c.currency} title={t('Top exposure entities for {currency}', { currency: c.currency })} tag="RECORDED" testId={`a6-m01-chart-top-${c.currency}`}
            subtitle={`${t('HHI')} ${fmtNum(c.hhi, 3)} · ${t('Top node share')} ${c.top_nodes?.[0] ? fmtPct(c.top_nodes[0].share) : '—'} · ${t('{n} node(s) with recorded outstanding', { n: c.nodes_with_recorded_outstanding })}`}
            legend={[{ label: 'Recorded outstanding', color: LAYER_COLORS.direct }]}>
            <EChart option={option} height={Math.max(150, 38 * rows.length + 30)} testId={`a6-m01-echart-top-${c.currency}`} ariaLabel={t('Top exposure entities for {currency}', { currency: c.currency })} />
          </ChartCard>
        )
      })}
    </div>
  )
}

/** Exposure concentration treemap per currency (recorded outstanding amounts; no cross-currency merging). */
export function ExposureConcentrationTreemaps({ network, loading, error }: {
  network: A6ExposureNetwork | null
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const nodes = network?.nodes ?? []
  const currencies = Array.from(new Set(nodes.flatMap((n) => (n.exposures_by_currency ?? []).map((x) => x.currency)))).sort()
  const datasets = currencies.map((cur) => {
    const items = nodes.flatMap((n) => (n.exposures_by_currency ?? [])
      .filter((x) => x.currency === cur && x.outstanding !== null && Number(x.outstanding) > 0)
      .map((x) => ({
        name: n.entity_id,
        value: Number(x.outstanding),
        depth: n.depth,
        share: (network?.concentration ?? []).find((c) => c.currency === cur)?.top_nodes?.find((tn) => tn.entity_id === n.entity_id)?.share ?? null,
      })))
    return { currency: cur, items }
  }).filter((d) => d.items.length > 0)
  if (loading || error) {
    return (
      <ChartCard title="Exposure concentration treemap" tag="RECORDED" testId="a6-m01-chart-treemap"
        loading={loading} error={error}>
        <div />
      </ChartCard>
    )
  }
  if (datasets.length === 0) {
    return (
      <ChartCard title="Exposure concentration treemap" tag="RECORDED" testId="a6-m01-chart-treemap"
        empty emptyText="No positive recorded outstanding exposure exists to show in a concentration treemap.">
        <div />
      </ChartCard>
    )
  }
  return (
    <div className="a6-chart-grid" data-testid="a6-m01-chart-treemap">
      {datasets.map((ds) => {
        const conc = (network?.concentration ?? []).find((c) => c.currency === ds.currency)
        const option: EChartsOption = {
          tooltip: {
            ...tooltipStyle,
            formatter: (p: any) => {
              const item = ds.items[p.dataIndex]
              return `${p.name}<br/>${ds.currency} ${fmtMoney(p.value, ds.currency)}<br/>${t('depth {n}', { n: item?.depth ?? '—' })}${item?.share !== null && item?.share !== undefined ? ` · ${t('Share')} ${fmtPct(item.share)}` : ''}`
            },
          },
          series: [{
            type: 'treemap',
            roam: false,
            nodeClick: false,
            breadcrumb: { show: false },
            width: '100%', height: '100%',
            label: { show: true, color: TEXT_COLORS.primary, fontSize: 11, formatter: (p: any) => `${p.name}\n${fmtNum(p.value, 0)}` },
            itemStyle: { borderColor: TEXT_COLORS.surface, borderWidth: 2, gapWidth: 2 },
            data: ds.items.map((it) => ({
              name: it.name, value: it.value,
              itemStyle: { color: it.depth === 0 ? LAYER_COLORS.origin : it.depth === 1 ? LAYER_COLORS.direct : LAYER_COLORS.indirect },
            })),
          }],
        }
        return (
          <ChartCard key={ds.currency} title={t('Exposure concentration treemap for {currency}', { currency: ds.currency })} tag="RECORDED" testId={`a6-m01-chart-treemap-${ds.currency}`}
            subtitle={`${t('HHI')} ${fmtNum(conc?.hhi, 3)} · ${t('Top node share')} ${conc?.top_nodes?.[0] ? fmtPct(conc.top_nodes[0].share) : '—'} · ${t('Rectangle area represents recorded outstanding exposure in this currency')}`}
            legend={[
              { label: 'Origin', color: LAYER_COLORS.origin },
              { label: 'Direct (depth 1)', color: LAYER_COLORS.direct },
              { label: 'Indirect (depth ≥ 2)', color: LAYER_COLORS.indirect },
            ]}>
            <EChart option={option} height={260} testId={`a6-m01-echart-treemap-${ds.currency}`} ariaLabel={t('Exposure concentration treemap for {currency}', { currency: ds.currency })} />
          </ChartCard>
        )
      })}
    </div>
  )
}

/** Confirmed vs inferred relationship edge counts (non-probabilistic evidence annotation). */
export function ConfirmedInferredChart({ network, loading, error }: {
  network: A6ExposureNetwork | null
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const confirmed = network?.confirmed_edge_count ?? 0
  const inferred = network?.inferred_edge_count ?? 0
  const total = confirmed + inferred
  const option: EChartsOption = {
    color: ['#55d7b9', '#f3c58a'],
    tooltip: {
      trigger: 'item', ...tooltipStyle,
      formatter: (p: any) => `${p.name}: ${fmtNum(p.value, 0)} (${fmtNum(p.percent, 1)}%)`,
    },
    legend: { show: false },
    series: [{
      type: 'pie', radius: ['52%', '76%'], center: ['50%', '52%'],
      itemStyle: { borderColor: TEXT_COLORS.surface, borderWidth: 2 },
      label: { show: false },
      data: [
        { name: t('Confirmed edges'), value: confirmed },
        { name: t('Inferred edges'), value: inferred },
      ],
    }],
    graphic: [{
      type: 'text', left: 'center', top: '45%',
      style: { text: `${total}`, fill: TEXT_COLORS.primary, fontSize: 18, fontWeight: 700, align: 'center' },
    }, {
      type: 'text', left: 'center', top: '56%',
      style: { text: t('edge(s)'), fill: TEXT_COLORS.muted, fontSize: 10, align: 'center' },
    }],
  }
  return (
    <ChartCard title="Relationship evidence basis" tag="RECORDED annotation" testId="a6-m01-chart-basis"
      subtitle="CONFIRMED vs INFERRED is an evidence annotation, never a probability of risk transmission."
      legend={[{ label: `Confirmed edges · ${confirmed}`, color: '#55d7b9' }, { label: `Inferred edges · ${inferred}`, color: '#f3c58a' }]}
      loading={loading} error={error} empty={total === 0}
      emptyText="No relationship edges exist within the current filters and depth.">
      <EChart option={option} height={220} testId="a6-m01-echart-basis" ariaLabel={t('Confirmed vs inferred relationship edges')} />
    </ChartCard>
  )
}

/** Read-only Agent 5 risk score of enterprises in the exposure network (data basis: Agent 5 snapshot score). */
export function RiskAssociationChart({ network, loading, error }: {
  network: A6ExposureNetwork | null
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const rows = [...(network?.risk_nodes ?? [])].slice(0, 12)
  const hasData = rows.some((r) => r.agent5_risk_score !== null && r.agent5_risk_score !== undefined)
  const option: EChartsOption = {
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const p = Array.isArray(params) ? params[0] : params
        const row = rows[p.dataIndex]
        return `${p.name} · ${row?.entity_label ?? ''}<br/>${t('Agent 5 risk score')}: ${fmtNum(row?.agent5_risk_score)} · ${row?.agent5_risk_level ?? '—'}<br/>${t('Role')}: ${row?.role ?? '—'} · ${t('depth {n}', { n: row?.depth ?? '—' })}`
      },
    },
    grid: { left: 10, right: 26, top: 12, bottom: 10, containLabel: true },
    xAxis: { type: 'value', min: 0, max: 100, axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
    yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.entity_id), axisLabel: { ...AXIS_LABEL, color: TEXT_COLORS.secondary }, axisLine: { show: false }, axisTick: { show: false } },
    series: [{
      type: 'bar', barMaxWidth: 16,
      data: rows.map((r) => ({
        value: r.agent5_risk_score,
        itemStyle: { color: riskLevelColor(r.agent5_risk_level), borderRadius: [0, 4, 4, 0] },
      })),
      label: { show: true, position: 'right', color: TEXT_COLORS.secondary, fontSize: 10, formatter: (p: any) => (p.value === null || p.value === undefined ? '—' : fmtNum(p.value, 1)) },
    }],
  }
  return (
    <ChartCard title="Agent 5 risk association by enterprise" tag="READ-ONLY Agent 5" testId="a6-m01-chart-risk"
      subtitle="Bars show the authoritative Agent 5 risk score (0–100) copied read-only from the latest snapshot; no score is recalculated."
      legend={[
        { label: 'Critical', color: '#ff6b6f' }, { label: 'High', color: '#f3a35c' },
        { label: 'Medium', color: '#e8c468' }, { label: 'Low', color: '#55d7b9' },
      ]}
      loading={loading} error={error} empty={!hasData}
      emptyText="No Agent 5 assessment snapshots are available for enterprises in this network.">
      <EChart option={option} height={Math.max(200, Math.min(12, rows.length) * 26 + 34)} testId="a6-m01-echart-risk" ariaLabel={t('Agent 5 risk association by enterprise')} />
    </ChartCard>
  )
}
