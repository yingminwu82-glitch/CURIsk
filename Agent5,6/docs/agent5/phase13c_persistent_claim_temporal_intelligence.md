# Agent 5 / CURisk — Phase 13C Persistent Claim & Temporal Risk Intelligence

> Risk Score tells how much risk is assessed. Persistent Claims tell what risk propositions remain, emerge, evolve
> or resolve. Evidence Evolution tells why the understanding changes.

Scope: Agent 5 only. No changes to Agents 1–4, Agent 6, Orchestrator, Main Dashboard, `transaction_fraud_v1`, the
scoring formula, the evidence-confidence formula, or the frozen Corporate Risk API Contract v1.0.0 (new capabilities
are additive internal tables + new `/api/corporate/...` endpoints). `.env` was never read or modified. No new Python or
npm dependency was added.

This phase also delivers the five follow-ups proposed after Phase 13B: (1) persistent Risk Claims as first-class
records with cross-assessment transitions and a Claim Change view; (2) evidence status changes (e.g. Agent 4
re-verification recorded in a newer snapshot context) are surfaced as claim transitions between snapshots;
(3) a labelled Evidence Quality composite **system index**; (4) graph export SVG/PNG and audit-trail PDF (print);
(5) an evaluated layout improvement (barycenter ordering; `@dagrejs/dagre` MIT deferred — see §12).

## 1. Files added / modified

### Backend (Agent 5)
| File | Change |
|---|---|
| `app/agents/agent5/models/claim_intelligence_entities.py` | **new** — `PersistentClaim`, `ClaimObservation`, `ClaimObservationEvidence`, `ClaimResolutionRecord` |
| `app/agents/agent5/services/claim_intelligence.py` | **new** — identity matching, lifecycle engine, observation processing, pairwise comparison, timeline, evidence evolution, longitudinal, overview, resolution records, AI-explain context |
| `app/agents/agent5/services/claim_explainer.py` | **new** — grounded AI evolution explanation (rule-based + LLM) with 9 validation checks |
| `app/agents/agent5/services/claim_demo.py` | **new** — labelled HYPOTHETICAL demo scenarios (5-assessment lifecycle scenario + 2-assessment risk-score-independence scenario) |
| `app/agents/agent5/schemas/claim_intelligence.py` | **new** — request / explanation schemas |
| `app/agents/agent5/services/evidence_intelligence.py` | **added** Evidence Quality composite **SYSTEM_INDEX** (`quality_index`) to the quality report (additive; confidence formula untouched) |
| `app/agents/agent5/services/deepseek_adapter.py` | **added** `generate_claim_evolution_explanation` (reuses the existing DeepSeekProvider) |
| `app/agents/agent5/routes.py` | **added** Phase 13C endpoints (existing endpoints unchanged) |
| `tests/test_claim_lifecycle.py` | **new** — 11 tests; `tests/test_evidence_intelligence.py` +1 test (quality index) |

### Frontend (Agent 5 workspace)
| File | Change |
|---|---|
| `src/agents/agent5/pages/lifecycle/ClaimLifecyclePage.tsx` | **new** — Claim Lifecycle Intelligence workspace (6 tabs) |
| `src/agents/agent5/pages/lifecycle/shared.tsx` | **new** — lifecycle/change chips, timeline list, persistent-claim detail drawer, AI Evolution Explanation block |
| `src/agents/agent5/pages/evidence/provenanceExport.ts` | **new** — SVG builder + PNG rasterisation (canvas) + download helper |
| `src/agents/agent5/pages/evidence/auditPrint.ts` | **new** — print-ready audit-trail report (browser print dialog → PDF; HTML download fallback) |
| `src/agents/agent5/pages/evidence/ProvenanceVisualiser.tsx` | SVG/PNG export buttons, deep-link node focus (`pendingNodeFocus`), barycenter layout with edges |
| `src/agents/agent5/pages/evidence/EvidenceProvenancePage.tsx` | accepts deep-link `intent` (entity / assessment / evidence) from Claim Lifecycle |
| `src/agents/agent5/pages/evidence/layout.ts` | barycenter ordering pass (crossing reduction) |
| `src/agents/agent5/pages/evidence/AuditTrailTab.tsx` | "Export PDF (print)" |
| `src/agents/agent5/pages/evidence/QualityTab.tsx`, `shared.tsx` | quality composite index (summary + per-row + drawer) |
| `src/agents/agent5/components/Sidebar.tsx`, `src/agents/agent5/Agent5Workspace.tsx` | `Claim Lifecycle` nav item + cross-page provenance intent |
| `src/shared/services/api.ts`, `src/shared/types/index.ts` | API wrappers + types |
| `src/index.css` | `.lc-*` styles, export button, select fixes |

