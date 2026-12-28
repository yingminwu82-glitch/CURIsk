# A6-04 — A6-01 Operations Intelligence Metrics Audit

Scope: `backend/app/agents/agent6/services/operations.py`, `services/dashboard.py`, `routes.py` L54-59, frontend `DashboardPage.tsx` / `OperationsIntelligence.tsx`; audit focus: whether A6-03 Alert Cluster & Cluster-to-Case Escalation affects metric accuracy, duplicate counting, or definitions.
Verification: source inspection + existing tests (`tests/test_agent6_dashboard.py`, 12 tests) + isolated reproduction `Temp/agent5_audit/audit_repro_temp.py` + `audit_repro2_temp.py`.

## 1. Metric-by-metric audit

### 1.1 MTTD — Mean Time to Detect (`mttd_hours`)

| Item | Detail |
| --- | --- |
| Formula | Per alert: `alert.created_at − earliest linked valid CorporateRiskEvent.event_time` in UTC hours. Value = mean over valid observations (2 dp). |
| Source implementation | `operations.compute_mttd` L197-229: sorts linked event IDs, finds `min(times)` among resolved `event_times`; `load_linked_event_times` L182-194 queries `CorporateRiskEvent.event_time IN linked ids`; `_mttd_metric` L296-308 wraps `_average_metric` L254-269. |
| Data source | `a6_alerts.created_at`, `a6_alerts.linked_event_ids`, Agent 5 `corporate_risk_events.event_time` (read-only). |
| Missing/invalid | Missing if no linked event resolves to non-null `event_time`; invalid if `created_at < source_time` (negative); future-dated alerts excluded globally before metrics (`build_operations` L757-771); zero valid. |
| Duplicate handling | Linked event IDs may contain duplicates; `min(times)` unaffected; each alert contributes one observation; `period_alerts` deduplicated by `alert_id` (`build_operations` L753-771). |
| A6-03 impact | None direct: cluster evaluation doesn't write alerts/events; cluster escalation doesn't change `created_at`/`linked_event_ids`/Agent 5 events. No double counting. |
| Edge findings | **INT-04 (MEDIUM Potential Risk):** `load_linked_event_times` L191 lacks enterprise filter; if an alert's `linked_event_ids` contains an event belonging to another enterprise, its event_time is used. Confirmed with isolated temp DB (`audit_repro2_temp.py`): alert `m-x` (entity `E-MINE`) linked to `ev-foreign` (entity `E-OTHER`) → MTTD `6.0` h `OK` valid 1 instead of missing. A6-02/A6-03 reference validation is entity-scoped (`similarity.py` L166-220), so A6-01 is the outlier. Normal alert-generation path links same-entity events, hence Potential Risk; fix in A6-01 later: join/filter events by entity (requires per-alert entity; e.g., query map event_id→(entity_id,event_time) and filter by alert.entity_id), add regression test. |
| Tests | `test_mttd_selection_missing_invalid_coverage_and_future_exclusion`, `test_mttd_no_observations_states`; repro above. |
| Recommendation | Add entity scope filter (separate approved fix; INT-04). Otherwise formula/implementation correct. |

### 1.2 MTTR — Mean Time to Resolve (`mttr_hours`)

