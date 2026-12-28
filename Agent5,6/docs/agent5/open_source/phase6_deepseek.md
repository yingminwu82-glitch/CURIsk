# Agent 5 — Phase 6 DeepSeek Adapter Research & Integration

## 结论（一句话）
复用现有 `app/shared/llm/deepseek.py::DeepSeekProvider` 的 HTTP 客户端（超时/限流/异常分类 + JSON mode），通过**子类化**新增 corporate 专用 adapter，**未引入任何新依赖，也未修改旧 provider**。

## 迁移方式：DIRECT REUSE（子类化）
- `CorporateDeepSeekAdapter(DeepSeekProvider)` 继承 `_complete()`（唯一 HTTP client）、`__init__`、`LLMServiceError`。
- 仅新增：corporate system prompt + `CorporateExplanation` schema 校验。
- **未创建第二套 DeepSeek API Client**；**未修改** `app/shared/llm/deepseek.py`（旧交易 LLM 零改动）。

## 搜索/评估过的候选（均 REFERENCE ONLY，未采用）
| 候选 | 用途 | 未采用原因 |
|---|---|---|
| 现有 `DeepSeekProvider` | DeepSeek HTTP client | ✅ **采用（子类化复用）** |
| `jxnl/instructor`（instructor-ai） | 结构化 LLM 输出 + Pydantic | 已有手动 `json.loads + model_validate` 模式（与交易 `AIReportContent` 一致），引入会新增依赖 |
| `jd/tenacity` | 重试/退避 | 现有 `_complete` 已含超时与错误分类；无重试需求，避免新增依赖 |
| DeepSeek 官方 SDK（OpenAI 兼容 `openai` 包） | DeepSeek API 调用 | 现有 provider 用裸 httpx 已够用，不重复引入 SDK |

> 说明：本次未重新拉取上述候选源码做深审——因现有 provider 已满足「复用、不重复造 client」的要求，且任务约束「不强行增加依赖」。以上分类基于对已知成熟项目的评估，未伪造源码级审计结论。

## 新增/修改文件
- 新增 `backend/app/agents/agent5/services/deepseek_adapter.py`（`CorporateDeepSeekAdapter` + `get_corporate_llm()`）
- 修改 `backend/app/agents/agent5/schemas/corporate.py`（新增 `CorporateExplanation`、`CorporateExplanationResponse`）
- 修改 `backend/app/agents/agent5/services/llm_explainer.py`（结构化 `CorporateExplanation` 输出 + `explain_assessment` 编排 + `build_llm_context` + `MockCorporateLLM` 结构化）
- 修改 `backend/app/agents/agent5/services/service.py`（抽取 `_compute`，新增 `explain()`）
- 修改 `backend/app/agents/agent5/routes.py`（新增 `POST /companies/{id}/explain`）

## 隔离保证（全部有测试锁定）
- Risk Score / Risk Level / Dimension Scores / Evidence Confidence 只来自确定性引擎，LLM 仅产出 `CorporateExplanation` 叙述。
- LLM 返回错误分数/等级/非法 JSON/缺失字段 → 自动回退 `RULE_BASED`，正式分数不变。
- DeepSeek 不可用（无 key / 超时 / 5xx）→ explain 走规则化解释，assess 端点完全不受影响。

## 真实 API 验证状态
**未完成**：本机未配置 DeepSeek API Key（按约束不读取 `.env`，不伪造调用成功）。Adapter 与 Mock 测试已完成；真实 DeepSeek 调用需在有合法 key 的环境验证，属待办，已明确标记。
