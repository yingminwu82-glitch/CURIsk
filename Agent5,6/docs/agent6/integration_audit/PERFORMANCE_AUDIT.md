# A6-04 — Performance Audit

Scope: Agent 6 services touched by A6-02/A6-03 integration: `clustering._evaluate` (evaluation/backfill/dry-run), `list_clusters`, `get_cluster`, `similarity.similar_alerts`, `operations.build_operations`. Read-only benchmark on an isolated temp SQLite database using `Temp/agent5_audit/audit_perf_temp.py` (no product code changes, no production data used).
Environment: Windows 11 (10.0.26300), Python 3.14.5, SQLite 3.50.4, SQLAlchemy 2.1.8 (reported by benchmark). Timings include SQLAlchemy ORM overhead and SQLite query-log counting via engine event hook.

## 1. Measured results

### 1.1 Dataset

- Primary dataset: 500 alerts (same entity), 25 linked events, 4 custom cluster rules (all enabled); 500 alerts × 4 rules = 2,000 alert-rule evaluations.
- Backfill dataset: 500 further alerts, 10 events, 1 rule (500 alert-rule evaluations).
- Similar alerts: 500 same-entity candidate alerts, limit 50, result truncated `true`, graph 51 nodes / 119 edges.
- Cluster list: 590 clusters after evaluations, page size 50.
- Operations: 500 alerts over 30 days.

### 1.2 Results

| Operation | Dataset | Latency | SQL statements | Notes |
| --- | --- | --- | --- | --- |
| `evaluate_clusters` (first run) | 500 alerts × 4 rules | **3602.6 ms** | **10,188** (~5.09 queries per alert-rule) | created 590 clusters, 2,000 memberships |
| `evaluate_clusters` (re-evaluate same data) | 500 × 4 | 1044.0 ms | 2,007 | 0 clusters/0 memberships created (idempotent skip) |
| `backfill_rule` (500 alerts × 1 rule) | 500 alerts | 926.0 ms | 2,188 | 30 clusters created |
| `similar_alerts` (limit 50) | 500 candidates same entity | p50 **30.31 ms**, p95 **35.77 ms**, p99 **75.34 ms**, min 25.44, max 75.34 | 6 per request | total 499 returned, 50 shown, `truncated=true` |
| `list_clusters` (page 50) | 590 clusters | p50 **86.23 ms**, p95 **141.93 ms**, p99 **146.83 ms** | 6 per request | all clusters loaded before Python filter/sort/paginate |
| `get_cluster` detail | per cluster | p50 **3.0 ms**, p95 **4.99 ms**, p99 **7.24 ms** | 7 per request | includes members/explainability/graph/timeline |
| `build_operations` | 500 alerts, 30 days | p50 **7.09 ms**, p95 **9.07 ms**, p99 **9.48 ms** | 1 per request (+ dashboard queries) | reads A6Alert rows passed in + CorporateRiskEvent times |

(Exact raw output is reproducible by `python -I C:\Users\yingm\AppData\Local\Temp\agent5_audit\audit_perf_temp.py`.)

## 2. Findings

### INT-03 — MEDIUM — Potential Risk (measured N+1 query pattern in cluster evaluation / backfill / dry-run)

- **Affected Module:** Module 04 `backend/app/agents/agent6/services/clustering.py` (`_evaluate` L824-834 existing membership query; L848-857 active cluster lookup; L860-869 frozen cluster lookup; L926-935 membership count; `dry_run_rule` L1077/L1099; `backfill_rule` L1002 → `_evaluate`).
- **Evidence:** 500 alerts × 4 rules produced **10,188 SQL statements** in ~3.6 s; re-evaluation produced 2,007 statements in ~1.04 s; backfill 500 alerts produced 2,188 statements in ~0.93 s. Queries scale linearly with alerts × rules (≈5 queries per alert-rule, more on creation).
- **Impact:** Current seed/small data is fine (milliseconds to a few seconds). At thousands of alerts and multiple rules, synchronous HTTP evaluation/backfill can take tens of seconds and block the request worker; dry-run over many alerts has the same per-alert query pattern. This is a scaling risk, not a current correctness defect.
- **Root cause:** Each alert×rule iteration re-queries membership, cluster, prior cluster, and membership counts instead of prefetching per entity/rule dictionaries and counts once per evaluation; cluster creation also flushes to obtain cluster id.
- **Suggested fix (approved later):** Prefetch maps for the entity + rule set: existing memberships by (alert_id, rule_id), active cluster by dedupe key, latest frozen cluster by dedupe key, membership counts by cluster id; batch inserts/flushes; keep deterministic behavior. For large volumes, provide batched/background backfill or explicit cap. Add query-count/large-data tests. No API contract change required.
- **Regression risk:** Medium — must preserve membership uniqueness, OPEN→ACTIVE transitions, follow-on `previous_cluster_id`, and idempotent re-evaluation; cover with existing cluster tests + new bulk tests.

### INT-08 — LOW — Potential Risk (in-memory filtering/pagination in list_clusters and full candidate scan in similar_alerts)

- **Affected Module:** Module 04 `clustering.list_clusters` L1291 (loads all clusters + memberships/alerts/escalations/cases, then filters/sorts/paginates in Python); `similarity.similar_alerts` L531 (loads same-entity candidate alerts and evaluates each pair).
- **Measured:** 590 clusters → list p50 86 ms / p95 142 ms / p99 147 ms, 6 SQL statements; 500 similar candidates → p50 30 ms / p95 36 ms / p99 75 ms, 6 SQL statements. Both acceptable at current data volume; they grow linearly/superlinearly with total clusters/candidates and response payload size.
- **Suggested fix (future):** Push status/rule/entity/date filters and pagination to SQL (`count` + `limit/offset`) for `list_clusters`; keep summary projection small; for `similar_alerts` consider indexed prefilter by shared reference or candidate cap with explicit `truncated` (already present). No change needed now; add performance guard test with threshold.

### Other performance observations (No Issue / acceptable)

- **Re-evaluation:** second evaluation over same data does not create duplicates and is cheaper (1.04 s) than creation path (3.6 s), confirming idempotent skip before insert.
- **Cluster detail:** 7 queries and p99 ~7 ms — acceptable.
- **Operations build_operations:** 1 query for external event times + in-memory loops; p99 ~9.5 ms for 500 alerts/30 days — acceptable and does not query cluster tables (no A6-03 performance regression on A6-01).
- **Dashboard/overview:** unchanged from A6-01; p17 109/109 within timeouts.
- **Synchronous endpoints:** all cluster evaluation/backfill/dry-run are synchronous HTTP handlers; there is no queue/worker. Note for scale (INT-03).
- **Indexes:** current cluster tables have indexes on entity/rule/status/dedupe key etc. (see DATABASE_DEPLOYMENT_AUDIT); no missing index identified for current queries at this data size.
- **Frontend:** no client-side heavy computation; graph capped by response limit; p19/p18 ran within standard timeouts.

## 3. Performance verdict

- No performance regression attributable to A6-03 integration in A6-01 Operations metrics (build_operations remains ~7–9 ms for 500 alerts, 1 extra query) or in A6-02 similar alerts (30–75 ms for 500 candidates, 6 queries, unchanged code path).
- **INT-03 (Medium)** is the main scalability risk: measured N+1 in `_evaluate` used by evaluation/backfill/dry-run. Recommend fix before large-scale alert volumes.
- **INT-08 (Low)** list/detail in-memory pagination and full candidate scan are acceptable now, should be revisited if cluster/candidate counts grow to tens of thousands.
- Overall: current-scale performance **No Issue Found**; scalability **Potential Risk** recorded only.
