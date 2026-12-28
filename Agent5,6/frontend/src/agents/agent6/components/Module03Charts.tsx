import type { EChartsOption } from 'echarts'
import type {
  A6Scenario, A6ScenarioCompareResponse, A6SensitivityAnalysisResponse, A6StressTestResponse,
} from '../types/agent6'
import { useA6 } from '../i18n'
import { fmtMoney, fmtNum } from '../shared'
import { CHART_PALETTE, LAYER_COLORS, TEXT_COLORS, tooltipStyle } from '../chartTheme'
import ChartCard from './ChartCard'
import EChart from './EChart'

const AXIS_LABEL = { color: TEXT_COLORS.muted, fontSize: 10 }
const SPLIT_LINE = { lineStyle: { color: TEXT_COLORS.grid } }

function shortLabel(value: string, max = 22): string {
  const s = String(value ?? '')
  return s.length > max ? `${s.slice(0, max - 1)}…` : s
}

/** Scenario Studio: recorded base exposure vs derived potentially affected vs adjusted (user assumption), per currency. */
export function ScenarioValueChart({ scenario }: { scenario: A6Scenario }) {
  const { t, e } = useA6()
  const baseCur = scenario.currency ?? (scenario.currencies && scenario.currencies.length === 1 ? scenario.currencies[0] : null)
  const byCurrency = scenario.by_currency && Object.keys(scenario.by_currency).length > 0
    ? Object.values(scenario.by_currency).map((row: any) => ({
      currency: String(row.currency),
      actual: row.actual_outstanding_exposure ?? null,
      potential: row.potentially_affected_exposure ?? null,
      adjusted: row.adjusted_potentially_affected_exposure ?? (baseCur && String(row.currency) === baseCur ? (scenario.adjusted_potentially_affected_exposure ?? null) : null),
      estimated: row.estimated_loss ?? null,
    }))
    : (() => {
      const cur = baseCur
      if (!cur && scenario.multi_currency) return []
      return [{
        currency: cur ?? scenario.currency ?? '—',
        actual: scenario.actual_outstanding_exposure ?? null,
        potential: scenario.potentially_affected_exposure ?? null,
        adjusted: scenario.adjusted_potentially_affected_exposure ?? null,
        estimated: scenario.estimated_loss ?? null,
      }]
    })()
  const currencies = byCurrency.filter((r) => [r.actual, r.potential, r.adjusted].some((v) => v !== null && v !== undefined))
  if (currencies.length === 0) {
    return (
      <ChartCard title="Recorded vs scenario exposure" tag="RECORDED × DERIVED × ASSUMPTION" testId="a6-scen-chart-overview"
        empty emptyText="No recorded or scenario exposure values are available to chart for this scenario.">
        <div />
      </ChartCard>
    )
  }
  const labels = [t('Actual outstanding (RECORDED)'), t('Potentially affected (DERIVED)'), t('Adjusted potentially affected (ASSUMPTION_BASED)')]
  return (
    <div className="a6-chart-grid" data-testid="a6-scen-chart-overview">
      {currencies.map((row) => {
        const cur = row.currency
        const option: EChartsOption = {
          color: ['#55d7b9', '#6fb4e8', '#f3c58a'],
          tooltip: {
            trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
            formatter: (params: any) => {
              const arr = Array.isArray(params) ? params : [params]
              return `${cur}<br/>${arr.map((p: any) => `${p.marker}${p.seriesName}: ${fmtMoney(p.value, cur, { notRecorded: t('Not available') })}`).join('<br/>')}`
            },
          },
          grid: { left: 58, right: 16, top: 18, bottom: 26 },
          xAxis: { type: 'category', data: [t('Recorded'), t('Derived'), t('Adjusted')], axisLabel: AXIS_LABEL, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
          yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
          series: [
            { name: labels[0], type: 'bar', barMaxWidth: 38, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: [row.actual, null, null] },
            { name: labels[1], type: 'bar', barMaxWidth: 38, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: [null, row.potential, null] },
            { name: labels[2], type: 'bar', barMaxWidth: 38, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: [null, null, row.adjusted] },
          ],
        }
        return (
          <ChartCard key={cur} title={t('Recorded versus scenario exposure for {currency}', { currency: cur })} tag="RECORDED × DERIVED × ASSUMPTION" testId={`a6-scen-chart-overview-${cur}`}
            subtitle={t('Actual outstanding exposure is recorded facility data. Potentially affected exposure is a derived scenario mapping; adjusted values include explicit user assumptions. Values are never summed across currencies.')}
            legend={[{ label: 'Actual outstanding (RECORDED)', color: '#55d7b9' }, { label: 'Potentially affected (DERIVED)', color: '#6fb4e8' }, { label: 'Adjusted potentially affected (ASSUMPTION_BASED)', color: '#f3c58a' }]}>
            <EChart option={option} height={260} testId={`a6-scen-echart-overview-${cur}`} ariaLabel={t('Recorded versus scenario exposure for {currency}', { currency: cur })} />
          </ChartCard>
        )
      })}
      <p className="muted rc-foot" style={{ gridColumn: '1 / -1' }}>{t('Data nature: {nature} · user assumptions are listed separately in assumption notes.', { nature: e(scenario.data_nature) })}</p>
    </div>
  )
}

/** Stress Testing: Best / Base / Worst / custom case comparison (scalar metrics, per reported currency). */
export function StressCaseChart({ stress }: { stress: A6StressTestResponse }) {
  const { t } = useA6()
  const cases = stress.cases ?? []
  const currencies = Array.from(new Set(cases.map((c) => c.summary?.currency).filter(Boolean)))
  const scalarAvailable = cases.some((c) => ['potentially_affected_exposure', 'adjusted_potentially_affected_exposure', 'estimated_loss', 'adjusted_estimated_loss']
    .some((k) => c.summary?.[k] !== null && c.summary?.[k] !== undefined))
  const cur = currencies.length === 1 ? String(currencies[0]) : null
  const metrics: { key: string; label: string; color: string }[] = [
    { key: 'potentially_affected_exposure', label: 'Potentially affected', color: '#6fb4e8' },
    { key: 'adjusted_potentially_affected_exposure', label: 'Adjusted potentially affected', color: '#55d7b9' },
    { key: 'estimated_loss', label: 'Estimated loss', color: '#f3c58a' },
    { key: 'adjusted_estimated_loss', label: 'Adjusted estimated loss', color: '#b79cf0' },
  ]
  const singleCurrency = cur || (currencies.length === 0 && !cases.some((c) => c.result?.multi_currency))
  const option: EChartsOption = {
    color: metrics.map((m) => m.color),
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const arr = Array.isArray(params) ? params : [params]
        const c = cases[arr[0]?.dataIndex ?? 0]
        return `${c?.label ?? ''}<br/>${arr.map((p: any) => `${p.marker}${p.seriesName}: ${fmtMoney(p.value, cur ?? '—', { notRecorded: t('Not calculated') })}`).join('<br/>')}${c?.result?.multi_currency ? `<br/><span style="color:#f3c58a">${t('Multiple currencies — see per-currency network chart')}</span>` : ''}`
      },
    },
    grid: { left: 58, right: 16, top: 18, bottom: 34 },
    xAxis: { type: 'category', data: cases.map((c) => shortLabel(c.label, 20)), axisLabel: { ...AXIS_LABEL, interval: 0, rotate: cases.length > 4 ? 20 : 0 }, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
    series: metrics.map((m) => ({
      name: t(m.label), type: 'bar', barMaxWidth: 28, itemStyle: { borderRadius: [4, 4, 0, 0] },
      data: cases.map((c) => {
        const v = c.summary?.[m.key]
        return v === null || v === undefined ? null : Number(v)
      }),
    })),
  }
  return (
    <ChartCard title="Stress case comparison" tag="HYPOTHETICAL · deterministic" testId="a6-scen-chart-stress"
      subtitle={scalarAvailable
        ? `${t('Best / Base / Worst and custom cases re-evaluate the selected scenario parameters.')} ${singleCurrency && cur ? t('Reported currency: {cur}', { cur }) : t('Scalar metrics are unavailable or span multiple currencies — use the per-currency network chart below.')}`
        : t('No scalar exposure/loss values are available for these cases (e.g. multi-currency or missing data); see the per-currency network chart below.')}
      legend={metrics.map((m) => ({ label: m.label, color: m.color }))}
      empty={!scalarAvailable || cases.length === 0}
      emptyText="No scalar stress case metrics are available to chart. Per-currency network results are shown below when available.">
      <EChart option={option} height={300} testId="a6-scen-echart-stress" ariaLabel={t('Stress case comparison chart')} />
    </ChartCard>
  )
}

