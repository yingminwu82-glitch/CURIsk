# A6-02 — Similar Alert Detection: Similarity Model

**Target:** Agent 6 → Module 04 (Risk Prioritisation & Early Warning)
**Service:** `backend/app/agents/agent6/services/similarity.py`
**Endpoint:** `GET /api/agent6/alerts/{alert_id}/similar`

This document defines the deterministic matching signals, reference validation, match classification,
correlation explanations, ordering, deduplication, enterprise isolation, graph construction and
performance/caching decisions. A6-02 identifies and explains related alerts only — it does **not**
cluster alerts, merge alerts or create investigation cases.

---

## 1. Open-source inspiration and clean-room boundary

Conceptual inspiration came from the DFIR-IRIS research recorded in
`docs/agent6/open_source_research/` (SOURCE_CODE_ANALYSIS.md §2.3, FEATURE_MAPPING.md IR-3/IR-4,
INTEGRATION_PROPOSAL.md §2.3). IRIS backend is LGPL-3.0 and its frontend is AGPL-3.0; therefore
**no IRIS code, schema, query, template or frontend component was copied, imported, linked or
vendored**. Agent 6 independently re-implemented the concepts in Python/FastAPI/SQLAlchemy and
React/SVG:

| IRIS concept (studied) | IRIS source location | CURisk A6-02 clean-room adaptation |
| --- | --- | --- |
| `AlertSimilarity` typed similarity rows (alert ↔ similar alert + similarity type + matching reference) | `iris-backend/source/app/models/alerts.py::AlertSimilarity` (L160) | Not persisted; computed on read as `related_alerts[].matching_signals`, `correlation_reasons[].references` and `shared_references` from existing Agent 6 alert fields. No new table or schema change. |
| `SimilarAlertsCache` denormalised lookup cache / `cache_similar_alert` | `models/alerts.py::SimilarAlertsCache` (L124); `datamgmt/alerts/alerts_db.py::cache_similar_alert` (L1566) | Deliberately **not** recreated: evaluation showed on-demand matching over same-enterprise alerts is cheap and avoids schema changes/staleness. See §8. |
| `register_related_alerts` (same-customer, exclude self, typed matches by title / shared asset / shared IOC) | `datamgmt/alerts/alerts_db.py::register_related_alerts` (L1594–1630) | Same-enterprise scoping and self-exclusion are preserved as hard rules, but matching signals are mapped to Agent 6's real structured references (`linked_event_ids`, `linked_evidence_ids`, `linked_facility_ids`, `impact_id`/`assessment_snapshot_id`, trigger `rule_id`). IRIS title/IOC/asset text matches are not applicable to Agent 6 and were not reproduced. |
| `_build_related_alerts_graph` / `alerts_get_related` (nodes + edges payload built from related alerts and shared indicators) | `business/alerts.py::_build_related_alerts_graph` (L348), `alerts_get_related` (L429) | Backend builds `{nodes, edges}` from the returned related alerts; every edge is derived from an actual correlation reason with real shared references. Frontend renders it as a lightweight SVG radial graph (no VisNetwork/graph dependency). |
| `alert_cluster_correlation_graph` (dedup nodes by key, edges connect alerts to shared records) | `business/alert_clusters.py::alert_cluster_correlation_graph` (L556–651) | The concept of deduplicating shared references and only drawing real edges is used. Cluster concepts are **not** implemented (A6-02 does not create or persist clusters). |
| IRIS frontend `AlertRelatedGraph` / `AlertClusterCorrelationGraph.svelte` | `iris-frontend-src/src/routes/(app)/alerts/components/AlertRelatedGraph`, `.../alert-clusters/[cluster_id]/AlertClusterCorrelationGraph.svelte` | Rebuilt from scratch in React + plain SVG (`SimilarAlertGraph.tsx`, `SimilarAlertIntelligence.tsx`); no Svelte/AGPL code copied. |

---

## 2. Common pair rules (hard invariants)

For source alert **S** (requested `alert_id`) and candidate alert **C**:

1. **Same enterprise only.** `C.entity_id` must be non-empty and exactly equal to `S.entity_id`.
   Cross-enterprise pairs are never evaluated and never returned, even if they share an event,
   evidence, facility, impact or trigger-rule ID.
