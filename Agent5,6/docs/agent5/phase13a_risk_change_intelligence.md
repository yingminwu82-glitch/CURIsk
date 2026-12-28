# Agent 5 / CURisk — Phase 13A Risk Change Intelligence

Scope: Agent 5 only. No changes to Agents 1–4, Agent 6, Orchestrator, Main Dashboard, `transaction_fraud_v1`,
the scoring formula, the evidence-confidence formula, or the frozen Corporate Risk API Contract v1.0.0.
`.env` was never read or modified. No new Python or npm dependency was added.

## 1. Files added / modified

### Backend (all Agent 5)
| File | Change |
|---|---|
| `app/agents/agent5/models/corporate_entities.py` | **added** `AssessmentContextSnapshot` (new table `corporate_assessment_contexts`; existing tables/columns untouched) |
| `app/agents/agent5/services/service.py` | `assess()` records the event/evidence state (with per-evidence status) at snapshot time into the new context table (additive; existing snapshot rows and responses unchanged) |
| `app/agents/agent5/services/change_intelligence.py` | **new** — deterministic snapshot comparison: overall change, exact decomposition, dimension decomposition, waterfall, missing information, evidence confidence, events/evidence diff, risk drivers, limitations |
| `app/agents/agent5/services/change_explainer.py` | **new** — grounded narrative builder (rule-based) + grounding check + LLM orchestration/fallback |
| `app/agents/agent5/services/change_service.py` | **new** — loads snapshots + snapshot bundles, resolves pairs, compare, explain |
| `app/agents/agent5/services/change_demo.py` | **new** — clearly-labelled HYPOTHETICAL 4-snapshot demo scenario (`HYPOTHETICAL-DEMO-CO`) |
| `app/agents/agent5/services/deepseek_adapter.py` | **added** `generate_change_explanation(context)` to `CorporateDeepSeekAdapter` (reuses the existing DeepSeekProvider HTTP client) |
| `app/agents/agent5/schemas/change_intelligence.py` | **new** — `ChangeExplainRequest`, `RiskChangeExplanation` (additive; `schemas/corporate.py` untouched) |
| `app/agents/agent5/routes.py` | **added** Agent 5 endpoints (existing endpoints unchanged): `GET /api/corporate/entities`, `GET /api/corporate/entities/{id}/risk-changes`, `GET /api/corporate/entities/{id}/risk-changes/compare`, `POST /api/corporate/entities/{id}/risk-changes/explain`, `POST /api/corporate/demo/hypothetical-change` |
| `tests/test_change_intelligence.py` | **new** — 17 tests |

### Frontend (Agent 5 workspace only)
| File | Change |
|---|---|
| `src/agents/agent5/pages/change/RiskChangeIntelligence.tsx` | **new** — module container, entity/snapshot selectors, comparison quick-picks, state |
| `src/agents/agent5/pages/change/ChangeSections.tsx` | **new** — A. overview + decomposition, B. dimension analysis + diverging chart, C. contribution waterfall |
| `src/agents/agent5/pages/change/ChangeNarrative.tsx` | **new** — C. driver explorer, event changes, D. evidence change timeline, E. AI explanation, F. drill-down drawer |
| `src/agents/agent5/pages/change/helpers.ts` | **new** — formatting/colour helpers |
| `src/agents/agent5/components/Sidebar.tsx` | added nav item `Risk Change` |
| `src/agents/agent5/Agent5Workspace.tsx` | renders `<RiskChangeIntelligence />` for the new page |
| `src/shared/services/api.ts`, `src/shared/types/index.ts` | added API wrappers + types |
| `src/index.css` | appended `.rc-*` styles |

## 2. Open-source research (GitHub) & licences

