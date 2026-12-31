# Fraud Radar 2.0 · Integration Gateway

成员 A（Agent 1/2）→ 成员 B（Agent 3/4）→ 成员 C（Agent 5/6）的 HTTP 集成网关（端口 `8200`）。
设计文档：`../docs/superpowers/specs/2026-12-27-interface-integration-design.md`。

## 端口与启动顺序

| 服务 | 目录 | 命令 | 地址 |
|---|---|---|---|
| Agent 1 | `../agent1,2` | `py -m uvicorn member_a.api.agent1:app --port 8101` | http://127.0.0.1:8101 |
| Agent 2 | `../agent1,2` | `py -m uvicorn member_a.api.agent2:app --port 8102` | http://127.0.0.1:8102 |
| Member B | `../agent 3,4` | `py -m uvicorn member_b.api:app --port 8130` | http://127.0.0.1:8130 |
| Member C | `../Agent5,6/backend` | `py -m uvicorn app.main:app --port 8000` | http://127.0.0.1:8000 |
| Gateway | `..`（CURisk 根） | `py -m uvicorn integration.api:app --port 8200` | http://127.0.0.1:8200 |
| Integration UI（C 前端 Vite dev） | `../Agent5,6/frontend` | `npm run dev -- --port 5173` | http://127.0.0.1:5173/?integration=1 |

（A 的 `data/agent1.db`、`data/agent2.db` 与 C 的 `fraud_radar.db` 首次使用时会自动建表/种子数据；
端到端脚本用临时库，见下文。Integration UI 通过 `VITE_GATEWAY_URL`（默认 `http://<当前主机>:8200`）直连网关，
通过 Vite `/api` 代理访问 C 后端；网关 CORS 允许 `localhost/127.0.0.1` 的 `5173 / 4173 / 8000`。）
C 的 Orchestrator external 模式需 `ORCHESTRATOR_AGENT_MODE=external`（默认仍为 `internal`）；Integration UI
顶部的「C Orchestrator 模式」徽标读取 `GET /api/health` 的 `orchestrator_agent_mode` 字段。

## 环境变量（网关）

| 变量 | 默认值 |
|---|---|
| `AGENT1_URL` | `http://127.0.0.1:8101` |
| `AGENT2_URL` | `http://127.0.0.1:8102` |
| `MEMBER_B_URL` | `http://127.0.0.1:8130` |
| `MEMBER_C_URL` | `http://127.0.0.1:8000` |
| `MEMBER_B_PROJECT_DIR` | `../agent 3,4` |
| `INTEGRATION_ENTITY_MAP` | `integration/entity_map.json` |
| `INTEGRATION_STATE_DIR` | `integration/.state` |
| `INTEGRATION_TIMEOUT_SECONDS` | `30` |
| `INTEGRATION_HEALTH_TIMEOUT_SECONDS` | `1.5` |
| `INTEGRATION_RUN_POLL_TIMEOUT_SECONDS` | `60` |

C 侧另有：`ORCHESTRATOR_AGENT_MODE=internal|external`（默认 `internal`）、`INTEGRATION_GATEWAY_URL`（默认 `http://127.0.0.1:8200`）、`INTEGRATION_TIMEOUT_SECONDS`。

## 实体映射

`entity_map.json` 每条 `{c_entity_id, a_entity_id, company_name, aliases}`；默认本地演示公司为 A 的
“星河智能股份有限公司”（`ent_xinghe_001`）。六 Agent ABC 演示使用
`local_data/abc/entity_map.json`（`ENT-ABC` / ABC Trading Limited），本地脚本 `start_local_abc.py`
和 Vercel 入口 `integration_vercel.py` 会自动选择这张映射。网关解析 `a_entity_id` 时先按 `c_entity_id`，再按公司名/别名；
B→C 落库时 `entity_id` 改写为请求里的 `c_entity_id`，`structured_attributes.a_entity_id` 保留 A 侧 ID。

## 上游错误契约（2A-1）

所有网关错误响应使用同一结构（不包含堆栈或上游原始响应体，原始细节只写入网关日志 `integration.clients / integration.api / integration.pipeline`）：

```json
{"status": "failed", "error": {"code": "...", "message": "...", "upstream": "member_b", "upstream_status": 500}, "errors": ["..."]}
```