## 2. Database migration

No destructive migration. Four new Agent 5 tables are created by the existing `Base.metadata.create_all` at app
startup (and were created in `fraud_radar.db` before seeding):
- `corporate_persistent_claims` (mutable projection: current lifecycle, latest verification, anchors, match basis)
- `corporate_claim_observations` (immutable per-assessment observation)
- `corporate_claim_observation_evidence` (immutable evidence snapshot per observation)
- `corporate_claim_resolution_records` (explicit resolution results)

Existing tables (`corporate_risk_events`, `corporate_evidence`, `corporate_assessment_snapshots`,
`corporate_assessment_contexts`, …) are only read.

## 3. New API (additive, under `/api/corporate`)

| Method | Path | Purpose |
|---|---|---|
| POST | `/claims/persistent/sync` | create immutable observations for assessments of an entity that have none yet (idempotent) |
| GET | `/claims/persistent?entity_id=&lifecycle_status=&dimension=&change_type=&assessment_id=&limit=&offset=` | persistent claim list (lazy sync; filters; pagination) |
| GET | `/claims/persistent/{id}` | detail: observations, evidence evolution, timeline, resolution records, match explanation, limitations |
| GET | `/claims/persistent/{id}/observations` | observation history |
| GET | `/claims/persistent/{id}/timeline` | temporal timeline events |
| GET | `/claims/persistent/{id}/evidence-evolution` | per-evidence evolution across observations |
| POST | `/claims/persistent/{id}/resolutions` | record an explicit resolution result for an unprocessed future assessment (409 if already processed → observations immutable) |
| GET | `/entities/{id}/claim-changes?assessment_id=` | claim changes of an assessment vs the previous chronological assessment (first assessment → `no_previous_assessment: true`) |
| GET | `/entities/{id}/claim-compare?previous_assessment_id=&current_assessment_id=` | pairwise comparison of any two assessments (default: last two) |
| GET | `/entities/{id}/claim-lifecycle-overview?assessment_id=` | Module 1 overview numbers |
| GET | `/entities/{id}/claim-longitudinal?persistent_claim_id=` | Module 6 full history (per assessment + observations) |
| POST | `/entities/{id}/claim-evolution-explain` | grounded AI evolution explanation (pairwise or persistent-claim scope) |
| POST | `/demo/hypothetical-claims` | idempotent seeding of the clearly-labelled HYPOTHETICAL claim scenarios |

Validation: unknown entity → 404; unknown / reversed / incomplete assessment ids → 422; unknown persistent claim → 404;
empty resolution note → 422; resolution for an already processed assessment → 409.

## 4. Identity Matching Engine (`IDENTITY_MATCHING_RULES_V1`)

Deterministic; LLM is never used. Candidates are always restricted to the **same entity** (different entities are never
compared or merged).

| Result | Rule |
|---|---|
| `MATCHED` | **M1**: the claim's stable `event_id` is already an anchor event of an existing persistent claim (certainty 0.95) |
| `UNCERTAIN` | **M2**: two or more possible-match candidates tie (score difference ≤ 0.05) → ambiguous → independent record kept (candidates listed) |
| `POSSIBLE_MATCH` | **M3 + M4**: event type matches, risk dimension matches, normalized proposition similarity ≥ 0.70 and composite score ≥ 0.70 → candidate retained in `match_basis.candidate_persistent_claim_ids`, **never auto-merged** (a new persistent claim is created with `match_result = POSSIBLE_MATCH`, change type `UNCERTAIN_MATCH`) |
| `NEW` | **M0**: no candidate qualifies |

