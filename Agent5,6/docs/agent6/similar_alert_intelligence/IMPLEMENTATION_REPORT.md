# A6-02 — Similar Alert Detection & Relationship Intelligence: Implementation Report

**Project:** CURisk / FraudRadar-Agent5
**Target Agent:** Agent 6 (Impact & Alert)
**Target Module:** Module 04 — Risk Prioritisation & Early Warning
**Target Features:** Similar Alert Detection, Alert Correlation, Relationship Graph, Correlation Explainability
**Status:** Implemented and verified. A6-03, alert clustering and cluster-to-case escalation were **not** implemented.

---

## 1. Scope and isolation

Only Agent 6 Module 04 files, Agent 6-specific tests and Agent 6-specific documentation were
changed. No other module was redesigned; no new module was created; existing Module 04 behaviour,
routes and tables were preserved.

- Authorized scope used:
  - `backend/app/agents/agent6/`
  - `frontend/src/agents/agent6/`
  - Agent 6 tests (`backend/tests/test_agent6_similar.py`)
  - Agent 6 documentation (`docs/agent6/similar_alert_intelligence/`)
- **Shared Agent 6 file modified:** `frontend/src/agents/agent6/AlertDetailDrawer.tsx`.
  - Reason: A6-02 must integrate a related-alerts section into the existing alert detail drawer,
    and the drawer is shared by Module 04 and Module 07.
  - Change is strictly opt-in: three new optional props (`showSimilarAlerts = false`,
    `previousAlertId = null`, `onBackToAlert`) and a gated render of the new Module 04-specific
    component when `showSimilarAlerts` is true and the loaded alert matches the requested id.
  - Default `false` means Module 07 / any other caller renders exactly the previous sections and
    makes **no** `/similar` request. Existing drawer state, lifecycle actions, case creation,
    escalation, history and legacy related-alerts section are unchanged.
- No file outside Agent 6 was changed. No `.env` file was read or modified.

---

## 2. Implemented capabilities (A6-02)

### Feature A — Similar Alert Detection (backend)
New service `backend/app/agents/agent6/services/similarity.py`:

- Deterministic structured matching for one source alert against other alerts in the **same
  enterprise** (candidate query filtered by `a6_alerts.entity_id`, source excluded, duplicates
  removed).
- Matching signals: `EVENT_MATCH` (shared `linked_event_ids`), `EVIDENCE_MATCH` (shared
  `linked_evidence_ids`), `FACILITY_MATCH` (shared `linked_facility_ids`), `SAME_IMPACT`
  (same `impact_id` and/or `assessment_snapshot_id`), `SAME_TRIGGER_RULE` (shared
  `trigger_rules[*].rule_id`), `SAME_ENTERPRISE` (contextual only).
- Reference validation against existing records (read-only, batched): Agent 5
  `CorporateRiskEvent`, `Evidence` (via its event), `AssessmentSnapshot`; Agent 6
  `A6CreditFacility`, `A6ImpactAssessment`, `A6AlertRule`. Missing, empty, unresolved or
  cross-enterprise references never create relationships.
- Deduplicated sorted reference sets; `shared_reference_count` counts distinct
  `(ref_type, ref_id)` references across direct signals only; contextual enterprise is never
  counted as a shared reference.
- Transparent classification: `STRONG` (event/evidence/facility/impact shared), `MODERATE`
  (trigger rule only), `CONTEXTUAL` (same enterprise only). No numeric score, no LLM, no
  text/title similarity.
- Deterministic ordering: classification rank → shared reference count desc → direct signal count
  desc → created_at desc → alert_id asc.
- `limit` (default 50, max 200) with `total` / `returned` / `truncated` metadata;
  `include_contextual_matches` (default true) to exclude contextual-only matches.
- On-demand computation, no cache table (see `SIMILARITY_MODEL.md` §9).

### Feature B — Alert Correlation Intelligence / Explainability
- Each related alert exposes `matching_signals`, `correlation_reasons` (one per signal with
  `classification` DIRECT/CONTEXTUAL, typed `references`, `reference_count` and a neutral English
  audit `message`), `shared_references` grouped lists, `shared_reference_count`,
  `direct_signal_count`, `match_classification`, `direct_match`, `contextual_only`.
- Contextual `SAME_ENTERPRISE` is clearly distinguished from direct shared-reference reasons and
  never described as evidence similarity; messages contain no causal claims ("caused", "led to",
  etc.). Missing/unresolved references produce no reason.
- Frontend renders localized reason sentences from the structured reason (signal + references);
  raw English audit `message` is not shown.

### Feature C — Related Alerts API
- New read-only endpoint `GET /api/agent6/alerts/{alert_id}/similar` in
  `backend/app/agents/agent6/routes.py` (`get_similar_alerts`) delegating to
  `similarity.similar_alerts(...)` through the existing `_errors()` mapping.
- Query parameters `limit` and `include_contextual_matches`.
- Returns source alert reference, related alerts with signals/reasons/classification, truncation
  metadata, graph payload, counts, cache/basis metadata.
- 404 for missing source alert; 422 for invalid limit/boolean; empty result returns 200 with
  empty `related_alerts` and a source-only graph.
