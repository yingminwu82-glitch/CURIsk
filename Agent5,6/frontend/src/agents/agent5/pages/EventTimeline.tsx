import { X } from 'lucide-react'
import type { CorporateAssessment } from '../../../shared/types'
import type { DrillDetail } from '../components/DetailDrawer'
import { DIMENSION_COLORS, DIMENSIONS } from './shared'
import { dimName } from './change/helpers'
import { useTranslation } from '../i18n/useTranslation'

export default function EventTimeline({ assessment, onOpenDetail, selectedDimension, onClearFilter }: {
  assessment: CorporateAssessment
  onOpenDetail: (d: DrillDetail) => void
  selectedDimension: string | null
  onClearFilter: () => void
}) {
  const { t } = useTranslation()
  const all = assessment.events ?? []
  const events = selectedDimension ? all.filter((e) => e.dimension_id === selectedDimension) : all
  const filterName = selectedDimension ? t(DIMENSIONS.find((d) => d.id === selectedDimension)?.full ?? selectedDimension) : null

  return (
    <div className="corp-module">
      <div className="welcome-row"><div><h2>{t("Risk Event Timeline")}</h2><p>{t("Events grouped by risk dimension, with related evidence counts. Click an event for detail.")}</p></div></div>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Event timeline")}</h3><p>{events.length}{' '}{t("of")}{' '}{all.length}{' '}{t("event(s)")}</p></div>{filterName && <span className="filter-note new-accent">{t("filtered:")}{' '}{filterName} <span className="new-badge">{t("NEW")}</span> <button onClick={onClearFilter} aria-label={t("Clear filter")}><X size={12} /></button></span>}</div>
        {events.length > 0 ? (
          <div className="timeline">
            {events.map((e) => {
              const dim = DIMENSIONS.find((d) => d.id === e.dimension_id)
              return (
                <div className="timeline-row clickable" key={e.event_id} onClick={() => onOpenDetail({ type: 'event', eventId: e.event_id })}>
                  <span className="timeline-dot" style={{ background: DIMENSION_COLORS[e.dimension_id ?? ''] ?? '#4c5d70' }} />
                  <div className="timeline-body">
                    <b>{e.event_type.replace(/_/g, ' ')}</b>
                    <small>{dim ? t(dim.full) : e.dimension_id ? dimName(e.dimension_id) : t('unclassified')} · {new Date(e.event_time).toLocaleString()}</small>
                    {e.description && <p>{e.description}</p>}
                  </div>
                  <span className="timeline-ev">{e.evidence_ids.length}{' '}{t("evidence")}</span>
                </div>
              )
            })}
          </div>
        ) : <div className="empty-note">{selectedDimension ? t('No events for this dimension.') : t('No events supplied.')}</div>}
      </section>
    </div>
  )
}
