# Agent 5 — Corporate Risk Assessment API Guide

> 基于当前真实代码生成（`backend/app/agents/agent5/routes.py`、`backend/app/agents/agent5/schemas/corporate.py`）。不虚构任何接口、字段或响应。
> 模型版本：`corporate_risk_v1` · 契约版本：`schema_version=1.0`（对齐任务书冻结 Schema）。

## 1. 功能定位与职责边界

Agent 5 是 CURisk 多代理系统中的**企业风险评估代理**。它接收 Agent 3（Event Detection）的风险事件与 Agent 4（Evidence Verification）的证据，对单个企业（`entity_id`）做**六维确定性风险评分**，并把结果交给 Agent 6（Impact & Alert）。

**Agent 5 只负责**：
- 六维风险评分：`risk_score = Σ(wᵢ × sᵢ)`，`Σwᵢ = 1`，`sᵢ ∈ [0,100]`
- 独立的 Evidence Confidence（证据置信度）
- 历史评估快照
- 规则化 / LLM 解释

**Agent 5 不负责**（由其他代理负责）：
- 信息采集（Agent 1）、实体识别（Agent 2）、事件提取（Agent 3）、证据验证（Agent 4）
- 业务影响分析与告警（Agent 6）
- 评分值不由 LLM 决定；阈值与事件严重度映射仍为 `PENDING_APPROVAL`

## 2. 端点总览

Base URL：`http://localhost:8000`（uvicorn 默认）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/corporate/events` | Agent 3 → 5：接收事件 |
| POST | `/api/corporate/evidence` | Agent 4 → 5：接收证据 |
| POST | `/api/corporate/entities/{entity_id}/assess` | 计算评估（六维评分 + 置信 + 快照） |
| POST | `/api/corporate/entities/{entity_id}/explain` | 生成解释（LLM / 规则化） |
| POST | `/api/corporate/demo` | 一键 mock 演示评估 |
| GET | `/api/corporate/entities/{entity_id}/history` | 历史评估快照 |

交互式 OpenAPI 文档：`http://localhost:8000/docs`，JSON Schema：`http://localhost:8000/openapi.json`。

## 3. 端点详情

### 3.1 POST /api/corporate/events

接收 Agent 3 的事件列表。字段（`RiskEventInput`）：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `event_id` | string(1–120) | 是 | 事件唯一 ID |
| `entity_id` | string(1–120) | 是 | 企业实体 ID（来自 Agent 2） |
| `event_type` | string(1–80) | 是 | 事件类型（如 `data_breach`、`lawsuit`） |
| `event_time` | datetime(ISO8601) | 是 | 事件发生时间 |
| `description` | string \| null | 否 | 描述 |
| `event_cluster_id` | string \| null | 否 | 事件簇 ID（用于去重/演化） |
| `evidence_ids` | string[] | 否 | 关联证据 ID |
| `structured_attributes` | object | 否 | 结构化属性 |

响应：`{"ingested": [...], "dropped_duplicates": [...], "dropped_cluster_members": [...]}`

```bash
curl -X POST http://localhost:8000/api/corporate/events \
  -H 'Content-Type: application/json' \
  -d '[
    {
      "event_id": "evt-1",
      "entity_id": "E1",
      "event_type": "data_breach",
      "event_time": "2026-01-10T00:00:00Z",
      "description": "Customer data breach",
      "event_cluster_id": null,
      "evidence_ids": ["evid-1"],
      "structured_attributes": {}
    }
  ]'
```

### 3.2 POST /api/corporate/evidence

接收 Agent 4 的证据列表。字段（`EvidenceInput`）：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `evidence_id` | string(1–120) | 是 | 证据唯一 ID |
| `event_id` | string(1–120) | 是 | 关联事件 ID |
| `source_url` | string(1–2048) | 是 | 来源 URL |
| `verification_status` | 四态枚举 | 是 | `verified` / `partially_supported` / `pending` / `contradicted` |
| `source_reliability` | float(0–1) | 是 | 来源可靠性 |
| `published_at` | datetime | 是 | 发布时间 |
| `verified_at` | datetime \| null | 否 | 验证时间 |
| `contradiction_group_id` | string \| null | 否 | 矛盾组 ID（非空即视为矛盾） |
| `verification_notes` | string \| null | 否 | 验证备注 |

响应：`{"ingested": <count>}`

```bash
curl -X POST http://localhost:8000/api/corporate/evidence \
  -H 'Content-Type: application/json' \
  -d '[
    {
      "evidence_id": "evid-1",
      "event_id": "evt-1",
      "source_url": "https://mock.example/report",
      "verification_status": "verified",
      "source_reliability": 0.9,
      "published_at": "2026-01-10T00:00:00Z",
      "verified_at": "2026-01-14T00:00:00Z",
      "contradiction_group_id": null,
      "verification_notes": null
    }
  ]'
```