/** Stress Testing: network weighted potentially affected exposure per currency across cases. */
export function StressPerCurrencyChart({ stress }: { stress: A6StressTestResponse }) {
  const { t } = useA6()
  const cases = stress.cases ?? []
  const currencySet = Array.from(new Set(cases.flatMap((c) => (c.summary?.network_by_currency ?? []).map((x: any) => x.currency)))).sort()
  if (currencySet.length === 0) {
    return (
      <ChartCard title="Per-currency network impact by stress case" tag="HYPOTHETICAL · DERIVED" testId="a6-scen-chart-stress-currency"
        empty emptyText="No per-currency network results exist for these stress cases (network_depth may be 0 or no related enterprises are included).">
        <div />
      </ChartCard>
    )
  }
  return (
    <div className="a6-chart-grid" data-testid="a6-scen-chart-stress-currency">
      {currencySet.map((cur) => {
        const metric = (c: any, key: string) => {
          const row = (c.summary?.network_by_currency ?? []).find((x: any) => x.currency === cur)
          return row?.[key] ?? null
        }
        const option: EChartsOption = {
          color: ['#6fb4e8', '#f3c58a'],
          tooltip: {
            trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
            formatter: (params: any) => {
              const arr = Array.isArray(params) ? params : [params]
              const c = cases[arr[0]?.dataIndex ?? 0]
              return `${c?.label ?? ''} · ${cur}<br/>${arr.map((p: any) => `${p.marker}${p.seriesName}: ${fmtMoney(p.value, cur, { notRecorded: t('Not available') })}`).join('<br/>')}`
            },
          },
          grid: { left: 58, right: 16, top: 18, bottom: 34 },
          xAxis: { type: 'category', data: cases.map((c) => shortLabel(c.label, 20)), axisLabel: { ...AXIS_LABEL, interval: 0, rotate: cases.length > 4 ? 20 : 0 }, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
          yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
          series: [
            { name: t('Weighted potentially affected'), type: 'bar', barMaxWidth: 26, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: cases.map((c) => metric(c, 'weighted_potentially_affected_exposure')) },
            { name: t('Weighted estimated loss'), type: 'bar', barMaxWidth: 26, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: cases.map((c) => metric(c, 'weighted_estimated_loss')) },
          ],
        }
        return (
          <ChartCard key={cur} title={`${t('Per-currency network impact by stress case')} · ${cur}`} tag="HYPOTHETICAL · DERIVED" testId={`a6-scen-chart-stress-currency-${cur}`}
            subtitle={t('Network weighted exposure = scenario adjusted exposure × path weight. Missing values are shown as unavailable, not zero.')}
            legend={[{ label: 'Weighted potentially affected', color: '#6fb4e8' }, { label: 'Weighted estimated loss', color: '#f3c58a' }]}>
            <EChart option={option} height={290} testId={`a6-scen-echart-stress-currency-${cur}`} ariaLabel={t('Per-currency stress case comparison for {currency}', { currency: cur })} />
          </ChartCard>
        )
      })}
    </div>
  )
}

/** Stress Testing: top impacted entities in the Worst (or last) case from its network result. */
export function StressEntityRankingChart({ stress }: { stress: A6StressTestResponse }) {
  const { t } = useA6()
  const cases = stress.cases ?? []
  const focus = cases.find((c) => String(c.case_type).toUpperCase() === 'WORST') ?? cases[cases.length - 1]
  const groups = (focus?.result?.network?.top_entities_by_currency ?? []) as any[]
  const withData = groups.filter((g) => (g.top ?? []).length > 0)
  if (!focus || withData.length === 0) {
    return (
      <ChartCard title="Impacted entity ranking" tag="HYPOTHETICAL · DERIVED" testId="a6-scen-chart-stress-entities"
        empty emptyText="No network entity ranking is available for the stress cases (network_depth may be 0 or no related enterprises are included).">
        <div />
      </ChartCard>
    )
  }
  return (
    <div className="a6-chart-grid" data-testid="a6-scen-chart-stress-entities">
      {withData.map((g) => {
        const rows = [...(g.top ?? [])].slice(0, 8).reverse()
        const cur = g.currency
        const option: EChartsOption = {
          color: [LAYER_COLORS.direct],
          tooltip: {
            trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
            formatter: (params: any) => {
              const p = Array.isArray(params) ? params[0] : params
              const r = rows[p.dataIndex] ?? {}
              return `${r.entity_id}<br/>${t('Weighted potentially affected')}: ${fmtMoney(r.weighted_potentially_affected_exposure, cur, { notRecorded: t('Not available') })}<br/>${t('Estimated loss')}: ${fmtMoney(r.estimated_loss, cur, { notRecorded: t('Not calculated') })}<br/>${t('Path weight')}: ${fmtNum(r.path_weight, 3)}`
            },
          },
          grid: { left: 10, right: 48, top: 10, bottom: 10, containLabel: true },
          xAxis: { type: 'value', axisLabel: { ...AXIS_LABEL, formatter: (v: number) => fmtNum(v, 0) }, splitLine: SPLIT_LINE },
          yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.entity_id), axisLabel: { ...AXIS_LABEL, color: TEXT_COLORS.secondary }, axisLine: { show: false }, axisTick: { show: false } },
          series: [{
            type: 'bar', barMaxWidth: 18, itemStyle: { borderRadius: [0, 4, 4, 0] },
            data: rows.map((r) => r.weighted_potentially_affected_exposure),
            label: { show: true, position: 'right', color: TEXT_COLORS.secondary, fontSize: 10, formatter: (p: any) => fmtNum(p.value, 0) },
          }],
        }
        return (
          <ChartCard key={cur} title={`${t('Impacted entity ranking for {currency}', { currency: cur })} · ${focus.label}`} tag="HYPOTHETICAL · DERIVED" testId={`a6-scen-chart-stress-entities-${cur}`}
            subtitle={t('Top network enterprises ranked by weighted potentially affected exposure in the {case} case.', { case: focus.label })}>
            <EChart option={option} height={Math.max(170, rows.length * 30 + 30)} testId={`a6-scen-echart-stress-entities-${cur}`} ariaLabel={t('Impacted entity ranking for {currency}', { currency: cur })} />
          </ChartCard>
        )
      })}
    </div>
  )
}

