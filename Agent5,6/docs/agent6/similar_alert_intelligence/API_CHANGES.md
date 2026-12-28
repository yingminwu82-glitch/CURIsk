# A6-02 — API Changes

**Target:** Agent 6 → Module 04 (Risk Prioritisation & Early Warning)
**Change type:** additive, read-only endpoint. Existing endpoints, response fields, database
schema and Agent 5 contracts are unchanged.

---

## 1. New endpoint

```
GET /api/agent6/alerts/{alert_id}/similar
```

Returns deterministic related alerts and the relationship graph for the source alert. The source
alert is looked up by `alert_id`; a missing source alert returns **404**
(`{"detail": "alert not found: <id>"}`).

### Query parameters

| Parameter | Type | Default | Validation | Description |
| --- | --- | --- | --- | --- |
| `limit` | integer | `50` | `1..200`; non-integer / boolean / out-of-range → 422 | Maximum related alerts returned (deterministic top-N after ordering). `total` still reports the full pre-limit count. |
| `include_contextual_matches` | boolean | `true` | Invalid boolean → FastAPI 422 | `true`: include same-enterprise alerts with no direct shared signal as `CONTEXTUAL` matches. `false`: return only alerts with at least one validated direct matching signal (direct matches still carry the supporting `SAME_ENTERPRISE` reason). |

No other query parameters are accepted/needed. `entity_id` is **not** a parameter: enterprise
isolation is enforced from the source alert's own `entity_id`, so callers cannot request another
enterprise's alerts through this endpoint.

### Error responses

| Status | Cause |
| --- | --- |
| 200 | Success (including empty related set → `total: 0`, `related_alerts: []`, graph with only the source node) |
| 404 | Source alert does not exist |
| 422 | `limit` not an integer / `< 1` / `> 200`, invalid `include_contextual_matches`, or FastAPI query type validation failure |

### Read-only guarantee

The endpoint performs only SELECT queries. It does not create, update or delete any row; it does
not modify alert lifecycle status, references, `related_alert_ids`, cases or Agent 5 records.
Existing alert detail/list/history endpoints are unchanged (`related_alerts` / `related_alert_ids`
from the legacy correlation group remain as before; deterministic similarity is returned only by
this new endpoint).

---

## 2. Response structure

```json
{
  "source_alert_id": "a6alert-…",
  "source_alert": {
    "alert_id": "…",
    "alert_reference": "…",
    "entity_id": "HYPOTHETICAL-IMPACT-DEMO",
    "enterprise_id": "HYPOTHETICAL-IMPACT-DEMO",
    "entity_label": "Hypothetical Impact Demo Co",
    "title": "…",
    "severity": "CRITICAL",
    "priority": "P1",
    "priority_label": "IMMEDIATE",
    "urgency": "IMMEDIATE",
    "status": "NEW",
    "impact_level": "CRITICAL",
    "created_at": "2026-12-26T12:00:00+00:00",
    "data_nature": "HYPOTHETICAL"
  },
  "entity_id": "HYPOTHETICAL-IMPACT-DEMO",
  "entity_label": "Hypothetical Impact Demo Co",
  "generated_at": "2026-12-26T12:34:56+00:00",
  "limit": 50,
  "include_contextual_matches": true,
  "total": 9,
  "returned": 9,
  "truncated": false,
  "related_alerts": [
    {
      "alert_id": "sim-strong",
      "alert_reference": "sim-strong",
      "entity_id": "HYPOTHETICAL-IMPACT-DEMO",
      "enterprise_id": "HYPOTHETICAL-IMPACT-DEMO",
      "title": "…",
      "severity": "HIGH",
      "priority": "P2",
      "priority_label": "HIGH",
      "urgency": "SOON",
      "status": "ACKNOWLEDGED",
      "impact_level": "HIGH",
      "created_at": "2026-12-26T10:00:00+00:00",
      "matching_signals": ["EVENT_MATCH", "EVIDENCE_MATCH", "FACILITY_MATCH", "SAME_IMPACT", "SAME_TRIGGER_RULE", "SAME_ENTERPRISE"],
      "correlation_reasons": [
        {
          "signal": "EVENT_MATCH",
          "classification": "DIRECT",
          "references": [{"ref_type": "EVENT", "ref_id": "hi-evt-1"}, {"ref_type": "EVENT", "ref_id": "hi-evt-2"}],
          "reference_count": 2,
          "message": "Both alerts reference shared risk event(s): hi-evt-1, hi-evt-2."
        }
      ],
      "shared_reference_count": 6,
      "direct_signal_count": 5,
      "matching_signal_count": 6,
      "match_classification": "STRONG",
      "direct_match": true,
      "contextual_only": false,
      "shared_references": {
        "event_ids": ["hi-evt-1", "hi-evt-2"],
        "evidence_ids": ["hi-evid-1"],
        "facility_ids": ["a6fac-hypo-term1"],
        "impact_ids": ["impact-sim-shared"],
        "assessment_snapshot_ids": [],
        "trigger_rule_ids": ["a6-rule-impact-level"]
      }
    }
  ],
  "graph": {
    "nodes": [
      {"id": "alert:<source>", "node_type": "ALERT", "alert_id": "<source>", "role": "SOURCE", "title": "…",
       "severity": "CRITICAL", "status": "NEW", "priority": "P1", "priority_label": "IMMEDIATE",
       "impact_level": "CRITICAL", "created_at": "…", "entity_id": "…"},
      {"id": "alert:sim-strong", "node_type": "ALERT", "alert_id": "sim-strong", "role": "RELATED", "title": "…",
       "severity": "HIGH", "status": "ACKNOWLEDGED", "priority": "P2", "priority_label": "HIGH",
       "impact_level": "HIGH", "created_at": "…", "entity_id": "…",
       "match_classification": "STRONG", "matching_signals": ["EVENT_MATCH", "…"], "shared_reference_count": 6}
    ],
    "edges": [
      {"id": "alert:<source>->alert:sim-strong:EVENT_MATCH", "source": "alert:<source>", "target": "alert:sim-strong",
       "source_alert_id": "<source>", "target_alert_id": "sim-strong", "signal": "EVENT_MATCH",
       "classification": "DIRECT", "is_contextual": false,
       "references": [{"ref_type": "EVENT", "ref_id": "hi-evt-1"}, {"ref_type": "EVENT", "ref_id": "hi-evt-2"}],
       "reference_count": 2}
    ],
    "node_count": 2,
    "edge_count": 6,
    "signal_edge_counts": {"EVENT_MATCH": 1, "EVIDENCE_MATCH": 1, "FACILITY_MATCH": 1, "SAME_IMPACT": 1, "SAME_TRIGGER_RULE": 1, "SAME_ENTERPRISE": 1},
    "basis": "Graph nodes are the source alert and returned related alerts; every edge corresponds to a matching signal returned by the deterministic similarity engine. …"
  },
  "signal_counts": {"EVENT_MATCH": 1, "EVIDENCE_MATCH": 1, "FACILITY_MATCH": 1, "SAME_IMPACT": 1, "SAME_TRIGGER_RULE": 1, "SAME_ENTERPRISE": 1},
  "classification_counts": {"STRONG": 1, "MODERATE": 0, "CONTEXTUAL": 0},
  "cache": {
    "used": false,
    "strategy": "ON_DEMAND",
    "note": "Similarity is recomputed per request from stored alert records; no persistent cache table is used, so results cannot be stale after alert changes."
  },
  "basis": "Deterministic similarity computed on read from structured references stored on Agent 6 alert records within the same enterprise only …"
}
```