### 3.3 POST /api/corporate/entities/{entity_id}/assess

计算企业六维风险评估。请求体（`AssessRequest`）：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `weights` | object | 是 | 六维权重，键为 6 个 dimension id，和为 1 |
| `dimension_scores` | object | 否 | 六维分数 `{dimension_id: 0–100 \| null}`；缺省/`null` 表示该维度 unavailable |

响应 `CorporateAssessmentResponse`（见 §4 与 §3.3 响应示例）。`weights` 不合法（缺维/越界/和≠1）或 `dimension_scores` 含未知键/越界 → **HTTP 422**。

```bash
curl -X POST http://localhost:8000/api/corporate/entities/E1/assess \
  -H 'Content-Type: application/json' \
  -d '{
    "weights": {
      "financial_risk": 0.1667, "legal_regulatory_risk": 0.1667,
      "reputation_risk": 0.1667, "operational_risk": 0.1666,
      "transaction_risk": 0.1666, "cyber_network_risk": 0.1667
    },
    "dimension_scores": {
      "financial_risk": 70, "legal_regulatory_risk": 80,
      "reputation_risk": 45, "operational_risk": null,
      "transaction_risk": 55, "cyber_network_risk": 90
    }
  }'
```

### 3.4 POST /api/corporate/entities/{entity_id}/explain

生成解释。请求体同 `AssessRequest`。响应 `CorporateExplanationResponse`：`risk_score`/`risk_level` 仍由确定性引擎给出，LLM 只产出 `explanation`（叙述）。无 DeepSeek key 时 `generation_mode` 为 `RULE_BASED`，LLM 失败时为 `RULE_BASED_FALLBACK`。

```bash
curl -X POST http://localhost:8000/api/corporate/entities/E1/explain \
  -H 'Content-Type: application/json' \
  -d '{"weights": {"financial_risk": 0.1667, "legal_regulatory_risk": 0.1667, "reputation_risk": 0.1667, "operational_risk": 0.1666, "transaction_risk": 0.1666, "cyber_network_risk": 0.1667}, "dimension_scores": {"financial_risk": 70, "legal_regulatory_risk": 80, "reputation_risk": 45, "operational_risk": null, "transaction_risk": 55, "cyber_network_risk": 90}}'
```

### 3.5 POST /api/corporate/demo

无请求体。种子写入明确标注的 mock 事件+证据并返回完整评估（`CorporateAssessmentResponse`），用于独立演示。

```bash
curl -X POST http://localhost:8000/api/corporate/demo
```

### 3.6 GET /api/corporate/entities/{entity_id}/history

返回该企业的历史评估快照列表（`list[AssessmentSnapshotRead]`），按创建顺序。每个快照含 `risk_score` 与 `weights_snapshot`，用于区分「评分变化」与「权重变化」。

```bash
curl http://localhost:8000/api/corporate/entities/E1/history
```

## 4. 通用信封字段（所有输出）

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | string | 契约版本，当前 `"1.0"` |
| `task_id` | string \| null | Orchestrator 分配的任务 ID，可为空 |
| `status` | string | 当前 `"COMPLETED"` |
| `created_at` | datetime | 生成时间 |
| `errors` | string[] | 失败/部分失败信息，成功为空数组 |

## 5. 四态 verification_status 语义

| 值 | 含义 | 对 Evidence Confidence 的影响 |
|---|---|---|
| `verified` | 已验证 | **唯一**计入「支持性证据」（可靠性/时效/覆盖） |
| `partially_supported` | 部分支持 | 计入 `unverified_count`，不计支持性证据 |
| `pending` | 待验证 | 计入 `unverified_count`，不计支持性证据 |
| `contradicted` | 存在矛盾 | 计入 `contradictory_count`，触发降置信 + 人工复核 flag |

> `contradiction_group_id` 非空也视为矛盾。

## 6. Risk Score vs Evidence Confidence

| | Risk Score | Evidence Confidence |
|---|---|---|
| 含义 | 企业风险有多大（0–100） | 结论被证据支持的程度（0–1） |
| 来源 | 确定性六维加权引擎 | 独立置信引擎 |
| 字段 | `risk_score` / `risk_level` / `dimension_scores` | `evidence_confidence` |
| 能否被 LLM 修改 | 否 | 否 |

两者**物理分离**：Evidence Confidence 绝不混入 `risk_score`。

## 7. Mock vs 真实 API 边界

- `mock_data.py`、`mock_agents.py`、`data/*.mock.json` 均为**明确标注的 MOCK**，仅用于独立演示与集成测试，不得伪装成真实数据。
- 真实 Agent 联调须待 Agent 1/2/3/4/6 交付其 API 后进行，当前未验证。
- 阈值与事件严重度映射仍 `PENDING_APPROVAL`，`risk_level` 在当前配置下返回 `"PENDING_APPROVAL"`。
