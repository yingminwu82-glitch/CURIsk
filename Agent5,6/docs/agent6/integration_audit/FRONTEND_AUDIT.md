# A6-04 — Frontend Integration Audit

Scope (read-only): Agent 6 frontend `frontend/src/agents/agent6/` — `Agent6Workspace.tsx`, `pages/PrioritisationPage.tsx`, `pages/CasesPage.tsx`, `pages/DashboardPage.tsx`, `components/AlertDetailDrawer.tsx`, `components/SimilarAlertIntelligence.tsx`, `components/SimilarAlertGraph.tsx`, `components/ClusterIntelligencePanel.tsx`, `components/ClusterRulesPanel.tsx`, `components/OperationsIntelligence.tsx`, `services/agent6Api.ts`, `types/agent6.ts`, `utils/similarityMeta.ts`, CSS `agent6-*.css`, i18n.
Verification: source inspection; automated E2E/regression scripts run from Temp (p19 73/73, p18 64/64, p17 109/109, p16 78/78, p15 115/115, p14 66/66); dedicated browser path audit `Temp/agent5_audit/audit_frontend_path.py` with live backend+frontend on 127.0.0.1:8000 against an isolated temp environment (production DB untouched, hash verified before/after). No frontend source was modified.

## 1. UI integration paths verified

| Path | Expected | Result | Evidence |
| --- | --- | --- | --- |
| Alerts tab → Alert Detail Drawer → Similar Alerts | Drawer shows Similar Alert Intelligence; loads `/alerts/{id}/similar`; graph + list; signals/classes translated | Pass | p18 64/64; `audit_frontend_path.py` A: `A similarity section present True`, similar total 5 related; p16 i18n 78/78 |
| Alert Detail Drawer → explicit cluster indication | Member alert shows link/indicator to belonging cluster(s) | **Gap INT-05** | `audit_frontend_path.py` A: `cluster elements in alert drawer 0`; source: `AlertDetailDrawer.tsx` has no cluster API call/import; no `agent6Api` cluster lookup by alert exists |
| Cluster Intelligence tab (Prioritisation sub-tab "Cluster Intelligence") → cluster list → cluster detail | Cluster selected shows members, explainability, graph, association, escalation | Pass | p19 73/73 (C/F/G/H/J groups); source `ClusterIntelligencePanel.tsx` |
| Cluster detail → member Alert Detail Drawer | Drawer opens; context of originating cluster available | **Gap INT-05** | `audit_frontend_path.py` B: `member alert drawer contains cluster id False, cluster elements 0`; closing returns to cluster detail `True`; drawer receives only alert id (`onOpenAlert`) |
| Cluster detail → Escalate dialog → case created → open case | Human confirm; success shows case id; "Open case" navigates to Cases module with focus | Pass (navigation in-session) | p19 F5-F13, G1-G6; `Agent6Workspace.openCase` L123 sets module cases + `focusCaseId`; `CasesPage` consumes `focusCaseId` via effect |
| Cases page → Source Alert Cluster section | Case created from cluster shows cluster section (cluster id, status, member snapshot, source refs, attempt history) | Pass | p19 G1-G6; p18 regression unaffected; `CasesPage.tsx` calls `caseClusters(caseId)` |
| Cluster Rules panel → dry-run / backfill / rule edit | Preview & evaluation results shown; refresh list | Pass (with INT-07 preview count semantics) | p19 A/B/C/D/H; `ClusterRulesPanel.tsx` |
| Operations Intelligence dashboard | Range switch, KPI/quality/rolling/lifecycle/daily/heatmap/insights render from `/overview` | Pass | p17 109/109; p16 78/78; `DashboardPage.tsx`, `OperationsIntelligence.tsx` |
| English / 简体中文 / 繁體中文 | New A6-03 keys in both dictionaries; switcher persists `curisk_agent6_language`; no raw key leakage | Pass | p16 78/78; counts 215 new keys per dictionary |
| Responsive layout | Panels usable on narrower widths | Pass (covered by p19 viewport checks / no regression in p17/p18) | p19, p17, p18 |

## 2. Detailed findings

### INT-05 — MEDIUM — Improvement Opportunity (confirmed UX navigation gap)

- **Affected Module:** Module 04 / Cluster Intelligence UI (`AlertDetailDrawer.tsx`, `PrioritisationPage.tsx`, `ClusterIntelligencePanel.tsx`, `agent6Api.ts`).
- **Actual behaviour:** There is no API call or UI element in Alert Detail Drawer (opened from Alerts tab, Similar Alerts or from a cluster member list) that tells the user which cluster(s) the alert belongs to or lets them jump to the cluster. When the drawer is opened from Cluster Detail the origin cluster id is not passed/shown (repro B: `contains cluster id False`). Conversely a user who starts from an alert cannot reach its cluster without manually switching to Cluster Intelligence and searching.
- **Expected behaviour:** Member alert drawer (and ideally Similar Alerts / alert detail area) shows belonging cluster chip(s) (cluster id, rule name, status) linking to Cluster Detail; when opened from a cluster, shows "Member of cluster …".
- **Root cause:** Cluster Intelligence panel was added as a separate Prioritisation sub-tab (`PrioritisationPage.tsx`); no read API `GET /alerts/{id}/clusters` was added in A6-03 and `AlertDetailDrawer` was not wired to cluster data; `onOpenAlert` passes only alert id.
- **Suggested fix:** Add optional read-only API `GET /alerts/{alert_id}/clusters` (list memberships joining cluster/rule, entity-scoped) + `agent6Api` method; render chip/link in `AlertDetailDrawer` when `showSimilarAlerts` or always; pass `originClusterId` from `ClusterIntelligencePanel` member click; i18n keys; Playwright tests. Backend additive read endpoint; regression low.
- **Evidence:** `audit_frontend_path.py` A/B output; `grep cluster` in `AlertDetailDrawer.tsx` 0 matches.
- **Regression risk:** Low (read-only additive UI/API).

