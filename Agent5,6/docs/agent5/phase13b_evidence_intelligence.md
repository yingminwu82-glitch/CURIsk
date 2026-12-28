# Agent 5 / CURisk — Phase 13B Evidence-to-Risk Intelligence

Scope: Agent 5 only (frontend workspace, backend service, additive internal model/API and tests).
No changes to Agents 1–4, Agent 6, Orchestrator, Main Dashboard, `transaction_fraud_v1`, the scoring formula,
the evidence-confidence formula, or the frozen Corporate Risk API Contract v1.0.0. `.env` was never read or modified.
No new Python or npm dependency was added.

## 1. Files added / modified

### Backend (Agent 5)
| File | Change |
|---|---|
| `app/agents/agent5/services/evidence_intelligence.py` | **new** — deterministic core: evidence views, risk claims + verification rules, provenance graph builder, evidence quality, evidence gaps, assessment audit trail, evidence explanation context |
| `app/agents/agent5/services/evidence_explainer.py` | **new** — grounded AI evidence explanation (rule-based + LLM), 6 grounding checks, numeric check, fallback |
| `app/agents/agent5/schemas/evidence_intelligence.py` | **new** — `EvidenceExplainRequest`, `EvidenceExplanation` (additive; `schemas/corporate.py` untouched) |
| `app/agents/agent5/services/deepseek_adapter.py` | **added** `generate_evidence_explanation(context)` on `CorporateDeepSeekAdapter` (reuses existing DeepSeekProvider) |
| `app/agents/agent5/routes.py` | **added** Agent 5 endpoints (existing endpoints unchanged): `GET /entities/{id}/evidence-graph`, `/claims`, `/claims/{claim_id}`, `/evidence-quality`, `/evidence-gaps`, `/audit-trails`, `/audit-trail/{snapshot_id}`, `POST /evidence-explain` |
| `tests/test_evidence_intelligence.py` | **new** — 17 tests |

No new DB tables were needed: Phase 13A's `corporate_assessment_contexts` is reused; the existing
`corporate_risk_events` / `corporate_evidence` / `corporate_assessment_snapshots` models are read-only inputs.

### Frontend (Agent 5 workspace)
| File | Change |
|---|---|
| `src/agents/agent5/pages/evidence/EvidenceProvenancePage.tsx` | **new** — page shell + 5 tabs, shared scope state (entity / assessment / claims / trails) |
| `src/agents/agent5/pages/evidence/ProvenanceVisualiser.tsx` | **new** — Evidence Provenance Visualiser (toolbar, left Claim Context, center React Flow graph, right Aggregator, bottom Assets) |
| `src/agents/agent5/pages/evidence/visualiserNodes.tsx`, `layout.ts` | **new** — unified custom node, layered layout, collapse state |
| `src/agents/agent5/pages/evidence/AggregatorPanel.tsx` | **new** — claim / node / edge detail renderer for the right panel |
| `src/agents/agent5/pages/evidence/ClaimsTab.tsx`, `QualityTab.tsx`, `GapsTab.tsx`, `AuditTrailTab.tsx`, `shared.tsx` | **new** — Claim Verification, Evidence Quality, Evidence Gaps, Assessment Audit Trail tabs + shared drawer/components |
| `src/agents/agent5/components/Sidebar.tsx`, `src/agents/agent5/Agent5Workspace.tsx` | added nav item `Evidence Provenance` and page wiring |
| `src/shared/services/api.ts`, `src/shared/types/index.ts` | API wrappers + types |
| `src/index.css` | appended `.ep-*` styles (graph canvas, nodes, three-column visualiser, tabs) |

## 2. Open-source research & licences

| Project | Licence | What it is | Decision |
|---|---|---|---|
| **@xyflow/react (React Flow / XYFlow)** | MIT | React node/edge graph library | **Reused (already a dependency from Phase 10)** — the largest possible reuse; custom gold/dark nodes, handles, edge markers, built-in zoom / pan / drag / fitView / controls |
| **Cytoscape.js** | MIT | Canvas graph theory library | Not adopted — would be a second graph engine; the requirement is to reuse `@xyflow/react` |
| **ELK.js (elkjs)** | EPL-2.0 | Layered graph layout engine (Eclipse) | Not adopted — weak copyleft licence + extra dependency; a deterministic small layered layout (`layout.ts`, ~50 lines) is sufficient for the 6-layer chain |
| **@dagrejs/dagre / dagre** | MIT | DAG layout | Not adopted — not needed for a fixed 6-layer layout |
| **NetworkX** | BSD-3-Clause | Python graph library | Not adopted — backend graph is a small acyclic chain; Python dict/set BFS is enough |
| **W3C PROV / prov (trungdong/prov)** | MIT | Provenance data model | Reference only — provenance is expressed as explicit snapshot/event/evidence/source ID chains; RDF/PROV export not needed |
| **react-cytoscapejs** | MIT | React wrapper for Cytoscape | Not adopted |