interface SensSeries { key: string; label: string; currency: string | null; values: (number | null)[] }

function sensitivitySeries(sens: A6SensitivityAnalysisResponse): SensSeries[] {
  const rows = sens.rows ?? []
  const scalarKeys = ['adjusted_potentially_affected_exposure', 'potentially_affected_exposure', 'adjusted_estimated_loss', 'estimated_loss', 'duration_scaled_estimated_loss']
  for (const key of scalarKeys) {
    const vals = rows.map((r: any) => (r[key] === null || r[key] === undefined ? null : Number(r[key])))
    if (vals.filter((v) => v !== null).length >= 2) {
      return [{
        key,
        label: key.replace(/_/g, ' '),
        currency: rows[0]?.result_summary?.currency ?? null,
        values: vals,
      }]
    }
  }
  const currencies = Array.from(new Set(rows.flatMap((r: any) => (r.network_by_currency ?? []).map((x: any) => x.currency)))).sort()
  return currencies.map((cur) => ({
    key: `network:${cur}`,
    label: `Network weighted potentially affected (${cur})`,
    currency: cur,
    values: rows.map((r: any) => {
      const slot = (r.network_by_currency ?? []).find((x: any) => x.currency === cur)
      const v = slot?.weighted_potentially_affected_exposure
      return v === null || v === undefined ? null : Number(v)
    }),
  })).filter((s) => s.values.filter((v) => v !== null).length >= 2)
}