### INT-06 — MEDIUM — Design Limitation (deep link / refresh / state persistence)

- **Affected Module:** Agent 6 Workspace navigation (`Agent6Workspace.tsx` L33-55, L67-76, L101-123; `App.tsx` workspace view state; `PrioritisationPage`, `CasesPage`, `ClusterIntelligencePanel`, `ClusterRulesPanel`).
- **Actual behaviour (reproduced):**
  - C: after creating/opening a case, URL = `/?a6=cases&a6_entity=HYPOTHETICAL-IMPACT-DEMO`; **case id not in URL**; browser reload → workspace not present (`workspace_present_immediately False`), returns to Main Dashboard; re-enter Agent 6 → module `cases` restored, case detail focus lost (`case detail present False`), cases table shown.
  - D: cluster detail open; URL carries no cluster id; reload → Main Dashboard; re-enter → `prioritisation` restored, cluster panel/detail not restored (`cluster detail False`), alerts table shown.
  - E: in Cluster Intelligence with a filter active, switching to Rules sub-tab and back resets sub-tab state/filters (`rows before 1 → after filter 0, search None`).
- **Expected behaviour (product expectation of a deep-linkable SPA):** URL reflects view/module/entity/sub-tab/selected cluster/case/filters (or at minimum selected cluster/case detail and sub-tab); refresh restores the same view; back/forward works. At minimum, refresh should return to the Agent 6 workspace rather than Main Dashboard.
- **Root cause:** `writeUrl` only writes `a6` and `a6_entity`; view state (`App.tsx` workspace open state, `focusCaseId`, selected cluster id, sub-tab, filters) is component-local; `ClusterIntelligencePanel` reset on unmount due to conditional page mount (`Agent6Workspace` L209-215 mounts only active page).
- **Suggested fix (frontend only, optional per product):** persist view state in URL (`a6_view`, `a6_subtab`, `a6_cluster`, `a6_case`, filters) or at least `a6_view=agent6` for refresh; restore selected id on mount; keep component mounted or lift state. No backend change. Note existing workspace-open state in `App.tsx` must be consulted (not modified in this audit).
- **Evidence:** `audit_frontend_path.py` C/D/E outputs; source lines above.
- **Regression risk:** Low–Medium (URL/state handling across modules; cover with existing p14-p19 regression suites).

### INT-14 — LOW — Improvement Opportunity (UI consistency polish)

- `CasesPage` cluster section formats timestamps with local `fmtDateTime` without UTC label, while `ClusterIntelligencePanel` uses `fmtUtc` (UTC labelled) → same record can show different displayed time depending on screen/viewer timezone. Repro/source inspection.
- Cluster status i18n keys render verbose chips e.g. "Cluster status ACTIVE" instead of concise "ACTIVE"/"Active" (applies to both dictionaries; functional but visually noisy).
- `previous_cluster_id` displayed as plain text, not a link to open the predecessor cluster.
- Suggested: unify timestamp formatter/label; concise status labels or keep sentence-case; link previous cluster when present (read-only). Low priority.

### Other observations (no issue / minor notes)

- **Loading/error/empty states:** Cluster panel, rules panel, escalation dialog, case cluster section, Similar Alerts, Operations dashboard show loading, error with retry/notice, and empty states; verified by p19/p18/p17 and source. No unhandled promise or stuck spinner found in tested paths.
- **Duplicate click / double submit:** Escalation confirm disabled while pending; idempotency key generated per dialog attempt; backend replay/409 covers double submission (p19 F10-F12). Dry-run/backfill buttons disable while running (p19).
- **Stale data after mutation:** After escalation, cluster detail refreshes and case association appears; after close, status/list refresh; rules panel refresh after dry-run/backfill; `refreshTick` in `Agent6Workspace` increments on case open (source). No stale-state bug observed in tested flows.
- **Backend success vs UI message:** Success feedback appears only after awaited API success (p19 F5-F13); errors show backend message (note INT-02 raw SQL text can surface in the last-failure area — see ESCALATION_AUDIT / INT-02).
- **Graph rendering:** `SimilarAlertGraph` reused for cluster star graph with optional `roleCaption`; no duplicated graph implementation; edges labelled `CLUSTER_MEMBERSHIP` (p19).
- **i18n:** `zh-CN.ts` / `zh-TW.ts` include A6-03 keys (215 each); p16 covers language switch and key completeness; no missing-key fallback observed.
- **No localStorage/sessionStorage dependency for correctness:** `a6_entity` persistence only; language preference stored separately; no sensitive data stored client-side beyond selected entity id/language.
- **Frontend does not compute metrics:** Operations charts/KPIs render backend payload; no duplication of business formulas in TS.
- **Build/type check:** `npx tsc --noEmit -p tsconfig.json` clean; `npm run build` succeeded (existing chunk-size advisory only); `node --test tests/intel.test.mjs` 8/8.

## 3. Frontend audit conclusion

- Core A6-02/A6-03/A6-01 UI flows work and remain regression-free (backend 52 Agent 6 tests; Playwright 73+64+78+109+115+66 all passing).
- Two medium UX gaps found: **INT-05** (no Alert↔Cluster cross-navigation) and **INT-06** (deep link/refresh resets state and returns to Main Dashboard).
- Low polish items **INT-14**; **INT-02** raw error text can be displayed in failure UI (fixed at backend).
- No frontend product code was modified during this audit.