No new dependency was installed. The graph is rendered with the existing `@xyflow/react` 13; layout, collapse/expand, filtering, search, focus and export are custom code over backend-provided graph data.

## 3. Evidence Provenance Graph (Stage 2)

`GET /api/corporate/entities/{id}/evidence-graph?assessment_id=&dimension=&evidence_status=&claim_id=`

**Nodes** (`id` is a typed graph id, `data_id` is the real record id; every value comes from recorded data):
- `assessment:{snapshot_id}` — entity, risk_score, risk_level, assessment_time, model_version, context_status, completeness, missing_dimensions, evidence_state_basis
- `dimension:{dimension_id}` — dimension_score, effective_weight, weighted_contribution, availability, high_risk_dimension, event_ids, claim_ids
- `driver:{driver_id}` — stable derived id (`drv-` + sha1(entity|snapshot|dimension)), driver_type `DIMENSION_RISK_DRIVER`, attribution tier, related dimension, impact direction (`CONTRIBUTES_TO_RISK` / `NO_CONTRIBUTION` / `NO_SCORE_AVAILABLE`), impact value, evidence tier
- `event:{event_id}` — event_type, title, event_time, dimension, event_status (claim verification status), claim_id, presence_basis
- `evidence:{evidence_id}` — verification status, role (SUPPORTING/CONTRADICTING/PENDING), source name/url/type, published/collected/verified time, source reliability (recorded), independent sources, reprint flag, contradiction group, traceability + independence status, status_basis
- `source:{source_id}` — derived `src-` id from URL (or source name), source name, source type (heuristic, with basis), URL, publication time, related evidence, traceability status

**Edges** — every edge carries `relation`, `basis` and `tier` (OBSERVED or INFERRED):
- `ASSESSES_DIMENSION` (Assessment → Dimension, OBSERVED: snapshot scores + weights; label = score, hidden for unavailable dims)
- `HAS_RISK_DRIVER` (Dimension → Driver, OBSERVED)
- `ATTRIBUTED_EVENT` (Driver → Event, **INFERRED**: event-type taxonomy classification; dashed edge)
- `SUPPORTED_BY` / `CONTRADICTED_BY` / `PENDING_EVIDENCE` (Event → Evidence, OBSERVED: `evidence.event_id = event.event_id`)
- `FROM_SOURCE` (Evidence → Source, OBSERVED: `evidence.source_url` or `verification_notes source=`)

No edge is created from title similarity; an event without evidence has no evidence edge (no fabricated link); an evidence with no URL/source name has no source node. `dimension` / `evidence_status` / `claim_id` filters and a `claim` subgraph are applied server-side; the UI applies claim focus, dimension filter, evidence-status filter, collapse/expand and search on the fetched graph for one assessment.

## 4. Risk Claim Verification (Stage 3)

Claims are generated per corporate event in the assessment scope: `claim-` + sha1(entity|event|claim_type)[:12], deterministic template from the event type + recorded description (no LLM).

| Status | Deterministic rule (rules R0–R6, `DETERMINISTIC_CLAIM_RULES_V1`) |
|---|---|
| `INSUFFICIENT_EVIDENCE` | R0: no evidence linked to the event |
| `CONTRADICTED` | R1: any contradicting (contradicted) evidence present (+ R1B when supporting evidence also exists) |
| `PENDING_VERIFICATION` | R2: evidence exists but is pending only — never treated as supporting |
| `SUPPORTED` | R3 + R4: ≥1 verified evidence AND ≥2 distinct independent sources across verified evidence (from recorded `independent_sources` metadata, no unknown-independence evidence) AND no contradiction |
| `PARTIALLY_SUPPORTED` | R3 + R5 (verified evidence but single source / independence unknown) **or** R6 (only partially_supported evidence — `partially_supported` is never treated as verified) |

