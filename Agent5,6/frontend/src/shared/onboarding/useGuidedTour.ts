import { useCallback, useEffect, useMemo, useState } from 'react'
import { TOURS, type TourId } from './tours'

const STORAGE_PREFIX = 'curisk.onboarding.'

function storageKey(tourId: string, version: number): string {
  return `${STORAGE_PREFIX}${tourId}.v${version}`
}

function wasSeen(tourId: string, version: number): boolean {
  try {
    return window.localStorage.getItem(storageKey(tourId, version)) === 'seen'
  } catch {
    return false
  }
}

function markSeen(tourId: string, version: number) {
  try {
    window.localStorage.setItem(storageKey(tourId, version), 'seen')
  } catch {
    // The guide remains usable when storage is unavailable.
  }
}

export interface GuidedTourController {
  active: boolean
  stepIndex: number
  totalSteps: number
  start: () => void
  next: () => void
  back: () => void
  skip: () => void
  finish: () => void
}

/**
 * First-visit tour controller. Completion and skipping are remembered per
 * tour id + version; replay always starts again without clearing that state.
 */
export function useGuidedTour(
  tourId: TourId,
  options: { auto?: boolean; enabled?: boolean; delayMs?: number } = {},
): GuidedTourController {
  const tour = TOURS[tourId]
  const { auto = true, enabled = true, delayMs = 700 } = options
  const [active, setActive] = useState(false)
  const [stepIndex, setStepIndex] = useState(0)

  const start = useCallback(() => {
    if (!tour.steps.length) return
    setStepIndex(0)
    setActive(true)
  }, [tour])

  const finish = useCallback(() => {
    markSeen(tour.id, tour.version)
    setActive(false)
  }, [tour])

  const skip = useCallback(() => {
    markSeen(tour.id, tour.version)
    setActive(false)
  }, [tour])

  const next = useCallback(() => {
    if (stepIndex >= tour.steps.length - 1) {
      markSeen(tour.id, tour.version)
      setActive(false)
      return
    }
    setStepIndex(stepIndex + 1)
  }, [stepIndex, tour])

  const back = useCallback(() => {
    setStepIndex((current) => Math.max(0, current - 1))
  }, [])

  useEffect(() => {
    if (!auto || !enabled || !tour.steps.length) return
    if (wasSeen(tour.id, tour.version)) return
    const timer = window.setTimeout(() => setActive(true), delayMs)
    return () => window.clearTimeout(timer)
  }, [auto, delayMs, enabled, tour])

  return useMemo(
    () => ({
      active,
      stepIndex,
      totalSteps: tour.steps.length,
      start,
      next,
      back,
      skip,
      finish,
    }),
    [active, back, finish, next, skip, start, stepIndex, tour.steps.length],
  )
}
