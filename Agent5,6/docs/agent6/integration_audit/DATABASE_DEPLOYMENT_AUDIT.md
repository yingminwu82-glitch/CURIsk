# A6-04 — Database & Deployment Audit

Scope: A6-03 additive schema (5 tables), startup/`create_all` behavior, constraints/indexes, SQLite settings, production database state (read-only check), deployment/rollback considerations.
Evidence: isolated fresh temp DB inspection `Temp/agent5_audit/audit_db_temp.py`; read-only schema query against the existing production SQLite file (file hash checked before/after, no writes); source `backend/app/main.py` L18-35; `backend/app/agents/agent6/models.py`; `backend/app/shared/core/database.py`. No DB structure or production data was modified.

## 1. New A6-03 tables (verified in fresh temp DB after `Base.metadata.create_all`)

| Table | Columns (from model) | Indexes / unique constraints |
| --- | --- | --- |
| `a6_alert_cluster_rules` | rule_id (pk), entity_id, name, description, priority, group_by (JSON), match_criteria (JSON), severity_filter (JSON), time_window_hours, is_enabled, is_default, created_by, created_at, updated_at | indexes on entity_id / (entity_id, is_enabled) per model; verify temp schema output: indexes `ix_a6_alert_cluster_rules_*` |
| `a6_alert_clusters` | cluster_id (pk), entity_id, rule_id, rule_name, rule_snapshot (JSON), dedupe_key, group_label, status, window_start, window_end, previous_cluster_id, created_at, updated_at, escalated_at, closed_at, closed_by, close_reason | index `ix_a6_alert_clusters_dedupe_key` (non-unique), entity/status/rule indexes |
| `a6_alert_cluster_memberships` | id (pk), cluster_id, alert_id, rule_id, entity_id, joined_at, reason (JSON) | `uq_a6_cluster_member_cluster_alert (cluster_id, alert_id)`, `uq_a6_cluster_member_alert_rule (alert_id, rule_id)`; indexes cluster_id/alert_id/entity_id |
| `a6_alert_cluster_escalations` | id (pk), cluster_id, case_id, entity_id, rule_id, primary_alert_id, selected_alert_ids (JSON), member_snapshot (JSON), source_evidence_refs (JSON), escalation_reason, idempotency_key, actor, created_at | `uq_a6_cluster_escalation_cluster (cluster_id)`, `uq_a6_cluster_escalation_case (case_id)`; indexes cluster_id/case_id/entity_id |
| `a6_alert_cluster_escalation_attempts` | id (pk), cluster_id, escalation_id (nullable), case_id (nullable), outcome (`COMPLETED`/`FAILED`), primary_alert_id, selected_alert_ids (JSON), member_count, source_evidence_refs (JSON), escalation_reason, idempotency_key, actor, failure_reason (TEXT), details (JSON), created_at | indexes cluster_id/escalation_id/case_id |

Exact column/index list captured by `audit_db_temp.py`; temp schema showed 5 cluster tables created, `create_all` second run succeeded (idempotent checkfirst), and a simulated pre-existing minimal `a6_alert_clusters` table was **not altered** by `create_all` (other 4 tables created) — confirming no automatic column migration.

## 2. Constraints / referential integrity observations

- **No foreign keys** on any of the five new tables (verified via `PRAGMA foreign_key_list` in fresh temp schema: none). Referential integrity relies on application logic and unique constraints.
- **SQLite `PRAGMA foreign_keys` = 0** on a new connection (SQLite default; the app does not enable it). This is existing project behavior, not introduced by A6-03, but relevant because new tables have no FKs either.
- **Journal mode = `delete`** (default) in the inspected temp DB — single-file SQLite, writes serialized, consistent with concurrency notes in ESCALATION_AUDIT.
- Unique constraints verified:
  - membership duplicate member / alert-per-rule: `uq_a6_cluster_member_cluster_alert`, `uq_a6_cluster_member_alert_rule`;
  - one cluster → at most one escalation: `uq_a6_cluster_escalation_cluster`;
  - one case → at most one cluster association: `uq_a6_cluster_escalation_case`.