| Item | Detail |
| --- | --- |
| Formula | Per alert: `resolved_at − created_at` UTC hours; mean over valid resolved alerts in selected period; semantic: time from alert creation to alert lifecycle resolution timestamp. |
| Source implementation | `_durations(rows, "created_at", "resolved_at")` L158-179; `_mttr_metric` L311-321; `_average_metric` L254-269. |
| Data source | `a6_alerts.created_at`, `a6_alerts.resolved_at`. |
| Missing/invalid | `resolved_at` null → missing (unresolved); negative → invalid; zero valid; null value if no valid obs; `INSUFFICIENT_DATA` vs `NOT_AVAILABLE`. Legacy all-time `alerts.avg_resolution_hours` preserved separately. |
| A6-03 impact | Cluster evaluation no effect. Cluster escalation creates case via existing `cases.create_case`; does **not** set alert `resolved_at`/`status=RESOLVED` (primary alert may move NEW/ACK/ACTION_REQUIRED → INVESTIGATION_IN_PROGRESS; `cases.py` L128-134). Therefore cluster escalation is not counted as resolution and does not alter MTTR. Alert lifecycle resolution after escalation does set `resolved_at` via existing `transition_alert` and affects MTTR as expected (repro: after cluster escalation MTTR stays `null`; after explicit alert RESOLVE, MTTR becomes `9.67` h). |
| Duplicate counting | Each alert once; cluster/case rows not counted. |
| Semantic risk | **INT-10 (LOW Design Limitation):** case outcome completion/cancellation does not set `alert.resolved_at`; MTTR and cluster/case status can diverge (alert RESOLVED while case OPEN; case COMPLETED while alert INVESTIGATION_IN_PROGRESS). Documented existing Module 06 behavior, no auto sync in A6-03. |
| Tests | `test_mttr_and_acknowledgement_valid_invalid_missing`; p17 H14 etc. |
| Recommendation | No formula change. Product should document/decide alert↔case resolution sync (INT-10); do not auto-modify alerts without approval. |

### 1.3 Mean Acknowledgement Time (`avg_acknowledgement_hours`)

| Item | Detail |
| --- | --- |
| Formula | `acknowledged_at − created_at` hours; mean over valid observations in selected period. |
| Source implementation | `_durations(rows,"created_at","acknowledged_at")` L158-179; `_ack_metric` L324-334. |
| Data source | `a6_alerts.created_at`, `a6_alerts.acknowledged_at`. |
| Boundary | Missing `acknowledged_at` → missing; negative invalid; zero valid; repeated acknowledgement? `transition_alert` ACKNOWLEDGE only allowed from NEW (`alerts.py` `_TRANSITIONS`), so one timestamp; reopen clears resolved/closed not acknowledged_at; single field per alert. |
| A6-03 impact | None; cluster/cluster escalation never writes `acknowledged_at`; primary alert status change doesn't change acknowledged_at. No double count. |
| Tests | `test_mttr_and_acknowledgement_valid_invalid_missing` (valid 2, invalid 1, missing 2; zero ack valid). |
| Recommendation | No change. |

### 1.4 False Positive Rate (Proxy) (`false_positive_rate_proxy`)

| Item | Detail |
| --- | --- |
| Formula | `resolved alerts with resolution_outcome == "NO_MATERIAL_IMPACT" ÷ resolved alerts with a valid resolution_outcome × 100`. Resolved := `resolved_at IS NOT NULL OR status IN ("RESOLVED","CLOSED")`; valid outcome ∈ `RESOLUTION_OUTCOMES`. Open/pending excluded. |
| Source implementation | `compute_false_positive_proxy` L337-345; `_fpr_metric` L348-362; `_rate_metric` L272-290; `proxy: true`, `proxy_outcome: "NO_MATERIAL_IMPACT"`. |
| Data source | `a6_alerts.status`, `resolved_at`, `resolution_outcome`. |
| Missing/invalid | Resolved without outcome → missing; non-empty unknown outcome → invalid; denominator 0 with resolved>0 but no valid → `INSUFFICIENT_DATA`; no resolved → `NOT_AVAILABLE`; actual 0% / 0/valid count allowed. |
| A6-03 impact | Cluster evaluation no effect. Cluster escalation creates OPEN case, does not mark alert resolved/outcome, so unfinished case is never counted prematurely (repro: before resolve FPR `null NOT_AVAILABLE`; after escalation still `null`). Conversely alert resolution with `NO_MATERIAL_IMPACT` while case remains OPEN yields FPR 100% (`audit_repro_temp.py` after alert resolve; cluster stays ESCALATED, case OPEN) — by definition proxy is alert resolution outcome based, not case outcome based. No duplicate count of cluster members: denominator counts resolved alert rows only, not case/cluster rows. |
| Design note | **INT-10:** case investigation outcome (`A6InvestigationCase.outcome`) is not synchronized to alert resolution/outcome; FPR proxy may diverge from actual case outcomes until alerts independently resolved; label "proxy" is correct and should remain. |
| Tests | `test_false_positive_rate_proxy`; repro above. |
| Recommendation | No change to proxy; clarify in docs/UI that it uses alert resolution outcome, not case outcome (already disclosed); decide INT-10 separately. |

