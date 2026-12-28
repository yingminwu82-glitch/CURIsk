# A6-02 — Test Report

**Date:** 2026-12-26
**Environment:** Windows 11, project `C:\Users\yingm\Desktop\FraudRadar-Agent5`,
Python `C:\Users\yingm\AppData\Local\Python\bin\python.exe`, headless Edge via Playwright.
Verification server ran against a disposable copy `backend/verify_fraud_radar.db`
(`DATABASE_URL=sqlite:///./verify_fraud_radar.db`), deleted after testing. Production
`backend/fraud_radar.db` remained unchanged (SHA-256 prefix `017df9e695452062`, 4,104,192 bytes).

---

## 1. Backend tests

### 1.1 Pre-existing baseline (from before this task)

```
cd backend
python -m pytest -q
→ 2 failed, 208 passed
```

Pre-existing failures (unrelated to Agent 6 / A6-02, unchanged):
1. `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`
2. `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`
   (`Ip Reputation` vs expected `IP Reputation` in mock text).

### 1.2 New A6-02 tests — `backend/tests/test_agent6_similar.py` (16 tests, all passing)

```
python -m pytest tests/test_agent6_similar.py -q
→ 16 passed in 10.64s
```

Coverage mapped to the required scenarios:

| Test | Verifies |
| --- | --- |
| `test_event_match_and_response_structure` | Shared event ID → `EVENT_MATCH`, STRONG, source/related structure, reasons, graph nodes/edges, edge tooltip data, cache metadata, classification/signal counts |
| `test_evidence_match` | Shared evidence ID → `EVIDENCE_MATCH`, refs/counts/reason |
| `test_facility_match` | Shared facility ID → `FACILITY_MATCH`, refs/counts/reason |
| `test_same_impact_and_same_assessment_snapshot` | Shared `impact_id` (+ `assessment_snapshot_id`) and snapshot-only match → `SAME_IMPACT`, typed references, counts |
| `test_same_trigger_rule_is_moderate` | Shared `rule_id` → `SAME_TRIGGER_RULE`, MODERATE classification, reason |
| `test_same_enterprise_only_is_contextual_and_can_be_excluded` | Same enterprise only → CONTEXTUAL, `direct_match=false`, shared refs 0, neutral contextual reason; `include_contextual_matches=false` excludes contextual-only but keeps direct matches with enterprise supporting reason |
| `test_multiple_signals_ordering_dedupe_and_counts` | All six signals simultaneously in canonical order; duplicate/blank/None references do not inflate counts; `shared_reference_count=5`, `direct_signal_count=5`, 6 graph edges |
| `test_no_matching_signals_and_enterprise_isolation` | No direct signals + cross-enterprise alert excluded even with shared event/evidence/facility/impact/rule; `include_contextual_matches=false` returns empty; pure helper returns `None` for cross-enterprise pair |
| `test_self_excluded_and_empty_population` | Source alert excluded from its own results; single-alert enterprise returns empty related list, source-only graph |
| `test_missing_referenced_records_do_not_create_relationships` | Ghost (unresolved) event/evidence/facility/impact/snapshot/rule IDs produce no direct signals; contextual only; contextual=false empty; missing/null reference fields handled without crash |
| `test_cross_enterprise_reference_validation` | Event existing under another enterprise cannot validate a reference for this enterprise |
| `test_evidence_validation_requires_entity_scoped_event` | Evidence belonging to another enterprise's event cannot validate a reference |
| `test_deterministic_ordering_limit_truncation_and_graph_subset` | Deterministic order (classification → shared refs → direct signals → created_at desc → alert_id asc); repeated calls identical; `limit=2` → total 6/returned 2/truncated true, graph only returned nodes/edges; candidate input order does not change ordering |
| `test_correlation_reasons_are_explainable_and_neutral` | Every reason has real non-empty references, correct counts/classifications, grouped shared refs traceable; no causal language |
| `test_missing_source_alert_and_invalid_query_parameters` | 404 for missing alert; 422 for `limit=0/-5/201/abc`, invalid boolean; valid `limit=1/200`; existing detail/history routes still work |
| `test_read_only_behaviour_and_existing_alert_api_compatibility` | Table row counts unchanged before/after similar calls; existing alert detail unchanged; legacy `related_alerts`/`related_alert_ids` unchanged; list endpoint unchanged |

### 1.3 Agent 6 combined suite