2. **Self excluded.** `C.alert_id != S.alert_id`; duplicates are removed by `alert_id`.
3. **Existing records only.** A shared reference only produces a signal if the referenced record
   exists and satisfies the enterprise scope (§3). Missing, empty, null or unresolved references
   never create a relationship.
4. **Structured references only.** No title/text similarity, no embeddings/LLM, no numeric score.
5. **No causal claims.** Reasons describe shared records in neutral language; they never state or
   imply that one alert caused another.
6. **Read-only.** The service only executes SELECT queries; it never creates, updates or deletes
   alert/event/case rows and never touches Agent 5 business data.
7. **Deterministic.** Identical stored data always produces identical signals, reasons, counts,
   ordering and graph payload.

Alert status (open/resolved/closed) does not exclude an alert from being related; historical
similarity is preserved.

---

## 3. Matching signals

Signal codes are canonical and ordered as listed below for `matching_signals`,
`correlation_reasons` and graph edges.

| # | Signal code | Meaning | Agent 6 alert fields compared | Validation against existing records (read-only) | Classification |
| --- | --- | --- | --- | --- | --- |
| 1 | `EVENT_MATCH` | Both alerts reference one or more of the same corporate risk events | `linked_event_ids` (non-empty strings, deduplicated & sorted) | `corporate_risk_events.event_id` must exist with `entity_id = S.entity_id` | Direct / STRONG |
| 2 | `EVIDENCE_MATCH` | Both alerts rely on one or more of the same evidence records | `linked_evidence_ids` | `corporate_evidence.evidence_id` must exist and its event (`corporate_evidence.event_id → corporate_risk_events.event_id`) must belong to `S.entity_id` | Direct / STRONG |
| 3 | `FACILITY_MATCH` | Both alerts concern one or more of the same banking facilities | `linked_facility_ids` | `a6_credit_facilities.facility_id` must exist with `entity_id = S.entity_id` | Direct / STRONG |
| 4 | `SAME_IMPACT` | Both alerts reference the same Agent 6 impact assessment record and/or the same assessment snapshot | `impact_id`, `assessment_snapshot_id` | `a6_impact_assessments.impact_id` must exist with `entity_id = S.entity_id`; `corporate_assessment_snapshots.snapshot_id` must exist with `entity_id = S.entity_id` | Direct / STRONG |
| 5 | `SAME_TRIGGER_RULE` | Both alerts were generated by the same alert trigger rule | `trigger_rules[*].rule_id` (non-empty strings, deduplicated & sorted) | `a6_alert_rules.rule_id` must exist | Direct / MODERATE |
| 6 | `SAME_ENTERPRISE` | Both alerts concern the same enterprise — supporting context only | `entity_id` | Equality and non-empty (enforced before matching) | Contextual only (never counts as a shared reference) |

Notes:

- `SAME_IMPACT` produces a single reason whose `references` include each shared
  `{"ref_type":"IMPACT","ref_id":...}` and/or
  `{"ref_type":"ASSESSMENT_SNAPSHOT","ref_id":...}` entry. If both are shared, both are recorded.
- `SAME_TRIGGER_RULE` matches on actual `rule_id` identifiers only; `rule_type` alone is not an
  identifier and does not create a match.
- `SAME_ENTERPRISE` is always recorded as a contextual reason for same-enterprise pairs (it is
  traceable to the enterprise ID). It is never counted in `shared_reference_count` and never makes
  a pair STRONG or MODERATE by itself.
- Validation is batched: only shared IDs across the candidate set are queried once per reference
  type (at most six small `IN` queries; skipped when there are no shared IDs).

---

## 4. Deduplication and counts

- Every reference list from a stored JSON column is normalised via
  `sorted({str(v).strip() for v in values if non-empty})`; duplicates, blanks and `None` are removed.
- `matching_signals`: list of signal codes in canonical order (no duplicates — one per signal type).
- `matching_signal_count = len(matching_signals)` (includes `SAME_ENTERPRISE` when present).
- `direct_signal_count` = number of matching signals excluding `SAME_ENTERPRISE`.
- `shared_reference_count` = sum of `reference_count` over direct reasons = number of distinct
  `(ref_type, ref_id)` references shared across event, evidence, facility, impact/snapshot and
  trigger rule signals. `SAME_ENTERPRISE` is excluded. The same ID repeated within a field is
  counted once; the same string in two different reference types (e.g. an event and a facility)
  is two distinct references.
