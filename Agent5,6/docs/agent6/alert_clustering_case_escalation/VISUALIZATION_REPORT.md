# A6-03 — Visualization & Interaction Report

**Target:** Agent 6 → Module 04 (Risk Prioritisation & Early Warning) and Module 06 (Investigation Cases)
**New frontend files:**
- `frontend/src/agents/agent6/ClusterIntelligencePanel.tsx` — Module 04 Cluster Intelligence tab, list, detail, rules integration, graph/explainability/members/timeline, escalation dialog & state
- `frontend/src/agents/agent6/ClusterRulesPanel.tsx` — cluster rule list/create/edit/enable/disable/dry-run/backfill
- `frontend/src/agents/agent6/agent6-clusters.css` — scoped dark-theme/responsive styles
**Modified (additive):**
- `PrioritisationPage.tsx` — `Alerts & Rules` / `Cluster Intelligence` sub-tabs within existing Module 04 page (no new module/navigation item); existing alert experience remains the default tab
- `CasesPage.tsx` — new “Source Alert Cluster” section in existing Case Detail
- `SimilarAlertGraph.tsx` / `similarityMeta.ts` — optional `roleCaption` prop + additive `CLUSTER_MEMBERSHIP` signal metadata for reusing the A6-02 graph
- `agent6Api.ts` + `types/agent6.ts` — additive A6-03 client/types
- `i18n/zh-CN.ts`, `zh-TW.ts` — 215 new keys each

No new frontend dependency was added (no graph/chart/form library).

---

## 1. Module 04 — Cluster Intelligence UI

### 1.1 Tab and placement

Inside `PrioritisationPage` (`[data-testid=a6-page-prioritisation]`) a two-button tab bar is rendered:

- `Alerts & Rules` (`a6-prio-tab-alerts`, default) — the entire existing Module 04 alert UI (rules table, evaluation, alert table, filters, drawer) unchanged.
- `Cluster Intelligence` (`a6-prio-tab-clusters`) — renders `ClusterIntelligencePanel` for the selected enterprise.

Existing Module 04 alerts, filters, rule evaluation, alert drawer and A6-02 Similar Alerts remain accessible and intact. Clicking a member “Open alert” opens the existing `AlertDetailDrawer` over the Cluster tab; closing it returns to the cluster detail. Clicking “Open case” / a case link calls the existing workspace `openCase(caseId)` flow to switch to Module 06 with the case focused.

### 1.2 Cluster toolbar and evaluation

- Toolbar (`a6-cluster-panel`): enterprise heading, explanatory note (“Original alerts remain independent and are never deleted or automatically status-changed by clustering.”), buttons Refresh (`a6-cluster-refresh`), Cluster rules (`a6-cluster-rules-toggle`), Evaluate Cluster Rules (`a6-cluster-evaluate`).
- Evaluation result notice (`a6-cluster-eval-result`): clusters created, memberships added, rules evaluated/skipped counts, per-rule matched/new cluster chips. Re-evaluation is idempotent (0/0).
- Error box uses the shared localized error pattern; loading notes for lists/rules.

### 1.3 Cluster Rules panel (`a6-cluster-rules`)

- Table (`a6-cluster-rules-table`) rows `a6-crule-row-<rule_id>`: name/id/description, priority, group-by chips (localized field labels), UTC time window hours, severity filter, Enabled/Disabled chip, and actions:
  - Enable/Disable (`a6-crule-toggle-<id>`),
  - Edit (`a6-crule-edit-<id>`),
  - Dry run (`a6-crule-dryrun-<id>`),
  - Backfill (`a6-crule-backfill-<id>`, disabled for disabled rules with tooltip).
- Create/Edit form (`a6-crule-form`): optional rule ID (create only), name, description, priority (1–1000), time window hours (1–720) with quick presets 1h/6h/24h/168h, Group-by field checkboxes (whitelisted fields, localized labels), Severity filter checkboxes, Enabled checkbox, Save/Cancel. Client-side validation mirrors backend (name required, ≥1 group field, window 1–720, priority 1–1000); backend validation errors displayed in `ErrorBox`.
- Dry-run preview panel per rule (`a6-crule-dryrun-result-<rule_id>`): explicitly labelled read-only; matched alert count, would-create cluster count, already clustered count, skipped count; groups showing `group_key`, UTC window, alert IDs, “new cluster” or “joins existing open cluster {id}”. No clusters written.
- Backfill result panel (`a6-crule-backfill-result`): attached count, clusters created, already clustered count; message notice `a6-crule-msg`.
- Dry-run works for enabled or disabled rules; backfill requires enabled rule (UI disables button, backend enforces).

