# A6-02 — Visualization & Interaction Report

**Target:** Agent 6 → Module 04 (Risk Prioritisation & Early Warning)
**Components:**
- `frontend/src/agents/agent6/SimilarAlertIntelligence.tsx` — Module 04-specific section
- `frontend/src/agents/agent6/SimilarAlertGraph.tsx` — lightweight SVG relationship graph
- `frontend/src/agents/agent6/similarityMeta.ts` — signal labels, colors, localized reason templates
- `frontend/src/agents/agent6/agent6-similarity.css` — scoped dark-theme styles
- `frontend/src/agents/agent6/PrioritisationPage.tsx` — opt-in wiring + alert navigation stack
- `frontend/src/agents/agent6/AlertDetailDrawer.tsx` — optional Module 04 opt-in props (default off)

No new frontend dependency was added (no graph library, no UI library). The graph is plain
React + inline SVG using the existing dark enterprise palette and lucide-react icons.

---

## 1. Where it appears

The existing Module 04 alert experience is preserved:

- `PrioritisationPage` keeps its heading, KPI row, rule evaluation, rule table, filters, alert
  table and existing `AlertDetailDrawer` usage.
- `PrioritisationPage` passes `showSimilarAlerts`, `previousAlertId` and `onBackToAlert` to the
  drawer and maintains a small alert-navigation stack for "Back to alert {id}".
- `AlertDetailDrawer` renders the new section only when `showSimilarAlerts` is true, so other
  Agent 6 modules that share the drawer (e.g. Module 07 dashboard) see **no behavior change**
  and make no `/similar` request.
- In Module 04 the new section appears inside the drawer as **"Related Alerts & Correlation
  Intelligence"** (`data-testid="a6-alert-similar"`), placed before the pre-existing
  `Related Alerts (correlation group …)` section, which remains unchanged.
- `SimilarAlertIntelligence` is keyed by the requested `alertId` and hidden until the drawer's
  alert payload matches that `alertId`; the component also discards any response whose
  `source_alert_id` does not equal the current alert. This prevents old alert data from being
  shown while switching between alerts.

Existing alert detail actions, lifecycle controls, case creation, escalation and history are
untouched and remain usable if the similar-alerts request fails (the error is contained inside
the new section).

---

## 2. Section layout (`SimilarAlertIntelligence.tsx`)

Order inside the section body:

1. **Basis note** — one sentence explaining deterministic, read-only same-enterprise matching,
   the matching signals and "No LLM, semantic text matching or causal inference".
2. **Summary / controls** (`.a6-sim-summary`):
   - Toggle button `Contextual matches: On / Off` (`a6-similar-context-toggle`,
     `aria-pressed`). Toggling issues a real backend request with
     `include_contextual_matches=true|false`; while loading, stale results for the previous mode
     are hidden and a loading state is shown.
   - Related count chip `N related alert(s)` (`a6-similar-total`).
   - Classification chips for non-zero classes: `Strong match · n`, `Moderate match · n`,
     `Contextual only · n` (`a6-similar-class-count-<CLASS>`).
   - Inline `Updating…` text when reloading with previous results visible.
3. **States:**
   - Loading: `Loading related alerts…` (`a6-similar-loading`).
   - Error: localized message `Unable to load related alerts: {error}` (`a6-similar-error`)
     + `Retry` button (`a6-similar-retry`); the rest of the drawer stays usable.
   - Truncated (backend limit): warning notice `Showing the first {returned} of {total} related
     alert(s) (limit {limit}).` (`a6-similar-truncated`).
   - Empty: `a6-similar-empty` — two variants:
     - contextual On: "No related alerts were found for this alert within the same enterprise.
       No shared references or other alerts are recorded for this enterprise."
     - contextual Off: "No direct related alerts were found. Enable contextual matches to include
       other alerts from the same enterprise."
4. **Relationship Graph:**
   - Header `Relationship Graph` + paged count `Showing {shown} of {total} related alert(s) in
     the graph.` (`a6-similar-graph-count`). Initially up to 8 related alerts are shown
     (`GRAPH_PAGE_SIZE = 8`); a `Show more in graph ({n} remaining)` button
     (`a6-similar-graph-more`) reveals the next page until all returned related alerts are shown.
   - **Legend / relationship-type filter** (`a6-similar-legend`): one button per signal present
     in the graph (`a6-similar-legend-<SIGNAL>`), showing a line sample (color/dash), localized
     signal label and related-alert count; `aria-pressed` toggles edge visibility for that
     signal. Hidden types use opacity + strike-through. Legend state is local and does not call
     the API. When all signals are hidden the graph shows only the source node and the message
     `No relationship edges match the selected relationship-type filters.`
     (`a6-similar-graph-filtered-empty`).
   - **SVG graph** (`a6-similar-graph`, `SimilarAlertGraph.tsx`; see §3).
   - **Node detail panel** (`a6-similar-node-detail`):
     - no selection → hint "Click a node in the graph to inspect its basic details and correlation
       reasons.";
     - source node selected → source chip `Selected alert`, alert id, severity/status/priority
       chips, title and "This is the source alert for this correlation view.";
     - related node selected → title, alert id, severity/status/priority chips, classification
       chip, `N shared reference(s)`, created timestamp, heading `Why these alerts are related`,
       the full localized reason list (`a6-similar-selected-reasons`) and an
       `Open alert detail` button (`a6-similar-open-selected`).