- `shared_references`: grouped lists `event_ids`, `evidence_ids`, `facility_ids`, `impact_ids`,
  `assessment_snapshot_ids`, `trigger_rule_ids` (sorted, deduplicated; unresolved references are
  absent).
- Candidate results are deduplicated by `alert_id` before sorting.

---

## 5. Match classification (transparent, no opaque score)

`match_classification` is derived from the validated direct signals:

| Classification | Condition |
| --- | --- |
| `STRONG` | At least one of `EVENT_MATCH`, `EVIDENCE_MATCH`, `FACILITY_MATCH`, `SAME_IMPACT` |
| `MODERATE` | No STRONG signal, but `SAME_TRIGGER_RULE` is present |
| `CONTEXTUAL` | No direct signal; only `SAME_ENTERPRISE` is present (contextual-only match) |

Additional per-item flags: `direct_match = direct_signal_count > 0`,
`contextual_only = direct_signal_count == 0`.

There is **no numeric similarity score**. The API exposes the factual evidence
(`matching_signals`, `correlation_reasons`, references, counts) instead of an opaque weighting.

### Contextual-match filter

`include_contextual_matches` (query parameter, default `true`):

- `true` → contextual-only same-enterprise alerts are included (classified `CONTEXTUAL`).
- `false` → only alerts with at least one validated direct signal are returned. Direct matches
  still include their `SAME_ENTERPRISE` supporting reason.

---

## 6. Correlation reasons (explainability)

Each related alert returns `correlation_reasons`: one reason per matching signal, in canonical
order. A reason has:

```json
{
  "signal": "EVENT_MATCH",
  "classification": "DIRECT",
  "references": [{"ref_type": "EVENT", "ref_id": "hi-evt-1"}],
  "reference_count": 1,
  "message": "Both alerts reference shared risk event(s): hi-evt-1."
}
```

- `classification` is `DIRECT` for shared structured references (event, evidence, facility,
  impact/snapshot, trigger rule) and `CONTEXTUAL` for `SAME_ENTERPRISE`.
- Every reason has at least one reference (`reference_count >= 1`) that is traceable to actual
  stored records; reasons cannot exist with empty references.
- `SAME_ENTERPRISE` reason message: *"Both alerts concern the same enterprise (…) — contextual
  information only, not a direct shared-reference match."* It never implies evidence similarity or
  causation.
- Backend `message` strings are neutral English audit text. The React UI does **not** display them
  directly; it renders localized templates from `signal` + `references` (`similarityMeta.ts`).
- No reason uses causal language.

---

## 7. Ordering and result limits

### Deterministic ordering

Related alerts are sorted by this immutable key:

1. `match_classification` rank: `STRONG (0)` → `MODERATE (1)` → `CONTEXTUAL (2)`
2. `shared_reference_count` descending
3. `direct_signal_count` descending
4. candidate `created_at` descending (UTC; missing/invalid treated as 0)
5. `alert_id` ascending (lexicographic tie-break)

Graph nodes are ordered source first, then the same related-alert order; edges are emitted per
related alert in `correlation_reasons` order.

### Limits

- `limit` query parameter: integer `1..200`, default `50`. `0`, negatives, `> 200`, booleans and
  non-integers are rejected (422).
- `total` = number of related alerts before truncation; `returned = len(related_alerts)`;
  `truncated = total > returned`.
- `related_alerts` and `graph` both contain only the returned (limited) alerts; `graph` never
  includes edges/nodes for truncated-away alerts. `classification_counts` and `signal_counts`
  describe the returned `related_alerts`.
- The frontend additionally pages the graph display to 8 related nodes at a time with an explicit
  "Show more in graph" button and "Showing X of Y related alert(s) in the graph." text. The full
  returned related list remains visible.

---

## 8. Relationship graph payload

`graph` is built from the returned related alerts (never from decorative or inferred links):

