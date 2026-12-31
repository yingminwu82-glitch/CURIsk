import { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, HelpCircle, Languages, Search, ShieldCheck } from 'lucide-react'
import { LANGUAGES } from '../i18n'
import { useTranslation } from '../i18n/useTranslation'

export default function Header({ title, subtitle, onGuide }: { title: string; subtitle: string; onGuide?: () => void }) {
  const { t, language, setLanguage } = useTranslation()
  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])

  const currentLabel = LANGUAGES.find((l) => l.id === language)?.label ?? 'English'

  return <header className="topbar" data-tour="agent5-header">
    <div>
      <div className="breadcrumbs">{t('AGENT 5')} <span>/</span> {title.toUpperCase()}</div>
      <h1>{title}</h1>
      <p>{subtitle}</p>
    </div>
    <div className="top-actions">
      <div className="secure-badge"><ShieldCheck size={15} /> {t('Contract v1.0.0')}</div>
      <div className="lang-switcher" ref={wrapRef}>
        <button
          type="button"
          className={`lang-btn ${open ? 'open' : ''}`}
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-label={t('Language')}
          title={t('Language')}
          onClick={() => setOpen((v) => !v)}
          data-testid="language-switcher"
        >
          <Languages size={15} aria-hidden="true" />
          <span className="lang-btn-label" data-testid="language-current">{currentLabel}</span>
          <ChevronDown size={14} className="lang-chev" aria-hidden="true" />
        </button>
        {open && (
          <ul className="lang-menu" role="listbox" aria-label={t('Language')} data-testid="language-menu">
            {LANGUAGES.map((l) => (
              <li key={l.id} role="presentation">
                <button
                  type="button"
                  role="option"
                  aria-selected={language === l.id}
                  className={`lang-option ${language === l.id ? 'active' : ''}`}
                  data-testid={`language-option-${l.id}`}
                  onClick={() => { setLanguage(l.id); setOpen(false) }}
                >
                  <span>{l.label}</span>
                  {language === l.id && <Check size={14} className="lang-check" aria-hidden="true" />}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      {onGuide && (
        <button className="icon-button" aria-label={t('Guide')} title={t('Guide')} onClick={onGuide} data-testid="agent5-guide-button">
          <HelpCircle size={18} />
        </button>
      )}
      <button className="icon-button" aria-label={t('Search')}><Search size={18} /></button>
    </div>
  </header>
}
