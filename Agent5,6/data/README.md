# Corporate Risk Contract Example Files (MOCK)

⚠️ **MOCK ONLY** — every file in this directory whose name ends in `.mock.json`
contains synthetic example data for documentation and integration testing. It
is NOT real production data and must never be presented as such.

## Files

| File | Contents | Validated against |
|---|---|---|
| `corporate_agent3_event_example.mock.json` | Agent 3 → Agent 5 event input | `list[RiskEventInput]` |
| `corporate_agent4_evidence_example.mock.json` | Agent 4 → Agent 5 evidence input (4-state) | `list[EvidenceInput]` |
| `corporate_agent5_output_example.mock.json` | Agent 5 → Agent 6 assessment output | `CorporateAssessmentResponse` |
| `corporate_error_example.mock.json` | 422 error response body | FastAPI `HTTPException` body |

All `entity_id` / `event_id` / `evidence_id` values use a `MOCK-` prefix and all
URLs use `https://mock.example/…` to keep the mock nature unambiguous.
