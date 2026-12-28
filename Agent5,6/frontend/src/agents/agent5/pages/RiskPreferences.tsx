import { CircleAlert, LoaderCircle, ShieldCheck } from 'lucide-react'
import { DIMENSIONS } from './shared'
import { useTranslation } from '../i18n/useTranslation'

export default function RiskPreferences({ weights, setWeights, weightTotal, weightValid, preview, busy }: {
  weights: Record<string, number>
  setWeights: (w: Record<string, number>) => void
  weightTotal: number
  weightValid: boolean
  preview: () => void
  busy: boolean
}) {
  const { t } = useTranslation()
  return (
    <div className="corp-module">
      <div className="welcome-row"><div><h2>{t("Risk Preferences")}</h2><p>{t("Configure the six dimension weights used in the weighted score.")}</p></div></div>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Dimension weights")}</h3><p>{t("Weights must total 100%. They do not change dimension scores.")}</p></div><span className={weightValid ? 'weight-ok' : 'weight-bad'}>{weightTotal.toFixed(1)}%</span></div>
        <div className="weight-sliders">
          {DIMENSIONS.map((d) => (
            <label className="slider-row" key={d.id}>
              <span className="slider-label"><b>{t(d.full)}</b></span>
              <input type="range" min="0" max="100" step="0.5" value={weights[d.id]} onChange={(e) => setWeights({ ...weights, [d.id]: Number(e.target.value) })} />
              <span className="slider-value">{weights[d.id].toFixed(1)}%</span>
            </label>
          ))}
        </div>
        <div className="ev-note">{t("Re-assess calls")}{' '}<code>{t("POST /entities/{id}/assess")}</code>{t(", which creates a new assessment and snapshot. It is not a side-effect-free preview.")}</div>
        <div className="editor-footer">
          <span>{weightValid ? <><ShieldCheck size={15} />{' '}{t("Weights total 100% — ready to re-assess")}</> : <><CircleAlert size={15} />{' '}{t("Weights must total 100%")}</>}</span>
          <button className="primary-button" onClick={preview} disabled={!weightValid || busy}>{busy ? <LoaderCircle className="spin" size={15} /> : t('Re-assess with new weights')}</button>
        </div>
      </section>
    </div>
  )
}
