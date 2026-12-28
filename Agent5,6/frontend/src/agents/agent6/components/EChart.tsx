import { useEffect, useRef } from 'react'
import * as echarts from 'echarts/core'
import {
  BarChart, LineChart, PieChart, RadarChart, ScatterChart, TreemapChart,
} from 'echarts/charts'
import {
  DataZoomComponent, DatasetComponent, GraphicComponent, GridComponent, LegendComponent, MarkLineComponent,
  RadarComponent, TitleComponent, TooltipComponent, VisualMapComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsOption } from 'echarts'

echarts.use([
  BarChart, LineChart, PieChart, RadarChart, ScatterChart, TreemapChart,
  GridComponent, TooltipComponent, LegendComponent, TitleComponent, RadarComponent,
  VisualMapComponent, MarkLineComponent, DatasetComponent, GraphicComponent, DataZoomComponent,
  CanvasRenderer,
])

/** Small reusable ECharts canvas wrapper with automatic resize and disposal. */
export default function EChart({ option, height = 280, testId, ariaLabel }: {
  option: EChartsOption
  height?: number
  testId?: string
  ariaLabel?: string
}) {
  const ref = useRef<HTMLDivElement | null>(null)
  const chartRef = useRef<echarts.ECharts | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const chart = echarts.init(el, undefined, { renderer: 'canvas' })
    chartRef.current = chart
    const ro = typeof ResizeObserver !== 'undefined'
      ? new ResizeObserver(() => { try { chart.resize() } catch { /* disposed */ } })
      : null
    if (ro) ro.observe(el)
    const onWinResize = () => { try { chart.resize() } catch { /* disposed */ } }
    window.addEventListener('resize', onWinResize)
    return () => {
      window.removeEventListener('resize', onWinResize)
      if (ro) ro.disconnect()
      if (chartRef.current === chart) chartRef.current = null
      chart.dispose()
    }
  }, [])

  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    try {
      chart.setOption(option, { notMerge: true, lazyUpdate: false })
    } catch (error) {
      // Never crash the page because of a chart option problem; the surrounding ChartCard still holds the real data table.
      console.error('Agent 6 chart option error', error)
    }
  }, [option])

  return (
    <div
      ref={ref}
      className="a6-echart"
      style={{ height }}
      data-testid={testId}
      role="img"
      aria-label={ariaLabel}
    />
  )
}
