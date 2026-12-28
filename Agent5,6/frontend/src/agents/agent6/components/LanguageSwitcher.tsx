import { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, Languages } from 'lucide-react'
import { A6_LANGUAGES, useA6 } from '../i18n'

/**
 * Agent 6 workspace language selector (English / 繁體中文 / 简体中文).
 * Switching updates the shared Agent 6 language context instantly — no reload, no state loss.
 * Persisted separately from Agent 5 under `curisk_agent6_language`.
 */
export default function LanguageSwitcher() {
  const { language, setLanguage, t } = useA6()
  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (event: MouseEvent) => { if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) setOpen(false) }
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])

  const current = A6_LANGUAGES.find((l) => l.id === language) ?? A6_LANGUAGES[0]

  return (
    <div className="a6-lang-switcher" ref={wrapRef}>
      <button
        type="button"
        className={`a6-lang-btn ${open ? 'open' : ''}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`${t('Language')}: ${current.label}`}
        title={t('Workspace language')}
        data-testid="a6-language-switcher"
        data-language={language}
        onClick={() => setOpen((v) => !v)}
      >
        <Languages size={13} />
        <span data-testid="a6-language-current">{current.label}</span>
        <ChevronDown size={12} />
      </button>
      {open && (
        <div className="a6-lang-menu" role="listbox" aria-label={t('Select language')} data-testid="a6-language-menu">
          {A6_LANGUAGES.map((l) => (
            <button
              key={l.id}
              type="button"
              role="option"
              aria-selected={l.id === language}
              className={`a6-lang-option ${l.id === language ? 'active' : ''}`}
              data-testid={`a6-language-option-${l.id}`}
              data-lang={l.id}
              onClick={() => { setLanguage(l.id); setOpen(false) }}
            >
              <span>{l.label}</span>
              {l.id === language && <Check size={13} className="a6-lang-check" aria-hidden="true" />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