5. **Related alert list** (`Related Alerts ({n})`, `a6-similar-list`) — every returned related
   alert as a card (`a6-similar-item-<alert_id>`, `data-classification`):
   - title button (`a6-similar-select-<alert_id>`) selects the alert and updates the node detail
     panel / graph selection ring;
   - `Open alert detail` button (`a6-similar-open-<alert_id>`) navigates within Module 04;
   - chips: severity (`LevelChip`), lifecycle status (`StatusChip`), priority (`PriorityChip`),
     match classification, shared reference count, created timestamp;
   - localized matching-signal chips (`a6-similar-signal-chips`);
   - localized correlation reasons (`a6-similar-reasons-<alert_id>`), each tagged `Direct shared
     reference` or `Contextual` with the actual shared reference IDs.
6. **Read-only disclaimer** (`a6-similar-disclaimer`): "DERIVED similarity — read-only. It does
   not merge alerts, create clusters or create investigation cases, and it does not imply that
   one alert caused another."

---

## 3. Relationship graph (`SimilarAlertGraph.tsx`)

### Structure and layout

- Responsive inline SVG with `viewBox="0 0 760 440"`, `role="group"`,
  `aria-label="Alert relationship graph"`. Inside `.a6-sim-graph-scroll` (`overflow-x:auto`) so
  narrow screens scroll the canvas horizontally without breaking the page.
- **Nodes:** one node per alert actually present in the graph payload.
  - Source alert at the centre (`role="SOURCE"`, `data-testid="a6-similar-node-<alert_id>"`,
    `data-role`, `data-severity`, `data-selected`), radius 26.
  - Related alerts on an ellipse around the source (radius 285 × 150, deterministic angular
    order). Only nodes connected by at least one currently visible edge are rendered (source is
    always rendered).
  - Each node: circle with restrained severity-colored stroke (`CRITICAL` red, `HIGH` amber,
    `MEDIUM` blue, `LOW` teal, unknown grey), priority text inside the circle, truncated title
    label below, role/classification caption above (`Selected alert` or localized
    `Strong match` / `Moderate match` / `Contextual only`). Full title + alert id + role are in
    the SVG `<title>` and `aria-label`.
  - Nodes are keyboard-focusable (`role="button"`, `tabIndex=0`, Enter/Space select;
    focus-visible ring in amber).
- **Edges:** one `<g data-testid="a6-similar-edge-<target_alert_id>-<SIGNAL>"
  data-signal data-contextual>` per backend graph edge (source → related alert, one per signal):
  - quadratic Bézier curves from source circle edge to related circle edge; multiple signals for
    the same pair are offset perpendicularly (16px steps) so each relationship remains visible;
  - color and dash by signal (see §4); contextual enterprise edges are thinner/dashed;
  - selected node's edges become thicker, unrelated edges dim;
  - edge has a wide transparent hit path; clicking an edge selects its target alert;
  - native `<title>` exposes e.g. `Shared event: hi-evt-1, hi-evt-2` (localized signal label +
    real reference IDs);
  - short edge labels (`Event`, `Evidence`, `Facility`, `Impact`, `Trigger rule`, `Enterprise`)
    are drawn at the curve midpoint when the visible edge count ≤ 10 or the edge belongs to the
    selected node (keeps dense graphs readable while still labelling relationships on inspection).

Every rendered edge comes from `response.graph.edges` (which the backend builds only from real
correlation reasons). Hidden filters remove edges; nothing is synthesised client-side.

### Interaction summary

| Action | Result |
| --- | --- |
| Click / Enter / Space on a related node | Selects node (`data-selected="true"`), detail panel shows its basic details, matching signals and full reason list; edges connected to it highlight |
| Click source node | Detail panel shows source alert summary and source note |
| Click an edge | Selects its target related alert and shows reasons |
| Click `Open alert detail` (detail panel or list card) | Navigates the existing Module 04 drawer to that alert (`onSelectAlert`); the previous alert is pushed to a small stack |
| `Back to alert {id}` button (`a6-similar-back`) | Appears in the section header after following a related alert; returns to the previous/original alert and pops the stack |
| Toggle a legend item | Shows/hides edges of that relationship type; nodes with no remaining visible edges are hidden |
| `Show more in graph` | Increases graph page size by 8 and updates count/edges |
| `Contextual matches` toggle | Re-queries backend with `include_contextual_matches` true/false |
| `Retry` in error state | Re-issues the similar-alerts request |

### Navigation and stale-data safeguards