| code | HTTP | 含义 |
|---|---|---|
| `upstream_timeout` | 504 | 连接/读取上游超时 |
| `upstream_unreachable` | 502 | 连接失败（上游未启动/拒绝连接） |
| `upstream_http_error` | 502 | 上游返回非 2xx（`upstream_status` 保留上游状态码） |
| `upstream_invalid_response` | 502 | 上游响应不是 JSON |
| `upstream_schema_error` | 502 | 上游 JSON 结构不符合预期（含 B 适配器校验失败） |
| `upstream_business_error` | 502 | 上游显式返回业务失败（如 `status=failed` / `ok=false` / `success=false`） |
| `invalid_request` | 422 | 网关入参错误（未知实体、缺字段等，`detail` 同步给出） |
| `run_not_found` | 404 | 查询了不存在的 `run_id` |

`/run` 与异步 run 内部不会把上游业务失败伪装成成功：任一步骤失败时该步骤 `status=failed`，
后续步骤 `status=skipped`，整体 `status` 为 `partial`（collect 失败时为 `failed`），并写入 `errors`。

## 健康检查（2A-2）

`GET /health` 并发探测 `agent1`、`agent2`、`member_b`、`member_c`（每个上游独立 `httpx.Client`，超时
`INTEGRATION_HEALTH_TIMEOUT_SECONDS`，不会因某个上游卡住而阻塞其他上游）：

```json
{"status": "ok | degraded", "gateway": "ok",
 "upstreams": {"agent1": {"ok": true, "status": "ok", "http_status": 200, "latency_ms": 3.1},
               "member_b": {"ok": false, "status": "unreachable | timeout | unhealthy", "http_status": null, "latency_ms": 1.2}}}
```

`status=degraded` 且 `gateway=ok` 表示网关自身正常、至少一个上游不可用。

## 接口

- `GET /health` — 并发健康检查（见上）
- `GET /api/integration/entities` — 实体映射表
- `POST /api/integration/collect` `{"c_entity_id", "company_name"?, "run_collection": true}`
- `POST /api/integration/match` `{"c_entity_id", "company_name"?, "documents": [A MonitoringDocument]?, "document_ids": [历史未匹配文档 ID]?}`
  - `document_ids` 用于重跑 A 侧历史未匹配（`unmatched`）文档：网关从自己的 A 文档缓存回查原始文档后重新调用 Agent 2；
    缓存中不存在的 ID 会在 `warnings` 中列出（不伪造结果）。
- `POST /api/integration/detect` `{"c_entity_id"?, "documents": [B Document]?, "document_ids"?: [...], "task_id"?}`
  - 传入 `documents` 时会写入按 `c_entity_id` 隔离的 B 文档缓存；仅传 `document_ids` 时按 `(c_entity_id, document_id)` 回查。
- `POST /api/integration/verify` `{"c_entity_id", "company_name"?, "events": [B Event], "documents"?, "task_id"?}`
- `POST /api/integration/run` `{"c_entity_id", "company_name"?, "run_collection": true, "weights"?}` — 同步全链路，返回带 `steps`
  与各阶段结果的完整 run 结果（保留兼容）
- `POST /api/integration/runs` `{"c_entity_id", "company_name"?}` — 异步全链路：`202` 返回 run 记录，后台线程执行并持续更新 `steps`
- `GET /api/integration/runs?limit=20` — 最近 run 摘要历史（最多保留 30 条，持久化于 `<state_dir>/runs.json`）
- `GET /api/integration/runs/{run_id}` — 单次 run 详情（`404` JSON 错误见上）

### 运行步骤与依赖策略（2C-8）

`/run` 与 `/runs` 的 8 个步骤固定为：`collect → match → detect → verify → ingest → assess → impact → alert`（线性依赖
`STEP_DEPENDS_ON`）。首个失败即停止后续执行：失败步骤 `status=failed`、`error` 给出统一错误信息，其余未执行步骤
`status=skipped`，`reason` 形如 `skipped because dependency 'detect' failed: upstream member_b returned HTTP 502`；
步骤对象另含 `duration_ms / input_count / output_count / summary`，`on_step` 回调在每步变化时刷新 run 记录，
`GET /runs/{id}` 与 trace 内容均反映真实状态，不提前标记成功。

### 幂等与计数语义（2A-3）

- `ingest` 步骤摘要：`events_ingested`、`evidence_ingested`、`events_skipped_existing[]`、`evidence_skipped_existing[]`。
  只有真正新建的 C 侧事件/证据计入 `*_ingested`，重复项单独计数并保留原记录（依赖 C Agent 5 ingest 的幂等行为）。