/** Sensitivity Analysis: Tornado chart around the base case when the base parameter value is in the sweep, else profile chart. */
export function SensitivityChart({ sens, selected }: { sens: A6SensitivityAnalysisResponse; selected: A6Scenario | null }) {
  const { t } = useA6()
  const rows = sens.rows ?? []
  const param = sens.parameter
  const baseParamValue = sens.base_parameters?.[param] ?? (selected?.parameters ? selected.parameters[param] : undefined)
  const baseIdx = baseParamValue === null || baseParamValue === undefined
    ? -1
    : rows.findIndex((r) => r.value !== null && r.value !== undefined && Number(r.value) === Number(baseParamValue))
  const seriesList = sensitivitySeries(sens)
  if (seriesList.length === 0) {
    return (
      <ChartCard title="Sensitivity chart" tag="HYPOTHETICAL · one-at-a-time" testId="a6-scen-chart-sensitivity"
        empty emptyText="No numeric scenario metrics are available across the sensitivity rows to chart.">
        <div />
      </ChartCard>
    )
  }
  return (
    <div className="a6-chart-grid" data-testid="a6-scen-chart-sensitivity">
      {seriesList.map((series) => {
        const ids = rows.map((r, i) => ({ r, i })).filter(({ r }) => series.values[rows.indexOf(r)] !== null)
        const baseMetric = baseIdx >= 0 ? series.values[baseIdx] : null
        const canTornado = baseIdx >= 0 && baseMetric !== null && ids.length >= 2
        const cur = series.currency
        if (canTornado) {
          const items = ids
            .filter(({ i }) => i !== baseIdx)
            .map(({ r, i }) => ({ label: `${param} ${r.value}`, value: series.values[i] as number, delta: (series.values[i] as number) - (baseMetric as number) }))
            .filter((x) => Math.abs(x.delta) > 0)
            .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta))
          const maxAbs = Math.max(1, ...items.map((x) => Math.abs(x.delta)))
          const option: EChartsOption = {
            color: ['#55d7b9', '#ff898d'],
            tooltip: {
              trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
              formatter: (params: any) => {
                const arr = Array.isArray(params) ? params : [params]
                const idx = arr[0]?.dataIndex ?? 0
                const it = items[idx]
                if (!it) return ''
                return `${it.label}<br/>${t('Metric')}: ${fmtMoney(it.value, cur, { notRecorded: '—' })}<br/>${t('Base case metric')}: ${fmtMoney(baseMetric, cur, { notRecorded: '—' })}<br/>${t('Delta vs base')}: ${it.delta > 0 ? '+' : ''}${fmtNum(it.delta, 2)}`
              },
            },
            grid: { left: 10, right: 22, top: 18, bottom: 26, containLabel: true },
            xAxis: { type: 'value', min: -maxAbs, max: maxAbs, axisLabel: { ...AXIS_LABEL, formatter: (v: number) => fmtNum(Math.abs(v), 1) }, splitLine: SPLIT_LINE },
            yAxis: { type: 'category', inverse: true, data: items.map((x) => x.label), axisLabel: { ...AXIS_LABEL, color: TEXT_COLORS.secondary }, axisLine: { show: false }, axisTick: { show: false } },
            series: [
              { name: t('Below base case'), type: 'bar', stack: 'tornado', barMaxWidth: 22, itemStyle: { borderRadius: [4, 0, 0, 4] }, data: items.map((x) => (x.delta < 0 ? x.delta : null)) },
              { name: t('Above base case'), type: 'bar', stack: 'tornado', barMaxWidth: 22, itemStyle: { borderRadius: [0, 4, 4, 0] }, data: items.map((x) => (x.delta > 0 ? x.delta : null)) },
            ],
          }
          return (
            <ChartCard key={series.key} title={`${t('Sensitivity tornado chart')} · ${t(sens.parameter_label)} · ${series.label}`} tag="HYPOTHETICAL · one-at-a-time" testId={`a6-scen-chart-sensitivity-${series.key.replace(/[^a-zA-Z0-9_-]/g, '_')}`}
              subtitle={`${t('Base case (parameter value): {value} · metric: {metric}', { value: String(baseParamValue), metric: fmtMoney(baseMetric, cur, { notRecorded: '—' }) })} · ${t('Bars show deviation from the base case row in the sweep; not statistical correlation or causation.')}`}
              legend={[{ label: 'Below base case', color: '#55d7b9' }, { label: 'Above base case', color: '#ff898d' }]}>
              <EChart option={option} height={Math.max(210, items.length * 34 + 60)} testId={`a6-scen-echart-sensitivity-${series.key.replace(/[^a-zA-Z0-9_-]/g, '_')}`} ariaLabel={t('Sensitivity tornado chart')} />
            </ChartCard>
          )
        }
        const option: EChartsOption = {
          color: [LAYER_COLORS.direct],
          tooltip: {
            trigger: 'axis', ...tooltipStyle,
            formatter: (params: any) => {
              const p = Array.isArray(params) ? params[0] : params
              const r = rows[p.dataIndex]
              return `${param} = ${r?.value}<br/>${series.label}: ${fmtMoney(p.value, cur, { notRecorded: '—' })}`
            },
          },
          grid: { left: 58, right: 22, top: 20, bottom: 32 },
          xAxis: { type: 'category', data: rows.map((r) => String(r.value)), name: param, nameLocation: 'middle', nameGap: 24, nameTextStyle: { color: TEXT_COLORS.muted, fontSize: 10 }, axisLabel: AXIS_LABEL, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
          yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
          series: [{ name: series.label, type: 'line', smooth: false, symbolSize: 7, lineStyle: { width: 2 }, areaStyle: { opacity: 0.12 }, data: series.values }],
        }
        return (
          <ChartCard key={series.key} title={`${t('Sensitivity profile chart')} · ${t(sens.parameter_label)} · ${series.label}`} tag="HYPOTHETICAL · one-at-a-time" testId={`a6-scen-chart-sensitivity-${series.key.replace(/[^a-zA-Z0-9_-]/g, '_')}`}
            subtitle={t('The base case parameter value {value} is not included in the sensitivity sweep, so a tornado around the base case cannot be derived without inventing it; showing metric by parameter value instead.', { value: String(baseParamValue ?? '—') })}>
            <EChart option={option} height={270} testId={`a6-scen-echart-sensitivity-${series.key.replace(/[^a-zA-Z0-9_-]/g, '_')}`} ariaLabel={t('Sensitivity profile chart')} />
          </ChartCard>
        )
      })}
    </div>
  )
}

