# Agent 5 — API Contract Freeze (v1.0.0)

> **Contract Version:** v1.0.0
> **Module:** corporate_risk_v1
> **Freeze Date:** 2026-12-25
> **Source of truth:** `backend/app/agents/agent5/schemas/corporate.py` + `backend/app/agents/agent5/routes.py`（真实代码为准，文档不得反向改代码）

## 1. Frozen API Endpoints

Base URL：`http://localhost:8000`

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/corporate/events` | Agent 3 → 5：接收事件 |
| POST | `/api/corporate/evidence` | Agent 4 → 5：接收证据 |
| POST | `/api/corporate/entities/{entity_id}/assess` | 六维评估 + 快照 |
| POST | `/api/corporate/entities/{entity_id}/explain` | 规则化/LLM 解释 |
| POST | `/api/corporate/demo` | Mock 演示评估 |
| GET | `/api/corporate/entities/{entity_id}/history` | 历史快照 |

## 2. Frozen Input Schema

### Agent 3 → 5：`RiskEventInput`（8 字段）

| 字段 | 类型 | 必填 |
|---|---|---|
| `event_id` | string | 是 |
| `entity_id` | string | 是 |
| `event_type` | string | 是 |
| `event_time` | datetime(ISO8601) | 是 |
| `description` | string \| null | 否 |
| `event_cluster_id` | string \| null | 否 |
| `evidence_ids` | string[] | 否 |
| `structured_attributes` | object | 否 |

### Agent 4 → 5：`EvidenceInput`（9 字段）

| 字段 | 类型 | 必填 |
|---|---|---|
| `evidence_id` | string | 是 |
| `event_id` | string | 是 |
| `source_url` | string | 是 |
| `verification_status` | `verified` \| `partially_supported` \| `pending` \| `contradicted` | 是 |
| `source_reliability` | float(0–1) | 是 |
| `published_at` | datetime | 是 |
| `verified_at` | datetime \| null | 否 |
| `contradiction_group_id` | string \| null | 否 |
| `verification_notes` | string \| null | 否 |

### 评估请求：`AssessRequest`

| 字段 | 类型 | 必填 |
|---|---|---|
| `weights` | object（6 维，和=1） | 是 |
| `dimension_scores` | object（`dimension_id → 0–100 \| null`） | 否 |

## 3. Frozen Output Schema

### Agent 5 → 6：`CorporateAssessmentResponse`（17 字段）

| 字段 | 类型 |
|---|---|
| `schema_version` | string（`"1.0"`） |
| `task_id` | string \| null |
| `status` | string（`"COMPLETED"`） |
| `created_at` | datetime |
| `errors` | string[] |
| `entity_id` | string |
| `model_version` | string（`"corporate_risk_v1"`） |
| `assessment_id` | string \| null |
| `risk_score` | float \| null |
| `risk_level` | string（当前 `"PENDING_APPROVAL"`） |
| `dimension_scores` | `DimensionScoreResult[]` |
| `evidence_confidence` | `EvidenceConfidenceResult` |
| `completeness_status` | string（`COMPLETE`/`PARTIAL`/`EMPTY`） |
| `missing_dimensions` | string[] |
| `weight_coverage` | float |
| `events` | `CorporateEvent[]` |
| `report` | object |

`DimensionScoreResult`：`dimension_id, dimension_name, score(float|null), weight, effective_weight(float|null), weighted_contribution(float|null), status("available"|"unavailable")`

`EvidenceConfidenceResult`：`confidence_score, confidence_level, verified_count, unverified_count, contradictory_count, missing_dimensions[], covered_dimensions[], coverage_ratio, source_reliability_mean, freshness_days_mean(float|null), human_review_flags[]`

### Agent 5 → 6：`CorporateExplanationResponse`（11 字段）

`schema_version, task_id, status, created_at, errors, entity_id, model_version, risk_score, risk_level, generation_mode, explanation`

`explanation`（`CorporateExplanation`）：`executive_summary, dimension_explanations(6 维), key_risk_drivers[], evidence_limitations[], recommended_attention[]`

### 历史：`AssessmentSnapshotRead`

含 `snapshot_id, entity_id, risk_score, risk_level, weights_snapshot, dimension_scores_snapshot, evidence_confidence_snapshot, model_version, schema_version, task_id, snapshot_reason, created_at, errors`

## 4. Frozen Error Contract

- 请求体 Pydantic 校验失败 → HTTP **422**，body `{"detail": [...]}`（FastAPI 默认）。
- 业务校验失败（如权重和≠1、越界、未知维度）→ HTTP **422**，body `{"detail": "<message>"}`。
- 无独立错误码枚举；错误语义由 `detail` 文本承载。

## 5. Contract Change Approval Rules

| 变更类型 | 是否允许 | 审批 |
|---|---|---|
| Dashboard 视觉/布局/图表 | ✅ 允许 | 无需改 API |
| 前端 Data Adapter | ✅ 允许（不改后端字段） | 无需审批 |
| 增加**可选**字段 | ⚠️ 需评估兼容性 + 记录 | 记录即可 |
| 删除字段 / 改类型 / 改必填 | ❌ 破坏性 | **必须审批** |
| Risk Engine 评分规则变化 | ❌ | **单独审批**（不属于 UI Redesign） |

契约回归测试 `backend/tests/test_corporate_contract.py`（9 项）会自动拦截：字段删除、字段新增、必填性变化、类型变化、四态枚举变化、JSON 示例与 Schema 失配。破坏性变更必须同时更新该测试并经过审批。

## 6. 冻结依据

- Phase 8 最终 `schemas/corporate.py`（entity_id、四态、risk_score、平铺 dimension_scores、信封）。
- `api/routes/corporate.py`（6 端点）。
- `docs/agent5/API.md`。
- `data/corporate_*.mock.json`（契约示例，已通过 Pydantic 校验）。
- 75 个 corporate 测试（含 9 个契约回归测试）。