Key rules: duplicates/reprints from the same independent source count once; missing independence metadata → UNKNOWN (never guessed); absence of contradicting evidence alone never makes a claim Supported. Each claim returns: claim_id, entity_id, assessment_id, claim_text, claim_type, related_dimension, related_event_ids, supporting/contradicting/pending evidence ids, verification_status + label, verification_explanation, rules_applied, independence summary, first/last observed time, limitations, evidence_state_basis.

## 5. Evidence Quality Intelligence (Stage 4)

`GET /api/corporate/entities/{id}/evidence-quality?assessment_id=` — descriptive only; the evidence-confidence formula is unchanged.
- **Source traceability**: has URL / source name / published / collected → FULLY_TRACEABLE / PARTIALLY_TRACEABLE / NOT_TRACEABLE (+ basis).
- **Source independence**: independent_sources parsed from `verification_notes`; REPRINT_DETECTED / MULTIPLE_INDEPENDENT_SOURCES / SINGLE_SOURCE / UNKNOWN; per-claim duplicate-source corroboration risk (multiple supporting evidence backed by fewer distinct sources).
- **Evidence support**: existing four states (`verified`, `partially_supported`, `pending`, `contradicted`) unchanged.
- **Temporal relevance**: published / collected / event time, age at reference time (assessment snapshot time), flags `OLDER_THAN_WINDOW_SYSTEM_RULE` (365-day window, explicitly `SYSTEM_ANALYSIS_RULE`, not an approved standard), missing time fields, timestamp anomalies.
- **Evidence conflict**: claims with both supporting and contradicting evidence, contradicted evidence, contradiction groups, reprint flags, duplicate-source corroboration risks.
- **Source reliability**: shown exactly as recorded on the evidence row (`evidence.source_reliability`); when absent → Unknown (never invented).

## 6. Evidence Gap Detection (Stage 5)

`GET /api/corporate/entities/{id}/evidence-gaps?assessment_id=` — deterministic rules, grouped by dimension:
`HIGH_RISK_DIMENSION_NO_SUPPORT`, `EVENT_WITHOUT_EVIDENCE`, `CLAIM_NO_VERIFIED_SUPPORT`, `UNRESOLVED_CONTRADICTION`, `EVIDENCE_MISSING_SOURCE_URL`, `INDEPENDENCE_UNKNOWN`, `MISSING_TIME_FIELDS`, `LEGACY_SNAPSHOT_NO_CONTEXT`, `SINGLE_SOURCE_DEPENDENCE`, `KEY_RISK_EVIDENCE_UNCONFIRMED`, plus `DIMENSION_SCORE_WITHOUT_SUPPORTING_EVENT`.
Each gap: gap_id, gap_type, related dimension/event/claim/evidence/snapshot ids, severity `DESCRIPTIVE_HIGH/MEDIUM/LOW` (explicitly a descriptive attention priority, **not** a risk level), detection_reason, missing_information, recommended_verification_action.

## 7. Assessment Evidence Audit Trail (Stage 6)

Reuses `corporate_assessment_contexts`; `GET /audit-trails` lists snapshots with `RECORDED_CONTEXT` vs `LEGACY_CONTEXT_UNAVAILABLE`.
`GET /audit-trail/{snapshot_id}` returns: context status + label, events included (presence basis), evidence included (status at assessment time, role at assessment time, presence basis, source, published, collected), supporting / contradicting / pending evidence ids (recorded context only), events/evidence not included (created later), derived relations with tier (EVENT_TO_DIMENSION INFERRED, EVENT_PRESENCE OBSERVED/INFERRED, EVIDENCE_TO_EVENT OBSERVED), unavailable information, limitations.
**Legacy snapshots**: `LEGACY / HISTORICAL CONTEXT UNAVAILABLE`; `status_at_assessment = null`, `status_basis = NOT_RECORDED_LEGACY`, `presence_basis = CREATION_TIMESTAMP_RECONSTRUCTED_INFERRED`, supporting/contradicting counts `null`; the current row status appears only in a separate "current recorded status (reference only — not the historical status)" column. Current status is never used to infer the historical status.

## 8. AI Evidence Explanation (Stage 8)