### 1.4 Cluster List (`a6-clusters`)

- **Status summary chips** (`a6-cluster-status-counts`): All · total, Open · n, Active · n, Escalated · n, Closed · n; clicking a status chip filters the list.
- **Filters** (`a6-filters`):
  - Search (`a6-cluster-search`) — placeholder: cluster ID, rule, group value, alert ID or title.
  - Status select (`a6-cluster-filter-status`), Rule select (`a6-cluster-filter-rule`), Severity select (`a6-cluster-filter-severity`).
  - First alert from / Last alert to UTC date inputs (`a6-cluster-filter-from`, `a6-cluster-filter-to`).
  - Sort select (`a6-cluster-sort`: Latest alert first, First alert oldest first, Highest severity first, Most members first, Recently updated first).
  - Clear filters (`a6-cluster-filter-clear`). All filters trigger real backend queries; changing any filter resets to page 1.
- **Table** (`a6-clusters-table`) rows `a6-cluster-row-<cluster_id>`:
  - Cluster id, localized rule name + `group_key`, UTC time window;
  - Status chip (`ClusterStatusChip`, `data-status`) using distinct status labels (Open / Active / Escalated / Closed localized via `Cluster status …` keys);
  - Rule id/name; Member count; Severity distribution mini bars (CRITICAL/HIGH/MEDIUM/LOW with counts and colored bars); highest priority chip + priority counts hint;
  - First/latest alert timestamps formatted in UTC;
  - Case column: linked case id + live status chip + `Open case` button when escalated, else `—`;
  - `Inspect` button (`a6-cluster-open-<id>`) and clickable row open Cluster Detail.
- **Pagination** (`a6-cluster-page-prev`, `a6-cluster-page-info`, `a6-cluster-page-next`): page size 10, “Page x of y · n cluster(s)”; buttons disabled at bounds. Backend `limit`/`offset`/`has_more` drive navigation.
- **Empty states** (`a6-clusters-empty`): distinguishes “no clusters exist yet” (guidance to configure rules/evaluate) from “no clusters match current filters”.
- Responsive: table wraps horizontally in `.rc-table-wrap`; filters wrap; toolbar stacks under 620px.

### 1.5 Cluster Detail (`a6-cluster-detail`)

Header/toolbar:
- Back to clusters (`a6-cluster-back`), cluster title (`Alert Cluster {id}`), status chip (`a6-cluster-status`, `data-status`), entity label/id chip, member count chip, rule chip.
- Cluster title line (data) + actions: Refresh (`a6-cluster-detail-refresh`), Escalate to Investigation Case (`a6-cluster-escalate-open`, only OPEN/ACTIVE and not escalated), Open case {id} (`a6-cluster-open-case`, when escalated & callback available), Close cluster (`a6-cluster-close`, only when closable: OPEN/ACTIVE, or ESCALATED with linked case COMPLETED/CANCELLED).

Sections:

1. **Success notice** (`a6-escalation-success`, after successful escalation in this session): case id, case status chip (`a6-escalation-success-case-status`), escalation timestamp (UTC), selected alert count, optional idempotent-replay chip, `Open investigation case` button (`a6-escalation-open-case`).
2. **Last failure notice** (`a6-cluster-last-failure`) when latest attempt FAILED and not escalated: timestamp + failure reason.
3. **Inline close form** (`a6-cluster-close-form`): warning explaining frozen closed clusters, optional close reason (`a6-cluster-close-reason`), Confirm close (`a6-cluster-close-confirm`) / Cancel (`a6-cluster-close-cancel`), localized error.
4. **Cluster Overview** (`a6-cluster-overview`): 4 compact KPI cards (Enterprise, Matched rule, Member alerts – original alerts preserved, Highest priority with counts), shared matching fields chips (`a6-cluster-shared-fields`), UTC time window (`a6-cluster-window` includes `(UTC)`), severity distribution bars, metadata key/value list (first/latest alert, created, updated, dedupe key, follow-on cluster link when present), basis text (`a6-cluster-basis`).
5. **Matching Explanation & Explainability** (`a6-cluster-explainability`, `a6-cluster-explanation`): deterministic rationale sentence with rule id, matched group-by values, UTC window; badges “Rule-based deterministic clustering”, “No LLM used”, “No causal claims”; optional severity filter / match criteria chips; per-alert inclusion reasons (`a6-cluster-explain-members`, rows `a6-cluster-explain-<alert_id>`) with joined/created UTC timestamps and matched fields; backend basis note.
6. **Cluster Relationship Graph** (`a6-cluster-graph-section`):
   - Reuses A6-02 `SimilarAlertGraph` inline SVG component (no duplicate graph implementation) with additive `roleCaption` callback: anchor member shown as “Cluster anchor alert”, other members as “Cluster member”.
   - Graph rendered from backend `graph` payload (real membership nodes/edges only); legend chip `Cluster membership · n edge(s)` (`a6-cluster-graph-legend`); edge signal `CLUSTER_MEMBERSHIP` with rule/group-field references in edge `<title>`.
   - Node click selects member; graph detail panel (`a6-cluster-graph-detail`) shows title/id/severity/status/priority, matched fields, joined time (UTC), and `Open alert detail` (`a6-cluster-graph-open-alert`) opening the existing AlertDetailDrawer.
   - Empty state `a6-cluster-graph-empty` if no present member alerts.