Similarity features (all recorded in `match_basis.features`): proposition similarity = 0.5·token Jaccard + 0.5·char-bigram
Dice over a normalized proposition (lower-case, non-alphanumeric stripped); event-type match; dimension match; evidence
overlap (Jaccard); event-time match (same instant). Score = 0.45·similarity + 0.20·type + 0.15·dimension + 0.10·evidence
overlap + 0.10·time. Text similarity alone can never produce `MATCHED`. The pipeline cluster id is not used as an identity
anchor (it is per event type, not per event).

## 5. Claim Lifecycle Engine (`CLAIM_LIFECYCLE_RULES_V1`)

Three separate layers: **Persistent lifecycle** (NEW / PENDING / SUPPORTED / PARTIALLY_SUPPORTED / CONTRADICTED /
RESOLVED / INACTIVE / UNCERTAIN), **observation verification status** (Phase 13B rules reused unchanged:
`EvidenceIntelligenceService.build_claims` — R0–R6), and the **evidence four-state**.

| Event | Lifecycle after | Transition / change types |
|---|---|---|
| first observation | `NEW` | `NEW_CLAIM` (plus `UNCERTAIN_MATCH` if POSSIBLE_MATCH/UNCERTAIN; plus `RESOLVED` if explicit resolution evidence) |
| observed again | mapped from verification: SUPPORTED→SUPPORTED, PARTIALLY_SUPPORTED→PARTIALLY_SUPPORTED, PENDING_VERIFICATION→PENDING, CONTRADICTED→CONTRADICTED, INSUFFICIENT_EVIDENCE→UNCERTAIN | `STATUS_UPGRADED` / `STATUS_DOWNGRADED` (rank INSUFFICIENT_EVIDENCE=CONTRADICTED=0 < PENDING_VERIFICATION=1 < PARTIALLY_SUPPORTED=2 < SUPPORTED=3) |
| new/contradicted evidence | same mapping | `CONTRADICTION_ADDED` (+ `STATUS_DOWNGRADED` when applicable) |
| contradicting evidence no longer observed, not re-observed as supporting | mapping of verification | `CONTRADICTION_REMOVED` — **not** `CONFLICT_RESOLVED` |
| previously contradicting evidence re-observed as verified/partially_supported (explicit re-verification in a recorded observation) | mapping of verification | `CONFLICT_RESOLVED` |
| status same but evidence snapshot differs | unchanged | `EVIDENCE_CHANGED` |
| nothing changed | unchanged | `CONTINUING_CLAIM` |
| explicit resolution record applies (recorded for this or an earlier assessment) **or** a verified evidence carries the recorded resolution marker `resolution=claim_resolved` / `resolution=confirmed_resolved` in `verification_notes` | `RESOLVED` | `RESOLVED` (only when it was not already RESOLVED) |

`CONTRADICTION_REMOVED` vs `CONFLICT_RESOLVED`: removing contradicting evidence without explicit re-verification/
resolution evidence is only a removal; `CONFLICT_RESOLVED` requires the contradicting evidence to be recorded as
supportive again. `RESOLVED` requires an explicitly recorded resolution result (`ClaimResolutionRecord`) or explicit
resolution evidence — absence of events/evidence or non-reappearance never triggers it.

### NOT_OBSERVED vs RESOLVED vs INACTIVE
- **NOT_OBSERVED** is an *observation result* and a *change type*: the claim was not part of that assessment's scope.
  It does not change lifecycle by itself, and never means resolved or "risk gone".
- **RESOLVED** only via explicit resolution (see above). It persists through later assessments (including NOT_OBSERVED).
- **INACTIVE** only under a labelled system rule: the claim is not observed, the assessment has a recorded context and
  the claim's risk dimension has an available dimension score (coverage = COVERED), and this is the **2nd consecutive
  covered non-observation** (`INACTIVE_AFTER_CONSECUTIVE_COVERED_NOT_OBSERVED = 2`, `CLAIM_LIFECYCLE_RULES_V1` — a
  system analysis rule, not an approved methodology). With insufficient coverage (legacy snapshot or no dimension
  score) the observation stays `NOT_OBSERVED` + `INSUFFICIENT_COVERAGE`, lifecycle unchanged — never `INACTIVE`.

