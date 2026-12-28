# Wave 1A — Visualization & UX Report

No page redesign was performed. Changes extend the existing Cluster Rules panel and Cluster Detail/Explainability sections using existing classes (`rc-chip`, `muted rc-foot`, `a6-chip-row`, `a6-link-btn`) and existing layout hierarchy. No new CSS files or stylesheets were added.

## 1. Cluster Rules Management (`ClusterRulesPanel.tsx`)

| Element | Before | After | Test id |
| --- | --- | --- | --- |
| Rule row header | name, `rule_id`, description | adds a muted line with **Config version {8-char fingerprint}** and **(UTC) Updated {date/time}** | `a6-crule-version-{ruleId}` |
| Save message after update | "Cluster rule … updated. Changes apply to future evaluations; existing clusters keep their rule snapshot." | "Cluster rule … updated. Changes apply to future evaluations; existing clusters keep their rule snapshot, **and new alerts matching the updated configuration form a new cluster version.**" | `a6-crule-msg` |
| Dry-run preview chips | Matched {n} alert(s), Would create {n} cluster(s), Already clustered: {n}, Skipped: {n} | `Matched {n}` (true total), optional warning `Preview truncated: showing {returned} of {total} matched alert(s)`, `Would create {n}` (full groups), `Total matched groups: {n}`, `Already clustered: {n}`, `Skipped: {n}` | result container `a6-crule-dryrun-result-{ruleId}`; truncation chip `a6-crule-dryrun-truncated-{ruleId}`; total groups `a6-crule-dryrun-total-groups-{ruleId}` |
| Dry-run truncation explanation | none | muted footnote under chips when truncated: totals cover every candidate alert; alert IDs and groups below limited to preview limit | `a6-crule-dryrun-truncated-note-{ruleId}` |

Default dry-run request uses `limit: 50`; for typical entity volumes no truncation is shown. The truncation chip/footnote logic is additive and does not appear when `truncated=false` (verified in p19 B2 and p20 A2/A7).

## 2. Cluster Intelligence detail (`ClusterIntelligencePanel.tsx`)

| Area | Before | After | Test id |
| --- | --- | --- | --- |
| Overview KPI "Matched rule" | rule name + rule id | adds `· Config version {8-char}` | `a6-cluster-rule-version-kpi` |
| Metadata "Follow-on of cluster" | plain `<code>` previous id | clickable link button (opens predecessor cluster detail) when `onOpenCluster` available; plain code otherwise | `a6-cluster-previous-open` |
| Explainability chip row | rule-based / no LLM / no causal / severity filter / match criteria | adds `Rule config version at cluster creation: {v}`, then either ok chip `Matches the current rule configuration` or warning chip `Current rule configuration differs (version {v}). New alerts matching it form a new cluster version instead of joining this cluster.` | `a6-cluster-rule-version`, `a6-cluster-rule-fingerprint`, `a6-cluster-rule-version-current`, `a6-cluster-rule-version-warning` |
| Explainability detail line (only when changed) | none | `Cluster creation snapshot: {snapshot name}; current rule: {current rule name}. This cluster keeps its creation-time rule snapshot and membership.` | `a6-cluster-rule-version-detail` |
| Per-alert inclusion reasons | alert id, join/create times, matched fields | appends `· rule version {8-char}`; if a legacy member's stored version differs from the cluster snapshot, appends `(differs from cluster snapshot)` | `a6-cluster-explain-version-{alertId}` |

Version is represented as the first 8 hex characters of the configuration fingerprint — a short, stable version label rather than a long internal hash. Full fingerprints remain in API responses and snapshot/reason JSON.

## 3. Bilingual text

New keys added to both `frontend/src/agents/agent6/i18n/zh-CN.ts` and `zh-TW.ts`:

- `Config version {v}` / 配置版本 / 設定版本
- `Updated {at} (UTC)`
- updated rule-save message (new key with "new cluster version")
- `Preview truncated: showing {returned} of {total} matched alert(s)`
- `Total matched groups: {n}`
- dry-run truncation footnote
- `Rule config version at cluster creation: {v}`
- `Current rule configuration differs (version {v}). New alerts matching it form a new cluster version instead of joining this cluster.`
- `Matches the current rule configuration`
- `Cluster creation snapshot: {snap}; current rule: {current}. This cluster keeps its creation-time rule snapshot and membership.`
- `rule version {v}`
- `differs from cluster snapshot`

zh-CN rendering of the new labels was verified in p20 check A16 (e.g., "当前规则配置已变更（版本 …）", "聚类创建时的规则配置版本：…", "配置版本 …"). English rendering verified throughout p20.

## 4. State handling verified

- Loading/error/empty states unchanged for rules panel and cluster detail; new chips render only from fields present in API responses.
- Dry-run error handling unchanged; repeated dry-run replaces result per rule.
- Clicking the previous-cluster link uses the existing `setSelectedClusterId` selection path; `ClusterDetail` remounts via `key={selectedClusterId}` and loads the predecessor's detail (fresh data, warning + snapshot + members verified in p20 A13/A14).
- Existing graph, timeline, member table, escalation dialogs and case association are unchanged; p19 73/73 confirms no visual/DOM regression in those sections.
- No horizontal overflow or layout changes introduced; last p19 mobile checks passed (I1/I2).
