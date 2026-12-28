import { useCallback, useEffect, useState } from 'react'

/** Read a query parameter from the current Agent 6 workspace URL. */
export function readUrlParam(key: string): string | null {
  try {
    return new URLSearchParams(window.location.search).get(key)
  } catch {
    return null
  }
}

/** Replace a query parameter without adding a browser history entry (preserves all other params). */
export function writeUrlParam(key: string, value: string | null | undefined): void {
  try {
    const url = new URL(window.location.href)
    if (value === null || value === undefined || value === '') url.searchParams.delete(key)
    else url.searchParams.set(key, value)
    window.history.replaceState(null, '', url.toString())
  } catch {
    /* URL unavailable — state still works in memory */
  }
}

/**
 * Module-level secondary navigation state persisted in the `a6_sub` query parameter.
 * The selected sub-tab survives browser refresh and can be restored by module entry points.
 */
export function useA6Subtab<T extends string>(moduleId: string, tabs: readonly T[], fallback: T): [T, (next: T) => void] {
  const read = useCallback((): T => {
    const fromUrl = readUrlParam('a6_sub')
    return fromUrl && (tabs as readonly string[]).includes(fromUrl) ? (fromUrl as T) : fallback
  }, [tabs, fallback])
  const [sub, setSubState] = useState<T>(read)

  useEffect(() => {
    // Normalise the URL on mount / module entry so a refresh always lands on a valid sub-tab for this module.
    writeUrlParam('a6_sub', sub)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [moduleId])

  useEffect(() => {
    const onPop = () => setSubState(read())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [read])

  const setSub = useCallback((next: T) => {
    setSubState(next)
    writeUrlParam('a6_sub', next)
  }, [])

  return [sub, setSub]
}