## 6. Historical integrity (observations & evidence snapshots)

- Observations are written once per (assessment, persistent claim) and never updated. `ensure_processed` skips any
  assessment that already has observations; there is no update/delete API. 409 for retroactive resolution records.
- `ClaimObservationEvidence` stores, for each observation, the evidence id, event id, source id/name/URL, the status
  **at observation** (from the recorded snapshot context; for legacy snapshots the current recorded state is explicitly
  labelled `CURRENT_RECORDED_STATE`), the relationship (SUPPORTING / CONTRADICTING / PENDING), recorded independent
  sources / independence status, and a provenance reference (URL, notes, published/collected, status basis).
- Changing current evidence rows later never rewrites stored observations or snapshots (tested).

## 7. Legacy context handling

Legacy snapshots (no Phase 13A context) are processed with `observation_basis = CURRENT_RECORDED_STATE` and a limitation
"LEGACY assessment: …"; the evidence snapshot's `provenance_reference.status_basis` records the same. Not-observed
claims on a legacy snapshot always get `INSUFFICIENT_COVERAGE`. The explanation validator enforces
`HISTORICAL_CONTEXT_HONESTY` (narrative must mention legacy / CURRENT_RECORDED_STATE when legacy observations are in scope).

## 8. Pairwise Comparison & Longitudinal Tracking

`pairwise(entity, prev, curr)`: for every persistent claim existing at `curr`, based on the two stored observations:
- claim created after `prev` → `NEW_CLAIM` (or `UNCERTAIN_MATCH` primary if match result is POSSIBLE_MATCH/UNCERTAIN);
- observed in both → evidence diff between the two evidence snapshots (new / removed / status changed / contradiction added / removed / conflict resolved, using the ever-contradicted history up to `prev`) plus status change, resolution, and `INACTIVE` from lifecycle changes → change types + primary change type (priority RESOLVED > CONFLICT_RESOLVED > CONTRADICTION_ADDED > CONTRADICTION_REMOVED > INACTIVE > STATUS_UPGRADED > STATUS_DOWNGRADED > UNCERTAIN_MATCH > NEW_CLAIM > NOT_OBSERVED > EVIDENCE_CHANGED > CONTINUING_CLAIM);
- observed → not observed → `NOT_OBSERVED` (+ `INACTIVE` / `INSUFFICIENT_COVERAGE`);
- not observed → observed → `CONTINUING_CLAIM` (+ evidence new);
- not observed in both → included only on lifecycle change or when coverage is insufficient.
Each change carries before/after statuses & lifecycles, evidence changes, match certainty/basis, coverage, explanation, rules, limitations.
The response also exposes `risk_change` (from recorded snapshot risk scores only, with `risk_score_changed`),
`claims_summary`, aggregated `evidence_summary`, `coverage` comparison, `substantive_intelligence_change` and
`risk_score_unchanged_but_claims_changed` (Demo C), plus an independence note and limitations.

`longitudinal(entity, persistent_claim_id?)`: all assessments in chronological order with each observation
(result, verification, lifecycle before→after, change types, evidence snapshot, explanation), optionally filtered to one
persistent claim. `claim-changes?assessment_id=` is the pairwise comparison against the previous chronological assessment.

**Risk score independence**: the lifecycle/observation code never writes risk scores or evidence confidence. The
snapshot `risk_score` and `evidence_confidence_snapshot` captured before and after claim processing are identical (tested).

## 9. Frontend — Claim Lifecycle Intelligence (Agent 5 sidebar → `Claim Lifecycle`)