- Enterprise isolation is enforced in the query and re-checked in pair evaluation; no caller
  parameter can select another enterprise.
- Existing alert APIs are untouched and backward compatible.

### Feature D — Related Alerts Graph
- Backend builds deterministic `graph = {nodes, edges, node_count, edge_count,
  signal_edge_counts, basis}` from the returned related alerts: source node (`role: SOURCE`),
  related nodes (`role: RELATED`), one edge per real matching signal carrying references and
  `is_contextual`.
- Frontend new component `SimilarAlertGraph.tsx` renders a lightweight inline SVG radial graph
  (no new dependency): centre source alert, related alert nodes around it, signal-specific edge
  colors/dash styles, multi-signal edge offsets, edge/legend tooltips, severity-colored node
  strokes, node priority + truncated title labels, keyboard focus/Enter selection.
- Relationship-type legend acts as a client-side filter (show/hide signal edges; nodes with no
  visible edges are hidden; explicit filtered-empty note).
- Graph pages 8 related nodes at a time with `Show more in graph` and a "Showing X of Y" count;
  backend truncation shown explicitly when `limit` truncates (`a6-similar-truncated`).

### Feature E — Alert Detail Integration
- New Module 04-specific component `SimilarAlertIntelligence.tsx` renders "Related Alerts &
  Correlation Intelligence" inside the existing drawer when Module 04 opts in via
  `showSimilarAlerts`.
- Displays related count/classification counts, contextual toggle, graph, legend, node detail
  panel, related alert list cards (severity, status, priority, classification, shared reference
  count, created time, matching-signal chips, full localized reasons), loading/error/empty/
  truncated states, retry and read-only disclaimer.
- Clicking a node/edge/list item inspects details and reasons; `Open alert detail` navigates to
  the related alert using the existing `onSelectAlert` flow; `PrioritisationPage` maintains a
  navigation stack and shows `Back to alert {id}` to return to the original alert.
- Stale-data prevention: section hidden until drawer alert matches requested id; keyed by
  `alertId`; results accepted only when source alert id and contextual mode match current props;
  selection/page/filters reset on alert or mode change.
- Existing drawer operations do not wait on the similar request; similar errors are contained in
  the section.

### Feature F — Performance, Data Integrity, Caching
- One indexed same-enterprise candidate query (`a6_alerts.entity_id` indexed), source excluded.
- Batched reference validation (≤ 6 `IN` queries using only shared IDs), no N+1 queries.
- In-memory set intersection, dedup and sort; O(n) over same-enterprise alerts.
- No database schema changes, no new tables, no writes from the similarity service.
- No persistent/in-memory cache: recomputed on demand per request; stale results are impossible;
  caching decision and future options documented in `SIMILARITY_MODEL.md` §9.

---

## 3. Existing Agent 6 functionality reused (not reimplemented)

- `A6Alert` model and existing alert fields (`linked_event_ids`, `linked_evidence_ids`,
  `linked_facility_ids`, `impact_id`, `assessment_snapshot_id`, `trigger_rules`, `entity_id`,
  titles/severity/status/priority/created_at). No new alert columns.
- Existing Agent 6 `alerts` constants (`PRIORITY_LABELS`) and `core` helpers (`iso`,
  `entity_label`, `data_nature`, `now_utc`).
- Existing Agent 6 alert detail/list/history/lifecycle/case endpoints and the existing
  `AlertDetailDrawer` (with the small opt-in described above).
- Existing Module 04 `PrioritisationPage` layout, alert table, filters, evaluation, rule table and
  existing legacy related-alerts section.
- Existing Agent 6 i18n context/dictionaries and persistence key `curisk_agent6_language`.
- Existing read-only Agent 5 models (`CorporateRiskEvent`, `Evidence`, `AssessmentSnapshot`).

---

## 4. Files changed

### Backend

| File | Change | Purpose |
| --- | --- | --- |
| `backend/app/agents/agent6/services/similarity.py` | **New** | Deterministic matching, reference validation, classification, reasons, ordering, limit, graph payload |
| `backend/app/agents/agent6/routes.py` | Modified | Added `GET /api/agent6/alerts/{alert_id}/similar` (`get_similar_alerts`) and similarity service import |
| `backend/tests/test_agent6_similar.py` | **New** | 16 focused backend tests (signals, isolation, validation, grading, ordering, limits, errors, read-only, compatibility) |

### Frontend (Agent 6 only)

