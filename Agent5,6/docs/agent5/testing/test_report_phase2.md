# Agent 5 — Testing Report (Phase 2–8)

## 全量结果（后端）
```
2 failed, 99 passed
```
2 个失败均为既有问题（详见下），非本模块引入。

## 新增 corporate 测试（66 个，全绿）
| 测试文件 | 数量 | 覆盖 |
|---|---|---|
| `test_corporate_dimensions.py` | 5 | 六维注册顺序、命名、版本化 |
| `test_corporate_weights.py` | 7 | 权重校验（和=1/缺维/越界/未知键/零回退） |
| `test_corporate_thresholds.py` | 4 | PENDING_APPROVAL、边界约定、乱序拒绝 |
| `test_corporate_severity.py` | 3 | 事件→维度结构分类、严重度待批 |
| `test_corporate_scoring.py` | 8 | Σw_i·s_i、缺失非零、EMPTY、越界/未知键 |
| `test_corporate_confidence.py` | 6 | 独立置信分、矛盾/未验证/缺失、与风险分无关 |
| `test_corporate_events.py` | 4 | 归一化、event_id 去重、cluster 取最早 |
| `test_corporate_report.py` | 4 | 规则化解释、主风险驱动、PENDING 提示、空处理 |
| `test_corporate_api.py` | 7 | Agent3/4 输入、评估、快照、权重校验、去重、demo、explain |
| `test_corporate_llm_explainer.py` | 5 | LLM 不改评分/等级、失败/校验失败降级 |
| `test_corporate_deepseek_adapter.py` | 5 | 正常返回、非法 JSON、schema 失败、超时、API 错误 |
| `test_corporate_integration.py` | 8 | Agent3/4→5、5→6 契约、缺失/矛盾证据、失败、端到端(Mock)、回归 |

## Phase 6 关键验证点（全部通过）
- **LLM 不能修改正式评分**：`test_llm_cannot_modify_engine_score`（LLM 叙述含「99/100」，正式分仍为引擎分 50）。
- **LLM 不能修改 Risk Level**：`test_llm_cannot_modify_engine_risk_level`。
- **非法 JSON / Schema 校验失败** → `LLMServiceError("invalid_response")`，编排层自动降级 `RULE_BASED_FALLBACK`。
- **超时 / API 错误** → `LLMServiceError` 正确分类并传播。
- **DeepSeek 不可用（无 key）** → explain 端点返回规则化解释，正式分数仍来自引擎（`test_explain_endpoint_returns_engine_score_without_deepseek`）。
- **MockLLM 继续工作**：结构化 `MockCorporateLLM` 测试覆盖。

## Phase 8 契约对齐验证点（全部通过）
- **Agent 3 → 5**：`entity_id` 事件被正确归一化/去重/评分（`test_agent3_to_agent5_ingest`）。
- **Agent 4 → 5**：4 态 `verification_status`（`verified/partially_supported/pending/contradicted`）全部被接受（`test_agent4_to_agent5_ingest_accepts_four_states`）。
- **Agent 5 → 6**：输出含 `risk_score`/`risk_level`/平铺 `dimension_scores`/`evidence_confidence` + 信封 `schema_version/task_id/created_at/errors`（`test_agent5_to_agent6_output_contract`）。
- **缺失证据**：缺维度显式 `PARTIAL` + `missing_dimensions`，不当作零风险。
- **矛盾证据**：`contradicted` → `contradictory_count` + human-review flag。
- **失败处理**：非法 `verification_status` → 422。
- **端到端（Mock）**：事件→证据→评估→告警（Mock stub）全链路。
- **回归**：`transaction_fraud_v1` 端点（`/api/health`、`/api/risk-profiles`）不受影响。

## 真实 Agent 联调状态
**未完成**：本机无 Agent 1/2/3/4/6 代码；集成仅基于任务书契约 + Mock fixture，须待其他成员交付后真实验证（不声称完成）。

## 前端构建
- `npm run build`（`tsc -b && vite build`）✅ 通过。
- 依赖提示：recharts 2.15.4 已停维护；lockfile 3 个既有漏洞（非本次引入）。

## 既有失败（非本模块引入，基线即存在，未改动）
1. `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile` — `latency_ms` 时序 flaky（旧事务模型）。
2. `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score` — Mock 文案「Ip Reputation」与断言「IP Reputation」大小写不符。

> 依据隔离约束，未修改旧 Risk Engine / 旧测试修复这两处。

## 真实 DeepSeek API 验证
**未完成**：本机未配置 DeepSeek API Key（不读取 `.env`、不伪造成功）。Adapter + Mock 测试已完成，真实调用需在有合法 key 的环境验证。
