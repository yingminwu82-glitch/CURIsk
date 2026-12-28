# Fraud Radar 2.0 · 三个成员代码接口对接设计

日期：2026-12-27
范围：`C:\Users\yingm\Desktop\CURisk` 下的 `agent1,2`（成员 A）、`agent 3,4`（成员 B）、`Agent5,6`（成员 C）

## 1. 意图与为什么

任务书要求三人在 Day 1 冻结统一 Schema、各自独立开发，Day 11–12 接口联调、Day 13 端到端测试：链路是
**A（Agent 1 信息采集、Agent 2 实体匹配）→ B（Agent 3 事件检测、Agent 4 证据核验）→ C（Agent 5 风险评分、Agent 6 影响与告警、Orchestrator 总控）**。

目前三人各自可独立运行，但真正跨成员的链路没有接上：

- B 已经写了 `member_b/adapters/from_a.py`（A→B）和 `to_c.py`（B→C），并用 `scripts/check_c_contract.py` 离线验证过 5 个事件、13 条证据能通过 C 的 `RiskEventInput` / `EvidenceInput`；但只是离线脚本，没有 HTTP 调用 A 和 C。
- C 的 `/api/orchestrator/*` 里的 Orchestrator 执行器（`app/services/orchestrator/executor.py`）调的是 C 自带的旧版 `app/services/monitoring/pipeline.py`（自己的 Agent 1–4 规则实现），并没有调用 A、B。
- A 的 Agent 1/2 是独立 HTTP 服务（默认 8101 / 8102），数据是“星河智能股份有限公司”（`ent_xinghe_001` 等）；B、C 演示数据多为 ABC Trading，实体 ID 体系不同。

本次工作：让三人的真实服务通过 HTTP 串起来，并提供两个可演示的入口。

## 2. 目标 / 非目标

**目标**

1. 在 `CURisk/integration/` 新建独立集成网关（任务书里的 `integration/api_gateway`），把 A → B → C 全链路通过 HTTP 编排起来，一个调用可跑完“采集 → 匹配 → 事件 → 证据 → C 入库 → Agent 5 评分 → Agent 6 告警”。
2. 给 C 的 Orchestrator 加一个可选的 **external 模式**（环境变量开关）：plan 中的 collect / match / detect / verify 四步改走集成网关调用 A、B 的真实 API；assess / alert 仍用 C 的 Agent 5/6 与现有数据库表。默认 `internal` 模式行为与现有测试完全不变。
3. 提供自动化测试和一次真实起服务（5 个 uvicorn 进程）的端到端验证脚本，结果可复现。

**非目标**

- 不改 A、B 的源码；A、B 现有测试保持通过。
- 不改 C 的前端；不改 C 旧 monitoring pipeline 的内部逻辑。
- 不引入新的第三方依赖（只用本机已有的 fastapi、httpx、pydantic、sqlalchemy、uvicorn、pytest）。
- 不让 LLM 参与对接判定；B 默认的 Mock LLM、C 默认的 Mock LLM 保持不变。
- 不覆盖 C Orchestrator 的 `evidence_verification` 计划里 `verify_existing` 之外的新语义（`verify_existing` 也要支持，见 5.4）。

## 3. 已比较的做法与选择

| 做法 | 说明 | 取舍 |
|---|---|---|
| 1. 只做独立网关 | 新 `integration/` 服务做 HTTP 编排，不动成员代码 | 清晰、零侵入；但 C 自己的 Orchestrator 页面仍然走旧 pipeline，总控台看不到真实 A/B |
| 2. 只改 C Orchestrator | executor 里直接通过 HTTP 调 A、B | C 总控台能看到真实链路；但缺少独立可演示的完整 A→B→C 入口，且改动集中在 C |
| 3. 网关 + C Orchestrator external 开关（**已选**） | 两者共享网关适配层；C 默认 internal 不变 | 兼顾完整链路演示与 C 总控台；改动可控、有回退开关 |

## 4. 约束与既定事实

