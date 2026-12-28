# Wave 1C — MTTD Cross-Enterprise Event Isolation (INT-04)

**Date:** 2026-12-27
**Scope:** Agent 6 Module 07 — Operations Intelligence (`backend/app/agents/agent6/services/operations.py`, Module 07 tests, Module 07 docs only).
**Issue fixed:** INT-04 (MEDIUM, Potential Risk — `operations.load_linked_event_times` lacked an enterprise filter for linked Agent 5 risk events) from `docs/agent6/integration_audit/`.
**Approval:** Wave 1C prompt explicitly approved implementing INT-04. No other KPI or module was changed.

## 1. Original problem and root cause

- `load_linked_event_times(db, rows)` collected all `linked_event_ids` from the passed alerts and queried:
  `db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id.in_(sorted(ids)))` — no `entity_id` condition and no per-alert enterprise check.
- `compute_mttd` then used the returned `{event_id: event_time}` map without knowing which enterprise owned the event.
- Result (audit repro `audit_repro2_temp.py`): an alert of enterprise `E-MINE` whose `linked_event_ids` erroneously pointed at an event owned by `E-OTHER` produced a valid MTTD from the foreign event's timestamp instead of being treated as missing.
- Normal alert generation links same-enterprise events, so this was a Potential Risk requiring malformed/cross-enterprise reference data; the fix closes it at the Module 07 query layer.

## 2. Fix implemented (only `backend/app/agents/agent6/services/operations.py`)

1. **`_alert_entity(a)`** — normalises `alert.entity_id`; missing/blank enterprise is treated as absent.
2. **`load_linked_event_times(db, rows)`** — now:
   - builds requested `(entity_id, event_id)` pairs, skipping alerts with missing/blank enterprise;
   - queries `CorporateRiskEvent` with **both** `event_id IN (requested ids)` **and** `entity_id IN (requested entities)`;
   - only returns pairs whose `(event.entity_id, event.event_id)` exactly matches a requested `(alert.entity_id, event_id)`;
   - returns `{(entity_id, event_id): event_time | None}` so an event owned by another enterprise can never resolve for a different-enterprise alert even when the passed alert list mixes enterprises.
3. **`_linked_event_time(alert, eid, event_times)`** — resolves an alert's linked event time only when the alert has a (non-blank) enterprise: looks up `(alert.entity_id, event_id)` first. Plain `{event_id: time}` maps are still accepted for existing pure-helper callers/tests, but only when the alert has an enterprise; an alert with missing/blank enterprise always resolves nothing.
4. **`compute_mttd(rows, event_times)`** — formula and selection unchanged (earliest linked event time; negative durations invalid; missing when no valid timestamp; alert `created_at` source unchanged). Only resolution is enterprise-gated.
5. **`count_cross_enterprise_event_references(db, rows)`** — small read-only diagnostic helper counting alert→event references whose event row exists but belongs to a different enterprise (distinct `(alert_id, entity_id, event_id)` references; nonexistent events and alerts with missing enterprise are not counted here). Used only for diagnostic reporting.
6. **`_mttd_metric`** — adds additive metric field `cross_enterprise_event_reference_count`; updates `source_event_selection` to "earliest linked event_time among linked Agent 5 events of the alert's own enterprise" and basis/data-source text to mention same-enterprise scoping and excluded cross-enterprise references.
7. **`build_operations` data_quality notes** — MTTD note updated to state same-enterprise event use and cross-enterprise exclusion/count. No structure or KPI change.

No database tables/columns/indexes changed; no new dependencies; no new caches/batching; no frontend changes.

## 3. Cross-enterprise / missing / invalid handling

| Data situation | Result |
| --- | --- |
| Same-enterprise event, normal | Used in MTTD exactly as before (earliest same-enterprise time when several valid events). |
| Event does not exist (ghost ID) | Missing (existing rule, unchanged). |
| Linked ID list empty | Missing (existing rule, unchanged). |
| Event belongs to another enterprise | **Excluded**; alert has no valid same-enterprise linked event → counted as **missing** under the existing missing/invalid quality structure; reference additionally counted in `mttd_hours.cross_enterprise_event_reference_count`. It never produces a valid or negative duration. |
| Alert `entity_id` missing/blank | No event resolution (cannot bypass isolation); alert counted as missing. |
| Mixed: one same-enterprise + one foreign event | Only same-enterprise event used; no duplicate counting; foreign reference counted in `cross_enterprise_event_reference_count`. |
| Multiple same-enterprise valid events | Earliest `event_time` selected (unchanged); duplicates harmless. |
| Same-enterprise event with time after alert creation | Invalid (negative duration), unchanged. |

**Classification choice:** existing MTTD quality structure has only valid / invalid / missing. A cross-enterprise reference cannot be used, so the alert falls under the existing **missing** rule (no valid same-enterprise timestamp); to avoid silently ignoring the cause, an additive diagnostic count (`cross_enterprise_event_reference_count`) is reported on the MTTD metric. `invalid_count` semantics (negative duration) are unchanged. No data-quality redesign, no frontend change (existing quality UI continues to show missing/invalid/valid counts; the additive metric field is available via the existing `/overview` payload).

## 4. MTTD calculation semantics — preserved

- Formula: `alert.created_at − earliest valid linked same-enterprise CorporateRiskEvent.event_time` (UTC hours; mean over valid observations; rounded 2 dp) — unchanged.
- Sources: `A6Alert.created_at`, `A6Alert.linked_event_ids`, `A6Alert.entity_id` (new filter), `CorporateRiskEvent.event_time`, `CorporateRiskEvent.entity_id` (read-only, new filter).
- Earliest selection, missing/invalid classification, valid count, numerator/denominator (still null), eligible count, coverage computation, status rules (`OK` / `INSUFFICIENT_DATA` / `NOT_AVAILABLE`), period/UTC handling, future/duplicate exclusion — unchanged.
- Other KPIs (MTTR, acknowledgement time, FPR proxy, escalation rate, rolling 24h, daily volume, heatmap, lifecycle, distributions, insights) — formulas and inputs untouched; regression tests pass.

## 5. Limitations / notes

- Cross-enterprise references are surfaced only as an additive count on `mttd_hours`; there is no dedicated invalid reason code or UI badge (existing missing/invalid UI reused per scope guidance).
- Alerts with missing/blank enterprise are counted as missing and do not increment `cross_enterprise_event_reference_count` (no enterprise to compare against).
- No frontend change; existing A6-01 dashboard UI and API shape remain backward compatible (`cross_enterprise_event_reference_count` additive).
