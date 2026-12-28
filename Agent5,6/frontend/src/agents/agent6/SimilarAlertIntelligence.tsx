import { useEffect, useMemo, useState } from 'react'
import { ArrowLeft, ExternalLink, Info, RefreshCw } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6CorrelationReason, A6RelationshipGraph, A6SimilarAlertsResponse } from './types/agent6'
import { useA6 } from './i18n'
import { ErrorBox, fmtDateTime, LevelChip, Notice, PriorityChip, Section, StatusChip, useLoader } from './shared'
import SimilarAlertGraph from './SimilarAlertGraph'
import {
  CLASSIFICATION_ORDER, SIGNAL_ORDER, classificationLabel, classificationTone, reasonClassificationLabel,
  reasonText, signalLabel, signalMeta, signalTone,
} from './similarityMeta'
import './agent6-similarity.css'

const GRAPH_PAGE_SIZE = 8

function SignalChips({ signals }: { signals: string[] }) {
  const { t } = useA6()
  if (!signals.length) return <span className="muted">—</span>
  return (
    <div className="a6-chip-row" data-testid="a6-similar-signal-chips">
      {signals.map((sig) => (
        <span key={sig} className={`rc-chip ${signalTone(sig)}`} data-signal={sig}>{signalLabel(t, sig)}</span>
      ))}
    </div>
  )
}

function ReasonList({ reasons, testId }: { reasons: A6CorrelationReason[]; testId?: string }) {
  const { t } = useA6()
  if (!reasons.length) return null
  return (
    <ul className="a6-sim-reasons" data-testid={testId}>
      {reasons.map((reason) => (
        <li key={reason.signal} className="a6-sim-reason" data-signal={reason.signal} data-classification={reason.classification}>
          <span className={`rc-chip ${reason.classification === 'CONTEXTUAL' ? 'muted' : signalTone(reason.signal)}`}>
            {reasonClassificationLabel(t, reason.classification)}
          </span>
          <span className="a6-sim-reason-text">{reasonText(t, reason)}</span>
        </li>
      ))}
    </ul>
  )
}