| Project | Licence | What it is | Adopted? |
|---|---|---|---|
| **riskplot** — github.com/OwenDinsmore/riskplot | MIT | Python plotting for risk attribution / P&L waterfall (matplotlib) | Reference only: charts are React; Python plotting library not applicable; very early-stage project |
| **QuantInvestStrats (qis)** — github.com/ArturSepp/QuantInvestStrats | MIT | Portfolio risk-contribution / Euler decomposition, performance attribution | Reference only: portfolio-based (needs return series); Agent 5 is a deterministic weighted-mean model where contribution = effective_weight × score is already exact and additive |
| **klar-charts** (npm) | MIT | Zero-dependency React SVG charts incl. waterfall | Reference only: the waterfall is a small custom HTML/CSS bridge (~60 lines) built on the existing design system; avoids a new dependency |
| **prov** — github.com/trungdong/prov | MIT | W3C PROV provenance model | Reference only: provenance is already carried as explicit snapshot/event/evidence ID chains; RDF/PROV export not needed |
| **SHAP / LIME** (shap, MIT) | MIT | Model-agnostic feature attribution | Not used: SHAP approximates attribution for non-linear black-box models; the corporate risk model is an exact linear weighted mean over available dimensions, so the exact additive decomposition is preferable and auditable |
| **ruptures** (BSD-2, reference from Phase 1 list) | BSD-2 | Change-point detection | Not needed: comparisons are between explicit analyst snapshots, not a continuous time series |

Recharts (already a dependency) is used for the diverging dimension-contribution bar chart. No new dependency was installed.

## 3. Data model: snapshot context (Agent 5 internal)

`AssessmentSnapshot` (frozen read model) stores scores/weights/evidence-confidence but not which events/evidence existed.
A new Agent-5-only table `corporate_assessment_contexts` records, at `assess()` time:
- `events_snapshot`: event_id, event_type, dimension_id, event_time, description, event_cluster_id, evidence_ids
- `evidence_snapshot`: evidence_id, event_id, verification_status, source_url, source_reliability, published_at, verified_at, contradiction_group_id, verification_notes

Legacy snapshots (created before Phase 13A) have no context row; the analysis then uses explicit, labelled fallbacks:
- event presence: **TIME_WINDOW_RECONSTRUCTED** — events with `created_at <= snapshot.created_at` (labelled INFERRED);
- evidence status: **NOT_AVAILABLE** — "Historical Evidence Not Available"; current evidence status is never used to infer past statuses;
- newly added evidence can still be detected from the recorded `Evidence.created_at` timestamp (status shown as `CURRENT_ROW_STATE`).

`data_nature`: `HYPOTHETICAL-*` → HYPOTHETICAL, `MOCK*` → MOCK, otherwise REAL.

## 4. Core calculation methods

All deterministic; the scoring rule is mirrored (not changed): `effective_weight_i = w_i / Σ w over available`, `score = Σ ew_i·s_i` (2 dp). Missing dimensions are excluded — never 0.

**Decomposition (overall)** — let `f(s, w)` be the engine score of dimension scores `s` under weights `w` (weights normalised over the dimensions available in `s`):
- `data_only = f(s_curr, w_prev) − f(s_prev, w_prev)` — risk-data effect at previous weights
- `weight_only = f(s_prev, w_curr) − f(s_prev, w_prev)` — weight effect at previous scores
- `interaction = total − data_only − weight_only` — only when both change together
- `data_attributed = data_only + interaction/2`, `weight_attributed = weight_only + interaction/2` (2-factor Shapley)
- `total = f(s_curr, w_curr) − f(s_prev, w_prev)`; exactness check `|round(f,2) − snapshot.risk_score| ≤ 0.01`; the difference to the stored 2-dp delta is reported as rounding.

**Dimension decomposition** — `c_i = effective_weight_i × score_i`, `Δc_i = c_curr − c_prev` (exact: `Σ Δc_i = total`):
- available in both: `score_effect = mean(ew_prev, ew_curr)·Δscore`, `weight_effect = mean(score_prev, score_curr)·Δew` (sums exactly to `Δc_i`); the weight term includes renormalisation caused by availability changes elsewhere;
- newly available: `availability_effect = +c_curr` (no previous score — missing is not zero); no longer available: `availability_effect = −c_prev`;
- unavailable in both: all values `null`.

**Waterfall** — start score, one floating bar per dimension contribution change, end score; reports `sum_of_step_changes`, `total_change`, `rounding_residual`, `engine_delta_vs_sum_of_steps`. If the stored snapshot score does not match the recomputed score, a Methodology Limitation is shown.

**Events / evidence** — events matched only by stable `event_id` (no title-similarity matching); same `event_cluster_id` + type on a removed/added pair is flagged `UNCERTAIN_MATCH` and not treated as the same event. Evidence status transitions: `status_upgraded` (pending→partially_supported→verified), `status_downgraded`, `newly_contradicted`, `contradiction_resolved`, `source_changed`, `no_longer_referenced`, `unchanged`, `newly_added`. Only computable when both snapshots have recorded context.