- 端口约定：Agent 1 `8101`，Agent 2 `8102`，成员 B `8130`，成员 C `8000`，集成网关 `8200`。
- **统一演示公司**：沿用 A 现有的“星河智能股份有限公司”（`ent_xinghe_001`，别名 星河智能 / 星河智造）。B 的规则不依赖公司名（从 `Document.entity_id` / `entity_name` 取值），C 的评分只认 `entity_id` 与事件维度，所以 C 侧监测目标用同一 entity_id 即可；B 自带的 ABC Trading 演示数据不受影响。
- **实体 ID 映射**放在网关的 `integration/entity_map.json`，每条 `{c_entity_id, a_entity_id, company_name, aliases}`；默认 `c_entity_id == a_entity_id == "ent_xinghe_001"`。网关在 B→C 边界把事件/证据的 `entity_id` 从 A 侧改写为 `c_entity_id`（两者相同时为无操作），并在 `structured_attributes.a_entity_id` 保留原值。映射表以列表/字典形式存储，允许配置成不同的 c_entity_id，测试覆盖“不同 ID 时被正确改写”。
- **B 的 adapter 是唯一转换实现**：网关把 B 项目根（环境变量 `MEMBER_B_PROJECT_DIR`，默认相对路径 `../agent 3,4`）加入 `sys.path`，直接 `from member_b.adapters.from_a import documents_from_a`、`from member_b.adapters.to_c import to_c_payloads`，并用 B 的 pydantic 模型（`Document`、`Event`、`VerificationResult`）做序列化/反序列化；不复制映射规则。
- A 的 HTTP 约定：
  - `GET /api/v1/documents?limit=500` 返回信封 `{status, data: {total, limit, offset, items: [MonitoringDocument]}}`；`GET /api/v1/sources` 返回 `data: [SourceHealth]`。
  - `POST /api/v1/monitoring/runs` 身体 `{target_ids, source_ids, mode}`，202 + 后台执行；A1 的 watch profile `target_id` 为 `target_xinghe`（`RunCreateRequest.target_ids` 要 A1 的 target_id，不是 entity_id）。
  - `POST /api/v1/entities/match` 身体 `{document: MonitoringDocument, target_entity_ids: [a_entity_id]}`，返回 `data: EntityMatchBatch {document_id, revision_id, results: [EntityMatchResult]}`，且会把 match 持久化到 A2 的库。