| Module | Where | Content |
|---|---|---|
| 1 Lifecycle Overview | tab `Lifecycle Overview` | entity / assessment scope, HYPOTHETICAL banner, 10 KPI cards (total persistent claims, new, continuing, status changes, newly supported, newly contradicted, resolved, inactive, uncertain/insufficient coverage, conflict resolved), distribution by lifecycle & verification, AI explanation |
| 2 Claim Change Explorer | tab `Claim Changes` | risk-score panel (independent), summary chips, filters (dimension / lifecycle / change type), change table with evidence changes & match certainty; click → claim drawer; evidence summary; AI explanation |
| 3 Persistent Claim Detail | drawer (from any tab) | persistent claim ID, canonical proposition, entity, dimension, event type, anchor events, lifecycle, latest verification, first/last observed, identity match certainty + match explanation (rules / candidates / note), current evidence snapshot grouped supporting/contradicting/pending, observation history (status, transition, evidence snapshot table, evidence changes, rules, limitations), evidence evolution, timeline, resolution records, AI explanation, open in Evidence Provenance |
| 4 Temporal Timeline | tab `Timeline & Evidence` | claim selector → full timeline (claim created, verification pending, new evidence, evidence verified/contradicted, status up/down, contradiction added/removed, conflict resolved, resolved, inactive, not observed, legacy context) with observation id + assessment + basis/tier, plus inline evidence evolution |
| 5 Pairwise Comparison | tab `Compare Assessments` | any two assessments: risk score panel, summary chips, change table, evidence summary, coverage comparison, limitations, AI explanation, open Evidence Provenance Visualiser for the current assessment, deep links to evidence |
| 6 Longitudinal Tracking | tab `Longitudinal Tracking` | assessments chronological; per assessment all persistent-claim observations (filter to one claim); click → drawer |
| 7 Evidence Evolution | within drawer + `Timeline & Evidence` tab + reused Visualiser | evidence timeline per evidence (status per assessment, status changes, "no longer associated" — not revoked); evidence chips/buttons deep-link into the Phase 13B **Evidence Provenance Visualiser** (entity/assessment selected, evidence node focused & highlighted) — no second graph implementation |

### Phase 13B follow-ups implemented in this phase
- **Persistent claims / claim changes** — the three-layer model + all tabs above.
- **Agent 4 re-verification → claim transitions** — when a recorded snapshot context shows an evidence status change
  (e.g. pending → verified, verified → contradicted, contradicted → verified), the next observation records
  `EVIDENCE_STATUS_CHANGED` / `STATUS_UPGRADED|DOWNGRADED` / `CONTRADICTION_ADDED|REMOVED` / `CONFLICT_RESOLVED` and the
  pairwise comparison shows the migration (tests; HYPOTHETICAL scenario simulates this re-verification; Agent 4 code
  itself is not modified).
- **Evidence Quality composite system index** — `quality_index` per evidence & mean: traceability (40%) + independence
  (35%) + temporal freshness (25%, max(0, min(1, 1 − age/365))), 0–100, labelled
  `SYSTEM_INDEX_NOT_APPROVED_METHODOLOGY`; shown in Evidence Quality cards, table column and drawer with component basis;
  it never changes Evidence Confidence or the risk score.
- **Graph SVG/PNG export & Audit Trail PDF** — Visualiser toolbar `SVG` and `PNG` (2× rasterisation via canvas) export
  the visible graph from the deterministic layout; Audit Trail tab `Export PDF (print)` opens a print-ready report
  (popup + `window.print()`, HTML download fallback if popups are blocked). No new dependency.
- **Layout improvement** — barycenter ordering pass in `layout.ts` (each later layer ordered by the mean y of its
  positioned parents). `@dagrejs/dagre` (MIT) evaluated: not adopted for now (one assessment scope has ≤ a handful of
  nodes per layer; the pass is ~30 lines and dependency-free). Revisit if graphs grow beyond a single assessment.

## 10. Demos

Real entities (existing data, lazily processed): `mon-servicenow-inc` 2 persistent claims, `mon-lkq` 2,
`mon-applied-aerospace-defense` 1, `mon-gof` 1 snapshot → 2 NEW claims, `MOCK-CO` 3, `HYPOTHETICAL-DEMO-CO` 5 claims
(1 SUPPORTED, 1 PARTIALLY_SUPPORTED, 3 CONTRADICTED). Their first observations on legacy snapshots are labelled
`CURRENT_RECORDED_STATE`.

Hypothetical scenarios (entity ids prefixed `HYPOTHETICAL-`, event/evidence ids `hyp2-`/`hyp3-`, descriptions
`[HYPOTHETICAL]`), seeded with `POST /api/corporate/demo/hypothetical-claims`:

