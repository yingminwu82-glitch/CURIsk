# A6-04 — Open-Source Reference Review (Integration Audit)

Scope: confirm how Agent 6 Modules 04/06/07 relate to the previously researched open-source projects (IRIS, OpenCTI CE, and rejected candidates), whether A6-03/A6-02/A6-01 implementations diverge from referenced source in ways that create integration risks, and whether new dependencies/integration are needed.
Method: review of project docs `docs/agent6/open_source_research/` (FEATURE_MAPPING, INTEGRATION_PROPOSAL, LICENSE_REVIEW, PROJECT_COMPARISON, SOURCE_CODE_ANALYSIS) and `docs/agent6/alert_clustering_case_escalation/OPEN_SOURCE_ATTRIBUTION.md`; direct read of extracted source code (in Temp research folder) for the functions mapped to our implementation. No dependency was installed or changed.

## 1. Reference projects and status

| Project | License/usage | Source reviewed | Mapping outcome | New dependency? |
| --- | --- | --- | --- | --- |
| **IRIS** (dfir-iris) — alert clustering | Referenced as design/feature source (see LICENSE_REVIEW for license constraints); no code copied verbatim; independent Python/SQLAlchemy implementation | `business/alert_clusters.py`: `close` L280-292, `alert_clusters_close_resolved` L295-341, `delete` L344, `add_alerts`/`remove_alerts` L352-389, `escalate_to_case` L406-472 (updates every member alert to `Escalated` L457-461), `merge_to_case` L475; `business/cluster_rules.py`: `_dedupe_key` L262-280 (wall-clock UTC now bucket), `_apply_create_cluster` L283-321; `models/cluster_rules.py` | **ADAPT** concepts: cluster rules with group_by/filters/time window, dry-run/backfill, dedupe key, cluster composition, cluster-to-case escalation, correlation graph; implementation deliberately improved/limited (see §2) | No |
| **OpenCTI CE** (opencti-community) — relationship graph / correlation view | Concept reference only; no code imported (different stack: GraphQL/JS) | `opencti-platform/opencti-graphql/src/database/oc_files/stixCoreRelationship.js` (relationship queries/resolvers) read in Temp research; see `PROJECT_COMPARISON.md`/`FEATURE_MAPPING.md` | **CONCEPT** only: relationship graph visualization, entity relationship model; Agent 6 implements its own `SimilarAlertGraph` (SVG) + `similarity.py` graph; no OpenCTI runtime/formats | No |
| **durable_rules / openNPL / Riskfolio** | Evaluated in earlier research | See `PROJECT_COMPARISON.md` / `INTEGRATION_PROPOSAL.md` | **SKIP** — not integrated (license/stack/maintenance/mismatch); no code or dependency present in Agent 6 | No |

No OpenCTI/IRIS package, service, module, or runtime integration exists in the repository; no new dependency was added by A6-03 or this audit.

## 2. Behavioral comparison — where our implementation intentionally differs from IRIS