- `detect` 摘要：`events_created`、`review_items`、`ignored_documents`；`verify` 摘要：`events`、`evidence`（本次生成的证据数）。
- `verify` 结果中的 `evidence` 仅包含真正新建的证据；`evidence_items` 附带 `source_name` 与 `supports_event` 供展示。
- 重复运行同一企业得到相同 `risk_score`，第二次 `ingest` 的 `*_ingested` 为 0、`*_skipped_existing` 非空。

### 结果中的复核信号

run 结果包含 `manual_review: {required, status: "pending_human_review" | "not_required", reason, alert_ids, source}`：
仅当本次 Agent 6 预警评估真正新建了 `P1/P2` 预警时为 `required=true`（等待原因与 alert_id 来自真实评估输出）。
C Orchestrator 的人工复核队列（`GET /api/orchestrator/reviews?status=pending`）独立展示在 Integration UI 的
「人工复核」面板中；两者都来自后端真实状态，不做前端推断。

## C Orchestrator external 模式（Wave 2 变更）

- `executor.py` 中 `collect/match/detect/verify` 在 external 模式下通过 `external_agents.py` 调网关，输出带 `via=external`。
- `match` 除本次新文档外，还会把 C 侧 `MonitorDocument(match_status="unmatched", entity_id is None)` 历史未匹配文档
  通过 `document_ids` 交给网关重匹配（沿用内部模式的重扫能力）；网关只缓存过经它流转的 A 文档，
  从未经过网关的纯历史文档会在 `warnings` 中报告并保持 `unmatched`（不伪造匹配结果）。
- `verify` 只把真正新建的证据计入返回；已存在的证据计入 `stats["evidence_skipped_existing"]`，
  `verify` 步骤输出 `evidence_skipped_existing`（数量）。
- `verify_existing`（external）：优先处理有 `structured_attributes.b_event` 的来源齐备事件；旧内部流水线遗留、
  无 `b_event` 的行不再静默跳过，也不创建事件/证据，而是记录在
  `skipped_legacy_rows / skipped_legacy_event_ids / skipped_reason`（原因
  `no b_event provenance (legacy internal-pipeline row)`），原记录保留不动。
- `GET /api/health` 增加 `orchestrator_agent_mode`。

## 文档缓存（2C-9 / 2C-10）

`<state_dir>/documents.json`（`version: 2`）由 `DocumentCache` 管理，`threading.RLock` 保护并以临时文件原子替换写入：

```json
{"version": 2, "entities": {"<c_entity_id>": {"<document_id>": {B Document}}}, "a_documents": {"<document_id>": {A MonitoringDocument}}}
```

- B 文档严格按 `c_entity_id` 隔离（`put_b_documents / get_b_documents / all_b_documents`），跨企业不会读到彼此的文档；
  `detect` 未传 `c_entity_id` 时使用 `_default` 作用域（单企业演示不受影响）。
- A 文档缓存供 `match(document_ids=...)` 回查历史文档使用。
- **限制**：缓存与 `runs.json` 均为单进程内存 + 文件实现，不支持多 worker/多实例共享；请以单 uvicorn worker 运行网关。

## 示例

```bash
curl -s http://127.0.0.1:8200/health
curl -s -X POST http://127.0.0.1:8200/api/integration/run -H "Content-Type: application/json" \
  -d '{"c_entity_id":"ent_xinghe_001","company_name":"星河智能股份有限公司"}'
curl -s -X POST http://127.0.0.1:8200/api/integration/runs -H "Content-Type: application/json" \
  -d '{"c_entity_id":"ent_xinghe_001","company_name":"星河智能股份有限公司"}'
```

C 的 Orchestrator external 模式（`ORCHESTRATOR_AGENT_MODE=external`）：

```bash
curl -s -X POST http://127.0.0.1:8000/api/orchestrator/tasks -H "Content-Type: application/json" \
  -d '{"goal":"Investigate corporate risk","company_name":"星河智能股份有限公司"}'
```

## Integration Workspace（前端统一入口）

- 入口：C 前端 `../Agent5,6/frontend`，URL `/?integration=1`（或 `#integration`）；未带参数时默认仍进入 Main Dashboard，
  Main Dashboard 与 A/B/C 原有业务页面未改动。
- 内容：企业选择/输入（默认 `星河智能股份有限公司 / ent_xinghe_001`）、一键运行、internal/external 模式徽标、
  运行状态与最近运行时间、任务历史（最近 30 条）、8 步流水线可视化（Pending/Running/Success/Failed/Skipped + 耗时 +
  输入/输出数量 + 失败/跳过原因，点击展开摘要）、风险情报结果（企业信息、文档、匹配、事件、证据、Agent 5 评分与维度、
  Evidence Confidence（含 LIMITED 等显式等级）、Agent 6 影响评估、预警评估、人工复核等待状态与原因）、中英文切换。