`POST /api/corporate/entities/{id}/evidence-explain {assessment_id?, claim_id?}` → `{generation_mode, explanation{claim_summary, chain_of_evidence, evidence_interpretation, source_independence, evidence_gaps_summary, open_verification_questions}, citations, grounding}`.
Modes: `RULE_BASED_GROUNDED` (deterministic builder; always available), `AI_GENERATED` (DeepSeek via the existing adapter, only when a key is configured and grounding passes), `RULE_BASED_FALLBACK` (LLM failed or grounding failed, with `fallback_reason` + rejected ids/numbers).
Grounding validation (6 explicit checks): `IDS_EXIST`, `BELONGS_TO_ENTITY`, `BELONGS_TO_ASSESSMENT_SCOPE`, `NUMBERS_GROUNDED` (every numeric token outside IDs/dates must match a deterministic analysis value), `NO_UNKNOWN_SOURCES_EVENTS`, `CITATIONS_VALID`. The UI shows the grounding checks and citations; the narrative never computes or changes scores, statuses or confidence.

## 9. Frontend — Evidence Provenance Visualiser + tabs

Agent 5 sidebar → **Evidence Provenance**; five tabs: **Provenance Visualiser · Claim Verification · Evidence Quality · Evidence Gaps · Assessment Audit Trail**.

**Visualiser** (three-column layout modelled on the reference Source Trace Visualiser):
- Top toolbar: title, Search nodes (event / evidence / claim / source ID, Enter focuses the match), Filter (dimension, evidence status, claim focus, reset), Export graph JSON, Fullscreen, Reload.
- Left **Claim Context**: entity + REAL/HYPOTHETICAL/MOCK badge, assessment selector (recorded vs legacy), risk-dimension selector, claims list with status + supporting/contradicting/pending counts, selected-claim context block; legacy notice.
- Center graph: React Flow with layered left→right layout (assessment → dimension → driver → event → evidence → source); gold assessment/dimension nodes, dark driver nodes, blue event nodes, evidence nodes colored/left-bordered by status (verified green, partially supported amber, pending slate, contradicted red), grey-blue source nodes; dashed edges = INFERRED; click node → select + highlight ancestors/descendants, dim others; click edge → relationship basis in the right panel; event nodes are collapsed by default (evidence/source on demand: click the event or its `+`) and auto-fit the event chain when expanded; drag nodes (positions kept), zoom/pan, fit control; legend; node/edge counts.
- Right **Aggregator**: empty-state overview (assessment, claim-status distribution, legend) or details for the selected claim / node / edge with clickable evidence, events, sources; evidence detail includes original-source URL; source detail has the external link; claim detail includes verification method, rules, independence and a grounded AI explanation block.
- Bottom **Assets** bar: entity chips (REAL/MOCK/HYPOTHETICAL colored), assessment id, dimensions / claims / events / evidence counts, **Clear Selection**.

Other tabs: **Claim Verification** (status summary cards as filters, dimension/status filters, claim list with rules/independence, claim detail drawer with evidence drill-down and AI explanation, "Focus in Visualiser →"); **Evidence Quality** (summary cards, per-evidence table + quality detail drawer, per-claim independence table, conflicts, temporal rule note); **Evidence Gaps** (summary, dimension chips, severity filter, gap cards grouped by dimension); **Assessment Audit Trail** (recorded/legacy banner, meta cards, evidence table, events table, not-included lists, derived relations, unavailable information & limitations; legacy "current recorded status (reference only)" column).

## 10. Real demos (existing DB data)

To have a real assessment with a recorded evidence context, one additional real assessment was run for two real entities through Agent 5's existing `assess` path with **the same weights and dimension scores** as their latest snapshot (events/evidence untouched; scores unchanged):
- `mon-servicenow-inc`: `snap-d6c1c0b4de8c` (RECORDED_CONTEXT, 2 events, 2 evidence, score 15.0) — earlier `snap-cae0fbfd6232` remains LEGACY.
- `mon-lkq`: `snap-7ac958cb7299` (RECORDED_CONTEXT, 2 events, 2 evidence, score 30.0) — earlier two snapshots remain LEGACY.

