# Agent 5 — Phase 8 Integration Audit

> 审计日期：2026-12-25 · 状态：✅ 审计 + 实施完成（方案 A 对齐任务书冻结 Schema），G1–G4 已闭合。

## 实施结果（Phase 8.1–8.6 完成）

| 缺口 | 处置 | 状态 |
|---|---|---|
| G1 `entity_id` | `company_id` 全量改名 `entity_id`（schemas/models/service/routes/frontend/tests/mock） | ✅ |
| G2 4 态 `verification_status` | `verified / partially_supported / pending / contradicted`；confidence 引擎只把 `verified` 计为支持性证据，`contradicted` 降置信+人工复核 flag | ✅ |
| G3 输出字段 | `risk_score`（替换 `corporate_risk_score`）+ 顶层平铺 `dimension_scores` | ✅ |
| G4 信封 | 全部输出补 `schema_version=1.0`、`task_id`、`created_at`、`errors` | ✅ |
| 其他 Agent | 新建 `mock_agents.py`（明确标注 MOCK 的 Agent3/4 事件证据 fixture + Agent6 stub） | ✅ |

**真实 Agent 联调未完成**：本机无 Agent 1/2/3/4/6 代码；集成仅基于任务书契约 + Mock fixture，须待其他成员交付后真实验证（不声称完成）。

## 0. 审计方法与关键发现

**方法**：文件系统探查（Desktop 全量目录）+ 提取权威任务书 `Fraud_Radar_2.0_三人独立开发任务书.docx`（44316 字符）中的「七、统一 Schema + Mock Data + 独立 API」契约表。

**关键发现（CONFIRMED）**：
1. **本机不存在 Agent 3 / Agent 4 / Agent 6 的任何实现代码。** 只有 `FraudRadar-Agent5/`（本仓库，Agent 5）与 `fraud-radar-main/`（原始单代理交易反欺诈基线，与本仓库同构）。`grep` 无 `event_detection` / `evidence_verification` / `impact_alert` / `orchestrator` / `entity_id` 命中。
2. 因此「真实接口联调」无法对真实代码验证，只能对**任务书冻结契约**做规格一致性审计 + Mock 集成测试。
3. 审计发现 Agent 5 与任务书冻结 Schema 存在**字段命名与取值不一致**，会阻碍未来 Agent 3/4 → Agent 5 → Agent 6 的真实对接。

---

## 1. Integration Architecture Diagram

```
[外部信息源：新闻 / 公告 / 监管]
        │
        ▼
Agent 1 · Information Monitoring ──document──▶ Agent 2 · Entity Intelligence
  document_id, source,                            entity_id, company_name,
  published_at, url, content                      aliases, relationships,
                                                  match_confidence
        └──────────────────────────┬────────────────────────────┘
                                   ▼
                     Agent 3 · Event Detection
                       event_id, entity_id, event_type, event_time, description
                                   │
                     Agent 4 · Evidence Verification
                       evidence_id, event_id, source_url, verification_status
                       (Verified / Partially Supported / Pending / Contradicted)
                                   │
                                   ▼
                   ┌ Agent 5 · Risk Assessment  ⭐（本仓库）┐
                   │  risk_score, risk_level,               │
                   │  dimension_scores, evidence_confidence  │
                   └──────────────────┬─────────────────────┘
                                   ▼
                     Agent 6 · Impact & Alert
                       alert_id, priority, impact_analysis, recommended_actions
                                   │
                                   ▼
                     Orchestrator ──▶ Human Review
```

**Agent 5 的定位**：确定性六维风险评分 + 独立 Evidence Confidence，输出给 Agent 6；上游接收 Agent 3 事件 + Agent 4 证据。

---

## 2. Interface Compatibility Table（任务书冻结契约 vs Agent 5 现状）

| 边界 | 任务书核心字段（冻结 Schema） | Agent 5 现状 | 一致? |
|---|---|---|---|
| Agent 3 → 5（Event） | `event_id` | `event_id` | ✅ |
| | `entity_id` | ❌ `company_id` | ❌ **命名不一致** |
| | `event_type` | `event_type` | ✅ |
| | `event_time` | `event_time` | ✅ |
| | `description` | `description` | ✅ |
| | — | `event_cluster_id`, `evidence_ids`, `structured_attributes`（本 Agent 扩展，可为可选） | ⚠️ 额外字段 |
| Agent 4 → 5（Evidence） | `evidence_id` | `evidence_id` | ✅ |
| | `event_id` | `event_id` | ✅ |
| | `source_url` | `source_url` | ✅ |
| | `verification_status` ∈ {Verified, Partially Supported, Pending, Contradicted} | `verification_status` ∈ {`verified`, `unverified`} | ❌ **取值不一致（2 态 vs 4 态）** |
| | — | `source_reliability`, `published_at`, `verified_at`, `contradiction_group_id`, `verification_notes`（扩展，可保留为可选） | ⚠️ 额外字段 |
| Agent 5 → 6（Risk） | `risk_score` | ❌ `corporate_risk_score` | ❌ **命名不一致** |
| | `risk_level` | `risk_level` | ✅ |
| | `dimension_scores`（平铺） | ❌ 嵌套在 `score.dimension_scores` | ⚠️ 结构不一致 |
| | `evidence_confidence` | `evidence_confidence`（顶层） | ✅ |
| 通用信封 | `schema_version`, `task_id`, `status`, `created_at`, 失败记 `errors` | `status` ✅；`model_version`(≠schema_version)、`generated_at`(≠created_at)、无 `task_id`、无 `errors` | ❌ **信封缺字段** |

