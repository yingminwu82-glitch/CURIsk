import { ResponsiveHeatMap } from '@nivo/heatmap'
import type { AssessmentSnapshot } from '../../../shared/types'
import { DIMENSIONS } from './shared'
import { useTranslation } from '../i18n/useTranslation'

const MAX_COLUMNS = 20

export default function DimensionHeatmap({ history }: { history: AssessmentSnapshot[] }) {
  const { t } = useTranslation()
  if (history.length === 0) return <div className="empty-note">{t("No assessment snapshots yet.")}</div>
  const shown = history.slice(-MAX_COLUMNS)
  const offset = history.length - shown.length
  const data = DIMENSIONS.map((d) => ({
    id: t(d.full),
    data: shown.map((s, i) => ({ x: String(offset + i + 1), y: s.dimension_scores_snapshot?.[d.id] ?? null })),
  }))

  return (
    <div>
      <div className="heatmap-wrap">
        <ResponsiveHeatMap
          data={data}
          margin={{ top: 8, right: 12, bottom: 48, left: 160 }}
          valueFormat={(v: number) => `${Math.round(v)}`}
          colors={{ type: 'quantize', domain: [0, 100], colors: ['#17382f', '#1f5145', '#7a6320', '#9a5230', '#8f3636'] }}
          emptyColor="#24303c"
          borderColor="#0b1927"
          borderWidth={1}
          axisTop={null}
          axisRight={null}
          axisBottom={{ tickSize: 0, tickPadding: 6, tickRotation: -45 }}
          axisLeft={{ tickSize: 0, tickPadding: 6 }}
          enableLabels={shown.length <= MAX_COLUMNS}
          labelTextColor="#f0f4f8"
          animate={false}
          theme={{
            text: { fill: '#8fa0b0', fontSize: 10 },
          }}
          tooltip={({ cell }) => (
            <div style={{ background: '#142536', color: '#d6e1e9', border: '1px solid #2b3d50', borderRadius: 8, fontSize: 11, padding: '6px 9px', boxShadow: '0 2px 8px rgba(0,0,0,0.45)', whiteSpace: 'nowrap' }}>
              <strong>{cell.serieId}</strong>
              <div>{t("Assessment")}{' '}{cell.data.x}: {cell.value === null ? t('N/A (no score)') : `${Math.round(cell.value)}/100`}</div>
            </div>
          )}
        />
      </div>
      <p className="muted">{t("Cells = dimension score at each assessment (darker green = lower risk, red = higher risk). Empty cell = no score (not zero). Showing last")}{' '}{shown.length}{' '}{t("of")}{' '}{history.length}{' '}{t("assessment(s).")}</p>
    </div>
  )
}
