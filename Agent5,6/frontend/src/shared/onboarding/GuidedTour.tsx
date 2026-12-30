import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ArrowLeft, ArrowRight, Check, X } from 'lucide-react'
import { useSystemLanguage, useSystemTranslate } from '../i18n/systemLanguage'
import type { TourDefinition, TourPlacement } from './tours'
import type { GuidedTourController } from './useGuidedTour'
import './GuidedTour.css'

const TOOLTIP_WIDTH = 376
const TOOLTIP_HEIGHT = 232

function prefersReducedMotion(): boolean {
  try {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches
  } catch {
    return false
  }
}

function tooltipPosition(
  rect: DOMRect | null,
  placement: TourPlacement | undefined,
  viewport: { width: number; height: number },
): { top?: number; left?: number; centered: boolean } {
  if (!rect) return { centered: true }
  const width = Math.min(TOOLTIP_WIDTH, Math.max(280, viewport.width - 24))
  const height = TOOLTIP_HEIGHT
  const margin = 12
  const gap = 14

  let top = rect.bottom + gap
  let left = rect.left + rect.width / 2 - width / 2
  let resolved = placement ?? 'bottom'

  if (resolved === 'center') return { centered: true }

  if (resolved === 'top' && rect.top - height - gap < margin) resolved = 'bottom'
  if (resolved === 'bottom' && rect.bottom + height + gap > viewport.height - margin) resolved = 'top'
  if (resolved === 'left' && rect.left - width - gap < margin) resolved = 'right'
  if (resolved === 'right' && rect.right + width + gap > viewport.width - margin) resolved = 'left'

  if (resolved === 'top') top = rect.top - height - gap
  if (resolved === 'bottom') top = rect.bottom + gap
  if (resolved === 'left') {
    top = rect.top + rect.height / 2 - height / 2
    left = rect.left - width - gap
  }
  if (resolved === 'right') {
    top = rect.top + rect.height / 2 - height / 2
    left = rect.right + gap
  }

  left = Math.max(margin, Math.min(left, viewport.width - width - margin))
  top = Math.max(margin, Math.min(top, viewport.height - height - margin))
  return { top, left, centered: false }
}

