import type { LucideIcon } from 'lucide-react'
import { useA6 } from '../i18n'

export interface A6SubTab<T extends string = string> {
  id: T
  label: string
  icon?: LucideIcon
  description?: string
}

/** Module-level secondary navigation shared by Agent 6 Modules 01–03. */
export default function ModuleSubNav<T extends string>({ moduleId, tabs, active, onChange }: {
  moduleId: string
  tabs: readonly A6SubTab<T>[]
  active: T
  onChange: (id: T) => void
}) {
  const { t } = useA6()
  return (
    <nav className="a6-subnav" data-testid={`a6-subnav-${moduleId}`} aria-label={t('Module sections')}>
      {tabs.map((tab, idx) => {
        const Icon = tab.icon
        const isActive = tab.id === active
        return (
          <button
            key={tab.id}
            type="button"
            className={`a6-subnav-item ${isActive ? 'active' : ''}`}
            data-testid={`a6-subnav-${moduleId}-${tab.id}`}
            data-active={isActive ? 'true' : 'false'}
            aria-current={isActive ? 'page' : undefined}
            onClick={() => onChange(tab.id)}
            title={tab.description ? t(tab.description) : undefined}
          >
            <span className="a6-subnav-index">{String(idx + 1).padStart(2, '0')}</span>
            {Icon && <Icon size={14} strokeWidth={1.9} className="a6-subnav-icon" />}
            <span className="a6-subnav-label">{t(tab.label)}</span>
          </button>
        )
      })}
    </nav>
  )
}
