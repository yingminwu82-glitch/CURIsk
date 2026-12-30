# Backend API map for the front-end

This file is for the front-end engineer. All data is served by the backend; the
front-end should render it, not recompute it.

## Local service map

| Service | Local base URL |
|---|---|
| Agent 1 · Information Monitoring | `http://127.0.0.1:8101` |
| Agent 2 · Entity Intelligence | `http://127.0.0.1:8102` |
| Agent 3/4 · Event Detection & Evidence Verification | `http://127.0.0.1:8130` |
| Agent 5/6 + Orchestrator | `http://127.0.0.1:8000` |
| Integration Gateway | `http://127.0.0.1:8200` |

Public Vercel route equivalents:

- `/member-b/*` → Agent 3/4 service
- `/agent1/*`, `/agent2/*` → Agent 1/2 services
- `/api/*` → Agent 5/6 + Orchestrator
- `/gateway/*` → Integration Gateway

## Agent 3/4 read endpoints

These are the main endpoints for a B evidence page / evidence graph / claim
conflict view.

### `GET /events?entity_id=ENT-ABC`

Returns the persisted events for an entity:

```json
{
  "events": [
    {
      "event_id": "evt_...",
      "entity_id": "ENT-ABC",
      "event_title": "ABC Trading defaulted on HK$5 million loan, sources say",
      "event_type": "financial",
      "event_subtype": "financial_distress",
      "dimension_id": "financial_risk",
      "event_time": "2026-12-18",
      "event_severity": "critical",
      "event_status": "update",
      "document_ids": ["doc_..."],
      "timeline": []
    }
  ]
}
```

### `GET /events/{event_id}`

Returns the full event object.

### `GET /evidence/{event_id}`

Returns the verification result:

- `verification_status`: `verified | partially_supported | pending | contradicted`
- `independent_sources`
- `supporting_evidence` / `contradicting_evidence`
- `contradictions`
- `unverified_claims`
- `review_reasons`
- `evidence[]` with per-evidence source, URL, independence group, reliability,
  supports_event, claims and status

### `GET /evidence/{event_id}/claims` — NEW

Returns a front-end-ready claim conflict table:

```json
{
  "event_id": "evt_...",
  "verification_status": "contradicted",
  "claim_values": {
    "default_status": {
      "yes": ["ev_..."],
      "no": ["ev_..."]
    },
    "liquidity_status": {
      "pressure": ["ev_..."]
    }
  },
  "contradictions": [
    {"claim": "default_status", "values": {"yes": ["ev_..."], "no": ["ev_..."]}}
  ],
  "unverified_claims": ["..."],
  "needs_human_review": true,
  "review_reasons": ["verification_status=contradicted", "contradictions=default_status"]
}
```

### `GET /evidence/{event_id}/graph` — NEW

Returns nodes and edges for an evidence relationship graph:

- node types: `event`, `evidence`, `source_group`
- edge relations: `supports`, `contradicts`, `belongs_to`
- evidence nodes include `source`, `source_type`, `url`, `independence_group`,
  `reliability_score`, `supports_event`, `claims`
- event node includes `event_type`, `event_subtype`, `dimension_id`,
  `verification_status`
- `source_groups` aggregates each group's evidence IDs, source types,
  support/contradict counts and maximum reliability

The front-end can render this as an SVG/canvas graph; the backend does not do
the visual layout.

### `GET /evidence/{event_id}/history` — NEW

Returns the append-only verification audit trail for the event, newest first.
Each item contains `saved_at` and the full verification snapshot. This lets the
front-end show how the evidence verdict evolved over time.

### Existing endpoints

- `GET /health`
- `GET /mock/documents`
- `GET /mock/entities`
- `GET /stats`
- `GET /playbook`

## C / Agent 5/6 endpoints

- `GET /api/health`
- `GET /api/corporate/entities/{entity_id}/history`
- `GET /api/corporate/entities/{entity_id}/risk-changes`
- `POST /api/corporate/entities/{entity_id}/assess`
- `POST /api/agent6/entities/{entity_id}/impact-assessments`
- `GET /api/agent6/entities/{entity_id}/relationship`
- `POST /api/agent6/entities/{entity_id}/alerts/evaluate`
- `GET /api/orchestrator/reviews?status=pending`
- `GET /api/orchestrator/tasks/{task_id}`

## Integration / one-click endpoints

- `GET /api/integration/entities`
- `POST /api/integration/runs` (async; `?sync=true` for Vercel)
- `GET /api/integration/runs?limit=20`
- `GET /api/integration/runs/{run_id}`
- `GET /health` (gateway health and upstream probes)

## Current ABC dataset values

- 40 documents / 10 sources
- 17 events
- 36 evidence items
- 14 verified, 1 partially_supported, 1 pending, 1 contradicted
- risk score 73.33
- evidence confidence 0.5772 (LIMITED)
- Agent 6 impact CRITICAL / confidence HIGH
- 5 HIGH alerts

The front-end should use these IDs directly; C's event IDs and B's evidence IDs
are preserved through the gateway.