- `PrioritisationPage` owns `openAlertId` + `alertBackStack`:
  - opening an alert from the table/search/evaluate result resets the stack (`openAlertFresh`);
  - following a related alert pushes the current alert (`openRelatedAlert`);
  - `Back to alert {id}` pops the stack and restores the previous alert;
  - closing the drawer clears the stack.
- `AlertDetailDrawer` renders `SimilarAlertIntelligence` only when the loaded alert matches the
  requested `alertId`, and keys the component by `alertId`, so switching alerts cannot display
  the previous alert's related list/graph/node detail.
- Inside `SimilarAlertIntelligence`, results are accepted only when
  `data.source_alert_id === alertId` and `data.include_contextual_matches === includeContextual`;
  selection, graph page and hidden-signal filters reset on alert/mode change.

---

## 4. Visual language (dark enterprise design system)

- Existing tokens/classes reused: `.panel.module-panel.rc-section`, `.rc-chip` tones
  (`ok`/`info`/`warn`/`muted`), `.rc-btn`, `.rc-table`, `.a6-chip-row`, `.a6-block-title`,
  `.a6-notice`, `.empty-note`, `.error-box`, `.a6-link-btn`, `.mon-actions`, drawer styles.
- Scoped `.a6-sim-*` additions in `agent6-similarity.css` (dark surfaces `#0b1927`/`#0b1724`/
  `#08131f`, borders `#203144`/`#1c2e42`, text `#c9d5e0`/`#b9c7d4`, muted `#7f92a4`/`#71869a`).
- Signal edge colors (also used by the legend swatches):
  - `EVENT_MATCH` — teal `#55d7b9`, solid
  - `EVIDENCE_MATCH` — blue `#6fb4e8`, solid
  - `FACILITY_MATCH` — amber `#f3a35c`, solid
  - `SAME_IMPACT` — violet `#b69bf5`, solid
  - `SAME_TRIGGER_RULE` — sand `#f3c58a`, dotted (`2 4`)
  - `SAME_ENTERPRISE` — grey `#8fa2b3`, dashed (`5 5`), contextual
- Classification chips: `Strong match` green (`ok`), `Moderate match` amber (`warn`),
  `Contextual only` grey (`muted`).
- Severity indicators stay restrained: node stroke color + existing severity chips in detail/list;
  text remains in text tokens.
- Responsive: drawer width unchanged; graph canvas scrolls inside its wrapper on small screens;
  list card header collapses to column at ≤700px. Verified no page horizontal overflow at 390px.

---

## 5. Internationalization

- All A6-02 UI text uses `useA6().t`; no hardcoded English strings in JSX.
- 53 new keys added to both `zh-CN.ts` and `zh-TW.ts` (English source strings are the keys):
  section title, basis note, controls, classification labels, signal labels/short edge labels,
  reason templates, node-detail labels, list labels, buttons, loading/error/empty/truncated text,
  disclaimer, graph aria labels/tooltips.
- Backend `correlation_reasons[].message` audit strings are **not** displayed; localized reason
  text is built from `signal` + structured `references` via `similarityMeta.ts` (so reference IDs,
  which are data, remain unchanged).
- Relation type labels and classifications are translated (not raw enum coercion):
  e.g. `EVENT_MATCH` → `Shared event` / `共享事件` / `共享事件`;
  `SAME_ENTERPRISE` → `Same enterprise (contextual)` / `同一企业（背景关联）` / `同一企業（背景關聯）`.
- Language switching is instant without reload; existing selected alert, section state and data
  are preserved. Persistence remains Agent 6 only (`localStorage['curisk_agent6_language']`);
  the Agent 5 language key is untouched (verified in Playwright).
- Simplified vs Traditional translations verified for titles, basis, toggle labels, legend,
  classification chips, reason sentences, node detail, buttons and back button; no fallback
  English section labels in zh-CN; no Simplified fallback in zh-TW.
- In English, `.rc-chip` CSS uppercases chip labels (existing Agent 6 design); all visible text is
  still the intended localized label and automated checks account for `inner_text` casing.

---

## 6. Verification artefacts

Playwright run (`p18_agent6_similar_test.py`, 64/64 checks) produced screenshots in the temporary
verification workspace (`C:\Users\yingm\AppData\Local\Temp\agent5_audit\`):

- `a6_02_similar_graph.png` — English drawer with graph, legend, node details and related list
- `a6_02_similar_zh_cn.png` — Simplified Chinese drawer
- `a6_02_similar_zh_tw.png` — Traditional Chinese drawer
- `a6_02_similar_mobile.png` — 390px viewport with drawer/graph

Screenshots are verification artefacts only and are not committed to the repository.

---

## 7. Explicitly not implemented in the UI

- No alert clustering UI, cluster creation/management, cluster-to-case escalation, merge dialog
  or automatic case creation.
- No enterprise-entity graph in Module 01, no impact propagation in Module 02, no scenario
  changes in Module 03, no dashboard redesign in Module 07.
- No AI/LLM narrative, semantic similarity or new graph library.
- No persistent similar-alert cache table.