```
python -m pytest tests/test_agent6_similar.py tests/test_agent6.py tests/test_agent6_dashboard.py -q
→ 36 passed in 27.44s
```

(16 new A6-02 + 8 existing `test_agent6.py` + 12 A6-01 `test_agent6_dashboard.py`.)

### 1.4 Full backend regression suite

```
python -m pytest -q
→ 2 failed, 224 passed in 96.74s
```

- Added A6-02 tests: +16 (208 → 224 passed).
- Same 2 pre-existing failures as baseline; no new backend failures.

---

## 2. Frontend checks

### 2.1 TypeScript

```
cd frontend
npx tsc --noEmit -p tsconfig.json
→ clean (no errors)
```

### 2.2 Production build

```
npm run build   # tsc -b && vite build
→ ✓ built in 14.54s
```

(Only the pre-existing Vite chunk-size informational warning.)

### 2.3 Existing frontend unit tests

```
node --test tests/intel.test.mjs
→ tests 8, pass 8, fail 0
```

### 2.4 Translation completeness

Extraction over `SimilarAlertIntelligence.tsx`, `SimilarAlertGraph.tsx`, `similarityMeta.ts`
(`t('…')` literals + signal label/short keys + dynamic classification/signal labels):

```
total extracted 56   missing 0   tw missing same? True
```

53 new keys were added to both `zh-CN.ts` and `zh-TW.ts`; existing entries were preserved.

---

## 3. Playwright verification (headless Edge)