| File | Change | Purpose |
| --- | --- | --- |
| `frontend/src/agents/agent6/SimilarAlertIntelligence.tsx` | **New** | Module 04 drawer section: controls, states, graph wrapper, legend/filter, node details, related list, disclaimers |
| `frontend/src/agents/agent6/SimilarAlertGraph.tsx` | **New** | Lightweight SVG radial relationship graph (nodes, edges, labels, tooltips, keyboard interaction) |
| `frontend/src/agents/agent6/similarityMeta.ts` | **New** | Signal metadata/colors/labels, classification labels, localized reason text builder |
| `frontend/src/agents/agent6/agent6-similarity.css` | **New** | Scoped `.a6-sim-*` dark-theme and responsive styles |
| `frontend/src/agents/agent6/AlertDetailDrawer.tsx` | Modified (shared, opt-in) | Added optional `showSimilarAlerts` (default false), `previousAlertId`, `onBackToAlert`; gated render of similar section keyed by alertId |
| `frontend/src/agents/agent6/PrioritisationPage.tsx` | Modified | Opts the drawer into similar alerts; adds alert navigation stack for related-alert navigation and back-to-original |
| `frontend/src/agents/agent6/types/agent6.ts` | Modified | Additive A6-02 TypeScript interfaces (`A6SimilarAlert`, `A6CorrelationReason`, `A6RelationshipGraph`, `A6SimilarAlertsResponse`, …) |
| `frontend/src/agents/agent6/services/agent6Api.ts` | Modified | Added `similarAlerts(alertId, { limit, includeContextual })` client method |
| `frontend/src/agents/agent6/i18n/zh-CN.ts` | Modified | 53 new A6-02 translation keys (Simplified Chinese) |
| `frontend/src/agents/agent6/i18n/zh-TW.ts` | Modified | 53 new A6-02 translation keys (Traditional Chinese) |

### Documentation

| File | Purpose |
| --- | --- |
| `docs/agent6/similar_alert_intelligence/IMPLEMENTATION_REPORT.md` | This report |
| `docs/agent6/similar_alert_intelligence/SIMILARITY_MODEL.md` | Signal definitions, validation, classification, reasons, ordering, graph, cache/performance, limitations |
| `docs/agent6/similar_alert_intelligence/API_CHANGES.md` | New endpoint, parameters, response schema, errors, compatibility, data access |
| `docs/agent6/similar_alert_intelligence/VISUALIZATION_REPORT.md` | UI sections, graph design, interactions, i18n, states, screenshots |
| `docs/agent6/similar_alert_intelligence/TEST_REPORT.md` | Backend/frontend/Playwright/regression results and baseline failures |

No other project source files were modified. Build artefacts (`frontend/dist`,
`frontend/tsconfig.tsbuildinfo`) are generated by the normal build.

---

## 5. Open-source integration summary

IRIS was used strictly as a concept reference. Full mapping is in `SIMILARITY_MODEL.md` §1.
Key studied references: `models/alerts.py::AlertSimilarity` / `SimilarAlertsCache`,
`datamgmt/alerts/alerts_db.py::cache_similar_alert` / `register_related_alerts`,
`business/alerts.py::_build_related_alerts_graph` / `alerts_get_related`,
`business/alert_clusters.py::alert_cluster_correlation_graph`, and IRIS frontend
`AlertRelatedGraph` / `AlertClusterCorrelationGraph.svelte`. CURisk implementation is clean-room:
no IRIS code imported/copied; no new runtime dependency; no cluster logic implemented.

---

## 6. Known limitations

- Structured-reference matching only (no title/text/semantic similarity) as required.
- Deleted/unresolved referenced records are not matched; historical similarity can decrease after
  deletions.
- Same-enterprise contextual matches can be numerous; users can turn them off with the toggle,
  and the graph pages nodes 8 at a time.
- No recency window/status filter in A6-02; all alerts of the enterprise (any status) are
  considered.
- Candidate scan loads all alerts of the source enterprise (result size capped by `limit`).
- Graph node limit paging affects display only; the related list shows all returned alerts.

## 7. Deferred functionality (not implemented, not claimed)

- A6-03+; alert clustering (creation, rules, management), cluster-to-case escalation, automatic
  investigation case creation, any change to Module 06.
- Enterprise-entity relationship graph (Module 01), impact propagation engine (Module 02),
  scenario changes (Module 03), dashboard redesign (Module 07).
- AI/LLM-based semantic alert similarity or new provider integration.
- Persistent similarity/cache tables or background recomputation.

## 8. Protection confirmation

- Agent 1, Agent 2, Agent 3, Agent 4 were **not modified**.
- Agent 5 (backend, frontend, models, services, schemas, risk scores/levels/evidence
  confidence/assessment logic/events/DB records and API contract) was **not modified**; only
  read-only SELECTs on existing Agent 5 models are used for reference validation.
- Orchestrator was **not modified**.
- Main Dashboard was **not modified**.
- Shared infrastructure outside Agent 6 (`backend/app/shared/`, `backend/app/main.py`,
  `backend/app/api/`, `backend/app/models/`, `backend/app/services/`, frontend `src/shared/`,
  `src/pages/`, etc.) was **not modified**.
- Agent 6 Modules 01, 02, 03, 05, 06 and 07 source files were **not modified**; the only shared
  Agent 6 file touched is `AlertDetailDrawer.tsx` with opt-in default-off props, explicitly
  disclosed in §1.
- `transaction_fraud_v1` was **not modified**.
- No `.env` file was read, displayed, copied, moved or modified.
- Production database `backend/fraud_radar.db` was not modified (SHA-256 prefix
  `017df9e695452062`, size 4,104,192 bytes before and after). Write-capable verification used a
  disposable copy that was deleted after testing.