### Field notes

- `source_alert` / `related_alerts[*]` include both `entity_id` (Agent 6 convention) and
  `enterprise_id` (same value) plus `alert_reference` (same as `alert_id`) for clarity.
- `matching_signals` is an ordered list of signal codes
  (`EVENT_MATCH`, `EVIDENCE_MATCH`, `FACILITY_MATCH`, `SAME_IMPACT`, `SAME_TRIGGER_RULE`,
  `SAME_ENTERPRISE`). `correlation_reasons` has one entry per matching signal, with
  `classification` (`DIRECT`/`CONTEXTUAL`), typed `references`, `reference_count` and a neutral
  audit `message`.
- `match_classification` ∈ `STRONG | MODERATE | CONTEXTUAL`; `direct_match` / `contextual_only`
  flags; `shared_reference_count` excludes `SAME_ENTERPRISE`.
- `total` = related alerts before `limit`; `returned` = `len(related_alerts)`; `truncated` =
  `total > returned`. `graph`, `signal_counts` and `classification_counts` describe the returned
  related alerts only.
- `graph.edges[*]` exists only for an actual correlation reason; `is_contextual` marks
  `SAME_ENTERPRISE` edges.
- `cache` documents the on-demand/no-cache decision.
- Related-alert titles may contain user/record text; no extra sensitive fields (summary, notes,
  trigger subjects, evidence bodies, Agent 5 snapshots) are exposed by this endpoint.

---

## 3. Data access

Read-only queries against existing tables only — **no schema changes, no migrations, no new
tables**:

- Agent 6: `a6_alerts` (source + same-enterprise candidates), and validation lookups in
  `a6_credit_facilities`, `a6_impact_assessments`, `a6_alert_rules`.
- Agent 5 (existing read-only models, no modification): `corporate_risk_events`,
  `corporate_evidence`, `corporate_assessment_snapshots`.

Validation queries are enterprise-scoped: events, evidence (via their event), facilities,
impact assessments and assessment snapshots must exist and belong to the source alert's
`entity_id`; trigger rules must exist in `a6_alert_rules`. Reference IDs that do not resolve
are dropped from the matching result.

---

## 4. Compatibility

- No existing endpoint path, method, parameter, response field or status code changed.
- `GET /api/agent6/alerts/{alert_id}`, `/history`, `/transitions`, `/escalate`, `/alerts`,
  `/alert-rules` and all other Agent 6 routes are unchanged.
- The legacy `related_alerts` (from `related_alert_ids` / entity-wide active correlation group)
  on alert detail and the related-alerts list in the existing drawer section remain unchanged;
  A6-02 adds a separate deterministic endpoint and a separate Module 04 UI section.
- No Agent 5 endpoint, service, model, schema, contract or database row was modified.
- OpenAPI: the new GET route and its query parameters are added; existing schemas/routes are
  untouched (no schema renames/removals).