Scripts and screenshots are kept in the temporary verification workspace
`C:\Users\yingm\AppData\Local\Temp\agent5_audit\` (not committed to the repo).

### 3.1 A6-02 dedicated verification — `p18_agent6_similar_test.py` → **64/64 passed**

Data: disposable verify DB cleaned with `cleanup_agent6_demo.py`, demo seeded via
`POST /api/agent6/demo/hypothetical` (events `hi-evt-1..3`, evidence `hi-evid-1..3`, facilities
`a6fac-hypo-term1/rev1`, snapshots), default rules ensured, then 11 controlled verification
alerts seeded by `seed_a6_02_verify.py` for `HYPOTHETICAL-IMPACT-DEMO` plus one isolated alert
for `HYPOTHETICAL-IMPACT-DEMO-2` (source `sim-source` with 9 related alerts: strong multi-signal,
shared-event, shared-evidence, shared-rule moderate, contextual-only, four extra event alerts;
one isolated alert for empty state).

Coverage:

- **A. Existing Module 04 retained (4):** heading, rules table (6), 10 alerts table rows, KPI
  count, evaluate button, filters present; severity filter → 1 row; search works.
- **B. Drawer + similar load (4):** drawer opens on `sim-source` with all existing sections
  preserved (priority breakdown, triggers, links, lifecycle, cases, history, legacy related
  alerts, new similar section); section title and 9 related alerts; deterministic/read-only
  basis, counts (STRONG 7 / MODERATE 1 / CONTEXTUAL 1), toggle aria-pressed; backend request URL
  carries `include_contextual_matches=true`.
- **C. Graph (6):** SVG graph renders source + 8 paged nodes (9), 20 real edges for paged nodes,
  edge tooltip contains actual references (`Shared event: hi-evt-1, hi-evt-2`), node labels /
  `data-role` / `data-severity`; Graph count text and show-more button; Show more reveals
  contextual node (10 nodes, 21 edges) and hides button.
- **D. Legend filters (5):** six relationship-type legend items with counts; toggling
  `EVENT_MATCH` removes only its edges (21→15) and restores them; hiding all types shows
  filtered-empty message with source-only node and no invented edges; restoring all returns 21
  edges.
- **E. Node/edge details & explanations (7):** node click selects and shows details/chips/reasons
  (6 reasons in canonical order, DIRECT ×5 + CONTEXTUAL ×1); reasons contain actual shared
  references for event/evidence/facility/impact/rule; contextual reason neutral and non-causal;
  direct/contextual tagging; source node details; edge click selects target and shows shared
  evidence reason.
- **F. Related list (5):** 9 items sorted strong first/contextual last; item shows
  severity/status/priority/classification/shared count/signal chips/reason texts; contextual-only
  item marked correctly; list selection updates node detail with shared trigger rule (moderate);
  read-only disclaimer present.
- **G. Navigation & stale prevention (4):** Open alert detail navigates drawer to `sim-strong`
  with fresh similarity results; new source alert not listed as related to itself (source node
  role SOURCE, old source node role RELATED); Back button appears; Back returns to `sim-source`
  and clears button.
- **H. Contextual toggle backend behavior (3):** toggle Off sends
  `include_contextual_matches=false`, total 8, contextual item/chip absent; direct matches remain;
  toggle On restores total 9 and contextual item.
- **I. Loading/error/retry (3):** delayed route + MutationObserver confirms `Loading related
  alerts…` state; aborted request shows localized error box + Retry while drawer summary and
  lifecycle remain usable; Retry clears error and reloads results.
- **J. Simplified Chinese (10):** total `9 条关联告警`; title/toggle/basis/classification/graph
  labels translated; relationship legend translated; all six reason sentences localized with
  real reference IDs (no raw English reasons); node detail/open button/list chips localized; no
  fallback English headings/labels; contextual toggle Off label/total 8 localized; related-alert
  navigation shows `返回告警 sim-source`; back returns; storage key `curisk_agent6_language=zh-CN`
  and Agent 5 key untouched (`zh-TW`).
- **K. Traditional Chinese (6):** total `9 條關聯告警`; title/toggle/basis/classification/legend
  translated in Traditional Chinese; reasons + node details translated (`共享風險事件`,
  `共享證據記錄`, `共享銀行信貸額度記錄`, `相同影響評估`, `相同觸發規則`, `僅作背景資訊`,
  `直接共享參照`, `強關聯`, `開啟告警詳情`); no Simplified fallback; language keys isolated;
  switching back to English restores English page.
- **L. Empty state (3):** isolated alert in `HYPOTHETICAL-IMPACT-DEMO-2` shows empty state
  (`No related alerts were found…`), `0 related alert(s)`, no graph/list; switching contextual
  off shows direct-mode empty copy; drawer existing summary remains.
- **M. Mobile 390×844 (2):** no horizontal page overflow (`overflow=0px`); graph scroll wrapper
  and related list still rendered.
- **N. Console/HTTP (2):** no browser console/page errors; no unexpected HTTP ≥ 400 responses.

Screenshots: `a6_02_similar_graph.png`, `a6_02_similar_zh_cn.png`, `a6_02_similar_zh_tw.png`,
`a6_02_similar_mobile.png` (visually inspected graph/list/i18n layout).

### 3.2 Existing Agent 6 English regression — `p15_agent6_test.py` → **115/115 passed**

Run on a fresh disposable DB reset from `fraud_radar.db` + demo cleanup. All existing Module 01–07
flows (including Module 04 alerts/drawer/related list, lifecycle, escalation, cases, dashboard)
remain intact after A6-02.

### 3.3 Existing Agent 6 i18n regression — `p16_agent6_i18n_test.py` → **78/78 passed**

Run on a separate fresh disposable DB reset + demo cleanup. All three-language Agent 6 workspace
checks (including Module 04 drawer in Chinese and Module 07 dashboard) pass; no regression from
the opt-in drawer prop or new translations.

### 3.4 Existing Agent 5 Module 04 regression — `p14_module04_test.py` → **66/66 passed**

(Existing script reports one pre-existing benign 404 resource console line; its totals are 66/66.)

---

## 4. Summary

| Check | Result |
| --- | --- |
| New A6-02 backend tests (`test_agent6_similar.py`) | **16 passed** |
| Agent 6 combined pytest (similar + agent6 + dashboard) | **36 passed** |
| Full backend pytest | **224 passed, 2 failed (pre-existing baseline)** |
| `npx tsc --noEmit` | **clean** |
| `npm run build` | **success** |
| `node --test tests/intel.test.mjs` | **8/8 passed** |
| A6-02 dictionary completeness | **0 missing in zh-CN and zh-TW** |
| A6-02 Playwright (`p18_agent6_similar_test.py`) | **64/64 passed** |
| Agent 6 English regression (`p15`) | **115/115 passed** |
| Agent 6 i18n regression (`p16`) | **78/78 passed** |
| Agent 5 Module 04 regression (`p14`) | **66/66 passed** |
| Production DB untouched | **hash `017df9e695452062`, 4,104,192 bytes unchanged** |

Not rerun as A6-02 gates (unchanged from baseline): stale Playwright scripts `p13e_i18n_test.py`
(34/35) and `nav_test.py` (47/51) predate the earlier Agent 5 Phase 14 monitoring redesign and
concern Agent 5 only.
