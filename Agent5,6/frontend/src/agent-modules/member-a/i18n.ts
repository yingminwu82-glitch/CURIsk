import { useEffect } from 'react'
import {
  getSystemLanguage,
  setSystemLanguage,
  systemTranslate,
  useSystemLanguage,
  useSystemTranslate,
} from '../../shared/i18n/systemLanguage'

export type MemberALanguage = ReturnType<typeof useSystemLanguage>

function isMemberALanguage(value: unknown): value is MemberALanguage {
  return value === 'en' || value === 'zh-CN' || value === 'zh-TW'
}

/**
 * Language bridge for the Agent 1/2 dashboard.
 *
 * The dashboard runs in its own Vite entry (agent12.html), usually inside the
 * main CURisk shell. The shell passes `lang` in the URL and keeps it current
 * with postMessage so switching the system language never reloads this app.
 */
export function useMemberALanguageBridge() {
  useEffect(() => {
    try {
      const fromUrl = new URLSearchParams(window.location.search).get('lang')
      if (isMemberALanguage(fromUrl) && fromUrl !== getSystemLanguage()) {
        setSystemLanguage(fromUrl)
      }
    } catch {
      // URL parsing is optional; localStorage still provides the current language.
    }

    const onMessage = (event: MessageEvent) => {
      if (event.origin !== window.location.origin) return
      const data = event.data as { type?: string; language?: unknown } | null
      if (data?.type !== 'curisk:language' || !isMemberALanguage(data.language)) return
      if (data.language !== getSystemLanguage()) setSystemLanguage(data.language)
    }

    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [])
}

export function useMemberATranslate() {
  return useSystemTranslate()
}

export function memberATranslate(key: string, vars?: Record<string, string | number>) {
  return systemTranslate(getSystemLanguage(), key, vars)
}

/**
 * Resolve a key immediately for non-React helpers. Callers re-render when the
 * system language changes, so label lookup stays in sync without a second
 * language store.
 */
export { useSystemLanguage as useMemberALanguage }
