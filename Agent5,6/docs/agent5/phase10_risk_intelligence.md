# Agent 5 — Phase 10 Risk Reasoning & Propagation Engine

## 1. Open-source migration (Stage 1)
| Item | Value |
|---|---|
| Adopted | `@xyflow/react` 13.1.0 (MIT, peers react >=18) — React Flow |
| Migrated API | `ReactFlow`, `Background`, `Controls`, `MiniMap`, `Handle`, `Position`, `MarkerType`, `useNodesState`, `useEdgesState` |
| Where used | `frontend/src/agents/agent5/pages/intel/RiskGraphView.tsx` |
| Auto-layout | Custom deterministic layered layout in `riskGraph.ts` (avoids ELK.js EPL-2.0/GPL-3.0) |
| Reference only | cytoscape 3.35.1 (MIT, imperative/non-React), elkjs 0.13.0 (EPL-2.0/GPL) |

Files added (all frontend, no backend change):
`intel/propagation.ts`, `intel/scenario.ts`, `intel/eventTaxonomy.ts`, `intel/riskGraph.ts`, `intel/decision.ts`, `intel/RiskGraphView.tsx`, `intel/ScenarioSimulator.tsx`, `intel/RiskIntelligence.tsx`
Files modified: `agents/agent5/components/Sidebar.tsx` (+Risk Intelligence nav), `agents/agent5/Agent5Workspace.tsx` (+case), `index.css` (graph/sim styles), `package.json` (+@xyflow/react), `tests/intel_entry.ts`, `tests/intel.test.mjs`.

## 2. Features
- New workspace module **Risk Intelligence** (8th nav item): Risk Dependency Graph · Risk Propagation Analysis · What-if Scenario Simulator · Risk Decision Intelligence.
- Graph: entity → 6 dimensions → events → evidence + inferred dimension→dimension edges; node click → existing DetailDrawer; edge click → relation basis; filter by dimension; zoom/pan/drag; MiniMap/Controls; "show on graph" highlights a propagation path.
- Simulator: per-dimension sliders, hypothetical event (event_type→dimension + user uplift), base→sim total + per-dim delta/contribution table, saved-scenario comparison, propagation change table.
- Decision Intelligence: Top Drivers, Critical Dependencies, Propagation Paths, Evidence Gaps, Recommended Actions, Uncertainty.
- Integration: node click routes to existing `DetailDrawer` (dimension/event/evidence/overview); dimension node also sets the workspace selection chip.

## 3. Graph data provenance & truthfulness labels
- **OBSERVED**: entity, dimension, event, evidence nodes; edges `entity→dimension` (assessed), `entity→event` (reported), `event→dimension` (`event.dimension_id`), `event→evidence` (`event.evidence_ids`).
- **INFERRED**: dimension→dimension edges from `PROPAGATION_MODEL` (heuristic, purple dashed, never shown as verified). Per-evidence detail is not in contract v1.0.0 → evidence nodes labeled aggregate-only.
- **HYPOTHETICAL**: simulator-only events (badge HYPOTHETICAL), never written to the graph/history.

## 4. Risk propagation method
- `PROPAGATION_MODEL`: 14 directed dimension edges each with modeled `strength` + rationale.
- Paths up to depth 2, no repeated nodes; `strength = (startScore/100) × Π(edge.strength)` clamped [0,1] (3 dp); sorted desc; status INFERRED.
- No dimension scores → "Insufficient Evidence". Strength is modeled, NOT Evidence Confidence.

## 5. What-if simulation
- `simulateScore` mirrors `corporate_risk_v1` `scoring.py`: `effective_weight = wᵢ / Σ(w over available)`; `score = Σ(effective × score)` (2 dp); missing excluded (not zero); COMPLETE/PARTIAL/EMPTY.
- Weights from `assessment.dimension_scores[].weight`. Hypothetical event → dimension via mirror of backend `EVENT_DIMENSION_CLASSIFICATION`; uplift is user-supplied (severity mapping is PENDING_APPROVAL).
- SIMULATED: computed in-browser, no API call, no snapshot/history write; saved scenarios live in component state only.

## 6. Verification
- `npm run build` ✅ (2531 modules; bundle 1135 KB).
- Node tests `tests/intel.test.mjs`: 8/8 pass (scenario formula mirror, missing-dim renormalization, EMPTY, clamp, propagation strength/sorted/no-cycle).
- Backend `test_corporate_contract/integration/api`: 25 passed (backend untouched).
- Playwright (Edge): 13 nodes / 29 edges; node click → drawer + selection chip; edge click → relation basis; dimension filter → 4 visible nodes; slider Financial 62→100 → sim 64 (Δ +6.33); hypothetical event chip; saved scenarios; console only favicon 404.