7. **Member Alerts** (`a6-cluster-members`, table `a6-cluster-members-table`, rows `a6-cluster-member-row-<id>`): alert title/id (missing-record indicator if applicable), severity/priority/status chips, created/joined UTC timestamps, Why included (`matched fields` + rule id + matched field count), Inspect (`a6-cluster-member-select-<id>`) selects graph/member detail, Open alert (`a6-cluster-member-open-<id>`) opens existing drawer. Original alerts are never edited/deleted; explanatory subtitle states this.
8. **Cluster Timeline** (`a6-cluster-timeline`): chronological events (`a6-cluster-timeline-<EVENT_TYPE>`) for `CLUSTER_CREATED` (rule name + rule id, cluster id), `ALERT_JOINED` (alert id, matched fields), `CLUSTER_ESCALATED` (case id, selected count), `CLUSTER_CLOSED` (close reason); real actor shown only if recorded. All timestamps formatted in UTC.
9. **Case Association & Escalation** (`a6-cluster-case-association`):
   - Not escalated (`a6-cluster-not-escalated`): explicit note that escalation requires human confirmation and clustering itself never creates cases/changes alert status; Escalate button (`a6-cluster-escalate-open-2`).
   - Escalated (`a6-cluster-escalated`): chips (Escalated, case id, live case status `a6-cluster-case-status`, escalated at UTC, selected count), key/value detail (case id/title, reason, actor or “Not recorded”, idempotency reference, rule id + name, selected alert IDs, assignee, due date, case outcome if any), snapshot table of all cluster members at escalation (`a6-cluster-escalation-snapshot`, rows `a6-cluster-snapshot-row-<id>`) with Selected marker, source evidence reference chips (`a6-cluster-source-refs`), `Open investigation case` button (`a6-cluster-open-case-2`).

### 1.6 Escalation confirmation dialog (`a6-cluster-escalation-dialog`)

- Modal overlay (`a6-cluster-escalation-overlay`); can close by clicking overlay (when not busy), Close X (`a6-escalation-cancel-x`) or Cancel (`a6-escalation-cancel`); `role="dialog"`, `aria-modal`.
- Content:
  - Explanation that confirming creates one Investigation Case through existing Module 06 lifecycle, the first selected member (earliest joined) becomes the case anchor alert, selected IDs/full member snapshot are recorded in audit, duplicate submissions with same idempotency reference return existing case and never create a second case.
  - Member selection list (`a6-escalation-alert-list`): checkbox per member (`a6-escalation-alert-<alert_id>`), default all selected; severity/status/priority chips + matched fields; Select all (`a6-escalation-select-all`) / Clear selection (`a6-escalation-select-none`); primary anchor chip (`Primary (anchor) alert: {id}`) derived from selected members in membership order.
  - Reason textarea (`a6-escalation-reason`, required), optional Case title (`a6-escalation-title`), optional Assign to (`a6-escalation-assignee`), optional Acting operator (`a6-escalation-actor`).
  - Localized error box (`a6-escalation-error`); submitting note (`a6-escalation-submitting`, “Creating investigation case…”); Confirm escalation (`a6-escalation-confirm`, disabled while busy with “Creating case…”); Cancel; generated idempotency key visible in monospace (`rc-foot code`) for transparency.
- Submission states:
  - **Submitting:** button disabled, note shown; repeated clicks are ignored while busy.
  - **Client validation errors:** missing reason / no selected alerts show localized error; dialog stays open.
  - **Failure/retry state:** network/server error shows localized `Escalation failed: …`; dialog stays open; the same idempotency key remains (visible) so retry is safe.
  - **Conflict state:** if backend responds with already-escalated or active-case conflict, localized `Escalation conflict: …` shown and cluster detail reloads to display current association (if any); user can cancel/adjust selection.
  - **Success state:** dialog closes, `a6-escalation-success` notice shows case id/status/time/selected count; cluster detail reloads ESCALATED with full association/snapshot/audit; timeline adds escalation event.
  - **Already escalated state:** Escalate button hidden; association panel displayed instead.