/** Scenario Comparison: headline metrics per scenario and delta vs baseline. */
export function ComparisonCharts({ compare }: { compare: A6ScenarioCompareResponse }) {
  const { t } = useA6()
  const scenarios = compare.scenarios ?? []
  const names = scenarios.map((s) => shortLabel(s.name, 20))
  const metrics: { key: string; label: string; color: string }[] = [
    { key: 'potentially_affected_exposure', label: 'Potentially affected', color: '#6fb4e8' },
    { key: 'adjusted_potentially_affected_exposure', label: 'Adjusted potentially affected', color: '#55d7b9' },
    { key: 'estimated_loss', label: 'Estimated loss', color: '#f3c58a' },
    { key: 'adjusted_estimated_loss', label: 'Adjusted estimated loss', color: '#b79cf0' },
  ]
  const currencies = Array.from(new Set(scenarios.map((s) => s.summary?.currency).filter(Boolean)))
  const cur = currencies.length === 1 ? String(currencies[0]) : null
  const scalarAvailable = scenarios.some((s) => metrics.some((m) => s.summary?.[m.key] !== null && s.summary?.[m.key] !== undefined))
  const option: EChartsOption = {
    color: metrics.map((m) => m.color),
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const arr = Array.isArray(params) ? params : [params]
        const s = scenarios[arr[0]?.dataIndex ?? 0]
        return `${s?.name ?? ''}${s?.scenario_id === compare.baseline_scenario_id ? ` (${t('baseline')})` : ''}<br/>${arr.map((p: any) => `${p.marker}${p.seriesName}: ${fmtMoney(p.value, cur ?? '—', { notRecorded: t('Not available') })}`).join('<br/>')}${s?.summary?.multi_currency ? `<br/><span style="color:#f3c58a">${t('Multiple currencies — see per-currency chart')}</span>` : ''}`
      },
    },
    grid: { left: 58, right: 16, top: 18, bottom: 34 },
    xAxis: { type: 'category', data: names, axisLabel: { ...AXIS_LABEL, interval: 0, rotate: names.length > 3 ? 18 : 0 }, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
    series: metrics.map((m) => ({
      name: t(m.label), type: 'bar', barMaxWidth: 30, itemStyle: { borderRadius: [4, 4, 0, 0] },
      data: scenarios.map((s) => {
        const v = s.summary?.[m.key]
        return v === null || v === undefined ? null : Number(v)
      }),
    })),
  }
  const currencySet = Array.from(new Set(scenarios.flatMap((s) => (s.summary?.network_by_currency ?? []).map((x: any) => x.currency)))).sort()
  const deltaSeries = scenarios.filter((s) => s.scenario_id !== compare.baseline_scenario_id && s.deltas_vs_baseline)
  const deltaOption: EChartsOption = {
    color: ['#6fb4e8', '#f3c58a'],
    tooltip: {
      trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
      formatter: (params: any) => {
        const arr = Array.isArray(params) ? params : [params]
        const s = deltaSeries[arr[0]?.dataIndex ?? 0]
        return `${s?.name ?? ''}<br/>${arr.map((p: any) => `${p.marker}${p.seriesName}: ${p.value === null || p.value === undefined ? '—' : `${p.value > 0 ? '+' : ''}${fmtNum(p.value, 2)}${cur ? ` ${cur}` : ''}`}`).join('<br/>')}`
      },
    },
    grid: { left: 62, right: 16, top: 18, bottom: 34 },
    xAxis: { type: 'category', data: deltaSeries.map((s) => shortLabel(s.name, 20)), axisLabel: { ...AXIS_LABEL, interval: 0, rotate: deltaSeries.length > 3 ? 18 : 0 }, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
    series: [
      { name: t('Δ adjusted potentially affected vs baseline'), type: 'bar', barMaxWidth: 26, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: deltaSeries.map((s) => s.deltas_vs_baseline?.adjusted_potentially_affected_exposure ?? null) },
      { name: t('Δ adjusted estimated loss vs baseline'), type: 'bar', barMaxWidth: 26, itemStyle: { borderRadius: [4, 4, 0, 0] }, data: deltaSeries.map((s) => s.deltas_vs_baseline?.adjusted_estimated_loss ?? null) },
    ],
  }
  return (
    <>
      <div className="a6-chart-grid a6-chart-grid-2" data-testid="a6-scen-chart-compare">
        <ChartCard title="Scenario comparison — exposure & loss metrics" tag="HYPOTHETICAL · stored results" testId="a6-scen-chart-compare-headline"
          subtitle={scalarAvailable ? (cur ? t('Reported currency: {cur}', { cur }) : t('Scalar metrics may be unavailable for multi-currency scenarios; per-currency network chart is shown below.')) : t('No scalar metrics are available for these scenarios; per-currency network results are shown below.')}
          legend={metrics.map((m) => ({ label: m.label, color: m.color }))}
          empty={!scalarAvailable}>
          <EChart option={option} height={290} testId="a6-scen-echart-compare-headline" ariaLabel={t('Scenario comparison chart')} />
        </ChartCard>
        <ChartCard title="Change vs baseline scenario" tag="DERIVED delta" testId="a6-scen-chart-compare-delta"
          subtitle={t('Deltas are scenario metric − baseline scenario metric (baseline = first selected scenario). Missing values are shown as —, never zero.')}
          legend={[{ label: 'Δ adjusted potentially affected vs baseline', color: '#6fb4e8' }, { label: 'Δ adjusted estimated loss vs baseline', color: '#f3c58a' }]}
          empty={deltaSeries.length === 0 || deltaSeries.every((s) => (s.deltas_vs_baseline?.adjusted_potentially_affected_exposure ?? null) === null && (s.deltas_vs_baseline?.adjusted_estimated_loss ?? null) === null)}
          emptyText="No adjusted-metric delta is available for the selected scenarios.">
          <EChart option={deltaOption} height={290} testId="a6-scen-echart-compare-delta" ariaLabel={t('Scenario delta versus baseline chart')} />
        </ChartCard>
      </div>
      {currencySet.length > 0 && (
        <div className="a6-chart-grid" data-testid="a6-scen-chart-compare-network">
          {currencySet.map((c) => {
            const option: EChartsOption = {
              color: [LAYER_COLORS.direct],
              tooltip: {
                trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
                formatter: (params: any) => {
                  const p = Array.isArray(params) ? params[0] : params
                  const s = scenarios[p.dataIndex]
                  const slot = (s?.summary?.network_by_currency ?? []).find((x: any) => x.currency === c)
                  return `${s?.name ?? ''} · ${c}<br/>${t('Weighted potentially affected')}: ${fmtMoney(slot?.weighted_potentially_affected_exposure, c, { notRecorded: t('Not available') })}<br/>${t('Weighted estimated loss')}: ${fmtMoney(slot?.weighted_estimated_loss, c, { notRecorded: t('Not calculated') })}`
                },
              },
              grid: { left: 58, right: 16, top: 18, bottom: 34 },
              xAxis: { type: 'category', data: names, axisLabel: { ...AXIS_LABEL, interval: 0, rotate: names.length > 3 ? 18 : 0 }, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
              yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
              series: [{
                name: t('Weighted potentially affected'),
                type: 'bar', barMaxWidth: 34, itemStyle: { borderRadius: [4, 4, 0, 0] },
                data: scenarios.map((s) => {
                  const slot = (s.summary?.network_by_currency ?? []).find((x: any) => x.currency === c)
                  const v = slot?.weighted_potentially_affected_exposure
                  return v === null || v === undefined ? null : Number(v)
                }),
              }],
            }
            return (
              <ChartCard key={c} title={`${t('Network weighted affected by scenario')} · ${c}`} tag="HYPOTHETICAL · DERIVED" testId={`a6-scen-chart-compare-network-${c}`}
                subtitle={t('Network weighted potentially affected exposure per scenario, kept per currency.')}
                legend={[{ label: 'Weighted potentially affected', color: LAYER_COLORS.direct }]}>
                <EChart option={option} height={250} testId={`a6-scen-echart-compare-network-${c}`} ariaLabel={t('Network weighted affected comparison for {currency}', { currency: c })} />
              </ChartCard>
            )
          })}
        </div>
      )}
      <ComparisonEntityCharts compare={compare} />
    </>
  )
}

function ComparisonEntityCharts({ compare }: { compare: A6ScenarioCompareResponse }) {
  const { t } = useA6()
  const entities = compare.entity_comparison ?? []
  const scenarios = compare.scenarios ?? []
  const currencies = Array.from(new Set(entities.flatMap((e) => Object.values(e.scenarios ?? {}).flatMap((bySc) => Object.keys(bySc ?? {}))))).sort()
  if (entities.length === 0 || currencies.length === 0) {
    return (
      <ChartCard title="Related-enterprise impact comparison" tag="HYPOTHETICAL · DERIVED" testId="a6-scen-chart-compare-entities"
        empty emptyText="No related-enterprise network impacts were recorded in the compared scenarios (network_depth may be 0).">
        <div />
      </ChartCard>
    )
  }
  const palette = CHART_PALETTE
  return (
    <div className="a6-chart-grid" data-testid="a6-scen-chart-compare-entities">
      {currencies.map((cur) => {
        const rows = entities.filter((e) => scenarios.some((s) => e.scenarios?.[s.scenario_id]?.[cur]))
        if (rows.length === 0) return null
        const option: EChartsOption = {
          color: palette,
          tooltip: {
            trigger: 'axis', axisPointer: { type: 'shadow' }, ...tooltipStyle,
            formatter: (params: any) => {
              const arr = Array.isArray(params) ? params : [params]
              return `${arr[0]?.axisValue ?? ''} · ${cur}<br/>${arr.map((p: any) => `${p.marker}${p.seriesName}: ${fmtMoney(p.value, cur, { notRecorded: t('Not available') })}`).join('<br/>')}`
            },
          },
          grid: { left: 10, right: 20, top: 18, bottom: 30, containLabel: true },
          xAxis: { type: 'category', data: rows.map((r) => r.entity_id), axisLabel: { ...AXIS_LABEL, interval: 0, rotate: rows.length > 4 ? 18 : 0 }, axisLine: { lineStyle: { color: TEXT_COLORS.axis } }, axisTick: { show: false } },
          yAxis: { type: 'value', axisLabel: AXIS_LABEL, splitLine: SPLIT_LINE },
          series: scenarios.map((s) => ({
            name: s.name, type: 'bar', barMaxWidth: 24, itemStyle: { borderRadius: [4, 4, 0, 0] },
            data: rows.map((r) => {
              const v = r.scenarios?.[s.scenario_id]?.[cur]?.weighted_potentially_affected_exposure
              return v === null || v === undefined ? null : Number(v)
            }),
          })),
        }
        return (
          <ChartCard key={cur} title={t('Related-enterprise impact comparison for {currency}', { currency: cur })} tag="HYPOTHETICAL · DERIVED" testId={`a6-scen-chart-compare-entities-${cur}`}
            subtitle={t('Weighted potentially affected exposure per enterprise (path weight applied). Missing entity values stay unavailable.')}
            legend={scenarios.map((s, i) => ({ label: s.name, color: palette[i % palette.length] }))}>
            <EChart option={option} height={280} testId={`a6-scen-echart-compare-entities-${cur}`} ariaLabel={t('Related-enterprise impact comparison for {currency}', { currency: cur })} />
          </ChartCard>
        )
      })}
    </div>
  )
}