- B 的 HTTP 约定：`POST /events/detect` 身体 `{documents: [Document], task_id?, min_match_confidence?}` 返回 `{events, review_items, ignored_documents, ...}`；`POST /evidence/verify` 身体 `{event: Event, documents: [Document], task_id?}` 返回 `{task_id, result: VerificationResult}`。
- C 的 HTTP 约定：`POST /api/corporate/events`（`list[RiskEventInput]`）、`POST /api/corporate/evidence`（`list[EvidenceInput]`）、`POST /api/corporate/entities/{entity_id}/assess`（`{weights, dimension_scores}`）、`POST /api/agent6/entities/{entity_id}/alerts/evaluate`（可空身体）、`POST /api/orchestrator/tasks`。
- C 的 Agent 5 评估用 `DEFAULT_WEIGHTS`（六个维度各 1/6）和“临时维度分”规则：`verified=30, partially_supported=15, pending=5, contradicted=0`，按事件维度累加，上限 100，0 分维度为 `None`（不参与评分）。这是 C 旧 pipeline 里的 `VERIFICATION_POINTS` / `provisional_dimension_scores`，网关的 `/run` 复用同样的常量与算法（集中定义在网关 `config.py`，注明镜像 C pipeline）。
- C 现有 `CorporateRiskService.ingest_events` / `ingest_evidence` 重复写入相同 `event_id` / `evidence_id` 会撞主键；需改为幂等跳过（已存在记入返回的 `skipped_existing`），首次写入行为不变。
- C 的 `MonitoringService.create_target` 用 `re.sub(r"[^a-z0-9]+", "-", name.lower())` 生成 entity_id，纯中文公司名会退化为 `mon-<uuid8>`。external 模式下 `OrchestratorService.resolve_target` 需从网关映射表取 `c_entity_id` 显式创建/查找目标，避免该问题。
- C 的 Agent 6 告警评估 `POST /api/agent6/entities/{entity_id}/alerts/evaluate` 要求该实体已有 Agent 6 impact assessment，否则 422（`services/alerts.py:467`）；impact assessment 由 `POST /api/agent6/entities/{entity_id}/impact-assessments`（身体 `{}`）基于最新 Agent 5 快照创建。`/run` 必须先建 impact assessment 再 evaluate。
- C 的 `ingest_events` / `ingest_evidence` 返回结构与现有测试：只增加 `skipped_existing` 字段，不删改已有字段。
- 回归基线（审查者实测）：A 在系统 Python 3.14 下 17 passed，另有 5 个测试因缺 `apscheduler`（在 A 的 `requirements.txt` 中）无法收集，A1/A2 服务启动不受影响；C 全量 269 passed、2 个既有失败（`tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`、`tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`），与本次改动无关，回归时记录为既有失败。
- 成员 B 的 SQLite 路径硬编码为 `agent 3,4/member_b/data/fraud_radar.db`（无环境变量覆盖），端到端验证会写入该文件，属预期。
- 当前本机没有 `.venv`，依赖装在系统 Python 3.14；端到端验证用临时 SQLite 文件（环境变量 `AGENT1_DATABASE_URL`、`AGENT2_DATABASE_URL`、C 的 `DATABASE_URL`）避免污染 A1/A2/C 三个现有库。

## 5. 设计

### 5.1 目录与新增文件

```
CURisk/
  integration/
    __init__.py
    config.py          # 网关设置（pydantic-settings 或 os.environ）：上游 URL、超时、entity_map 路径、MEMBER_B_PROJECT_DIR
    entity_map.json    # 实体映射（见 §4）
    clients.py         # httpx 客户端：A1/A2/B/C，A 信封解包、错误映射
    adapters.py        # 复用 B 的 from_a/to_c；B 模型 JSON 互转；entity_id 改写；A MonitoringDocument → C MonitorDocument 字段
    document_cache.py  # 网关本地 B Document JSON 缓存（integration/.state/documents.json），供 verify / verify_existing 回查
    pipeline.py        # IntegrationPipeline：collect / match / detect / verify / run 的业务编排（不依赖 FastAPI）
    api.py             # FastAPI app：/health 与 /api/integration/*
    requirements.txt
    README.md          # 启动顺序、端口、env、curl 示例
    tests/
      test_adapters.py
      test_gateway.py
  docs/superpowers/specs/2026-12-27-interface-integration-design.md   # 本文件
Agent5,6/backend/
  app/shared/core/config.py                         # 新设置：orchestrator_agent_mode、integration_gateway_url、integration_timeout_seconds
  app/services/orchestrator/external_agents.py      # 新：C 侧 external 步骤（collect/match/detect/verify/verify_existing）
  app/services/orchestrator/executor.py             # 通过分发函数在 internal/external 间选择，替换直接 pipeline.agent* 调用
  app/services/orchestrator/service.py              # resolve_target：external 模式下从网关映射表取 c_entity_id 显式建目标
  app/agents/agent5/services/service.py             # ingest 幂等跳过已存在 ID
  tests/test_external_orchestrator.py               # 新测试
```

### 5.2 网关 HTTP 接口（均挂 `/api/integration`，JSON）