**HYPOTHETICAL-CLAIM-DEMO** — 5 assessments: A1 `snap-023b4023c24c` (5.0), A2 `snap-e9adc15c1ef0` (37.5),
A3 `snap-0d5e3b1db32e` (37.5), A4 `snap-506aa2839095` (35.0), A5 `snap-8d1af1be675a` (45.0).

| Demo | Pair | Result |
|---|---|---|
| A — PENDING → SUPPORTED | A1 → A2 | legal lawsuit claim matched by stable event id (`MATCHED`, 0.95) → `STATUS_UPGRADED`; evidence `hyp2-evid-legal-1` pending → verified, new `hyp2-evid-legal-3` verified (2 independent sources) → SUPPORTED (R3+R4); 3 new claims (cyber, operational, reputation); risk 5.0 → 37.5 |
| B1 — contradiction added | A2 → A3 | lawsuit claim `CONTRADICTION_ADDED` + `STATUS_DOWNGRADED` (SUPPORTED → CONTRADICTED); contradicting `hyp2-evid-legal-2`; newly contradicted 1 |
| B2 — CONTRADICTION_REMOVED ≠ CONFLICT_RESOLVED | A3 → A4 | `hyp2-evid-legal-2` no longer observed → `CONTRADICTION_REMOVED` (+ `STATUS_UPGRADED`); `CONFLICT_RESOLVED` **not** set, conflict_resolved count 0; operational claim `NOT_OBSERVED` (coverage COVERED, 1st → lifecycle stays SUPPORTED); reputation claim `NOT_OBSERVED` + `INSUFFICIENT_COVERAGE` (dimension unavailable) |
| B3/D — CONFLICT_RESOLVED, INACTIVE, NOT_OBSERVED | A4 → A5 | `hyp2-evid-legal-2` re-observed as verified → `CONFLICT_RESOLVED` (ever-contradicted history); operational claim 2nd consecutive covered non-observation → `INACTIVE`; reputation claim `NOT_OBSERVED` + `INSUFFICIENT_COVERAGE` (never INACTIVE); cyber claim `CONTINUING_CLAIM` |
| Long range | A1 → A5 | same legal persistent claim → SUPPORTED with `STATUS_UPGRADED`; operational → `NEW_CLAIM` relative to A1 (not yet existing); A2 → A5 → `INACTIVE` / `NOT_OBSERVED`+`INSUFFICIENT_COVERAGE` |

**HYPOTHETICAL-INDEPENDENCE-DEMO** — C1 `snap-6066e48f851f` (62.0) → C2 `snap-bfc928b2ad73` (62.0):
**Demo C** risk score `UNCHANGED` (62 → 62), claim `PENDING_VERIFICATION → SUPPORTED` (`STATUS_UPGRADED`), evidence
`hyp3-evid-legal-1` pending → verified + new `hyp3-evid-legal-2`; `risk_score_unchanged_but_claims_changed = true`,
`substantive_intelligence_change = true`. Stored risk scores and evidence-confidence snapshots are byte-identical before
and after claim processing.

Verification outcomes (Playwright, Edge headless): overview KPIs (total 4, inactive 1, uncertain/insufficient 1, conflict
resolved 1), claim changes 4 rows, drawer with 5 observations + timeline, compare A4→A5 & A1→A5, AI evolution explanation
`RULE_BASED_GROUNDED` (grounding valid, 9 checks, 13 numbers), longitudinal 5 assessments / 17 observation rows,
timeline 22 events + 3 evidence-evolution items, deep link from timeline evidence → Evidence Provenance Visualiser focused
on `hyp2-evid-legal-1` (evidence node highlighted, right panel detail), SVG (16.9 KB) and PNG (386 KB) downloads, quality
SYSTEM_INDEX mean 96.8, Audit Trail printable report opened (3,140 chars), real entity `mon-servicenow-inc` overview (2 persistent claims).
Console errors: only the pre-existing favicon 404.