```json
{
  "nodes": [
    {"id": "alert:<id>", "node_type": "ALERT", "alert_id": "...", "role": "SOURCE", "title": "...",
     "severity": "CRITICAL", "status": "NEW", "priority": "P1", "priority_label": "IMMEDIATE",
     "impact_level": "CRITICAL", "created_at": "...", "entity_id": "..."},
    {"id": "alert:<id>", "node_type": "ALERT", "alert_id": "...", "role": "RELATED", "...": "...",
     "match_classification": "STRONG", "matching_signals": ["EVENT_MATCH", "SAME_ENTERPRISE"], "shared_reference_count": 1}
  ],
  "edges": [
    {"id": "alert:<src>->alert:<dst>:EVENT_MATCH", "source": "alert:<src>", "target": "alert:<dst>",
     "source_alert_id": "<src>", "target_alert_id": "<dst>", "signal": "EVENT_MATCH",
     "classification": "DIRECT", "is_contextual": false,
     "references": [{"ref_type": "EVENT", "ref_id": "..."}], "reference_count": 1}
  ],
  "node_count": 2, "edge_count": 2, "signal_edge_counts": {"EVENT_MATCH": 1, "SAME_ENTERPRISE": 1},
  "basis": "..."
}
```

- One edge per matching signal per related alert (a pair with 6 signals has 6 edges, visually
  offset on the SVG canvas and styled by signal).
- Every edge carries the real references and `is_contextual`; there is no edge without a
  corresponding correlation reason.
- The frontend colors edges by signal, uses dashed lines for contextual/trigger-rule signals,
  and exposes the signal + references in native SVG `<title>` tooltips.

---

## 9. Performance and cache decision

### Query pattern

1. One `SELECT` for the source alert by unique `alert_id`.
2. One `SELECT` of same-enterprise alerts, excluding the source, ordered by primary key
   (`a6_alerts.entity_id` is an indexed column).
3. One batched validation query per reference type that has shared IDs (≤ 6 small `IN` queries).
4. In-memory set intersections and sorting; no per-candidate queries (no N+1).

Complexity is O(n) in the number of alerts belonging to the source enterprise for intersection/
matching and sorting; matching is cheap relative to the indexed query. The service does not scan
alerts of other enterprises.

### Cache decision (IRIS `SimilarAlertsCache` not recreated)

- **Decision:** no persistent cache table and no in-memory cache; matching is computed on demand
  per request (`cache: {"used": false, "strategy": "ON_DEMAND"}`).
- **Why:** the similarity computation is a single indexed same-enterprise alert query plus a few
  batched `IN` lookups; at current Agent 6 data volumes this is inexpensive. Recreating IRIS's
  `SimilarAlertsCache`/`AlertSimilarity` would require a new database table (explicitly avoided)
  and would need invalidation whenever alert references, statuses or referenced records change.
- **Invalidation behaviour:** because nothing is cached, every response is derived from the
  current stored records; any alert edit/transition or referenced-record change is reflected on
  the next request. There is no stale cache to invalidate and no cache-facing enterprise leak.

If alert volume per enterprise grows substantially, a bounded, versioned application cache or an
additive similarity table could be evaluated separately; that is explicitly out of A6-02 scope.

---

## 10. Known limitations

- Matching is limited to the structured references above; no free-text/title similarity, no
  semantic embeddings and no LLM (intentional).
- References that no longer resolve to existing records (deleted events/evidence/facilities/
  impacts/snapshots/rules) do not create matches; historical similarity may therefore decrease
  after deletions.
- Trigger-rule matching uses `rule_id` only; two different rules with the same `rule_type` are not
  treated as the same trigger rule.
- Same enterprise alone is contextual; the UI defaults to including contextual matches (toggle
  "Contextual matches") so a source alert can list every other alert of the enterprise as
  contextual-only. Users can switch to direct matches only.
- All statuses are included (including resolved/closed alerts); there is no recency/time-window
  filter in A6-02.
- Each request loads all alerts of the source enterprise to guarantee completeness; result size
  is bounded by `limit` (max 200), but candidate scan size is not bounded by `limit`.
- The frontend graph pages nodes in groups of 8; edges for hidden-page nodes are not rendered
  until "Show more in graph" is used.
- A6-02 does not create persistent clusters, does not merge alerts and does not create or link
  investigation cases.

---

## 11. Deferred / explicitly out of scope

- Alert clustering, cluster rules, cluster management, cluster-to-case escalation, automatic
  investigation-case creation or changes to Module 06.
- Dashboard redesign (Module 07) and entity-relationship graph in Module 01.
- Impact propagation engine (Module 02) and scenario analysis (Module 03).
- AI-based semantic similarity or any new LLM provider.