### 1.5 Escalation Rate (`escalation_rate`)

| Item | Detail |
| --- | --- |
| Formula (current) | distinct alerts in selected period with `escalation_level > 0` ÷ distinct eligible alerts with non-null `escalation_level` × 100; deduplicated by `alert_id`. |
| Source implementation | `compute_escalation` L365-370; `_escalation_metric` L373-383; `escalation_level` written only by `alerts.escalate_alert` L718 (`A6Alert.escalation_level`). |
| Data source | `a6_alerts.alert_id`, `a6_alerts.escalation_level`. |
| A6-03 impact / semantic finding | **INT-09 (LOW Design Limitation / Decision Needed):** cluster-to-case escalation writes `A6AlertCluster.status="ESCALATED"` and creates a case; it does **not** increment `A6Alert.escalation_level` or call `alerts.escalate_alert`. Therefore cluster escalations are **not counted** in the alert Escalation Rate. Alert-level escalation and cluster escalation are distinct fields/objects, so there is **no duplicate counting** (disjoint). Repro: before/after cluster escalation in `audit_repro_temp.py` escalation stayed `0.0`; primary alert status changed but escalation_level remained 0. |
| Recommendation | Keep existing metric definition & scope for backwards compatibility; explicitly document "Escalation Rate = alert-level escalation (`A6Alert.escalation_level > 0`); cluster-to-case escalations are tracked separately in cluster status/case association." If product wants cluster escalation metrics, add a new additive metric (e.g., `cluster_escalation_rate` / cluster counts) in a future approved A6-01 change; do not redefine existing metric silently. No change in audit. |
| Tests | `test_escalation_rate_distinct_alerts_and_zero_population`; repro above. |

### 1.6 Rolling 24h Alert Volume (`alerts_last_24h`)

| Item | Detail |
| --- | --- |
| Formula | Count of distinct scope alerts with `now − 24h <= created_at <= now`; independent of selected analysis range; follows entity scope; future-dated excluded. |
| Source implementation | `compute_last_24h` L386-410 (window_start = now−24h; loop on `scope_alerts`); `build_operations` uses `scope_alerts` after future/invalid/duplicate exclusion L752-783. |
| Data source | `a6_alerts.created_at` (UTC via `alerts.aware`); all timestamps UTC. |
| Boundary | Window inclusive both ends; timezone UTC via `_aware`; missing/invalid created_at excluded; no cluster table queried; `value=0` actual zero; coverage 100% if scope alerts else null. |
| A6-03 impact | None; cluster evaluation/escalation never creates alerts; counts only `A6Alert` rows (not clusters/cases). Repro before/after cluster evaluation/escalation `last24=1` unchanged. No double count. |
| Tests | `test_alerts_last_24h_rolling_window_excludes_future`; p17 H4/H12 etc. |
| Recommendation | No change. |

### 1.7 Lifecycle Analysis (`lifecycle.by_status`) / Data Quality & Coverage