| Demo | Entity / assessment | Result |
|---|---|---|
| 1 — full evidence chain | ServiceNow, `snap-d6c1c0b4de8c` | Graph: 1 assessment, 6 dimensions, 2 drivers, 2 events, 2 evidence, 1 source; 14 edges (6 ASSESSES_DIMENSION, 2 HAS_RISK_DRIVER, 2 ATTRIBUTED_EVENT, 2 SUPPORTED_BY, 2 FROM_SOURCE). Legal dimension score 15, effective weight 0.5, contribution 7.5 → driver `drv-870776e1d8` → event `mon-evt-d14b770fd7b32c73` (lawsuit) → evidence `mon-evid-1ed1ee240e136c95` (partially_supported, PR Newswire, FULLY_TRACEABLE, SINGLE_SOURCE) → source `src-7a2c346d10` (PR Newswire, PRESS_RELEASE_WIRE) → original URL (prnewswire.com…). Transaction dimension chain: fraudulent_transaction → `mon-evid-42e7f8312305f5f2`. |
| 2 — supporting + contradicting evidence | HYPOTHETICAL-DEMO-CO, `snap-3d21d3942e1c` (S3) | 5 claims: legal investigation CONTRADICTED (supporting `hyp-evid-legal-1a`, `hyp-evid-legal-1c`; contradicting `hyp-evid-legal-1d`; pending `hyp-evid-legal-1b`), reputation CONTRADICTED (`hyp-evid-rep-1`), cyber data breach CONTRADICTED (`hyp-evid-cyber-1`), cyber ransomware SUPPORTED (`hyp-evid-cyber-2`, 2 independent sources HypoWire D/E), operational PARTIALLY_SUPPORTED (`hyp-evid-ops-1`, single source). Graph 32 nodes. Evidence nodes colored contradicted (red) / verified (green) / pending (slate) / partially supported (amber). |
| 3 — evidence gaps | ServiceNow `snap-d6c1c0b4de8c` | 7 gaps: HIGH ×2 (`HIGH_RISK_DIMENSION_NO_SUPPORT` for financial + cyber), MEDIUM ×4 (`CLAIM_NO_VERIFIED_SUPPORT`, `SINGLE_SOURCE_DEPENDENCE` for legal and transaction claims), LOW ×1 (`LEGACY_SNAPSHOT_NO_CONTEXT` for the other legacy snapshot). Gaps grouped by dimension (financial, legal, transaction, cyber + entity-level legacy). |
| 4 — legacy snapshot | ServiceNow `snap-cae0fbfd6232` (also LKQ legacy snapshots) | Audit trail banner `LEGACY / HISTORICAL CONTEXT UNAVAILABLE`; evidence `status_at_assessment = null` (NOT RECORDED), `presence_basis = CREATION_TIMESTAMP_RECONSTRUCTED_INFERRED`, separate "current recorded status (reference only)" column; events basis `TIME_WINDOW_RECONSTRUCTED`; supporting/contradicting = N/A; gaps include `LEGACY_SNAPSHOT_NO_CONTEXT`. Visualiser on legacy snapshots shows the legacy notice and `CURRENT_RECORDED_STATE` basis. |
| 5 — insufficient evidence | HYPOTHETICAL S1 (`snap-23768263a3e1`) / unit tests | HYPOTHETICAL S1 cyber claim has only pending evidence → `PENDING_VERIFICATION` (not treated as supported); the rule R0 → `INSUFFICIENT_EVIDENCE` for events without evidence and R6 never elevates `partially_supported` are covered by tests (`E-CLAIM-INSUF`, `E-CLAIM-PART`). |

No real entity data was modified; the HYPOTHETICAL scenario remains isolated under `HYPOTHETICAL-DEMO-CO`.

Screenshots (`C:\Users\yingm\AppData\Local\Temp\agent5_audit`): `p13b_visualiser.png`, `p13b_dimension_selected.png`, `p13b_event_expanded.png`, `p13b_evidence_selected.png`, `p13b_source_selected.png`, `p13b_edge_selected.png`, `p13b_claim_focus.png`, `p13b_dimension_filter.png`, `p13b_hypothetical_contradicted.png`, `p13b_legacy_visualiser.png`, `p13b_claims.png`, `p13b_claim_drawer.png`, `p13b_claim_ai.png`, `p13b_quality.png`, `p13b_quality_drawer.png`, `p13b_gaps.png`, `p13b_audit_recorded.png`, `p13b_audit_legacy.png`.

## 11. Tests