- `GET /health` → `{status: "ok", upstreams: {agent1, agent2, member_b, member_c}}`，每个上游一条短超时可达性探测，不抛 500。
- `GET /api/integration/entities` → 返回 `entity_map.json` 条目列表（C 的 Orchestrator 用它解析目标）。
- `POST /api/integration/collect`
  请求 `{c_entity_id, company_name, run_collection?: true}`；网关解析 `a_entity_id`：先按 `c_entity_id` 查 `entity_map.json`，查不到再按 `company_name` / 别名查（兼容 C 里旧的 `mon-...` 目标）。
  行为：若 `run_collection` 为真，调用 A1 `GET /api/v1/monitoring/targets`，找 `company_names` 含该公司名或别名的 `WatchProfile` 取其 `target_id`（找不到则 `target_ids: []`，A1 会展开为全部 active 目标），再 `POST /api/v1/monitoring/runs`（`mode="incremental"`），轮询 `GET /api/v1/monitoring/runs/{run_id}` 直到 `status` 非 queued/running（上限超时）；然后 `GET /api/v1/documents?limit=500` 与 `GET /api/v1/sources`。
  响应 `{documents: [A MonitoringDocument JSON], total, sources: [{source, status, items}]}`，其中 `sources` 是 C executor 约定的形状：`source`=A 的 `source_name`，`status`= `healthy`/`never`→`"ok"`、`failed`→`"error"`，`items`= `last_document_count`。不按文档过滤目标，A 返回的全部文档都带回，由 A2 匹配决定相关性。
- `POST /api/integration/match`
  请求 `{c_entity_id, company_name, documents: [A docs]}`。
  行为：对每篇文档调用 A2 `POST /api/v1/entities/match`（`target_entity_ids=[a_entity_id]`），收集每个文档的 `results`（`EntityMatchResult` 列表，扁平数组）→ 调 B 的 `documents_from_a(docs, matches, target_entity_id=a_entity_id, entity_name=company_name)` 得到 B `Document` 列表；把 B Document JSON 写入 document_cache。
  响应 `{documents: [B Document JSON], matches: [EntityMatchResult JSON]}`。
- `POST /api/integration/detect`
  请求 `{documents?: [B Document JSON], document_ids?: [str], task_id?}`；行为：使用 `documents`，或按 `document_ids` 从 document_cache 回查 B 文档（C 的 resume 场景用后者）；把 `documents` 存入 document_cache；调用 B `POST /events/detect`；响应原样返回 B 的 `{events, review_items, ignored_documents}`。缓存中查不到的 ID 写入 `warnings` 并忽略。
- `POST /api/integration/verify`
  请求 `{c_entity_id, events: [B Event JSON], documents?: [B Document JSON]}`。
  行为：每个事件取相关文档（`documents` 中 `document_id ∈ event.document_ids`；未提供时从 document_cache 按 `event.document_ids` 回查；仍缺则取 `documents` 全部 / 缓存全部并记 `warnings`）→ 调 B `POST /evidence/verify` → 把 `event`（B `Event` 模型）与 `result`（B `VerificationResult` 模型）交给 `to_c_payloads` → `c_event` 的 `entity_id` 改写为 `c_entity_id`、`structured_attributes["a_entity_id"] = a_entity_id` → `c_evidence` 原样。
  响应 `{results: [{event_id, verification: B VerificationResult JSON, c_event: RiskEventInput, c_evidence: [EvidenceInput]}]}`。
- `POST /api/integration/run`
  请求 `{c_entity_id, company_name, run_collection?: true, weights?: {6 维权重}}`。
  行为：顺序执行 collect → match → detect → verify（全部事件）→ 汇总所有 `c_event` POST 到 C `/api/corporate/events`、所有 `c_evidence` POST 到 C `/api/corporate/evidence` → 按 C 的临时维度分规则与权重（缺省 1/6 均分）计算 `dimension_scores` → POST C `/api/corporate/entities/{c_entity_id}/assess` → POST C `/api/agent6/entities/{c_entity_id}/impact-assessments`（身体 `{}`，基于最新 Agent 5 快照建 impact assessment）→ POST C `/api/agent6/entities/{c_entity_id}/alerts/evaluate`。
  响应 `{task_id, status: ok|partial|failed, entity_id: c_entity_id, documents, events, evidence, ingest: {events, evidence, ...}, assessment: C assessment JSON, impact: C impact JSON, alerts: C agent6 evaluate JSON, steps: [{name, status, duration_ms, summary}], errors: [...]}`；单步失败记录到 `errors` 并继续能继续的步骤，整体状态据此为 `partial` / `failed`。
