# Agent 5 — Phase 9 Independent Acceptance & Handover Audit

> 日期：2026-12-25 · 只读审查，未修改任何代码 · 结论：**代码层面 Handover Ready，文档层面尚缺一份 API/接入指南**

## A. Agent 5 独立验收结果

| 验收项 | 结论 | 证据 |
|---|---|---|
| 独立启动 | ✅ | `uvicorn app.main:app`（自动 `create_all` + 种子数据 + 挂载 corporate router） |
| 独立测试 | ✅ | 66 个 corporate 测试全绿；后端全量 99 passed / 2 failed（2 个为既有 transaction 问题） |
| 独立演示 | ✅ | `POST /api/corporate/demo` 一键返回完整 mock 评估；Dashboard 8 面板接真实 API |
| 前端构建 | ✅ | `tsc -b && vite build` 通过（2208 模块） |
| 六维评分 | ✅ | `Rₜ=Σwᵢsᵢ,ₜ`、Σwᵢ=1、缺失维度非零风险 |
| Evidence Confidence | ✅ | 独立于 risk_score；4 态验证语义正确（仅 `verified` 计支持） |
| LLM 解释 | ✅ | 结构化输出 + 评分隔离 + 规则化降级 |
| 历史快照 | ✅ | append-only，权重快照与分数分离 |
| 模型隔离 | ✅ | `corporate_risk_v1` 与 `transaction_fraud_v1` 完全隔离，旧代码零改动 |

## B. API Contract 完整性检查

6 个端点（`prefix=/api/corporate`）：

| 端点 | 方法 | 输入 | 输出 |
|---|---|---|---|
| `/events` | POST | `list[RiskEventInput]`（`entity_id`、`event_type`…） | `{ingested, dropped_duplicates, dropped_cluster_members}` |
| `/evidence` | POST | `list[EvidenceInput]`（4 态 `verification_status`） | `{ingested}` |
| `/entities/{entity_id}/assess` | POST | `AssessRequest{weights, dimension_scores}` | `CorporateAssessmentResponse`（`risk_score`/`risk_level`/平铺 `dimension_scores`/`evidence_confidence` + 信封） |
| `/entities/{entity_id}/explain` | POST | 同 assess | `CorporateExplanationResponse`（+ `generation_mode`/`explanation`） |
| `/demo` | POST | — | 完整 mock 评估 |
| `/entities/{entity_id}/history` | GET | — | `list[AssessmentSnapshotRead]` |

**契约对齐**：✅ 与任务书冻结 Schema 一致（`entity_id`、4 态 `verification_status`、`risk_score`、`dimension_scores`、`evidence_confidence`、信封 `schema_version/task_id/created_at/errors`）。OpenAPI 由 FastAPI `/docs`、`/openapi.json` 自动生成。

**缺口**：❌ 无**面向其他成员的 Markdown API 接入指南**（含 curl 请求/响应示例）。README.md 仍是交易模型版，未提及 corporate 模块。

## C. 测试失败原因（2 failed）

均为 `transaction_fraud_v1` 既有失败，**非 corporate 引入，未改动**：

1. `test_api.py::test_same_transaction_can_be_rescored_with_another_profile`
   - 原因：两次 mock provider 调用的 `latency_ms` 记录真实耗时，微小差异导致 `provider_results` 列表不相等（时序 flaky）。
   - 归属：旧交易模型。
2. `test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`
   - 原因：断言 `"IP Reputation" in answer`，而 `MockLLMProvider.answer` 用 `.title()` 生成 `"Ip Reputation"`（大小写不一致）。
   - 归属：旧交易模型 Mock LLM。

**是否需要修复**：属旧模型、非 corporate 范围；按隔离约束未擅自改动。建议交由交易模型负责人修复；若需我修，需单独批准（会触及 `transaction_fraud_v1` 代码）。

## D. 当前功能缺口

1. **真实 Agent 联调未验证**：本机无 Agent 1/2/3/4/6 代码，仅契约 + Mock fixture 验证（不声称真实集成完成）。
2. **阈值/严重度 `PENDING_APPROVAL`**：按约束保留，待团队批准后填正式值（非缺陷）。
3. **DeepSeek 真实 API 未验证**：本机无 key，Adapter+Mock 已测，真实调用待有 key 环境。
4. **README/API 接入文档缺失**：其他成员无法从 README 得知 corporate 端点与契约。
5. **无 `.env.example`**：README 引用它但文件不存在（无 `.env`，无泄密风险）。
6. **无独立 corporate mock JSON 契约文件**：mock 数据在 `mock_data.py`/`mock_agents.py` 内，可补 `data/corporate_contract_example.json` 便于成员 A/B 对齐。

## E. 其他成员接入所需交付清单

| 项 | 现状 | 需要补 |
|---|---|---|
| API 端点 + curl 示例 | OpenAPI 有 `/docs`，无 Markdown 指南 | ❌ 需补 `docs/agent5/API.md` |
| 输入 Schema（Agent3/4 字段） | `schemas/corporate.py` | 需写入人读文档 |
| 输出 Schema（Agent5→6） | `schemas/corporate.py` | 需写入人读文档 |
| Mock Fixtures | `mock_agents.py`（明确 MOCK） | ✅ 已有，需指路 |
| 运行/测试/演示命令 | README 未提 corporate | ❌ 需补 README 段 |
| 环境变量 | 无 `.env.example` | ❌ 需补（仅键名，不含密钥） |

## F. Handover Ready 标准

- **代码/功能**：✅ **Handover Ready**（后端确定性强、契约对齐、66 测试绿、前端构建通过、可独立演示）。
- **文档**：❌ **未完全 Ready**——缺一份「API 接入指南 + curl 示例 + README 更新」，否则其他成员需读源码才能接入。
- 综合：**条件性 Handover Ready**，补齐 E 表文档项后即达交付标准。

## G. 下一阶段 Dashboard UI/UX Redesign 建议

1. **风险等级 `PENDING_APPROVAL` 可视化**：当前 badge 语义偏「风险档位」，需醒目提示「阈值待审批」，避免误读。
2. **Evidence Confidence 四态呈现**：当前仅 verified/unverified/contradictory/missing 四桶，建议显式展示 `partially_supported` 与 `pending` 子状态。
3. **权重面板**：显示总和 % + 一键「归一化到 100%」，减少手动凑和。
4. **历史趋势**：用标记区分「评分变化」vs「权重变化」（Phase 5 硬约束的可视化）。
5. **事件时间线**：为 `contradicted`/`contradiction_group` 证据加冲突标记，链接到证据详情。
6. **开发视角**：加一个「Contract / Schema」页签展示当前 JSON Schema，便于联调。
7. 保持 Recharts（不重复引入图表库），雷达图可加各维权重标注。

---

**等待批准**：本阶段只审查。批准后，我建议先补 E 表文档（API 指南 + README + `.env.example` + 契约 JSON），再进入 Dashboard Redesign。