### 1.7 Module 06 — Case Detail integration (`CasesPage.tsx`)

Existing Case Detail (`a6-case-detail`) keeps all sections (traceability, assignment/status, checklist, notes, evidence, escalation, outcome) and adds:

- **Source Alert Cluster** section (`a6-case-clusters`):
  - Loading (`Loading cluster association…`), error box, empty state `a6-case-clusters-empty` (“This case was not created from an alert cluster.”) for normal single-alert cases.
  - For cluster-created cases, panel per association (`a6-case-cluster-<cluster_id>`): source cluster chip + id + cluster status (`a6-case-cluster-status`) + localized rule name + selected/cluster member counts; key/value rows: escalated at, escalation reason, actor or Not recorded, rule id + name, idempotency reference, selected alert IDs, source evidence references; **Cluster member snapshot at escalation** table (`a6-case-cluster-snapshot`, rows `a6-case-cluster-snapshot-<alert_id>`) with title/id/severity/priority/status at escalation/selected marker/matched fields; **Escalation audit trail** list (`a6-case-cluster-audit`) with outcome chip (Completed/Failed), timestamp, idempotency key, actor if present, case id, failure reason if any.
  - Case lifecycle actions continue to work normally on cluster-created cases; every action refreshes both case detail and cluster association (shared `tick` dependency).

---

## 2. Internationalization

- All new UI strings use `useA6()` (`t`, `e`); no hardcoded English labels in JSX. 215 new keys were added to both `zh-CN.ts` and `zh-TW.ts` (English source keys in code).
- Dynamic dictionary keys (`STATUS_LABEL_KEYS`, `TIMELINE_LABEL_KEYS`, `GROUP_BY_LABEL_KEYS`, sort options, default rule names/descriptions, `CLUSTER_MEMBERSHIP` signal labels, role captions) are all present in both dictionaries (0 missing at verification).
- Signal/status/severity/priority/case outcome enums use existing `e()` where applicable; cluster statuses use dedicated localized keys to avoid colliding with existing button/asset enum translations.
- Language switch is instant without reload; selected cluster/detail/dialog state is preserved while text re-renders. Persistence remains Agent 6 only (`localStorage['curisk_agent6_language']`); Agent 5 language key untouched (verified).
- Verified languages:
  - English: list, rule panel, detail, graph captions, dialog, case association, close flow.
  - Simplified Chinese: tab “聚类情报”, list/status chips/rule names, detail/explainability/graph/members/timeline, escalation dialog (reason, select-all/none, primary hint, confirm/cancel), case detail cluster section (来源告警聚类, 来源聚类, 升级原因, 幂等引用, 升级时的聚类成员快照, 升级审计轨迹, 已完成).
  - Traditional Chinese: tab “聚類情報”, list/status chips (“活躍”, “已升級”), rule names, detail/explainability/graph/members/timeline, escalation dialog, and no Simplified fallback in checked views; storage isolation verified.
- Known display note: `.rc-chip` uses the existing Agent 6 uppercase chip style; in English chips such as technical IDs are displayed uppercase by CSS (existing design system behaviour); Chinese text is unaffected.

---

## 3. Responsive & accessibility

- Desktop (1600×1000) verified visually via screenshots; mobile 390×844 verified no page horizontal overflow for cluster detail/graph and the escalation dialog fits within the viewport (`width=362px`, overlay scrolls internally).
- Graph wrapper scrolls horizontally on narrow screens (`.a6-sim-graph-scroll`); tables use `.rc-table-wrap`; overview/KV grids collapse to one column under 900px; rule check grid collapses under 620px; toolbar stacks under 620px.
- Interactive elements are real buttons/checkbox labels/selects with `aria-pressed` (legend/filters), `role="dialog"`/`aria-modal` for the escalation dialog, `data-testid` hooks for deterministic E2E, and keyboard-accessible graph nodes (from shared A6-02 graph).
- States: loading/empty/error/retry/conflict/success/already-escalated are all present; no decorative/fake metrics or fake edges; all counts derive from backend data.

---

## 4. Screenshots (temporary verification workspace)

Generated by `p19_agent6_clusters_test.py` (not committed):
- `a6_03_cluster_escalated.png` — escalated cluster detail/success state
- `a6_03_case_cluster_zh_cn.png` — Module 06 case detail cluster section (Chinese)
- `a6_03_cluster_detail_mobile.png` — mobile cluster detail
- `a6_03_escalation_dialog_mobile.png` — mobile escalation dialog