export default function SimilarAlertIntelligence({ alertId, version = 0, onSelectAlert, previousAlertId, onBackToAlert }: {
  alertId: string
  version?: number
  onSelectAlert?: (alertId: string) => void
  previousAlertId?: string | null
  onBackToAlert?: () => void
}) {
  const { t, language } = useA6()
  const [includeContextual, setIncludeContextual] = useState(true)
  const [graphLimit, setGraphLimit] = useState(GRAPH_PAGE_SIZE)
  const [selectedAlertId, setSelectedAlertId] = useState<string | null>(null)
  const [hiddenSignals, setHiddenSignals] = useState<string[]>([])

  const { data, loading, error, reload } = useLoader<A6SimilarAlertsResponse>(
    () => agent6Api.similarAlerts(alertId, { includeContextual }),
    [alertId, includeContextual, version],
  )
  // Never render results computed for a previous source alert or a different contextual setting.
  const res = data && data.source_alert_id === alertId && data.include_contextual_matches === includeContextual ? data : null

  useEffect(() => {
    setSelectedAlertId(null)
    setGraphLimit(GRAPH_PAGE_SIZE)
    setHiddenSignals([])
  }, [alertId])

  useEffect(() => {
    setSelectedAlertId(null)
    setGraphLimit(GRAPH_PAGE_SIZE)
  }, [includeContextual])

  const graphPage = useMemo(() => {
    if (!res) return null
    const pageRelated = res.related_alerts.slice(0, graphLimit)
    const pageIds = new Set(pageRelated.map((a) => a.alert_id))
    const graph: A6RelationshipGraph = {
      ...res.graph,
      nodes: res.graph.nodes.filter((n) => n.role === 'SOURCE' || pageIds.has(n.alert_id)),
      edges: res.graph.edges.filter((e) => pageIds.has(e.target_alert_id)),
    }
    return { graph, shown: pageRelated.length }
  }, [res, graphLimit])

  const legendSignals = useMemo(() => {
    if (!res) return []
    const present = new Set(res.graph.edges.map((e) => e.signal))
    return SIGNAL_ORDER.filter((sig) => present.has(sig))
  }, [res])

  const toggleSignal = (sig: string) => {
    setHiddenSignals((prev) => (prev.includes(sig) ? prev.filter((x) => x !== sig) : [...prev, sig]))
  }

  const backAction = previousAlertId && onBackToAlert ? (
    <button type="button" className="rc-btn" data-testid="a6-similar-back" onClick={onBackToAlert}>
      <ArrowLeft size={12} /> {t('Back to alert {id}', { id: previousAlertId })}
    </button>
  ) : undefined

  const selectedRelated = res && selectedAlertId && selectedAlertId !== res.source_alert_id
    ? res.related_alerts.find((a) => a.alert_id === selectedAlertId) ?? null
    : null
  const selectedSource = Boolean(res && selectedAlertId && selectedAlertId === res.source_alert_id)
  const visibleEdgeCount = graphPage && res ? graphPage.graph.edges.filter((e) => !hiddenSignals.includes(e.signal)).length : 0

  return (
    <Section title={t('Related Alerts & Correlation Intelligence')} testId="a6-alert-similar" actions={backAction}>
      <p className="muted rc-foot" data-testid="a6-similar-basis">
        {t('Deterministic, read-only similarity within the same enterprise: matching uses shared event, evidence and facility references, the same impact assessment or assessment snapshot, the same trigger rule, or same-enterprise context. No LLM, semantic text matching or causal inference is used.')}
      </p>
      <div className="a6-sim-summary">
        <button
          type="button"
          className={`rc-btn ${includeContextual ? 'primary' : ''}`}
          data-testid="a6-similar-context-toggle"
          aria-pressed={includeContextual}
          title={t('When on, other alerts from the same enterprise with no shared structured reference are shown as contextual-only matches (moderate relevance is never implied).')}
          onClick={() => setIncludeContextual((v) => !v)}
        >
          {includeContextual ? t('Contextual matches: On') : t('Contextual matches: Off')}
        </button>
        {res && (
          <>
            <span className="rc-chip info" data-testid="a6-similar-total">{t('{n} related alert(s)', { n: res.total })}</span>
            {CLASSIFICATION_ORDER.map((c) => {
              const count = res.classification_counts?.[c] ?? 0
              return count > 0 ? (
                <span key={c} className={`rc-chip ${classificationTone(c)}`} data-testid={`a6-similar-class-count-${c}`}>
                  {classificationLabel(t, c)} · {count}
                </span>
              ) : null
            })}
            {loading && <span className="muted rc-foot">{t('Updating…')}</span>}
          </>
        )}
      </div>

      {!res && loading && <div className="empty-note" data-testid="a6-similar-loading">{t('Loading related alerts…')}</div>}

      {error && (
        <div className="a6-sim-error" data-testid="a6-similar-error">
          <ErrorBox message={t('Unable to load related alerts: {error}', { error })} />
          <button type="button" className="rc-btn" data-testid="a6-similar-retry" onClick={reload}><RefreshCw size={12} /> {t('Retry')}</button>
        </div>
      )}

      {res && res.truncated && (
        <Notice tone="warn" testId="a6-similar-truncated">
          {t('Showing the first {returned} of {total} related alert(s) (limit {limit}).', { returned: res.returned, total: res.total, limit: res.limit })}
        </Notice>
      )}

      {res && res.related_alerts.length === 0 && (
        <div className="empty-note a6-sim-empty" data-testid="a6-similar-empty">
          {includeContextual
            ? t('No related alerts were found for this alert within the same enterprise. No shared references or other alerts are recorded for this enterprise.')
            : t('No direct related alerts were found. Enable contextual matches to include other alerts from the same enterprise.')}
        </div>
      )}

      {res && res.related_alerts.length > 0 && graphPage && (
        <>
          <div className="a6-sim-section-head">
            <b className="a6-block-title">{t('Relationship Graph')}</b>
            <span className="muted rc-foot" data-testid="a6-similar-graph-count">
              {t('Showing {shown} of {total} related alert(s) in the graph.', { shown: graphPage.shown, total: res.related_alerts.length })}
            </span>
          </div>
          <div className="a6-sim-legend" data-testid="a6-similar-legend">
            {legendSignals.map((sig) => {
              const meta = signalMeta(sig)
              const active = !hiddenSignals.includes(sig)
              return (
                <button
                  key={sig}
                  type="button"
                  className="a6-sim-legend-item"
                  data-testid={`a6-similar-legend-${sig}`}
                  aria-pressed={active}
                  title={t('Toggle relationship type: {signal}', { signal: signalLabel(t, sig) })}
                  onClick={() => toggleSignal(sig)}
                >
                  <span className="a6-sim-legend-line" style={{ borderTopColor: meta.color, borderTopStyle: meta.dash ? 'dashed' : 'solid' }} />
                  {signalLabel(t, sig)} · {res.signal_counts?.[sig] ?? 0}
                </button>
              )
            })}
          </div>
          <SimilarAlertGraph
            graph={graphPage.graph}
            hiddenSignals={hiddenSignals}
            selectedAlertId={selectedAlertId}
            onSelectAlert={(id) => setSelectedAlertId(id)}
          />
          {visibleEdgeCount === 0 && (
            <div className="empty-note a6-sim-empty" data-testid="a6-similar-graph-filtered-empty">
              {t('No relationship edges match the selected relationship-type filters.')}
            </div>
          )}
          {res.related_alerts.length > graphLimit && (
            <div className="mon-actions">
              <button
                type="button"
                className="rc-btn"
                data-testid="a6-similar-graph-more"
                onClick={() => setGraphLimit((n) => n + GRAPH_PAGE_SIZE)}
              >
                {t('Show more in graph ({n} remaining)', { n: res.related_alerts.length - graphLimit })}
              </button>
            </div>
          )}

          <div className="a6-sim-node-detail" data-testid="a6-similar-node-detail">
            {selectedSource && (
              <>
                <div className="a6-chip-row">
                  <span className="rc-chip info">{t('Selected alert')}</span>
                  <code>{res.source_alert.alert_id}</code>
                  <LevelChip level={res.source_alert.severity} />
                  <StatusChip status={res.source_alert.status} />
                  <PriorityChip priority={res.source_alert.priority} label={res.source_alert.priority_label} />
                </div>
                <b>{t(res.source_alert.title)}</b>
                <span className="muted rc-foot">{t('This is the source alert for this correlation view.')}</span>
              </>
            )}
            {selectedRelated && (
              <>
                <div className="a6-chip-row">
                  <b>{t(selectedRelated.title)}</b>
                  <code>{selectedRelated.alert_id}</code>
                  <LevelChip level={selectedRelated.severity} />
                  <StatusChip status={selectedRelated.status} />
                  <PriorityChip priority={selectedRelated.priority} />
                  <span className={`rc-chip ${classificationTone(selectedRelated.match_classification)}`}>
                    {classificationLabel(t, selectedRelated.match_classification)}
                  </span>
                  <span className="rc-chip muted">{t('{n} shared reference(s)', { n: selectedRelated.shared_reference_count })}</span>
                </div>
                <span className="muted rc-foot">{t('Created {date}', { date: fmtDateTime(selectedRelated.created_at, language) })}</span>
                <b className="a6-block-title">{t('Why these alerts are related')}</b>
                <ReasonList reasons={selectedRelated.correlation_reasons} testId="a6-similar-selected-reasons" />
                {onSelectAlert && (
                  <div className="mon-actions">
                    <button
                      type="button"
                      className="rc-btn primary"
                      data-testid="a6-similar-open-selected"
                      onClick={() => onSelectAlert(selectedRelated.alert_id)}
                    >
                      <ExternalLink size={12} /> {t('Open alert detail')}
                    </button>
                  </div>
                )}
              </>
            )}
            {!selectedSource && !selectedRelated && (
              <span className="muted a6-sim-hint"><Info size={11} /> {t('Click a node in the graph to inspect its basic details and correlation reasons.')}</span>
            )}
          </div>

          <b className="a6-block-title">{t('Related Alerts ({n})', { n: res.related_alerts.length })}</b>
          <ul className="a6-sim-list" data-testid="a6-similar-list">
            {res.related_alerts.map((a) => (
              <li
                key={a.alert_id}
                className={`a6-sim-item ${selectedAlertId === a.alert_id ? 'is-selected' : ''}`}
                data-testid={`a6-similar-item-${a.alert_id}`}
                data-classification={a.match_classification}
              >
                <div className="a6-sim-item-head">
                  <button
                    type="button"
                    className="a6-link-btn"
                    data-testid={`a6-similar-select-${a.alert_id}`}
                    onClick={() => setSelectedAlertId(a.alert_id)}
                  >
                    <b>{t(a.title)}</b>
                  </button>
                  <span className="muted rc-foot"><code>{a.alert_id}</code></span>
                  {onSelectAlert && (
                    <button
                      type="button"
                      className="rc-btn"
                      data-testid={`a6-similar-open-${a.alert_id}`}
                      onClick={() => onSelectAlert(a.alert_id)}
                    >
                      <ExternalLink size={12} /> {t('Open alert detail')}
                    </button>
                  )}
                </div>
                <div className="a6-chip-row">
                  <LevelChip level={a.severity} />
                  <StatusChip status={a.status} />
                  <PriorityChip priority={a.priority} />
                  <span className={`rc-chip ${classificationTone(a.match_classification)}`}>{classificationLabel(t, a.match_classification)}</span>
                  <span className="rc-chip muted">{t('{n} shared reference(s)', { n: a.shared_reference_count })}</span>
                  <span className="muted rc-foot">{fmtDateTime(a.created_at, language)}</span>
                </div>
                <SignalChips signals={a.matching_signals} />
                <ReasonList reasons={a.correlation_reasons} testId={`a6-similar-reasons-${a.alert_id}`} />
              </li>
            ))}
          </ul>
          <Notice tone="muted" testId="a6-similar-disclaimer">
            {t('DERIVED similarity — read-only. It does not merge alerts, create clusters or create investigation cases, and it does not imply that one alert caused another.')}
          </Notice>
        </>
      )}
    </Section>
  )
}
