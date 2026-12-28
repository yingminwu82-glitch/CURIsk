import type { EChartsOption } from 'echarts'
import { useA6 } from '../i18n'
import { DIMENSION_LABELS, fmtMoney, fmtNum } from '../shared'
import { CHART_PALETTE, LAYER_COLORS, TEXT_COLORS, tooltipStyle } from '../chartTheme'
import ChartCard from './ChartCard'
import EChart from './EChart'

const AXIS_LABEL = { color: TEXT_COLORS.muted, fontSize: 10 }
const SPLIT_LINE = { lineStyle: { color: TEXT_COLORS.grid } }

function layerColor(depth: number): string {
  if (depth === 0) return LAYER_COLORS.origin
  if (depth === 1) return LAYER_COLORS.direct
  return LAYER_COLORS.indirect
}

export function TopContributorBar({ currency, rows, loading, error }: {
  currency: string
  rows: Record<string, any>[]
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const list = rows.filter((r) => r.risk_weighted_impact !== null && r.risk_weighted_impact !== undefined)
    .slice().sort((a, b) => Number(b.risk_weighted_impact) - Number(a.risk_weighted_impact))
  const option: EChartsOption = {
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const p = Array.isArray(params) ? params[0] : params
        const r = list[p.dataIndex] ?? {}
        return `${p.name}${r.entity_label ? ` · ${r.entity_label}` : ''}<br/>${t('Risk-weighted impact')}: ${fmtMoney(r.risk_weighted_impact, currency)}<br/>${t('Agent 5 score')}: ${fmtNum(r.agent5_risk_score)} · ${t('Path weight')}: ${fmtNum(r.path_weight, 3)}<br/>${t('Share')}: ${r.risk_weighted_share === null || r.risk_weighted_share === undefined ? '—' : `${fmtNum(r.risk_weighted_share * 100, 2)}%`}`
      },
    },
    grid: { left: 10, right: 48, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: 'value', axisLabel: { ...AXIS_LABEL, formatter: (v: number) => fmtNum(v, 0) }, splitLine: SPLIT_LINE },
    yAxis: { type: 'category', inverse: true, data: list.map((r) => r.entity_id), axisLabel: { ...AXIS_LABEL, color: TEXT_COLORS.secondary }, axisLine: { show: false }, axisTick: { show: false } },
    series: [{
      type: 'bar', barMaxWidth: 18,
      data: list.map((r) => ({
        value: r.risk_weighted_impact,
        itemStyle: { color: layerColor(Number(r.depth ?? 0)), borderRadius: [0, 4, 4, 0] },
      })),
      label: { show: true, position: 'right', color: TEXT_COLORS.secondary, fontSize: 10, formatter: (p: any) => fmtNum(p.value, 0) },
    }],
  }
  return (
    <ChartCard title={t('Top contributing entities for {currency}', { currency })} tag="DERIVED linear weighted" testId={`a6-rc-chart-top-${currency}`}
      subtitle={t('risk_weighted_impact = recorded outstanding × (Agent 5 risk score / 100) × path weight. Prioritisation indicator only — not probability, expected loss, VaR/CVaR or causal transmission.')}
      legend={[
        { label: 'Origin', color: LAYER_COLORS.origin },
        { label: 'Direct (depth 1)', color: LAYER_COLORS.direct },
        { label: 'Indirect (depth ≥ 2)', color: LAYER_COLORS.indirect },
      ]}
      loading={loading} error={error} empty={list.length === 0}
      emptyText="No entity has both recorded outstanding exposure, an Agent 5 risk score and a path weight in this currency.">
      <EChart option={option} height={Math.max(170, Math.min(10, list.length) * 30 + 30)} testId={`a6-rc-echart-top-${currency}`} ariaLabel={t('Top contributing entities for {currency}', { currency })} />
    </ChartCard>
  )
}