**Risk drivers** — every driver carries: name, type, related dimension/event/evidence, first/latest observed time, previous/current status, impact direction & value (score points, where applicable), attribution explanation, source reference, `observation_tier`, `attribution_tier`, `evidence_tier`
(`OBSERVED` = recorded in snapshots/context; `INFERRED` = rule-based link, e.g. event → dimension; `HYPOTHETICAL` = scenario data; `INDEPENDENT` = evidence confidence, not a score component). Types: DIMENSION_CONTRIBUTION, NEW_EVENT, EVENT_REMOVED, EVENT_STATUS_CHANGE, NEW_EVIDENCE, EVIDENCE_STATUS_CHANGE, EVIDENCE_CONTRADICTED, EVIDENCE_CONTRADICTION_RESOLVED, EVIDENCE_SOURCE_CHANGE, EVIDENCE_NO_LONGER_REFERENCED, WEIGHT_CHANGE, DATA_COMPLETENESS, EVIDENCE_CONFIDENCE_CHANGE. Sorted by |impact|. Driver impact values are views of the same decomposition (DIMENSION_CONTRIBUTION / WEIGHT_CHANGE / DATA_COMPLETENESS / EVIDENCE_CONFIDENCE_CHANGE overlap by design and are not additive across rows; the additive ledger is the dimension/waterfall section).

**AI Risk Change Explanation** — sections: Executive Summary, What Changed, Why It Changed, Key Risk Drivers, Evidence Supporting the Change, Positive Developments, Data Quality and Limitations, Recommended Investigation (+ citations and grounding). Modes: `RULE_BASED_GROUNDED` (deterministic builder), `AI_GENERATED` (DeepSeek via the existing adapter, only when an API key is configured and the grounding check passes), `RULE_BASED_FALLBACK` (LLM failed or cited identifiers that do not exist). The grounding check extracts every snapshot/event/evidence ID from the text and citations and requires it to exist in the deterministic analysis.

## 5. API (additive, Agent 5)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/corporate/entities` | entities with ≥1 snapshot: label, `data_nature`, snapshot count, latest snapshot/score |
| GET | `/api/corporate/entities/{id}/risk-changes` | snapshots (with labels for the HYPOTHETICAL scenario) + consecutive pairs (delta, direction, weights changed) |
| GET | `/api/corporate/entities/{id}/risk-changes/compare?previous_snapshot_id=&current_snapshot_id=` | deterministic comparison (default: last two). Fewer than 2 snapshots → `status: INSUFFICIENT_HISTORY`, `insufficient_history: true` (no fabricated analysis). Invalid ids / reversed order → 422 |
| POST | `/api/corporate/entities/{id}/risk-changes/explain` | `{previous_snapshot_id?, current_snapshot_id?}` → analysis + grounded explanation |
| POST | `/api/corporate/demo/hypothetical-change` | idempotent seeding of the labelled HYPOTHETICAL scenario |

## 6. Frontend

New Agent 5 sidebar page **Risk Change** (`Risk Change Intelligence`), existing pages unchanged:
- **Controls**: entity selector (REAL / MOCK / HYPOTHETICAL badge), previous/current snapshot selectors, comparison quick-picks, "Seed HYPOTHETICAL demo scenario" button.
- **A. Risk Change Overview**: previous/current score with snapshot ids & times, absolute change, direction, weight-difference notice, four decomposition cards (risk-data effect, weight effect, interaction, total), attributed split + exactness chip, counterfactuals, weight-change chips, data completeness, evidence confidence (independent), limitations.
- **B. Dimension Change Analysis**: diverging contribution-change bar chart + table of all six dimensions (prev/curr score, Δ score, effective weights, contributions, Δ contribution, effect split, availability).
- **C. Contribution Waterfall**: floating-bar bridge from previous to current score; Σ steps vs total vs rounding residual.
- **C. Risk Driver Explorer**: sorted drivers with evidence/attribution tiers, expandable detail, clickable related events/evidence.
- **Events** panel and **D. Evidence Change Timeline** (newly added / upgraded / downgraded / newly contradicted / contradiction resolved / source changed / no longer referenced; "Historical Evidence Not Available" notice for legacy snapshots).
- **E. AI Change Explanation**: button → grounded narrative with mode badge, grounding status (IDs checked), citations.
- **F. Drill-down**: clicking a dimension row/bar, driver reference, event or evidence opens a side drawer with the dimension effect split, or event/evidence details (previous/current status, status basis, source link, related drivers/events/evidence). Drawer closes with ✕ or Esc.
- **Insufficient history** state: message, recorded snapshots table, requirements — no charts or fabricated deltas.