- 上游传输/5xx 错误统一返回 HTTP 502 `{status: "failed", errors: ["..."]}`；上游 4xx 透传为 502 + 原始 detail。

### 5.3 A → B → C 字段流（已核对）

| 环节 | 输入 | 转换 | 输出 |
|---|---|---|---|
| A1 → B | `MonitoringDocument`（source.source_name/type、title、content、published_at/fetched_at、url/canonical_url、revision_id） | B `from_a.document_from_a`（source_type：regulator→regulator、news→mainstream_news、announcement→exchange/company_official、other→unknown） | B `Document` |
| A2 → B | `EntityMatchResult`（document_id、target_entity_id、decision、match_confidence、needs_human_review、review_reason、relation_path） | 同上，按 document_id 对齐；`needs_human_review` 或低置信度 → B 的 review_items | B `Document` 的匹配字段 |
| B → C | B `Event` + `VerificationResult` | `to_c.to_c_payloads`：`event_type`=细分类 `event_subtype`，`event_time`=UTC 零点，`event_cluster_id`=event_id，`structured_attributes` 带 dimension_id/status/severity/verification 等；证据 9 字段 | `RiskEventInput`、`EvidenceInput` |
| 网关改写 | `c_event.entity_id`、`structured_attributes.a_entity_id` | 映射 A id → C id | 同上 |
| C 内部 | `RiskEventInput` / `EvidenceInput` | `CorporateRiskService.ingest_*` → `assess`（6 维、evidence_confidence）→ Agent 6 evaluate | 评估响应、告警响应 |

### 5.4 C Orchestrator external 模式

**配置**（`app/shared/core/config.py`，pydantic-settings 读取 `.env`）：
- `orchestrator_agent_mode: Literal["internal", "external"] = "internal"`（env `ORCHESTRATOR_AGENT_MODE`）
- `integration_gateway_url: str = "http://127.0.0.1:8200"`（env `INTEGRATION_GATEWAY_URL`）
- `integration_timeout_seconds: float = 30.0`

**`external_agents.py`** 提供与 `pipeline.agent*` 返回形态一致的函数（全部经 httpx 调网关，测试可注入 `httpx.MockTransport`）：