- `backend/tests/test_evidence_intelligence.py` — **17 passed**: notes parsing / source type; claim Supported (needs ≥2 distinct independent sources); Partially Supported (partially_supported only / verified single source / verified with unknown independence); duplicate-source not counted twice + duplicate corroboration risk; Pending / Contradicted (support+contradiction) / Insufficient; claim detail; graph nodes/edges/relations/tiers/no-dangling/no-fabricated edges/dimension contribution; graph filters (dimension, status, claim, validation); recorded context keeps status at assessment time (pending at S1 vs verified at S2); audit trail recorded context + not-included events; legacy snapshot audit trail + gap; evidence quality metrics + system temporal rule; missing URL / unknown independence (unit-level, because EvidenceInput requires a URL); gap types/grouping/severity; contradiction gap; rule-based grounded explanation; grounding checks & fallbacks (invented id, out-of-scope id, other-entity id, non-existent number, valid AI output, LLM failure); legacy explanation mentions legacy.
- Full backend suite: **170 passed, 2 failed** — the 2 failures are the pre-existing `transaction_fraud_v1` tests (`test_api.py::test_same_transaction_can_be_rescored_with_another_profile`, `test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`). Contract freeze tests pass.
- Frontend `npm run build`: passed (2546 modules). `node --test tests/intel.test.mjs`: 8 passed.
- Playwright (Edge headless) walkthrough of the whole page: dimension → event expand (chain fit) → evidence → source (PR Newswire link in panel) → edge detail → claim focus → clear → dimension filter → search by evidence ID → HYPOTHETICAL contradicted claim → LKQ legacy snapshot → Claim Verification tab + claim drawer + AI explanation (RULE_BASED_GROUNDED, grounding valid, 6 checks, 4 numbers) → Focus in Visualiser → Evidence Quality + drawer → Evidence Gaps → Audit Trail recorded → Audit Trail legacy; console errors only the pre-existing favicon 404.

## 12. Unresolved limitations / methodology notes

- Claim verification, graph and quality on a **legacy** snapshot use the current recorded evidence state, explicitly labelled `CURRENT_RECORDED_STATE`; the historical evidence status is unavailable and never inferred. Only snapshots created after Phase 13A have a recorded context.
- Risk Claim statuses are business states derived from the frozen evidence four-state; they do not alter the evidence states, the risk score or the evidence-confidence formula.
- Driver nodes are derived per dimension (stable `drv-` id, no persisted driver table); driver→event attribution is rule-based (INFERRED). Isolated per-event score impact is not claimed.
- Source type classification (PRESS_RELEASE_WIRE / NEWS_OUTLET / … / HYPOTHETICAL_SCENARIO_SOURCE) is a labelled heuristic from the URL host / data nature, not an approved taxonomy. Source reliability is only the recorded value; no reliability score is computed.
- The 365-day temporal window is a `SYSTEM_ANALYSIS_RULE`, not an approved staleness standard.
- Missing-time-field gaps cannot occur for stored evidence in the current model (published_at is required and created_at is always set), so those rules are defensive only; missing URL cannot be created through the ingest contract and is unit-tested via a patched scope.
- "Insufficient Evidence" (no evidence linked) and "Pending Verification" (pending only) exist as rules and tests; current live data has no real event without evidence, so Demo 5 uses the HYPOTHETICAL pending claim plus rule tests.
- The visualiser renders one assessment scope at a time (on-demand expansion via event collapse); nodes are positioned by a deterministic 6-layer layout (no edge-crossing minimisation).
- LLM explanation path is exercised with fake adapters in tests; without a configured DeepSeek key the endpoint returns `RULE_BASED_GROUNDED`. Numeric grounding checks numeric tokens against deterministic values; semantic mis-statements are not fully detectable.

## 13. Suggested next phase

1. Persist risk claims as first-class records (claim history / status transitions over assessments) once claim stability is agreed.
2. Agent 4 re-verification loop: with snapshot contexts, an evidence status change becomes visible as a claim transition over snapshots; surface "claim changed between snapshots".
3. Evidence-quality scoring for triage (weighted view over traceability/independence/temporal) clearly labelled as a system index, not an approved methodology.
4. Graph export (SVG/PNG) and audit-trail PDF export.
5. Optional layout improvement with an MIT layered layout library (e.g. `@dagrejs/dagre`) if graphs grow beyond one assessment scope.