Visual language follows the existing Agent 5 dark teal design (`.rc-*` classes; Manrope headings; red = risk-increasing, teal = risk-decreasing, neutral grey).

## 7. Demos

### Real data (existing real snapshots)
| Demo | Entity | Snapshots | Result |
|---|---|---|---|
| Real — unchanged | `mon-lkq` (LKQ) | `snap-2337d9f3a9ca` (30.0) → `snap-8bb3c7207d08` (30.0) | UNCHANGED, Δ 0.00; data effect 0, weight effect 0; exact match; 2 events in both (time-window basis, INFERRED); "Historical Evidence Not Available" (legacy snapshots); no drivers. The explanation states weights identical and no contribution changed. |
| Real — unchanged (3 snapshots) | `mon-applied-aerospace-defense` | last two 15.0 → 15.0 | UNCHANGED; same legacy basis. |
| Real — insufficient history (Demo 4) | `mon-servicenow-inc` (1 snapshot), `mon-gof` (1 snapshot) | — | `INSUFFICIENT_HISTORY`: "Only 1 assessment snapshot(s) recorded… No change analysis is generated." Explanation returns the same message; no analysis is produced. |
| Real — MOCK entity | `MOCK-CO` | 43+ snapshots (identical) | UNCHANGED, data nature MOCK (labelled "MOCK demo entity — not a real company"). |

Real snapshots predate Phase 13A context recording, so per-evidence status transitions are correctly reported as not available for these legacy pairs. No real pair with a score increase/decrease exists in the current data (all real entities either have one snapshot or identical scores), so Demos 1–3 use the clearly-labelled HYPOTHETICAL scenario below — no fake history was inserted into any real entity.

### HYPOTHETICAL scenario (`HYPOTHETICAL-DEMO-CO`, all events/evidence prefixed `hyp-`, descriptions `[HYPOTHETICAL]`, PROVISIONAL dimension points)
| Scenario | Snapshots | Scores | Decomposition |
|---|---|---|---|
| Demo 1 — Risk increased | S1 → S2 | 13.33 → 38.75 (Δ +25.42) | data_only +25.4167, weight_only 0, interaction 0, exact. Contribution changes: Cyber & Network +13.3333 (score 5→60, ew 0.3333→0.25), Reputation +7.5 (newly available), Legal & Regulatory +5.8333 (score 20→50), Operational −1.25 (weight/renormalization only). Events added: `hyp-evt-cyber-2` (ransomware), `hyp-evt-rep-1` (negative media). Evidence: upgraded `hyp-evid-cyber-1` pending→verified; newly added `hyp-evid-legal-1c`, `hyp-evid-cyber-2`, `hyp-evid-rep-1`. Driver tiers HYPOTHETICAL / attribution OBSERVED or INFERRED. |
| Demo 2 + 3 — Risk decreased with evidence changes | S2 → S3 | 38.75 → 26.67 (Δ −12.08) | data_only −12.0833. Contribution changes: Reputation −7.5 (no longer available — contradicted evidence), Cyber & Network −5.0, Operational +1.25 (renormalization), Legal & Regulatory −0.8333. Evidence: newly contradicted `hyp-evid-cyber-1`, `hyp-evid-rep-1`; downgraded `hyp-evid-legal-1c` verified→partially_supported; newly added contradicted `hyp-evid-legal-1d`. 3 event status changes. **Evidence changes that did not by themselves change the score are still listed**: e.g. `hyp-evid-legal-1d` (newly added, contradicted, 0 provisional points) leaves the Legal & Regulatory score at 35 — its evidence driver has `impact_value: null` and the explanation states that evidence status alone does not change the risk score (risk_score is computed from dimension scores). |
| Weight change only | S3 → S4 | 26.67 → 29.67 (Δ +3.00) | data_only 0, weight_only +3.0, interaction 0; weights Legal 40%, Cyber 20%, Operational 15%; risk-data unchanged. |
| Demo 3 — evidence confidence independent | any pair | — | e.g. S3→S4 evidence confidence 0.4643 → 0.4643 while weight-only change; evidence-confidence driver is `attribution_tier: INDEPENDENT`, impact_value null. |