- `collect(db, target, state)` → 调 `/collect`（`run_collection` 由 env 或默认 true；`target.entity_id` 作为 c_entity_id）。把返回的 A 文档落库为 C `MonitorDocument`：`document_id`、`source_name=source.source_name`、`title`、`content`、`url=canonical_url or url`、`published_at`、`fetched_at`、`content_hash`；按 `document_id`/`content_hash` 去重，已存在的跳过。`state["a_documents"] = A docs JSON`。返回 `(source_results, new_docs_orm, run_status)`，`source_results` 来自网关 `sources`。
- `match(db, target, state)` → 调 `/match` 传 `state["a_documents"]`；`state["b_documents"] = B Document JSON`。对 state 中 `new_docs`（以及 C 库里该目标的文档）逐篇按 A `EntityMatchResult` 决策映射到 C 的 `match_status`：`direct`/`indirect` → `matched`；`ambiguous`、`needs_human_review=true`、或置信度 < 0.6 → `needs_review`；其余 → `unmatched`。写入 `doc.entity_id/match_status/match_confidence/matched_on`，返回 matched + needs_review 的 `MonitorDocument` 列表（与 `pipeline.agent2_match` 返回语义一致，供 `_decide_followups` 生成 entity_match 人工复核）。
- `detect(db, target, state, task_id)` → 调 `/detect` 传 `state["b_documents"]`。对每个 B 事件落库 `CorporateRiskEvent`（已存在 event_id 跳过）：`event_type` = B 的 `event_subtype`（缺省按 event_type 默认子类），`dimension_id` = B `dimension_id`，`event_time` = B `event_time`，`description` = event_title，`event_cluster_id` = event_id，`structured_attributes = {"monitoring": {document_id: 首个文档、source_name、url、reported_at、collected_at、event_time_source: "published_at", is_duplicate_report: False, duplicate_of: None, matched_keywords: [], match_status: "matched"}, "b_event": <完整 B event JSON>}`（`b_event` 是 `structured_attributes` 的顶层兄弟键，全篇统一按此读写）。`new_event_dicts` 元素含 `event_id, event_type, dimension_id, event_time, title, source_name, document_id, match_status, b_event`。返回 `(rows, dicts)`；B 的 `review_items` 记入 step output。
- `detect_by_document_ids(db, target, document_ids, task_id)` → resume 场景：人工确认 entity_match 后从 C 库取这些文档对应的 `MonitorDocument` 行，把文档 ID 交给网关 `/detect` 的 `document_ids`（网关从 document_cache 回查 B `Document` JSON），余下同 `detect`。仅当该任务原本是经 external detect 入库的事件才会命中缓存。
- `verify(db, target, state)` → 调 `/verify` 传 `events = [d["b_event"] for d in state["new_event_dicts"]]`（文档由网关 document_cache 按 event.document_ids 回查）。对每个结果：`c_evidence` 落库 `Evidence`（已存在 evidence_id 跳过），更新对应 `CorporateRiskEvent.evidence_ids` 与 `structured_attributes["verification"]`；`new_evidence_dicts` 元素含 `evidence_id, event_id, verification_status, source_name, source_reliability, independent_sources（支持该事件的独立来源名列表）, is_reprint`；`new_event_dicts` 每项写入 `verification_status`（无结果记 `pending`）、`needs_human_review`、`review_reasons`、`independent_sources`。返回 `new_evidence_dicts`。
- `verify_existing(db, target, state)` → 从 C 库取该目标下无证据的 `CorporateRiskEvent`，用 `structured_attributes.get("b_event")` 重建 B events，调 `/verify`（同一函数）并落库；无 `b_event` 的旧行返回空并说明跳过（external 模式只覆盖经 external detect 入库的事件）。

**executor.py 接线**：新增四个分发函数（`_collect` / `_match` / `_detect` / `_verify`），按 `settings.orchestrator_agent_mode` 选择 `pipeline.*` 或 `external_agents.*`；`_run_step`、`run_task` 的自动补证循环、`resume_task` 里所有直接 `pipeline.agent1_collect/agent2_match/agent3_detect/agent4_verify` 调用改为走分发函数。external 模式的 step output 带 `"via": "external"` 便于 Demo 展示；internal 模式输出与现状逐字节一致。

**目标解析**：`OrchestratorService.resolve_target` 在 external 模式下：先按现有逻辑（`entity_id` 或 `company_name`）查 C 已有 target；找不到时 `GET 网关 /api/integration/entities` 按公司名（或别名）匹配条目，先 `ms.get_target(条目.c_entity_id)` 存在则直接复用，不存在再用 `entity_id=条目.c_entity_id` 调 `ms.create_target(...)`；映射表里没有该公司则回退现有逻辑（并会在 collect 时由网关报错）。C 里已存在的旧 `mon-...` 目标按名称命中后被复用，网关按 `company_name` 解析 `a_entity_id`、按请求里的 `c_entity_id`（即该旧目标 ID）写入 C 并改写 B payload 的 `entity_id`。

### 5.5 幂等

- 网关：`document_cache` 按 document_id 覆盖写入；`/run` 可重复执行。
- C Agent 5 入库：`ingest_events` / `ingest_evidence` 跳过已存在的 `event_id` / `evidence_id`，返回中增加 `skipped_existing`（现有测试若断言返回字段，只增不减）。
- C Orchestrator external：重复任务对同一目标不重复建事件/证据行（按 ID 跳过）。

### 5.6 错误处理

