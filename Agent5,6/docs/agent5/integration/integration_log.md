# Agent 5 — Integration Log

## 模型隔离
- `corporate_risk_v1` 全部代码位于 `backend/app/agents/agent5/services/`、`backend/app/agents/agent5/schemas/corporate.py`、`backend/app/agents/agent5/models/corporate_entities.py`、`backend/app/agents/agent5/routes.py`。
- `transaction_fraud_v1` 的 `risk_engine/`、`entities.py`、`schemas/risk.py`、`api/routes/api.py` **零修改**。

## 共享文件改动（唯一一处，加法式）
- `backend/app/main.py`：新增两行——`from app.agents.agent5.routes import router as corporate_router` 与 `app.include_router(corporate_router)`。
- 理由：FastAPI 无法在不触碰入口文件的情况下注册新路由；此为最小加法式接线，不改任何既有逻辑。
- 影响：仅新增 `/api/corporate/*` 路由；旧 `/api/*` 不变。

## 上游引用（仅参考思想，未复制源码）
- `robert-mcdermott/riskwren@8fe54a2d4890bef5165e269452e1248e346f9332`（Apache-2.0）
- `virattt/ai-hedge-fund@4b9a91e472baa05fe7c6fed0804fee8370b2fdb0`（MIT）
- `sqlalchemy-continuum@3d3c86bde8fcca29b7232f196ce7525f827c051d`（BSD-3-Clause）
- `trungdong/prov@fedc6dc0797f21ce7b81523afa4e2babdccba15d`（MIT）

均未 vendor 任何上游代码，故无 license 版权声明需随附。

## 环境
- 测试运行于 `C:\Users\yingm\AppData\Local\Python\bin\python.exe`（Python 3.14.5），已补装 `pytest`/`pytest-asyncio`/`httpx`/`pydantic-settings`/`python-dotenv`（均来自 `backend/requirements.txt` 已声明依赖，非新增第三方）。

## Phase 6 — DeepSeek Adapter
- **复用旧代码**：`CorporateDeepSeekAdapter(DeepSeekProvider)` 子类化复用现有 HTTP client（`_complete`）/`LLMServiceError`；**未修改** `app/shared/llm/deepseek.py`，未新增任何依赖。
- **新增**：`app/agents/agent5/services/deepseek_adapter.py`。
- **修改**：`schemas/corporate.py`（+`CorporateExplanation`/`CorporateExplanationResponse`）、`llm_explainer.py`（结构化输出重构）、`service.py`（+`_compute`/`explain`）、`api/routes/corporate.py`（+`POST /companies/{id}/explain`）。
- **真实 API 验证**：未完成（本机无 DeepSeek key，不伪造成功）。

## Phase 8 — 契约对齐（方案 A）
- **G1**：`company_id` → `entity_id` 全量改名（schemas/models/service/routes/frontend/tests/mock_data）。
- **G2**：`verification_status` 扩为 4 态 `verified/partially_supported/pending/contradicted`；confidence 引擎仅 `verified` 计支持性证据，`contradicted` 降置信+人工复核。
- **G3**：输出 `risk_score`（替换 `corporate_risk_score`）+ 顶层平铺 `dimension_scores`。
- **G4**：所有输出补信封 `schema_version=1.0`、`task_id`、`created_at`、`errors`。
- **路由**：`/api/corporate/companies/{id}/...` → `/api/corporate/entities/{entity_id}/...`。
- **新增**：`mock_agents.py`（明确标注 MOCK 的 Agent3/4 事件证据 fixture + Agent6 stub）。
- **隔离**：`transaction_fraud_v1` 与旧 `DeepSeekProvider` 零改动。