---

## 3. Identified Integration Gaps（按严重度）

| # | 严重度 | 缺口 | 证据 |
|---|---|---|---|
| G1 | 🔴 关键 | `entity_id` vs `company_id`：Agent 3 事件使用 `entity_id`，Agent 5 输入用 `company_id` | 任务书 §142 Event 字段；`schemas/corporate.py::RiskEventInput` |
| G2 | 🔴 关键 | `verification_status` 4 态 vs 2 态：Agent 4 会发 `Partially Supported`/`Pending`/`Contradicted`，Agent 5 的 `Literal["verified","unverified"]` 会拒绝 | 任务书 §72、§144；`EvidenceInput` |
| G3 | 🟠 高 | 输出字段名 `risk_score` vs `corporate_risk_score`；`dimension_scores` 嵌套 vs 平铺 | 任务书 §146；`CorporateAssessmentResponse` |
| G4 | 🟡 中 | 通用信封缺 `schema_version`/`task_id`/`created_at`/`errors` | 任务书 §149 |
| G5 | ⚪ 信息 | Agent 3/4/6 无实现，无法真实联调 | 文件系统探查 |

> 另：`entity_id` 语义源于 Agent 2 Entity Intelligence 输出的 `entity_id`（任务书 §140），是整个链路的企业标识；Agent 5 应沿用，而非自造 `company_id`。

---

## 4. Proposed Implementation Plan（全部 REQUIRES APPROVAL）

**方案 A（推荐）：将 Agent 5 对齐任务书冻结 Schema。** 理由：任务书明确「Day 1 冻结第一版 Schema」且无其他 Agent 已消费本仓库输出，无向后兼容负担。

1. **G1**：`company_id` → `entity_id`（schemas、models、service、api、frontend、tests、mock_data 全量改名）。
2. **G2**：`verification_status` 扩为 `Literal["verified","partially_supported","pending","contradicted"]`；confidence 引擎映射 4 态（verified→verified；partially_supported/pending→未确认；contradicted→矛盾）。
3. **G3**：对外输出新增 `risk_score`（或重命名 `corporate_risk_score`）与平铺 `dimension_scores`；保留内部引擎命名不变、由 API 层映射。
4. **G4**：所有输出补充 `schema_version`、`task_id`、`created_at`，失败路径补充 `errors`。
5. 保留扩展字段（`event_cluster_id`、`evidence_ids`、`structured_attributes`、`source_reliability`、`published_at`、`verified_at`、`contradiction_group_id`、`verification_notes`）为**可选**，向前兼容 Agent 4 的更丰富输出。
6. 新增 Mock 的 Agent 1/2/3/4/6 stub（明确标注 MOCK）以支持端到端测试。

**方案 B（保守）：** 保留内部字段，仅加 Pydantic `alias` / Adapter 做外部映射。改动小、但引入双字段心智负担与长期不一致风险。

> 建议选 A。G2 的 4 态取值需要你确认英文 snake_case 命名（`verified` / `partially_supported` / `pending` / `contradicted`）。

---

## 5. Test Plan & Acceptance Criteria（批准后按 TDD 实施）

| 测试 | 验收标准 |
|---|---|
| T1 Agent3→Agent5 | 用 `entity_id` 格式事件 POST 后正确归一化、去重、评分 |
| T2 Agent4→Agent5 | 4 态 `verification_status` 全部被接受并正确计入 Evidence Confidence |
| T3 Agent5→Agent6 | 输出含 `risk_score`、`risk_level`、平铺 `dimension_scores`、`evidence_confidence`、信封字段 |
| T4 缺失证据 | 缺维度显式 `unavailable`/`PARTIAL`，不当作零风险 |
| T5 矛盾证据 | `contradicted` / `contradiction_group_id` → 置信下降 + human-review flag |
| T6 Agent 失败 | 非法/缺失输入 → 4xx + `errors`；DeepSeek 不可用 → 规则化降级 |
| T7 端到端（Mock） | Monitoring→Entity→Event→Evidence→Risk→Alert 全链路（Mock stub）通过 |
| T8 回归 | `transaction_fraud_v1` 既有测试不变（仍 33 passed / 2 个既有失败） |

**边界约束（延续）**：LLM 不得改分；Risk Score 确定性；阈值/严重度 `PENDING_APPROVAL`；Mock 明确标注；不读取 `.env`；不修改旧 `DeepSeekProvider` / 旧 Risk Engine。

---

## 6. 结论

- 集成审计完成。Agent 5 的**内部确定性引擎正确**（六维公式 `Rₜ=Σwᵢsᵢ,ₜ`、置信独立、LLM 隔离、快照，58 测试绿）。
- 但与**任务书冻结 Schema** 在 `entity_id`、4 态 `verification_status`、输出字段命名、信封字段四处不一致（G1–G4），须在对齐前阻止真实 Agent 3/4/6 对接。
- **等待批准**：方案 A vs B，以及 G2 的 4 态取值命名。
