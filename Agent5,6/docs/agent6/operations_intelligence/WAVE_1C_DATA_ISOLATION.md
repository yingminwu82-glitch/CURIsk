# Wave 1C — Data Isolation Notes (MTTD Linked Events)

## 1. Isolation rule

For every linked event reference used by Module 07 MTTD:

```
alert.entity_id (normalised, non-empty) == CorporateRiskEvent.entity_id
AND CorporateRiskEvent.event_id == linked event id
```

Enforcement points:

1. **Database query filter** in `operations.load_linked_event_times`:
   ```python
   CorporateRiskEvent.event_id.in_(requested_event_ids)
   AND CorporateRiskEvent.entity_id.in_(requested_entity_ids)
   ```
2. **Exact pair matching after query**: only `(event.entity_id, event.event_id)` pairs that were actually requested by a same-enterprise alert enter the returned map `{(entity_id, event_id): event_time}`.
3. **Per-alert resolution** in `compute_mttd` via `_linked_event_time`: an alert with missing/blank `entity_id` resolves nothing; tuple-keyed lookups are enterprise-scoped; legacy plain `event_id` keys are honoured only for alerts with an enterprise (pure-helper compatibility).
4. **Diagnostic separation**: `count_cross_enterprise_event_references` counts references whose event exists but belongs to another enterprise; these are excluded from MTTD and reported as `cross_enterprise_event_reference_count` on the MTTD metric.

## 2. Behaviour matrix (verified by tests)

| Alert entity | Event owner | Event exists | Outcome | Quality bucket | Cross count |
| --- | --- | --- | --- | --- | --- |
| E-DASH | E-DASH | yes | valid (or invalid if negative) | valid/invalid | 0 |
| E-DASH | E-OTHER | yes | not used | missing | +1 |
| E-DASH | n/a | no | not used | missing | 0 |
| E-DASH | n/a | linked id empty/absent | no event | missing | 0 |
| missing/blank | any | any | not used | missing | 0 |
| E-OTHER | E-OTHER | yes | valid/invalid normally | valid/invalid | 0 |
| E-DASH (mixed: same-enterprise + foreign) | both | yes | uses same-enterprise only | valid/invalid by own event; no double count | +1 for foreign ref |

## 3. Data not read across enterprises

For an enterprise-scoped dashboard request (`/overview?entity_id=...`), alerts are scoped to that enterprise; the linked-event query only requests that enterprise's entity id, so another enterprise's `CorporateRiskEvent` rows for a referenced id are filtered out in SQL and never returned to the Python layer. For direct service calls with mixed-enterprise alert lists (tests), pair-keyed resolution still prevents cross-use.

## 4. Read-only guarantee

- Module 07 only reads `CorporateRiskEvent.event_id`, `entity_id`, `event_time`; it does not modify Agent 5 models/services/tables; Agent 5 code was inspected read-only only.
- No new index, cache, table or column added.

## 5. Residual considerations

- The diagnostic count queries events by referenced event ids once per MTTD metric; this is a small read-only query alongside the existing linked-event lookup. No measurable impact expected at current data sizes; no additional optimization was added.
- A referenced event whose owning enterprise's data was deleted (`event_id` no longer exists) is indistinguishable from a generic missing event and is not counted as cross-enterprise.