Screenshots (`C:\Users\yingm\AppData\Local\Temp\agent5_audit`): `p13c_overview.png`, `p13c_changes.png`,
`p13c_claim_drawer.png`, `p13c_claims.png`, `p13c_compare.png`, `p13c_compare_a1_a2.png`, `p13c_compare_ai.png`,
`p13c_longitudinal.png`, `p13c_timeline.png`, `p13c_claim_drawer_timeline.png`, `p13c_deeplink_provenance.png`,
`p13c_provenance_after_export.png`, `p13c_quality_index.png`, `p13c_real_entity.png`; exports under `downloads/`.

## 11. Tests

- `backend/tests/test_claim_lifecycle.py` — **11 passed**: proposition similarity; PENDING→SUPPORTED with identity match
  `MATCHED`, evidence changes and immutable history (later DB updates / new assessment never rewrite stored observations
  or evidence snapshots; sync idempotent); identity matching (entity isolation, POSSIBLE_MATCH not auto-merged with
  candidate retained, UNCERTAIN tie with two candidates, unrelated → NEW); PENDING→CONTRADICTED→RESOLVED via recorded
  resolution (409 retroactive, resolution persists); explicit resolution evidence marks RESOLVED on first observation;
  hypothetical claim demos end-to-end (A1→A2, A2→A3, A3→A4 contradiction removed ≠ resolved, A4→A5 conflict resolved /
  INACTIVE / NOT_OBSERVED + insufficient coverage, overview, detail, evidence evolution, timeline, long-range compare);
  risk score unchanged + confidence independence; legacy context labelled & never fabricated (legacy non-observation ≠
  INACTIVE); evidence no longer associated (not revoked) and re-appearing claim; lists/filters/pagination/entity isolation,
  longitudinal, validation errors; AI evolution explanation rule-based + 9 grounding checks + LLM valid / invented
  persistent claim id / ungrounded number / invalid status token / foreign entity id / legacy-honesty failure / LLM error.
- `backend/tests/test_evidence_intelligence.py` — **18 passed** (incl. new quality composite index test: labelled
  SYSTEM_INDEX, weights, mean, confidence snapshot unchanged).
- Full backend suite: **182 passed, 2 failed** — the 2 failures are the pre-existing `transaction_fraud_v1` tests
  (`test_api.py::test_same_transaction_can_be_rescored_with_another_profile`,
  `test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`). Contract freeze tests pass.
- Frontend `npm run build`: passed (2550 modules). `node --test tests/intel.test.mjs`: 8 passed.

## 12. Open limitations

- Observations are computed lazily (first API call / sync after a new assessment); they are not generated inside the
  `assess` transaction. Assessments already processed are never re-observed (immutability).
- Legacy snapshots: observations use the current recorded evidence state labelled `CURRENT_RECORDED_STATE`; historical
  status at that time is unavailable, and coverage is `INSUFFICIENT_COVERAGE` so legacy assessments never make a claim INACTIVE.
- Identity `MATCHED` relies on the stable event id (events persist across assessments in Agent 5). If upstream ever
  re-issues event ids for the same real-world event, only `POSSIBLE_MATCH`/`UNCERTAIN` candidates are produced (never auto-merged).
- Lifecycle `INACTIVE` uses a system rule (2 consecutive covered non-observations); thresholds are not an approved methodology.
  `RESOLVED` requires a recorded resolution result (Agent 5 API) or an explicit resolution-evidence marker in
  `verification_notes` — there is no human UI form for recording resolutions yet.
- Claim verification remains event-level (Phase 13B). Agent 4 itself is untouched; evidence status changes are only
  observed when a later snapshot context records them.
- `CONFLICT_RESOLVED` is derived from recorded evidence snapshots (an earlier contradicting evidence re-observed as
  supportive); it does not read an external resolution document.
- Pairwise comparison shows persistent claims existing at the current assessment; claims first created after the previous
  assessment are `NEW_CLAIM` relative to the previous one (documented semantics; e.g. A1→A5 treats A2 claims as new).
- Evidence Quality index is a labelled system composite; graph export is a static SVG/PNG of the current view (nodes/edges
  as positioned); audit PDF relies on the browser print dialog. `@dagrejs/dagre` not adopted (barycenter pass used).
- Heavy graphs (many nodes per assessment scope) rely on event-level collapse; no virtualisation beyond on-demand expansion.
