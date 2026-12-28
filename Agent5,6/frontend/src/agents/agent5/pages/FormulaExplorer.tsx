import type { ExplanationBlock } from './explanation'
import { useTranslation } from '../i18n/useTranslation'

export default function FormulaExplorer({ block }: { block: ExplanationBlock }) {
  const { t } = useTranslation()
  return (
    <div className="formula-explorer">
      <div className="fx-head">
        <div><b>{block.metric}</b><span className="fx-value">{block.value}</span></div>
        <span className={`status-badge ${block.dataStatus.toLowerCase()}`}>{block.dataStatus}</span>
      </div>
      {block.formula && <div className="fx-formula"><span>{t("Formula")}</span><code>{block.formula}</code></div>}
      {block.steps && block.steps.length > 0 && (
        <ol className="fx-steps">{block.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
      )}
      <div className="fx-source"><span>{t("Source")}</span><code>{block.dataSource}</code></div>
      {block.codeReference && <div className="fx-source"><span>{t("Code")}</span><code>{block.codeReference}</code></div>}
      {block.limitations && block.limitations.length > 0 && (
        <div className="fx-limits"><span>{t("Limitations")}</span>{block.limitations.map((l, i) => <p key={i}>{l}</p>)}</div>
      )}
    </div>
  )
}