- `dedupe_key` is intentionally **not unique** (follow-on clusters after ESCALATED/CLOSED reuse the same key; uniqueness is enforced for active membership semantics in application code, not by DB).
- No columns are nullable-unexpected in the new tables beyond intentionally nullable `escalation_id/case_id` in attempts (FAILED attempts have null case/escalation), `failure_reason` (null on COMPLETED), and nullable timestamps.
- `A6AlertClusterEscalationAttempt` is append-only by design; no update/delete API.

## 3. Startup / schema creation behavior

- `backend/app/main.py` lifespan L20 runs `Base.metadata.create_all(bind=engine)` — this creates missing tables only (SQLAlchemy `checkfirst=True`); it does **not** add columns/indexes to existing tables.
- The project additionally has inline additive ALTER statements for `provider_results`/`risk_analyses`/`chat_sessions` in `main.py` (existing pattern), but **no migration framework** (no Alembic) and **no inline migration for the A6-03 tables** (not needed for new tables since `create_all` creates them).
- **Deployment implication (INT-13):** the first application start after deploying A6-03 against an existing database (including production) will execute `CREATE TABLE` for the five cluster tables plus indexes. The database user/file must be writable (SQLite file write permission); schema changes happen automatically at startup. If the app is run with a read-only DB or without permission, startup will fail at `create_all` (existing app behavior for any new table).
- **Production DB check (read-only):** existing production SQLite database contains 9 existing Agent 6 `a6_%` tables (`a6_alert_events, a6_alert_rules, a6_alerts, a6_banking_relationships, a6_credit_facilities, a6_exposure_scenarios, a6_impact_assessments, a6_investigation_cases, a6_transaction_relationships`) and **no cluster tables** — i.e., the production app has not yet been started with A6-03 code since it was written. File size 4,104,192 bytes; SHA-256 (first 16 hex used in console) `017df9e695452062`; unchanged before/after the audit (hash verified after cleanup; no test/app writes touched it).
- Therefore: **the 5 cluster tables will be created on first production startup.** This is expected additive behavior, not corruption; document it in deployment notes.
- No changes were made to `transaction_fraud_v1` or any Agent 5 tables during A6-03/A6-04; A6-03 adds no Agent 5 schema.

## 4. Deployment / rollback findings

- **INT-13 — LOW — Design Limitation / Deployment Risk:**
  - No foreign keys → direct SQL/manual delete of alerts or clusters can orphan memberships/escalations/attempts; no cascade/restrict. Normal API has no delete endpoints for these entities; risk is operational/manual.
  - No migration framework / rollback script beyond restoring the SQLite file from backup; `create_all` cannot evolve changed columns on existing tables (relevant if A6-03 fields change later).
  - First-start schema creation requires write permission and should be preceded by a file backup; additive tables can be dropped manually as rollback (data in clusters lost) without touching existing tables.
  - `ensure_default_cluster_rules` writes default rules lazily on rule-list/evaluate/dry-run calls, not at startup; startup itself only creates schema.
  - SQLite default journal mode `delete` and single-writer behavior limit concurrent write throughput; existing project characteristic; escalation concurrency is protected by unique constraints/transactions (tested).
  - Suggested (future approved ops work): document backup-before-first-start and verification query for the 5 tables; consider Alembic or an explicit schema version table for future schema changes; optionally add FKs/cleanup checks; keep production file backup in deployment runbook. No schema change made now.
- **No data loss or corruption risk found in normal API paths**; no destructive operations executed; no production writes.
- **Production DB hash unchanged** after audit; temporary test/verify DBs removed; no server left running.

## 5. Verdict

- Schema creation on fresh/temp DB: **No Issue Found** (5 tables, constraints present, `create_all` idempotent).
- Deployment against existing production DB: expected first-start creation of 5 tables, no migration needed for additive tables; **INT-13 Low** documents lack of FKs/migration/rollback and write-permission/backup requirement. Production DB was not modified by this audit; it currently lacks the new tables until the app is restarted with A6-03 code.