export function ExposureRiskScatter({ currency, rows, loading, error }: {
  currency: string
  rows: Record<string, any>[]
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const points = rows.filter((r) => r.outstanding !== null && r.outstanding !== undefined && r.agent5_risk_score !== null && r.agent5_risk_score !== undefined)
  const maxWeighted = Math.max(1, ...points.map((r) => Math.abs(Number(r.risk_weighted_impact) || 0)))
  const grouped = [0, 1, 2].map((bucket) => ({
    name: bucket === 0 ? t('Origin') : bucket === 1 ? t('Direct (depth 1)') : t('Indirect (depth ≥ 2)'),
    color: bucket === 0 ? LAYER_COLORS.origin : bucket === 1 ? LAYER_COLORS.direct : LAYER_COLORS.indirect,
    data: points.filter((r) => {
      const d = Number(r.depth ?? 0)
      return bucket === 0 ? d === 0 : bucket === 1 ? d === 1 : d >= 2
    }).map((r) => ({
      value: [Number(r.outstanding), Number(r.agent5_risk_score)],
      entityId: r.entity_id,
      entityLabel: r.entity_label,
      weighted: r.risk_weighted_impact,
      share: r.risk_weighted_share,
      pathWeight: r.path_weight,
      symbolSize: 10 + Math.round(16 * Math.sqrt(Math.abs(Number(r.risk_weighted_impact) || 0) / maxWeighted)),
    })),
  })).filter((g) => g.data.length > 0)
  const option: EChartsOption = {
    color: grouped.map((g) => g.color),
    tooltip: {
      trigger: 'item', ...tooltipStyle,
      formatter: (p: any) => {
        const d = p.data
        return `${d.entityId}${d.entityLabel ? ` · ${d.entityLabel}` : ''}<br/>${t('Recorded outstanding')}: ${fmtMoney(d.value[0], currency)}<br/>${t('Agent 5 risk score')}: ${fmtNum(d.value[1])}<br/>${t('Risk-weighted impact')}: ${fmtMoney(d.weighted, currency)}<br/>${t('Share')}: ${d.share === null || d.share === undefined ? '—' : `${fmtNum(d.share * 100, 2)}%`} · ${t('Path weight')}: ${fmtNum(d.pathWeight, 3)}`
      },
    },
    grid: { left: 52, right: 22, top: 18, bottom: 36 },
    xAxis: { type: 'value', name: t('Recorded outstanding ({currency})', { currency }), nameLocation: 'middle', nameGap: 24, nameTextStyle: { color: TEXT_COLORS.muted, fontSize: 10 }, axisLabel: { ...AXIS_LABEL, formatter: (v: number) => fmtNum(v, 0) }, splitLine: SPLIT_LINE },
    yAxis: { type: 'value', min: 0, max: 100, name: t('Agent 5 risk score'), nameTextStyle: { color: TEXT_COLORS.muted, fontSize: 10 }, axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
    series: grouped.map((g) => ({
      name: g.name, type: 'scatter', data: g.data,
      itemStyle: { color: g.color, opacity: 0.82, borderColor: TEXT_COLORS.surface, borderWidth: 1 },
    })),
  }
  return (
    <ChartCard title={t('Exposure weight versus Agent 5 risk score for {currency}', { currency })} tag="RECORDED × READ-ONLY score" testId={`a6-rc-chart-scatter-${currency}`}
      subtitle={t('X-axis: recorded outstanding exposure in this currency. Y-axis: read-only Agent 5 risk score. Bubble size: risk-weighted impact.')}
      legend={grouped.map((g) => ({ label: g.name, color: g.color }))}
      loading={loading} error={error} empty={points.length === 0}
      emptyText="No entity has both a recorded outstanding amount and an Agent 5 risk score in this currency.">
      <EChart option={option} height={280} testId={`a6-rc-echart-scatter-${currency}`} ariaLabel={t('Exposure weight versus Agent 5 risk score for {currency}', { currency })} />
    </ChartCard>
  )
}

export function ContributionTreemap({ currency, rows, loading, error }: {
  currency: string
  rows: Record<string, any>[]
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const list = rows.filter((r) => r.risk_weighted_impact !== null && r.risk_weighted_impact !== undefined && Number(r.risk_weighted_impact) > 0)
  const option: EChartsOption = {
    tooltip: {
      ...tooltipStyle,
      formatter: (p: any) => {
        const r = list[p.dataIndex] ?? {}
        return `${p.name}<br/>${t('Risk-weighted impact')}: ${fmtMoney(r.risk_weighted_impact, currency)}<br/>${t('Share')}: ${r.risk_weighted_share === null || r.risk_weighted_share === undefined ? '—' : `${fmtNum(r.risk_weighted_share * 100, 2)}%`} · ${t('Agent 5 score')}: ${fmtNum(r.agent5_risk_score)}`
      },
    },
    series: [{
      type: 'treemap', roam: false, nodeClick: false, breadcrumb: { show: false },
      width: '100%', height: '100%',
      label: { show: true, color: TEXT_COLORS.primary, fontSize: 11, formatter: (p: any) => `${p.name}\n${fmtNum(p.value, 0)}` },
      itemStyle: { borderColor: TEXT_COLORS.surface, borderWidth: 2, gapWidth: 2 },
      data: list.map((r) => ({
        name: r.entity_id, value: r.risk_weighted_impact,
        itemStyle: { color: layerColor(Number(r.depth ?? 0)) },
      })),
    }],
  }
  return (
    <ChartCard title={t('Risk-weighted contribution treemap for {currency}', { currency })} tag="DERIVED linear weighted" testId={`a6-rc-chart-treemap-${currency}`}
      subtitle={t('Rectangle area represents deterministic risk-weighted impact in this currency (zero or unavailable values are not shown).')}
      legend={[
        { label: 'Origin', color: LAYER_COLORS.origin },
        { label: 'Direct (depth 1)', color: LAYER_COLORS.direct },
        { label: 'Indirect (depth ≥ 2)', color: LAYER_COLORS.indirect },
      ]}
      loading={loading} error={error} empty={list.length === 0}
      emptyText="No positive risk-weighted contribution exists in this currency.">
      <EChart option={option} height={250} testId={`a6-rc-echart-treemap-${currency}`} ariaLabel={t('Risk-weighted contribution treemap for {currency}', { currency })} />
    </ChartCard>
  )
}

export function ExposureShareDonut({ currency, rows, loading, error }: {
  currency: string
  rows: Record<string, any>[]
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const list = rows.filter((r) => r.outstanding !== null && r.outstanding !== undefined && Number(r.outstanding) > 0)
  const option: EChartsOption = {
    color: CHART_PALETTE,
    tooltip: {
      trigger: 'item', ...tooltipStyle,
      formatter: (p: any) => {
        const r = list[p.dataIndex] ?? {}
        return `${p.name}<br/>${t('Recorded outstanding')}: ${fmtMoney(r.outstanding, currency)}<br/>${t('Exposure share')}: ${r.exposure_share === null || r.exposure_share === undefined ? '—' : `${fmtNum(r.exposure_share * 100, 2)}%`}`
      },
    },
    legend: { show: false },
    series: [{
      type: 'pie', radius: ['52%', '76%'], center: ['50%', '52%'],
      itemStyle: { borderColor: TEXT_COLORS.surface, borderWidth: 2 },
      label: { show: false },
      data: list.map((r) => ({ name: r.entity_id, value: r.outstanding })),
    }],
    graphic: [{
      type: 'text', left: 'center', top: '44%',
      style: { text: `${list.length} ${t('enterprise(s)')}`, fill: TEXT_COLORS.primary, fontSize: 12, fontWeight: 600, align: 'center' },
    }, {
      type: 'text', left: 'center', top: '55%',
      style: { text: `${t('exposure share')} · ${currency}`, fill: TEXT_COLORS.muted, fontSize: 10, align: 'center' },
    }],
  }
  return (
    <ChartCard title={t('Exposure share by enterprise for {currency}', { currency })} tag="RECORDED exposure" testId={`a6-rc-chart-exposure-donut-${currency}`}
      subtitle={t('Share of recorded outstanding exposure among entities with positive recorded exposure in this currency.')}
      legend={list.slice(0, 6).map((r, i) => ({ label: `${r.entity_id} · ${fmtNum((Number(r.exposure_share) || 0) * 100, 1)}%`, color: CHART_PALETTE[i % CHART_PALETTE.length] }))}
      loading={loading} error={error} empty={list.length === 0}
      emptyText="No positive recorded outstanding exposure exists in this currency.">
      <EChart option={option} height={250} testId={`a6-rc-echart-exposure-donut-${currency}`} ariaLabel={t('Exposure share by enterprise for {currency}', { currency })} />
    </ChartCard>
  )
}

export function DimensionBar({ currency, rows, mode, loading, error }: {
  currency: string
  rows: Record<string, any>[]
  mode?: string | null
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const list = rows.filter((r) => r.weighted_score !== null && r.weighted_score !== undefined)
  const option: EChartsOption = {
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const p = Array.isArray(params) ? params[0] : params
        const r = list[p.dataIndex] ?? {}
        return `${t(DIMENSION_LABELS[r.dimension] ?? r.dimension)}<br/>${mode === 'SCORE_ONLY_NO_EXPOSURE' ? t('Agent 5 dimension score (score-only)') : t('Weighted score')}: ${fmtNum(r.weighted_score)}<br/>${t('Contribution share')}: ${r.contribution_pct === null || r.contribution_pct === undefined ? '—' : `${fmtNum(r.contribution_pct, 2)}%`}`
      },
    },
    grid: { left: 10, right: 54, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: 'value', axisLabel: { ...AXIS_LABEL, formatter: (v: number) => fmtNum(v, 0) }, splitLine: SPLIT_LINE },
    yAxis: { type: 'category', inverse: true, data: list.map((r) => t(DIMENSION_LABELS[r.dimension] ?? r.dimension)), axisLabel: { ...AXIS_LABEL, color: TEXT_COLORS.secondary }, axisLine: { show: false }, axisTick: { show: false } },
    series: [{
      type: 'bar', barMaxWidth: 22,
      data: list.map((r, i) => ({ value: r.weighted_score, itemStyle: { color: CHART_PALETTE[i % CHART_PALETTE.length], borderRadius: [0, 4, 4, 0] } })),
      label: {
        show: true, position: 'right', color: TEXT_COLORS.secondary, fontSize: 10,
        formatter: (p: any) => {
          const r = list[p.dataIndex]
          return r?.contribution_pct === null || r?.contribution_pct === undefined ? fmtNum(p.value, 0) : `${fmtNum(p.value, 0)} (${fmtNum(r.contribution_pct, 1)}%)`
        },
      },
    }],
  }
  return (
    <ChartCard title={t('Dimension contribution for {currency}', { currency })} tag={mode === 'SCORE_ONLY_NO_EXPOSURE' ? 'SCORE_ONLY_NO_EXPOSURE' : 'DERIVED exposure-weighted'} testId={`a6-rc-chart-dimension-bar-${currency}`}
      subtitle={mode === 'SCORE_ONLY_NO_EXPOSURE'
        ? t('No valid recorded exposure is available in this currency — bars show Agent 5 dimension-score shares only (not exposure-weighted, not expected/actual economic loss).')
        : t('Weighted score = Σ (recorded outstanding × Agent 5 dimension score). Contribution share = dimension weighted score / Σ weighted scores.')}
      loading={loading} error={error} empty={list.length === 0}
      emptyText="No Agent 5 dimension scores are available for this currency.">
      <EChart option={option} height={Math.max(190, list.length * 34 + 34)} testId={`a6-rc-echart-dimension-bar-${currency}`} ariaLabel={t('Dimension contribution for {currency}', { currency })} />
    </ChartCard>
  )
}

export function DimensionRadar({ currency, rows, loading, error }: {
  currency: string
  rows: Record<string, any>[]
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const list = rows.filter((r) => r.weighted_score !== null && r.weighted_score !== undefined)
  const usable = list.length >= 3
  const maxVal = Math.max(1, ...list.map((r) => Number(r.weighted_score) || 0)) * 1.12
  const option: EChartsOption = {
    tooltip: {
      trigger: 'item', ...tooltipStyle,
      formatter: (p: any) => {
        const values = p.value || []
        return list.map((r, i) => `${t(DIMENSION_LABELS[r.dimension] ?? r.dimension)}: ${fmtNum(values[i])}${r.contribution_pct === null || r.contribution_pct === undefined ? '' : ` (${fmtNum(r.contribution_pct, 1)}%)`}`).join('<br/>')
      },
    },
    radar: {
      indicator: list.map((r) => ({ name: t(DIMENSION_LABELS[r.dimension] ?? r.dimension), max: maxVal })),
      radius: '62%',
      splitLine: { lineStyle: { color: TEXT_COLORS.grid } },
      splitArea: { areaStyle: { color: ['rgba(13,28,42,0.5)', 'rgba(8,21,34,0.25)'] } },
      axisLine: { lineStyle: { color: TEXT_COLORS.axis } },
      axisName: { color: TEXT_COLORS.secondary, fontSize: 10 },
    },
    series: [{
      type: 'radar',
      data: [{ value: list.map((r) => r.weighted_score), name: currency, areaStyle: { color: 'rgba(111,180,232,0.22)' }, lineStyle: { color: '#6fb4e8', width: 2 }, itemStyle: { color: '#6fb4e8' } }],
    }],
  }
  return (
    <ChartCard title={t('Dimension profile radar for {currency}', { currency })} tag="DERIVED" testId={`a6-rc-chart-dimension-radar-${currency}`}
      subtitle={t('Auxiliary profile of the same weighted scores. Exact values and shares are in the table below; missing dimensions are omitted, never zero-filled.')}
      loading={loading} error={error} empty={!usable}
      emptyText="A radar needs at least three available dimension scores; exact values are shown in the table.">
      <EChart option={option} height={280} testId={`a6-rc-echart-dimension-radar-${currency}`} ariaLabel={t('Dimension profile radar for {currency}', { currency })} />
    </ChartCard>
  )
}

export function DirectIndirectContributionChart({ byCurrency, loading, error }: {
  byCurrency: { currency: string; direct_indirect?: Record<string, any> }[] | null
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const list = (byCurrency ?? []).map((b) => ({
    currency: b.currency,
    direct: b.direct_indirect?.direct_layer?.risk_weighted_impact ?? null,
    indirect: b.direct_indirect?.indirect_layer?.risk_weighted_impact ?? null,
  }))
  const hasData = list.some((x) => x.direct !== null || x.indirect !== null)
  const option: EChartsOption = {
    color: [LAYER_COLORS.direct, LAYER_COLORS.indirect],
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const arr = Array.isArray(params) ? params : [params]
        const cur = arr[0]?.axisValue ?? ''
        return `${cur}<br/>${arr.map((p: any) => `${p.marker}${p.seriesName}: ${fmtMoney(p.value, cur, { notRecorded: t('Not available') })}`).join('<br/>')}`
      },
    },
    grid: { left: 54, right: 16, top: 18, bottom: 26 },
    xAxis: { type: 'category', data: list.map((x) => x.currency), axisLabel: AXIS_LABEL, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
    series: [
      { name: t('Direct contribution (origin + depth 1)'), type: 'bar', barMaxWidth: 30, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: list.map((x) => x.direct) },
      { name: t('Indirect contribution (depth ≥ 2)'), type: 'bar', barMaxWidth: 30, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: list.map((x) => x.indirect) },
    ],
  }
  return (
    <ChartCard title="Direct vs indirect risk-weighted impact" tag="DERIVED linear weighted" testId="a6-rc-chart-direct-indirect"
      subtitle={t('Direct layer = origin + depth-1 enterprises; indirect layer = depth ≥ 2. Each currency is shown separately and never summed across currencies.')}
      legend={[{ label: 'Direct contribution (origin + depth 1)', color: LAYER_COLORS.direct }, { label: 'Indirect contribution (depth ≥ 2)', color: LAYER_COLORS.indirect }]}
      loading={loading} error={error} empty={!hasData}
      emptyText="No risk-weighted contribution is available for either layer in any currency.">
      <EChart option={option} height={240} testId="a6-rc-echart-direct-indirect" ariaLabel={t('Direct versus indirect risk-weighted impact')} />
    </ChartCard>
  )
}

export function EventContributionBar({ rows, loading, error }: {
  rows: Record<string, any>[]
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const list = rows.filter((r) => r.contribution_pct !== null && r.contribution_pct !== undefined)
  const option: EChartsOption = {
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const p = Array.isArray(params) ? params[0] : params
        const r = list[p.dataIndex] ?? {}
        return `${r.event_id} · ${r.entity_id}<br/>${t('Event type')}: ${r.event_type ?? '—'}<br/>${t('Dimension')}: ${t(DIMENSION_LABELS[r.dimension] ?? r.dimension ?? '—')}<br/>${t('Dimension score')}: ${fmtNum(r.dimension_score)} · ${t('Share')}: ${fmtNum(r.contribution_pct, 2)}%<br/>${t('Event time')}: ${r.event_time ?? '—'}`
      },
    },
    grid: { left: 10, right: 50, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: 'value', max: 100, axisLabel: { ...AXIS_LABEL, formatter: (v: number) => `${v}%` }, splitLine: SPLIT_LINE },
    yAxis: { type: 'category', inverse: true, data: list.map((r) => `${r.event_id} · ${r.entity_id}`), axisLabel: { ...AXIS_LABEL, color: TEXT_COLORS.secondary }, axisLine: { show: false }, axisTick: { show: false } },
    series: [{
      type: 'bar', barMaxWidth: 18,
      data: list.map((r) => Number(r.contribution_pct)),
      itemStyle: { color: '#6fb4e8', borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: 'right', color: TEXT_COLORS.secondary, fontSize: 10, formatter: (p: any) => `${fmtNum(p.value, 1)}%` },
    }],
  }
  return (
    <ChartCard title="Event contribution shares" tag="DERIVED dimension-score weighted" testId="a6-rc-chart-events"
      subtitle={t('Share of Agent 5 snapshot event dimension scores in scope. This is not a causal attribution, event probability or expected loss.')}
      loading={loading} error={error} empty={list.length === 0}
      emptyText="No dimension-weighted event contribution is available for the current event filters.">
      <EChart option={option} height={Math.max(180, Math.min(12, list.length) * 30 + 30)} testId="a6-rc-echart-events" ariaLabel={t('Event contribution shares')} />
    </ChartCard>
  )
}

export function EventDimensionDonut({ rows, loading, error }: {
  rows: Record<string, any>[]
  loading?: boolean
  error?: string
}) {
  const { t } = useA6()
  const agg: Record<string, number> = {}
  rows.forEach((r) => {
    const d = r.dimension
    const w = Number(r.dimension_weight)
    if (d && Number.isFinite(w)) agg[d] = (agg[d] ?? 0) + w
  })
  const total = Object.values(agg).reduce((a, b) => a + b, 0)
  const list = Object.entries(agg).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1])
  const option: EChartsOption = {
    color: CHART_PALETTE,
    tooltip: {
      trigger: 'item', ...tooltipStyle,
      formatter: (p: any) => `${p.name}<br/>${t('Dimension score weight')}: ${fmtNum(p.value)}<br/>${t('Share of event score weight')}: ${fmtNum(p.percent, 1)}%`,
    },
    legend: { bottom: 0, textStyle: { color: TEXT_COLORS.secondary, fontSize: 10 } },
    series: [{
      type: 'pie', radius: ['42%', '68%'], center: ['50%', '44%'],
      itemStyle: { borderColor: TEXT_COLORS.surface, borderWidth: 2 },
      label: { show: false },
      data: list.map(([dim, val]) => ({ name: t(DIMENSION_LABELS[dim] ?? dim), value: val })),
    }],
  }
  return (
    <ChartCard title="Event contribution by dimension" tag="DERIVED" testId="a6-rc-chart-events-dimension"
      subtitle={t('Events grouped by their Agent 5 dimension score weight (not an exposure amount and not a probability).')}
      loading={loading} error={error} empty={total <= 0 || list.length === 0}
      emptyText="No numeric dimension scores are available for the included events.">
      <EChart option={option} height={280} testId="a6-rc-echart-events-dimension" ariaLabel={t('Event contribution by dimension')} />
    </ChartCard>
  )
}