| Item | Detail |
| --- | --- |
| Lifecycle | Counts current `A6Alert.status` for alerts created in period; existing six statuses only (`NEW`, `ACKNOWLEDGED`, `INVESTIGATION_IN_PROGRESS`, `ACTION_REQUIRED`, `RESOLVED`, `CLOSED`); `_lifecycle` L416-430. |
| A6-03 impact | **Expected indirect effect (No Issue):** existing `cases.create_case` (called by cluster escalation) moves primary alert from NEW/ACKNOWLEDGED/ACTION_REQUIRED → INVESTIGATION_IN_PROGRESS; A6-01 lifecycle reflects the real stored alert status (repro: NEW 1 → INVESTIGATION_IN_PROGRESS 1 after escalation). Cluster evaluation alone changes no alerts (repro: lifecycle unchanged NEW 1). Cluster statuses (`OPEN/ACTIVE/ESCALATED/CLOSED`) are separate and not counted as alert statuses. |
| Data quality/coverage | Coverage = valid / eligible per metric; eligible = period alerts for MTTD/MTTR/ack; resolved alerts for FPR; distinct alerts for escalation; counts are disjoint per metric (`_average_metric` L254-269, `_rate_metric` L272-290, `_fpr_metric` L348-362, `_escalation_metric` L373-383); invalid/missing classified mutually exclusively in each metric (`_durations` missing vs invalid; `compute_false_positive_proxy` resolved split into valid/invalid/missing; `compute_mttd` missing when no timestamp before sign check). No new tables/statuses inflate or reduce denominators. |
| Tests | `test_daily_volume_zero_fill_order_boundaries_and_custom_range`, `test_heatmap_distributions_and_performance_groups`, data-quality assertions in dashboard tests; p17. |
| Recommendation | No change. Optionally document in A6-01 docs that cluster-to-case escalation changes primary alert lifecycle via existing Module 06 case creation, so lifecycle distribution changes; other KPIs unaffected. |

## 2. Isolated repro evidence (metrics before/after A6-03 operations)

From `Temp/agent5_audit/audit_repro_temp.py` (fixed `NOW=2026-12-26T12:00Z`, alert `m1` created NOW−5h linked event NOW−10h, status NEW, entity E-MET):

```
before: {"mttd": 5.0, "mttr": null, "ack": null, "fpr": null, "escalation": 0.0, "last24": 1, "lifecycle": {"NEW": 1}, "fpr_status": "NOT_AVAILABLE"}
after_cluster_eval: {"mttd": 5.0, "mttr": null, "ack": null, "fpr": null, "escalation": 0.0, "last24": 1, "lifecycle": {"NEW": 1}, "fpr_status": "NOT_AVAILABLE"} cluster_created: True
after_cluster_escalation: {"mttd": 5.0, "mttr": null, "ack": null, "fpr": null, "escalation": 0.0, "last24": 1, "lifecycle": {"INVESTIGATION_IN_PROGRESS": 1}, "fpr_status": "NOT_AVAILABLE"} case: a6case-... case_status: OPEN
after_alert_resolve: {"mttd": 5.0, "mttr": 9.67, "ack": null, "fpr": 100.0, "escalation": 0.0, "last24": 1, "lifecycle": {"RESOLVED": 1}, "fpr_status": "OK"}
cluster_status_after_alert_resolve: ESCALATED | case_status_after_alert_resolve: OPEN | case_outcome: None
```

- Confirms: cluster evaluation leaves all metrics unchanged; cluster escalation changes only lifecycle status of primary alert (via existing case creation); alert resolution later changes MTTR/FPR as designed, while cluster/case remain OPEN/ESCALATED. No cluster/case row is counted as an alert; no double counting.
- **INT-04** evidence in `audit_repro2_temp.py`: `mttd: 6.0 status: OK valid: 1 missing: 0` for alert linked to foreign-entity event.

## 3. Overall operations-metrics verdict

- MTTD formula/valid selection/duplicate handling correct; **enterprise scope filter gap INT-04 (Medium Potential Risk)** should be fixed in an approved A6-01 change.
- MTTR/ack/FPR/rolling volume/data-quality/coverage: **No Issue Found** for A6-03 integration; definitions are alert-record based, cluster/case records are not included, no double counting; cluster escalation does not count as resolution.
- Escalation Rate: **INT-09 Low Design Limitation** (cluster-to-case escalation not counted; disjoint from alert escalation, no double count) — document/decide.
- Lifecycle: indirect status change from existing Module 06 case creation is expected and consistent; **INT-10 Low Design Limitation** for alert↔case outcome sync.
- Test evidence: dashboard backend tests 12/12; full backend 240 passed/2 historical; p17 109/109; p16 78/78; p15 115/115.
- Recommendations: fix INT-04 via entity-scoped event lookup when A6-01 changes approved; document INT-09/INT-10; do not alter existing metric formulas without product/API contract approval. No new table/index required for metrics.