| IRIS behaviour (source evidence) | Agent 6 A6-03 behaviour | Assessment |
| --- | --- | --- |
| `_dedupe_key` in `cluster_rules.py` L262-280 uses wall-clock UTC **now** bucket (`now` floored to window); late-arriving alerts for an earlier period can form a new cluster under a later key | `dedupe_key_for` L510-520: SHA-256 over entity + rule_id + group values + **UTC bucket of the alert's `created_at`** | **Improvement / deliberate divergence** — deterministic, late alerts stay in their event-time bucket; Follow-on cluster behaviour handled via `previous_cluster_id`. No issue. |
| `escalate_to_case` L406-472 updates **every member alert status** to `Escalated` (L457-461) | `cluster_escalation.escalate_cluster` calls existing `cases.create_case` for the primary (earliest-joined selected) alert only; other selected alerts remain in snapshot/association, no status change | **Deliberate scope limit** — reuses existing Module 06 lifecycle; avoids mass-mutating alerts/MTTR/ack/operations side effects. Must be documented (done in CASE_ESCALATION.md); no integration defect. Related note: alert `escalation_level` is not touched → Escalation Rate excludes cluster escalations (INT-09). |
| `close` L280-292 only closes Open/Investigating; `alert_clusters_close_resolved` L295-341 auto-closes when all member alerts done; `delete` L344; manual `add_alerts`/`remove_alerts` L352-389; `merge_to_case` L475 | `close_cluster` allows OPEN/ACTIVE→CLOSED and ESCALATED→CLOSED only when linked case COMPLETED/CANCELLED; **no auto-close** on alert resolution; **no delete**; **no manual add/remove membership**; **no merge-to-case** (new case only) | **Deliberate divergence** — simpler, append-only membership, human-driven lifecycle. Design limitations noted: no auto-close (CLUSTER_LIFECYCLE_AUDIT §2), no manual membership correction (documented). No incoherence with A6-01/A6-02: not auto-resolving alerts avoids hidden metric changes (INT-10). |
| Cluster rule DSL / complex matching filters | Whitelist `group_by` fields + `match_criteria`/`severity_filter` validated against same-enterprise references (`clustering._collect_existing_refs` → `similarity.existing_reference_ids`) | **ADAPT/simplify** — safer fail-closed validation; documented in CLUSTER_MODEL_AND_RULES.md. |
| IRIS relationship graph shows alert correlation relationships across clusters | Agent 6 A6-02 `SimilarAlertGraph` renders pair relationship graph (DIRECT/CONTEXTUAL signals); A6-03 reuses it as a **star** graph with `CLUSTER_MEMBERSHIP` edges + optional `roleCaption` | **Reuse** with different edge semantics; UI labels distinct; low confusion risk documented INT-11. |

## 3. A6-01 / A6-02 relation to research

- **A6-01 Operations Intelligence** (MTTD/MTTR/FPR proxy/escalation rate/rolling 24h/lifecycle) is an Agent 6-specific analytics design; no open-source formula was copied; metric definitions and proxy labels are documented in `docs/agent6/operations_intelligence/`. No open-source review finding; the MTTD entity-scope gap (INT-04) is an internal implementation issue, unrelated to reference projects.
- **A6-02 Similar Alert** matches shared validated references (EVENT/EVIDENCE/FACILITY/SAME_IMPACT/SAME_TRIGGER_RULE/SAME_ENTERPRISE) — inspired by relationship/correlation concepts (OpenCTI/IRIS graph ideas) but independently implemented with deterministic sorting/limit and entity scoping. No external library (no networkx/neo4j/etc.) used; graph built in `similarity.build_relationship_graph` L446.
- No Agent 5 source was modified or required beyond read-only models; research extracts live only in Temp and are not shipped.

## 4. Integration risks attributable to open-source choices

| Risk | Severity | Assessment |
| --- | --- | --- |
| License contamination from copied source | None found | Independent implementation; attribution docs exist (`OPEN_SOURCE_ATTRIBUTION.md`, `LICENSE_REVIEW.md`); no verbatim source files added to repo during A6-03/A6-04 (only docs). |
| Hidden runtime dependency on IRIS/OpenCTI | None | No imports/packages/URLs; checked requirements/package manifests unchanged from A6-03 (no new deps in A6-04). |
| Semantic surprise for users familiar with IRIS (no auto-close, no mass alert escalation, no merge-to-case) | Low (documentation) | Documented in alert_clustering_case_escalation docs; cluster UI shows status/actions explicitly. Could add a docs note referencing differences; no code change required. |
| OpenCTI CE project naming/format expectations | None | Only concept reuse; no STIX/GraphQL objects exported. |

## 5. Verdict

- Open-source usage remains **reference/adaptation only**, no new dependency or external integration; aligns with earlier `INTEGRATION_PROPOSAL.md`.
- Deliberate divergences from IRIS are sound for this system's integration with A6-01 operations metrics and existing Module 06 lifecycle; no change recommended, documentation of differences (already in A6-03 docs) is sufficient.
- No open-source-related integration bug found. No SKILL.md/dependency changes were needed.