Screenshots (`C:\Users\yingm\AppData\Local\Temp\agent5_audit`): `p13_increased_overview.png` (full page, S1→S2),
`p13_drivers_expanded.png`, `p13_drawer_dimension.png`, `p13_drawer_evidence.png`, `p13_explanation.png`,
`p13_decreased.png` (S2→S3), `p13_drawer_evidence_changed.png`, `p13_weight_only.png` (S3→S4),
`p13_insufficient.png` (mon-servicenow-inc), `p13_real_unchanged.png` (mon-lkq, legacy basis + Historical Evidence Not Available).

## 8. Tests

- `backend/tests/test_change_intelligence.py` — **17 passed**: data-only exact decomposition & waterfall residual; weight-only change (data_only 0, weight 10, per-dim breakdown); data+weight with non-zero interaction and exact sums; availability added/removed (missing never zero); empty snapshot not comparable; evidence status transitions (upgraded/downgraded/newly contradicted/contradiction resolved/source changed/no longer referenced/newly added/unchanged) and event status derivation; legacy snapshots → Historical Evidence Not Available + time-window basis; event added/removed + uncertain cluster match; drivers sorting/tiers/required fields + HYPOTHETICAL tier; rule-based explanation grounding & citations; grounding rejects invented IDs; unchanged wording; API: insufficient history + entity list; real flow compare + explain (context recording verified); compare validation errors; LLM explain valid → AI_GENERATED, invalid citations → RULE_BASED_FALLBACK with rejected citations, LLM failure → fallback; HYPOTHETICAL scenario demo (increased / decreased with evidence changes / weight only), labels, idempotency.
- Full backend suite: **153 passed, 2 failed** — the 2 failures are the pre-existing `transaction_fraud_v1` tests (`test_api.py::test_same_transaction_can_be_rescored_with_another_profile`, `test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`). Contract freeze tests pass (frozen models untouched).
- Frontend `npm run build`: passed (2536 modules). `node --test tests/intel.test.mjs`: 8 passed.
- Playwright (Edge headless) walkthrough of the new page: hypothetical S1→S2/S2→S3/S3→S4, driver expand, waterfall click → dimension drawer → evidence drawer, evidence item click → evidence drawer, AI explanation (RULE_BASED_GROUNDED, grounding valid, 12 IDs checked), insufficient history (ServiceNow), real unchanged (LKQ), MOCK entity; console errors only the pre-existing favicon 404.

## 9. Unresolved limitations

- Legacy snapshots (created before Phase 13A) have no recorded per-evidence status context → status transitions cannot be computed for pairs involving them; UI shows "Historical Evidence Not Available". Event presence for legacy snapshots is inferred from `created_at` (INFERRED time-window basis).
- Real data currently contains no score increase/decrease pair (real entities have one snapshot or unchanged scores); Demos 1–3 rely on the labelled HYPOTHETICAL scenario. Real data only supports "unchanged" and "insufficient history".
- Event/evidence → score attribution is rule-based (dimension membership); individual event/evidence isolated score impact is not isolable from a weighted-mean model and is deliberately not claimed (`impact_value: null`, attribution INFERRED).
- Weight-only changes cannot change the score when only one dimension is available (effective weight always 1.0) — a property of the frozen scoring rule, documented by the decomposition showing weight_only 0 for such snapshots.
- The LLM explanation path was exercised with a fake adapter in tests and returns RULE_BASED_GROUNDED live when no DeepSeek key is configured; numerical claims in LLM text are not exhaustively verified beyond identifier grounding.
- Driver `impact_value` rows are overlapping views of the same decomposition and are not meant to be summed.
- The snapshot context table grows one row per assessment (same growth pattern as snapshots); no retention policy yet.

## 10. Suggested next phase

1. Backfill/record context for future monitoring runs only; optionally add a "context version" marker to make legacy-vs-recorded explicit in the snapshot list.
2. Evidence lifecycle: allow Agent 4 re-verification to update evidence status (with snapshot contexts now capturing transitions, the analysis will show upgrades/downgrades automatically).
3. Multi-snapshot trend view: compare N snapshots (chained waterfall) and flag the largest change between consecutive snapshots.
4. Export a grounded change report (PDF/JSON) reusing the same analysis object.
5. Optional: verify LLM numeric claims by checking that any number in the narrative appears in the analysis (in addition to ID grounding).