- 网关：每步捕获 httpx 异常/非 2xx，写入 `errors`；`/run` 中 collect 失败即 `failed` 并返回；match/detect/verify 失败按 `partial`/`failed` 记录；C 入库失败（非重复）记入 `errors`。
- C external 步骤：抛异常时由 executor 现有 `try/except` 转为该 step `status="failed"` 并继续后续步骤（与 internal 行为一致）。
- 网关不可达时，C external 模式给出明确错误信息（包含网关 URL）。

### 5.7 测试与验证

- 网关单元测试（`integration/tests/`，不依赖真实网络）：
  - `test_adapters.py`：用 A 形状的 `MonitoringDocument` + `EntityMatchResult` fixture 调真实 B adapter，断言 B `Document` 字段映射；`to_c_payloads` 输出通过 C 的 `RiskEventInput` / `EvidenceInput`（直接 import C 的 schema 文件或校验关键字段）；entity_id 改写与 `a_entity_id` 保留；`c_entity_id != a_entity_id` 场景。
  - `test_gateway.py`：FastAPI `TestClient` + 注入 `httpx.MockTransport` 假上游（A1/A2/B/C 的 JSON 来自 B 的 `shared/mock_data` 与 B 服务的真实输出形状），断言 collect/match/detect/verify/run 的编排顺序、请求体、响应结构、幂等与部分失败路径。
- C 测试（`Agent5,6/backend/tests/test_external_orchestrator.py`）：
  - 用 `httpx.MockTransport` 假网关返回固定 collect/match/detect/verify 结果，设 `orchestrator_agent_mode="external"`，走 `POST /api/orchestrator/tasks`：断言 steps 为 collect→match→detect→verify→assess→alert 且前四步 `via=external`，C 库里 `monitor_documents` / `corporate_risk_events` / `corporate_evidence` 有对应行，Agent 5 评分与 Agent 6 告警正常，`task.result.events/evidence/report` 形状符合前端/现有报告结构。
  - 断言 internal 模式（默认）所有现有 orchestrator 测试不变通过。
  - 断言 ingest 幂等：重复 POST 同一事件/证据返回 `skipped_existing` 且不报错。
- 回归：A 的 pytest（系统 Python 3.14 下 17 passed；`test_agent1_monitoring.py` 的 5 个测试需 `pip install APScheduler`，该包已在 A 的 `requirements.txt`，不装则跳过该项并如实说明）、B 的 unittest（预期 25 passed）、C 全量 pytest（预期 269 passed；2 个既有失败见 §4，与本次无关，如实记录）。
- 真实端到端（实现阶段执行，并留脚本 `integration/scripts/e2e_check.py` 可重跑）：以临时 SQLite 启动 5 个服务（A1 :8101、A2 :8102、B :8130、C :8000、网关 :8200）→ 调 `/api/integration/run` 对 `ent_xinghe_001` → 断言返回 `status=ok`、C 的 `risk_score` 非空、`evidence_confidence` 存在、impact assessment 与告警 evaluate 成功 → 再以 `ORCHESTRATOR_AGENT_MODE=external` 启动 C 调 `POST /api/orchestrator/tasks` 建任务（company_name=星河智能股份有限公司）→ 断言任务完成/待复核、trace 中四步 via=external。

## 6. 已定的设计取舍（实现者按此执行）

- 网关复用 B adapter 的导入方式：`sys.path.insert(0, MEMBER_B_PROJECT_DIR)`；B 项目依赖只有 pydantic，网关环境可直接导入。
- 网关自身用 FastAPI + httpx（已有依赖）；C 侧用 httpx（C requirements 已声明）。
- 维度分临时规则、默认权重在网关 `config.py` 常量中集中定义并写明“镜像 C `pipeline.VERIFICATION_POINTS` / `weights.DEFAULT_WEIGHTS`”。
- 所有新增开关默认关闭/向后兼容（`ORCHESTRATOR_AGENT_MODE=internal`）。
- 网关状态文件放 `integration/.state/`（加入 `.gitignore` 式忽略，不提交）。
