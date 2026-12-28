# Wave 2A — Module 01 Relationship & Exposure: Implementation Report

**Date:** 2026-12-27. **Scope:** Agent 6 Module 01 only (`a6_entity_relationships` additive table, `services/relationships.py`, Module 01 routes, Module 01 frontend, i18n, tests). No Agent 5 or Modules 02–07 product code was modified.

## 1. What was built

| Area | Implementation |
| --- | --- |
| Relationship model | New additive table `a6_entity_relationships` (`A6EntityRelationship`): `relationship_id`, `source_entity_id`, `target_entity_id`, `relationship_type` (whitelist), `direction` (`OUTBOUND` / `BIDIRECTIONAL`), `relation_basis` (`CONFIRMED` / `INFERRED`), `confidence` (`HIGH`/`MEDIUM`/`LOW`/`UNKNOWN`), `source_reference`, `evidence_refs` JSON, `valid_from`, `valid_until`, `status` (`ACTIVE`/`INACTIVE`), `notes`, `data_nature`, `created_by`, timestamps. |
| Relationship types | `PARENT_SUBSIDIARY`, `SHAREHOLDER_INVESTEE`, `DIRECTOR_COMPANY`, `SUPPLIER_BUYER`, `CUSTOMER_COMPANY`, `GUARANTOR_BORROWER`, `RELATED_PARTY`, `BUSINESS_PARTNER`, `CUSTOM` (plus `UNKNOWN` display fallback for older/free values). |
| Confirmed vs inferred | `relation_basis` is validated: `CONFIRMED` requires `source_reference` or `evidence_refs`; when basis is omitted it is inferred automatically unless evidence/source is supplied. Inferred relationships are visually and structurally separate; nothing unverified is presented as fact. |
| CRUD + validation | `POST /entities/{id}/relationships` (source = path entity), `PATCH/DELETE /relationships/{id}`, `GET /entities/{id}/relationships?as_of=`. Validates types, direction, confidence, validity dates (`valid_from <= valid_until`), no self-relationship, duplicate active (source, target, type) → 409, evidence list size, enterprise/entity id. `effective_status` computed for current/`as_of` date: `ACTIVE`, `INACTIVE`, `EXPIRED`, `NOT_YET_VALID`. |
| Relationship graph query | `GET /entities/{id}/relationship-graph` with bounded deterministic BFS: `depth` 1–4 (default 2), `max_nodes` 1–100 (default 50, `truncated` flag), filters `types`, `basis`, `min_confidence`, historical `as_of`. Returns nodes (origin/direct/indirect, depth, role, data nature, recorded exposure summary from active Agent 6 credit facilities, read-only latest Agent 5 risk snapshot, shortest path with steps/edge ids/relationship types/bases/confidences/min confidence/min basis/`path_weight`) and edges (all fields, validity, effective status, confidence/basis weights, traversal direction, BFS-tree flag). |
| Enterprise isolation | Graph traversal starts only from the requested enterprise and follows recorded relationships; unrelated enterprises/edges are never included. Relationship list returns only relationships where the requested enterprise is source or target. |
| Exposure network | `GET /entities/{id}/exposure-network`: layers on the graph — `origin`, `direct_exposure` (depth 1), `indirect_exposure` (depth ≥ 2), `exposure_paths`, `risk_nodes` (read-only Agent 5 snapshots), per-currency recorded exposure concentration (`top_nodes`, HHI), `direct_indirect` recorded exposure split, confirmed/inferred edge counts, gaps, and explicit causation note. No exposure/risk value is propagated along edges; missing values are unavailable, never invented; multi-currency values never summed. |
| Frontend | New `RelationshipNetworkPanel.tsx` + `RelationshipGraph.tsx` rendered in `RelationshipExposurePage.tsx`: interactive SVG graph (click node → detail panel with path, recorded exposure per currency, Agent 5 risk; “Explore from this enterprise” re-roots the network; back to original root), depth/type/basis/min-confidence filters, edge table, recorded relationships table with delete, add-relationship form, exposure network tables (direct/indirect, concentration, direct/indirect split, gaps, causation note). |

## 2. Files changed (Module 01)

- Backend: `backend/app/agents/agent6/models.py` (additive `A6EntityRelationship`), new `backend/app/agents/agent6/services/relationships.py`, `backend/app/agents/agent6/schemas.py` (`EntityRelationshipCreate`, `EntityRelationshipUpdate`), `backend/app/agents/agent6/routes.py` (Module 01 Wave 2A endpoints), new `backend/tests/test_agent6_relationships.py`.
- Frontend: new `RelationshipGraph.tsx`, `RelationshipNetworkPanel.tsx`, `relationshipMeta.ts`; `RelationshipExposurePage.tsx`; `types/agent6.ts`; `services/agent6Api.ts`; `i18n/zh-CN.ts`, `zh-TW.ts` (additive keys; translations for all new Module 01 strings plus shared relation type/dimension labels).

## 3. Open-source mapping (summary; details in OPEN_SOURCE_INTEGRATION.md)

- **OpenCTI CE — REBUILD (concept):** entity–relationship model, bounded graph traversal/path queries, node/edge detail, confirmed vs inferred relation separation, confidence/basis annotations, graph visualisation. No OpenCTI code copied (TypeScript/GraphQL stack; Apache-2.0 CE with EE caution).
- **DFIR-IRIS — SKIP for this wave** (no relationship-network feature; its LGPL/AGPL source not copied).
- No new dependency; no external runtime/service.

## 4. Tests

`tests/test_agent6_relationships.py` (3 tests): CRUD/validation/default inferred basis/duplicate 409/confirmed evidence requirement/patch/delete; graph depth 1/2/3, path, filters (type/basis/min-confidence), isolation, unrelated enterprise, bounded max_nodes truncation, historical validity/as_of (expired hidden, visible historically), direction/traversal; exposure network direct/indirect rows, paths, risk nodes, concentration (HHI), direct/indirect split, confirmed/inferred counts, missing-facility enterprise not invented, deletion updates network. Result: **3 passed**. Full backend: **259 passed, 2 failed** (historical baseline only). Frontend `tsc --noEmit` clean, `npm run build` success. Targeted Playwright `p22_wave2_modules_01_03_e2e.py`: **23/23** (Module 01 checks A1–A9).

## 5. Deployment / rollback

New table is created automatically by existing `Base.metadata.create_all` on first startup (`main.py` L20); no migration/alter of existing tables. Rollback: drop `a6_entity_relationships` (loses recorded relationship data) or restore DB backup; no existing data affected. No production DB was opened/written during development (verify copy only, deleted; prod hash `017df9e695452062` unchanged).

## 6. Limitations

- Relationship graph query itself does not infer new relationships from other Agent 6 data; confirmed/inferred is a recorded property (OpenCTI-style relation inference rules were not added).
- Static SVG layout (origin centre, direct ring, indirect ring) is designed for bounded graphs (max 100 nodes); very dense graphs rely on filtering/depth limits.
- Relationships are between entity ids; no global entity registry/lookup/search is added (target typed by entity id).
- No authentication/authorization (existing project-wide INT-15).
