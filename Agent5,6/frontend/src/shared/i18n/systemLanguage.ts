import { useSyncExternalStore } from 'react'
import { isLanguage, translate, type Language } from '../../agents/agent5/i18n'

export type SystemLanguage = Language

export const SYSTEM_LANGUAGE_STORAGE_KEY = 'curisk.system.language'
const SYSTEM_LANGUAGE_EVENT = 'curisk:system-language-change'
const LEGACY_LANGUAGE_KEYS = ['curisk.agent5.language', 'curisk_agent6_language']
const listeners = new Set<() => void>()

function readLanguage(): SystemLanguage {
  try {
    const saved = window.localStorage.getItem(SYSTEM_LANGUAGE_STORAGE_KEY)
      ?? LEGACY_LANGUAGE_KEYS.map((key) => window.localStorage.getItem(key)).find(Boolean)
    return isLanguage(saved) ? saved : 'en'
  } catch {
    return 'en'
  }
}

let currentLanguage = readLanguage()

function notify() {
  listeners.forEach((listener) => listener())
}

if (typeof window !== 'undefined') {
  document.documentElement.lang = currentLanguage
  window.addEventListener(SYSTEM_LANGUAGE_EVENT, () => {
    currentLanguage = readLanguage()
    document.documentElement.lang = currentLanguage
    notify()
  })
  window.addEventListener('storage', (event) => {
    if (event.key !== SYSTEM_LANGUAGE_STORAGE_KEY && !LEGACY_LANGUAGE_KEYS.includes(event.key ?? '')) return
    currentLanguage = readLanguage()
    document.documentElement.lang = currentLanguage
    notify()
  })
}

export function getSystemLanguage(): SystemLanguage {
  return currentLanguage
}

export function setSystemLanguage(language: SystemLanguage) {
  currentLanguage = language
  try {
    window.localStorage.setItem(SYSTEM_LANGUAGE_STORAGE_KEY, language)
    for (const key of LEGACY_LANGUAGE_KEYS) window.localStorage.setItem(key, language)
  } catch {
    // Keep the current session usable when browser storage is unavailable.
  }
  document.documentElement.lang = language
  notify()
  window.dispatchEvent(new Event(SYSTEM_LANGUAGE_EVENT))
}

export function useSystemLanguage(): SystemLanguage {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    getSystemLanguage,
    () => 'en',
  )
}

export function systemTranslate(language: SystemLanguage, key: string): string {
  return translate(language, key)
}
