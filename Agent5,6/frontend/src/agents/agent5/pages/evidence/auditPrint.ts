import type { AuditTrail } from '../../../../shared/types'
import { getRuntimeLanguage, tStatic as tt } from '../../i18n/runtime'

function esc(s: unknown): string {
  return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

/** Build a printable audit-trail report (the browser print dialog saves it as PDF; no PDF dependency). */
export function buildAuditTrailHtml(data: AuditTrail): string {
  const legacy = data.context_status === 'LEGACY_CONTEXT_UNAVAILABLE'
  const rows = (items: unknown[][]) => items.map((cells) => `<tr>${cells.map((c) => `<td>${c ?? '—'}</td>`).join('')}</tr>`).join('')
  const ev = data.evidence_included.map((e) => ([
    `<code>${esc(e.evidence_id)}</code>`, `<code>${esc(e.event_id ?? '')}</code>`,
    e.status_at_assessment ? esc(e.status_at_assessment) : `<b>${tt('NOT RECORDED')}</b>`,
    e.role_at_assessment ? esc(e.role_at_assessment) : tt('not available'), esc(e.presence_basis),
    esc(e.source_name ?? ''), esc(e.published_at ?? ''), esc(e.collected_at ?? ''),
    ...(legacy ? [`<i>${esc(e.current_recorded_status ?? '—')} (${tt('reference only — not the historical status')})</i>`] : []),
  ]))
  const evHead = `<tr><th>${tt('Evidence')}</th><th>${tt('Event')}</th><th>${tt('Status at assessment')}</th><th>${tt('Role at assessment')}</th><th>${tt('Presence basis')}</th><th>${tt('Source')}</th><th>${tt('Published')}</th><th>${tt('Collected')}</th>${legacy ? `<th>${tt('Current recorded status (reference only)')}</th>` : ''}</tr>`
  const evRows = data.events_included.map((e) => [`<code>${esc(e.event_id)}</code>`, esc(String(e.event_type ?? '').replace(/_/g, ' ')), esc(e.dimension_id ?? ''), esc(e.event_time ?? ''), esc(e.presence_basis), `<code>${esc(e.claim_id ?? '')}</code>`, esc(e.description ?? '')])
  return `<!DOCTYPE html><html lang="${getRuntimeLanguage()}"><head><meta charset="utf-8"><title>${tt('Assessment Audit Trail ·')} ${esc(data.assessment.snapshot_id)}</title>
<style>
body{font-family:Segoe UI,Arial,sans-serif;color:#1b2430;margin:28px;font-size:12px;line-height:1.45}
h1{font-size:20px;margin:0 0 4px}h2{font-size:14px;margin:22px 0 6px;border-bottom:1px solid #c9d3de;padding-bottom:3px}
.meta{color:#4b5a6b;margin-bottom:10px}.banner{padding:8px 10px;border-radius:6px;margin:10px 0;border:1px solid #c9d3de;background:#f4f7fa}
.banner.legacy{background:#fff4e0;border-color:#d9a441}.banner.recorded{background:#eaf7f1;border-color:#4aa585}
table{border-collapse:collapse;width:100%;margin:6px 0 12px}th,td{border:1px solid #c9d3de;padding:4px 6px;text-align:left;vertical-align:top;font-size:10.5px}
th{background:#eef2f6}code{font-family:Consolas,monospace;font-size:10px}ul{margin:4px 0 10px 18px;padding:0}
.kv{display:flex;gap:8px;margin:2px 0}.kv b{min-width:150px}.foot{margin-top:24px;color:#5b6a7b;font-size:10px;border-top:1px solid #c9d3de;padding-top:8px}
</style></head><body>
<h1>${tt('Assessment Evidence Audit Trail')}</h1>
<div class="meta">${tt('Entity')} <b>${esc(data.label)}</b> (${esc(data.entity_id)}) · ${tt('data nature')} <b>${esc(data.data_nature)}</b> · ${tt('snapshot')} <code>${esc(data.assessment.snapshot_id)}</code> · ${tt('risk score')} ${esc(data.assessment.risk_score ?? 'N/A')} (${esc(data.assessment.risk_level)}) · ${tt('generated')} ${esc(new Date().toLocaleString())}</div>
<div class="banner ${legacy ? 'legacy' : 'recorded'}"><b>${legacy ? tt('LEGACY / HISTORICAL CONTEXT UNAVAILABLE') : tt('RECORDED SNAPSHOT CONTEXT')}</b><br>${legacy ? tt('This assessment predates snapshot-context recording. Evidence status at assessment time was NOT recorded and is not inferred from the current rows.') : tt('This assessment has a recorded snapshot context: events and per-evidence statuses as they were at assessment time.')}</div>
<h2>${tt('Summary')}</h2>
<div class="kv"><b>${tt('Assessment time')}</b><span>${esc(data.assessment.created_at ?? '—')}</span></div>
<div class="kv"><b>${tt('Events included')}</b><span>${esc(data.summary.events_included)} (${tt('basis:')} ${esc(data.events_basis)})</span></div>
<div class="kv"><b>${tt('Evidence included')}</b><span>${esc(data.summary.evidence_included)} (${tt('basis:')} ${esc(data.evidence_state_basis)})</span></div>
<div class="kv"><b>${tt('Supporting / contradicting / pending')}</b><span>${data.summary.supporting_evidence === null ? tt('N/A (not recorded)') : `${data.summary.supporting_evidence} / ${data.summary.contradicting_evidence} / ${data.summary.pending_evidence}`}</span></div>
<div class="kv"><b>${tt('Not included')}</b><span>${esc(data.summary.events_not_included)} ${tt('event(s),')} ${esc(data.summary.evidence_not_included)} ${tt('evidence item(s)')}</span></div>
<h2>${tt('Evidence used at this assessment')}</h2>
<table><thead>${evHead}</thead><tbody>${rows(ev)}</tbody></table>
<h2>${tt('Events included')}</h2>
<table><thead><tr><th>${tt('Event')}</th><th>${tt('Type')}</th><th>${tt('Dimension (INFERRED)')}</th><th>${tt('Event time')}</th><th>${tt('Presence basis')}</th><th>${tt('Claim')}</th><th>${tt('Description')}</th></tr></thead><tbody>${rows(evRows)}</tbody></table>
<h2>${tt('Not included in this assessment')}</h2>
<ul>${data.events_not_included.map((e) => `<li><code>${esc(e.event_id)}</code> — ${esc(e.reason)}</li>`).join('') || `<li>${tt('None.')}</li>`}</ul>
<ul>${data.evidence_not_included.map((e) => `<li><code>${esc(e.evidence_id)}</code> — ${esc(e.reason)}</li>`).join('') || `<li>${tt('None.')}</li>`}</ul>
<h2>${tt('Derived relations')}</h2>
<table><thead><tr><th>${tt('Relation')}</th><th>${tt('Tier')}</th><th>${tt('Basis')}</th><th>${tt('Items')}</th></tr></thead><tbody>${rows(data.derived_relations.map((r) => [`<code>${esc(r.relation)}</code>`, esc(r.tier), esc(r.basis), esc(r.items.length)]))}</tbody></table>
<h2>${tt('Unavailable information at this assessment')}</h2>
<ul>${data.unavailable_information.map((u) => `<li>${esc(u)}</li>`).join('')}</ul>
<h2>${tt('Audit trail limitations')}</h2>
<ul>${data.limitations.map((u) => `<li>${esc(u)}</li>`).join('')}</ul>
<div class="foot">${tt('Generated by Agent 5 from recorded Assessment Snapshot / context data (Corporate Risk API Contract v1.0.0 unchanged). Use the browser print dialog to save this report as PDF. Risk-level thresholds remain PENDING_APPROVAL.')}</div>
</body></html>`
}

export function openAuditPdf(data: AuditTrail): void {
  const html = buildAuditTrailHtml(data)
  const w = window.open('', '_blank', 'width=1100,height=820')
  if (w) {
    w.document.open()
    w.document.write(html)
    w.document.close()
    w.focus()
    window.setTimeout(() => { try { w.print() } catch { /* printing unavailable */ } }, 450)
    return
  }
  // popup blocked: download a printable HTML report instead (open it and print to PDF)
  const blob = new Blob([html], { type: 'text/html;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `audit-trail-${data.assessment.snapshot_id}.html`
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