- 所有数值直接展示后端返回值（Agent 5 确定性评分、Agent 6 影响评估与预警），前端不重算、不生成虚假数据。
- 「一键运行完整流程」的实际顺序：先 `POST /api/orchestrator/tasks`（C Orchestrator，external 模式；新事件会触发
  `important_event` / `high_risk_alert` 待复核并暂停为 `waiting_review`），再 `POST /api/integration/runs` 异步 8 步流水线并轮询。
  这与 `e2e_check.py` 的验证顺序一致（新数据先进入人工复核，随后网关流水线幂等跳过已有事件/证据）。

## 测试

```bash
cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests -q
```

网关测试（Wave 2 后共 45 个）：`test_clients.py`、`test_adapters.py`、`test_gateway_collect_match.py`、
`test_gateway_detect_verify.py`、`test_gateway_run.py`、`test_gateway_reliability.py`（统一错误契约、健康检查并发/降级、
缓存实体隔离、`document_ids` 重匹配、detect 实体作用域、跳过原因/计数、异步 run 与历史、404 等）。

C 后端 Integration 相关测试：

```bash
cd C:/Users/yingm/Desktop/CURisk/Agent5,6/backend
py -m pytest tests/test_external_wave2.py tests/test_external_orchestrator.py tests/test_external_agents_collect_match.py tests/test_integration_ingest_idempotent.py tests/test_orchestrator.py -q
```

`test_external_wave2.py` 覆盖：verify 计数与幂等、历史未匹配文档重扫（`document_ids`）、`verify_existing` 遗留行跳过统计、
`c_entity_id != a_entity_id` 全映射链路、external 模式下高风险预警暂停 → 确认复核 → resume 不重跑已完成 detect。

## 端到端真实服务验证

```bash
cd C:/Users/yingm/Desktop/CURisk && py integration/scripts/e2e_check.py
```

脚本以临时 SQLite 启动 5 个服务（C 以 `ORCHESTRATOR_AGENT_MODE=external` 启动），严格校验每一步真实状态
（orchestrator 任务 6 个动作 `collect/match/detect/verify/assess/alert` 全部 `success`、前四步 `via=external`、
`entity_id=ent_xinghe_001`、`waiting_review` 必须有待复核；网关 `/run` 连续两次，8 步全部 `success`，第二次 ingest 必须报告
幂等跳过），只有全部符合预期才输出 `E2E OK`；任何步骤状态异常（包括 alert 失败）都会报错并以非 0 退出。
完成后恢复成员 B 硬编码的 `member_b/data/fraud_radar.db`（原本不存在则删除），并清理临时目录。

### 浏览器验证（Integration Workspace）

```bash
cd C:/Users/yingm/Desktop/CURisk && py integration/scripts/ui_verify.py
```

需要本机 Chrome/Edge（可用 `CHROME_PATH` 指定）与 Python `playwright` 包。脚本同样以临时库启动 5 个服务 + Vite dev
（`:5173`），用无头浏览器完成：打开 `/?integration=1` → 一键运行（8/8 成功、KPI 有值、LIMITED 显式展示、Orchestrator
`waiting_review` 且待复核列出）→ 中英文切换 → 重复运行（评分一致、ingest 跳过已有事件/证据、历史新增）→ 停止 Member B
后的失败流程（detect 失败、下游 skipped 带原因、无堆栈泄漏）。截图输出到临时目录（可用 `UI_SHOTS_DIR` 指定），全部通过才输出 `UI VERIFY OK`。

### 验证结果（2026-12-27 实测，Wave 2）

- 网关 pytest：45 passed。
- C 后端：全量测试中既有 2 个失败与本次无关（`test_api.py::test_same_transaction_can_be_rescored_with_another_profile`、
  `test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`），其余通过；新增/相关 external
  集成测试全部通过（详见交付报告）。
- `e2e_check.py`：`E2E OK`（orchestrator `waiting_review`，2 条 pending 复核 `important_event` + `high_risk_alert`；
  网关首次 6 文档 → 1 事件 / 1 证据，`risk_score=30.0`、`risk_level=PENDING_APPROVAL`、`evidence_confidence=0.4917 (LIMITED)`、
  `manual_review=not_required`（Agent 6 当次 0 预警，属真实结果）；第二次运行 ingest 跳过已有事件/证据）。
- `ui_verify.py`：`UI VERIFY OK`（无头 Chrome，见上）。