export default function GuidedTour({
  tour,
  controller,
}: {
  tour: TourDefinition
  controller: GuidedTourController
}) {
  const t = useSystemTranslate()
  const language = useSystemLanguage()
  const [rect, setRect] = useState<DOMRect | null>(null)
  const [viewport, setViewport] = useState({
    width: typeof window === 'undefined' ? 1280 : window.innerWidth,
    height: typeof window === 'undefined' ? 800 : window.innerHeight,
  })
  const primaryRef = useRef<HTMLButtonElement | null>(null)
  const step = tour.steps[controller.stepIndex]

  useEffect(() => {
    if (!controller.active || controller.showOverview || !step) return
    const update = () => {
      const target = step.target
        ? document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`)
        : null
      if (!target) {
        setRect(null)
      } else {
        setRect(target.getBoundingClientRect())
      }
      setViewport({ width: window.innerWidth, height: window.innerHeight })
    }

    let frame = 0
    if (step.target) {
      const target = document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`)
      if (target) {
        target.scrollIntoView({
          block: 'center',
          inline: 'center',
          behavior: prefersReducedMotion() ? 'auto' : 'smooth',
        })
      }
    }

    update()
    frame = window.requestAnimationFrame(update)
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, true)
    return () => {
      window.cancelAnimationFrame(frame)
      window.removeEventListener('resize', update)
      window.removeEventListener('scroll', update, true)
    }
  }, [controller.active, controller.showOverview, controller.stepIndex, language, step])

  useEffect(() => {
    if (!controller.active) return
    primaryRef.current?.focus()
  }, [controller.active, controller.showOverview, controller.stepIndex])

  useEffect(() => {
    if (!controller.active) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        controller.skip()
      } else if (controller.showOverview) {
        if (event.key === 'ArrowRight') controller.begin()
      } else if (event.key === 'ArrowRight') {
        controller.next()
      } else if (event.key === 'ArrowLeft') {
        controller.back()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [controller])

  const position = useMemo(
    () => tooltipPosition(rect, step?.placement, viewport),
    [rect, step?.placement, viewport],
  )

  if (!controller.active) return null

  if (controller.showOverview) {
    const overviewWidth = Math.min(760, Math.max(300, viewport.width - 24))
    return createPortal(
      <div className="guide-layer" data-testid="guided-tour-overview" data-tour-id={tour.id}>
        <div className="guide-panel guide-panel-full" style={{ inset: 0 }} />
        <section
          className="guide-card guide-card-overview"
          role="dialog"
          aria-modal="true"
          aria-labelledby="guided-overview-title"
          aria-describedby="guided-overview-description"
          style={{
            top: '50%',
            left: '50%',
            transform: 'translate(-50%, -50%)',
            width: overviewWidth,
          }}
        >
          <button
            type="button"
            className="guide-close"
            onClick={controller.skip}
            aria-label={t('Close guide')}
          >
            <X size={16} />
          </button>
          <div className="guide-kicker">{t('Interface overview')}</div>
          <h2 id="guided-overview-title" className="guide-title">{t(tour.overview.title)}</h2>
          <p id="guided-overview-description" className="guide-body">{t(tour.overview.description)}</p>
          <div className="guide-sections">
            {tour.overview.sections.map((section, index) => (
              <article className="guide-section" key={section.title}>
                <span className="guide-section-num">{String(index + 1).padStart(2, '0')}</span>
                <div>
                  <h3>{t(section.title)}</h3>
                  <p>{t(section.body)}</p>
                </div>
              </article>
            ))}
          </div>
          <div className="guide-footer">
            <div className="guide-section-count">
              {t('{n} sections', { n: tour.overview.sections.length })}
            </div>
            <div className="guide-actions">
              <button type="button" className="guide-btn guide-btn-ghost" onClick={controller.skip}>
                {t('Skip')}
              </button>
              <button
                ref={primaryRef}
                type="button"
                className="guide-btn guide-btn-primary"
                onClick={controller.begin}
                data-testid="guide-start"
              >
                {t('Start guide')} <ArrowRight size={14} />
              </button>
            </div>
          </div>
        </section>
      </div>,
      document.body,
    )
  }

  if (!step) return null

  const isLast = controller.stepIndex >= controller.totalSteps - 1
  const width = Math.min(TOOLTIP_WIDTH, Math.max(280, viewport.width - 24))
  const tooltipStyle = position.centered
    ? {
        top: '50%',
        left: '50%',
        transform: 'translate(-50%, -50%)',
        width,
      }
    : {
        top: position.top,
        left: position.left,
        width,
      }

  const targetBox = rect
    ? {
        top: Math.max(0, rect.top - 6),
        left: Math.max(0, rect.left - 6),
        width: Math.min(viewport.width, rect.width + 12),
        height: Math.min(viewport.height, rect.height + 12),
      }
    : null

  return createPortal(
    <div className="guide-layer" data-testid="guided-tour" data-tour-id={tour.id}>
      {rect && targetBox ? (
        <>
          <div className="guide-panel" style={{ top: 0, left: 0, right: 0, height: Math.max(0, targetBox.top) }} />
          <div className="guide-panel" style={{ top: targetBox.top, left: 0, width: Math.max(0, targetBox.left), height: targetBox.height }} />
          <div className="guide-panel" style={{ top: targetBox.top, left: targetBox.left + targetBox.width, right: 0, height: targetBox.height }} />
          <div className="guide-panel" style={{ top: targetBox.top + targetBox.height, left: 0, right: 0, bottom: 0 }} />
          <div className="guide-spotlight" style={targetBox} aria-hidden="true" />
        </>
      ) : (
        <div className="guide-panel guide-panel-full" style={{ inset: 0 }} />
      )}

      <section
        className="guide-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="guided-tour-title"
        aria-describedby="guided-tour-body"
        style={tooltipStyle}
      >
        <button
          type="button"
          className="guide-close"
          onClick={controller.skip}
          aria-label={t('Close guide')}
        >
          <X size={16} />
        </button>
        <div className="guide-kicker">
          {t('Step {n} of {total}', { n: controller.stepIndex + 1, total: controller.totalSteps })}
        </div>
        <h2 id="guided-tour-title" className="guide-title">{t(step.title)}</h2>
        <p id="guided-tour-body" className="guide-body">{t(step.body)}</p>
        <div className="guide-footer">
          <div className="guide-progress" aria-hidden="true">
            {Array.from({ length: controller.totalSteps }).map((_, index) => (
              <span key={index} className={index === controller.stepIndex ? 'active' : ''} />
            ))}
          </div>
          <div className="guide-actions">
            {controller.stepIndex > 0 && (
              <button type="button" className="guide-btn guide-btn-ghost" onClick={controller.back}>
                <ArrowLeft size={14} /> {t('Back')}
              </button>
            )}
            <button type="button" className="guide-btn guide-btn-ghost" onClick={controller.skip}>
              {t('Skip')}
            </button>
            <button
              ref={primaryRef}
              type="button"
              className="guide-btn guide-btn-primary"
              onClick={isLast ? controller.finish : controller.next}
              data-testid="guide-next"
            >
              {isLast ? <><Check size={14} /> {t('Finish')}</> : <>{t('Next')} <ArrowRight size={14} /></>}
            </button>
          </div>
        </div>
      </section>
    </div>,
    document.body,
  )
}
