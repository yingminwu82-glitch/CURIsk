# Fraud Radar 2.0 · 成员 A（Day 1–10）

## 先读：轻量化与恢复

当前仓库为了减小体积，已经删除以下两个自动生成目录：

- `.venv/`：Python 虚拟环境和依赖；
- `member_a/dashboard/node_modules/`：前端 npm 依赖。

删除后项目源码、Schema、Mock 数据、测试、报告、截图、`requirements.txt`、`package.json`、`package-lock.json` 仍然保留，但**不能直接启动 Python 服务或前端**。首次执行时需要先恢复依赖。

### 1. 恢复 Python 环境

前提：本机已安装 Python 3.12+。

```powershell
cd C:\Users\qzyje\Desktop\BS
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. 恢复前端依赖

前提：本机已安装 Node 18+ 和 npm。

```powershell
cd C:\Users\qzyje\Desktop\BS\member_a\dashboard
npm ci
```

如果 `npm ci` 因环境问题失败，可退回使用：

```powershell
npm install
```

### 3. 启动服务

恢复 `.venv` 后，在两个独立终端分别启动 Agent 1 和 Agent 2：

```powershell
cd C:\Users\qzyje\Desktop\BS
.\.venv\Scripts\python.exe -m uvicorn member_a.api.agent1:app --port 8101
```

```powershell
cd C:\Users\qzyje\Desktop\BS
.\.venv\Scripts\python.exe -m uvicorn member_a.api.agent2:app --port 8102
```

第三个终端启动前端：

```powershell
cd C:\Users\qzyje\Desktop\BS\member_a\dashboard
npm run dev
```

访问 <http://127.0.0.1:5173/>。如果只需要构建后预览：

```powershell
npm run build
npm run preview
```

访问 <http://127.0.0.1:4173/>。

### 4. 恢复后验证

```powershell
cd C:\Users\qzyje\Desktop\BS
.\.venv\Scripts\python.exe -m pytest -q
```

当前测试集预期结果为 `22 passed`。

注意：

- 不要删除 `member_a/dashboard/package.json`、`package-lock.json`、`src/`、`requirements.txt` 等源码或依赖声明文件；
- 不需要执行 `.\.venv\Scripts\Activate.ps1`，直接使用 `.\.venv\Scripts\python.exe` 即可；
- 如果 PowerShell 因执行策略无法加载 `Activate.ps1`，不影响上面这些直接调用 Python 的命令；
- `member_a/dashboard/dist/`、测试报告和截图属于保留产物，执行 `npm ci` 不会删除它们。

---

本仓库完成成员 A 的 Day 1–10 开发：统一 Schema 与 Mock 数据、Agent 1 的信息采集与增量监测、Agent 2 的企业实体识别与基础匹配、企业关系图谱、规则抽取、人工复核和间接关联匹配，以及测试指标、测试报告和四个独立演示面板。

当前范围严格对应方案书：

- **Day 1–2**：共享契约、Mock 数据、两个 Agent 的工程骨架。
- **Day 3–5**：信息源接入、标准化、增量/修订检测、来源健康；企业档案、别名和标识符、候选召回与基础实体匹配。
- **Day 6–8**：关系持久化与证据、人工导入/规则抽取/复核、NetworkX 子图与路径查询、间接关联匹配。
- **Day 9–10**：可复现的测试指标与测试报告，以及 Source Coverage、Monitoring Activity Timeline、Entity Matching Confidence、Corporate Relationship Graph 演示面板。

## 已完成内容

### 共享层

- `shared/schemas/common.py`：统一 `APIResponse` 包装、`ErrorItem`、`schema_version`。
- `shared/schemas/monitoring.py`：`MonitoringDocument`、`DocumentRevision`、`DocumentChange`、`SourceHealth`、`MonitoringRun`、`CoverageSummary`。
- `shared/schemas/entity.py`：`EntityProfile`、`EntityMatchResult`、`EvidenceSpan`、`EntityCandidate`、`Relationship`、图谱查询契约和间接路径契约。
- `shared/mock_data/`：三来源 Fixture、企业/别名/标识符、同名歧义用例、关系 Seed（供应商、董事关系）、评估案例 `evaluation_cases.json`。
- 所有核心对象统一使用 `schema_version`、带时区时间戳和 Pydantic v2 校验。

### Agent 1 · Information Monitoring

- 适配器：本地 Fixture、JSON Feed、RSS/Atom。
- 来源注册和健康状态：最后成功时间、连续失败次数、错误码/错误信息、来源文档数。
- 文档标准化：正文清洗、URL 规范化、发布时间/采集时间、稳定的 `source_item_id` 身份。
- 增量处理：
  - 相同来源条目重复采集不产生重复文档；
  - 标题或正文变化生成新的 `revision_id`，保留旧修订；
  - 内容未变化只更新采集时间和统计；
  - 新条目即使发布时间早于本次运行，也按首次发现处理。
- 运行记录：`queued / running / success / partial / failed`，逐来源结果，部分失败隔离。
- 目标关联：监测目标可按企业名称、股票代码、行业、关键词和排除词关联文档；目标更新后重建检索关联。这里只产生“检索提示”，不替代 Agent 2 的实体判断。
- Source Coverage：基于已配置且启用的来源计算覆盖率，不把局部来源覆盖率描述成全网覆盖率。
- API：目标、运行、运行历史、文档、修订、来源健康、覆盖率。
- APScheduler 独立调度进程。

### Agent 2 · Entity Intelligence

- 企业档案：企业/人员/基金类型、法定名称、别名、标识符、注册信息、确认状态。
- 别名索引：识别法定名称、别名、股票代码、统一社会信用代码等。
- 同名歧义：
  - 同一别名对应多个企业时返回 `ambiguous`；
  - 输出候选企业列表和 `needs_human_review=true`；
  - 有标识符或其他唯一证据时才能自动判定 `direct`。
- 置信度与解释：
  - 输出 `match_confidence`（0–1）；
  - 输出匹配证据：字段、起止位置、命中文本、引文、候选企业 ID；
  - 返回匹配候选的排名和分数。
- 目标企业隔离：未知 `target_entity_id` 返回 404；匹配结果持久化。
- 关系图谱：
  - 关系与关系证据持久化，支持有效时间 `valid_from/valid_to`；
  - 支持 `supplier_of`、`director_of`、`shareholder_of`、`subsidiary_of`、`customer_of`、`guarantees` 等规范关系类型；
  - 手动导入、规则抽取、待复核/接受/拒绝状态；
  - NetworkX 子图查询、最短路径查询、关系类型和 `as_of` 时间点过滤。
- 间接关联匹配：目标企业没有被直接提及时，可通过已接受的关系路径关联，并返回 `relation_path`、`via_entity_ids` 和逐步 `relationship_path`；待复核或已拒绝关系不会进入间接匹配。
- API：企业新增/更新、企业查询、候选解析、文档实体匹配、匹配历史、关系导入、关系抽取、人工复核、子图和路径查询。
- 当前匹配决策：`direct / ambiguous / indirect / unmatched`。

### Day 9–10 · 测试指标与演示面板

- 评估脚本：`scripts/generate_day9_10_report.py`，在临时数据库上运行受控场景并输出 Markdown 和 JSON。
- 评估案例：`shared/mock_data/evaluation_cases.json`，12 个合成标注案例、24 个目标企业判断对。
- 指标：Monitoring Coverage、Entity Matching Accuracy、Case Accuracy、Graph Provenance Coverage、A 范围采集/匹配耗时。
- 报告：`member_a/reports/day9_10_test_report.md`。
- 独立前端：`member_a/dashboard/`，使用 React + TypeScript + ECharts，四个视图直接调用 Agent 1/2 API：
  - Source Coverage Dashboard；
  - Monitoring Activity Timeline；
  - Entity Matching Confidence；
  - Corporate Relationship Graph。
- API 已为面板补充：
  - `GET /api/v1/monitoring/runs`：运行历史时间线；
  - `GET /api/v1/matches`：持久化匹配结果；
  - 本地 Dashboard 来源的 CORS 配置。
- 演示数据准备脚本：`scripts/prepare_dashboard_demo.py`。

## 成员 A 完成度与跨成员协作

### A 已完成（独立验收范围）

- 两个可独立运行的 FastAPI Agent、统一响应 envelope、OpenAPI 文档和独立 SQLite 配置。
- Agent 1 的信息源适配、标准化、增量/修订检测、目标检索关联、来源健康、Source Coverage 和定时调度。
- Agent 2 的企业档案、别名和标识符治理、同名歧义处理、可解释匹配置信度与证据、匹配结果持久化。
- 企业关系的证据持久化、时间有效期、手工导入、规则抽取、人工复核、NetworkX 子图/路径查询和间接关联匹配。
- 四个 Dashboard 视图、演示数据准备脚本和独立测试报告生成脚本。
- 已验证结果：`pytest` 为 `22 passed`；前端 `npm run build` 通过；四个页面已用本地浏览器实际加载验证。
- 当前独立演示不依赖成员 B/C 的代码或数据库。

结论：**A 侧独立开发、独立 API、独立测试和独立演示已经完成。**

### A 未完成 / 待补齐事项

以下事项不属于当前 Day 1–10 的独立演示范围，但不代表生产环境已经全部完成：

1. **真实官网专用采集适配器**
   - 当前已实现 Fixture、通用 JSON Feed、RSS/Atom；
   - 尚未实现上交所、深交所、巨潮资讯、证监会、金融监管总局等具体站点的专用适配器；
   - 当前 Mock 文档中的 `example.invalid` 是合成链接；真实文章链接需要在真实来源接入后由适配器写入 `url/canonical_url`。
2. **真实企业关系与注册数据**
   - 当前关系来自 Seed、手工导入和规则抽取；
   - 尚未接入真实工商登记、股权、董监高、供应商或司法数据；
   - 企业注册信息目前是 Mock 字段，不是生产主数据。
3. **Goal-driven Adaptive Monitoring 闭环**
   - 当前已有目标版本、来源过滤、关键词配置和关联重建；
   - 尚未实现基于检索效果自动分析并推荐/调整关键词的闭环；
   - 该功能属于方案书中的建议创新点，不是当前独立演示的硬性依赖。
4. **真实规模评估集**
   - 当前报告基于 12 个合成案例、24 个目标判断对；
   - 若比赛材料需要真实业务准确率，应扩大人工标注集并重新测量；
   - 报告已经明确标注合成集边界，没有把 100% 写成真实市场准确率。
5. **生产化与运维**
   - 当前默认 SQLite，适合独立 Demo；PostgreSQL 已可通过环境变量切换；
   - 当前调度器是单进程，暂时没有分布式来源锁；
   - 尚未加入统一认证、权限、审计、限流和正式部署编排；
   - 当前没有正式的 Alembic 迁移链，仅对 Day 6–8 的匹配表做了兼容性增量列升级。
6. **与 B/C 的端到端联调**
   - A 侧接口已经可用，但 C 的 Orchestrator、风险评分/预警和完整链路集成仍需联合验证；
   - B 的证据验证结果目前没有专门的写回 A 图谱接口；如果集成需要，应通过 C 的 Orchestrator 或双方约定的独立字段/接口实现，而不是直接修改 A 数据库。

### 成员 B 应该怎样与 A 协作

成员 B 负责 Agent 3 事件检测和 Agent 4 证据验证，A 不替代 B 做事件归类、最终证据验证、矛盾判断或来源可信度结论。

B 可以从 A 获取：

- Agent 1 的标准化文档、修订历史、来源名称、原始 URL、发布时间、采集时间和 `raw_payload`；
- `DocumentChange` 中的新增/更新信号，用于识别需要重新分析的事件；
- Agent 2 的 `EntityProfile`、`EntityMatchResult`、匹配置信度和证据；
- Agent 2 的关系图谱、关系证据、复核状态和间接关系路径。

建议的调用顺序：

1. 通过 `GET /api/v1/documents` 和 `/documents/{document_id}/revisions` 读取文档；
2. 使用 `document_id + revision_id + url` 保留证据来源；文档更新时以新修订为准；
3. 使用 Agent 2 的匹配结果确定事件主体；共享简称、冲突标识符或 `ambiguous` 结果必须保留人工确认；
4. 使用 Agent 1 的来源元数据和 Agent 2 的关系证据，但最终验证状态由 B 维护；
5. 把事件和验证结果交给 C 的 Orchestrator/风险模块。

B 需要特别注意：

- **不要直接把 Agent 1 的 `retrieval_target_ids` 当作企业级匹配结果。** 它只是检索提示，正式判断在 Agent 2 的 `decision/match_confidence` 中。
- **不要把 A 的 `relationship.review_status=accepted` 当成 B 的最终证据验证。** 它只表示该关系已经进入 A 的可用于图谱/间接匹配的状态。
- **不要直接访问或修改 A 的 SQLite/PostgreSQL 表。** 读接口和写入接口以 A 的 API 与共享 Schema 为准。
- **证据引用请使用 `document_id`、`revision_id`、`url` 和引文。** 仅保存内容文本会在公告更正后失去追溯能力。
- B 的 Agent 3/4 可以使用 A 的 `GET /api/v1/relationships`、`/api/v1/entities/{entity_id}/relationships` 和图谱路径接口获取关系证据，但候选 `pending` 关系不应被描述为已验证事实。

当前尚未提供“B 的证据验证结果回写 A 关系图谱”的正式接口。若最终集成需要 A 在图中展示 B 的验证状态，建议在联调阶段新增独立的 `verification_status`/来源引用字段，由 B 输出、C 编排，A 不直接猜测 B 的结论。

### 成员 C 应该怎样与 A 协作

成员 C 负责 Orchestrator、Agent 5 风险评分和 Agent 6 影响分析与预警。A 只提供信息、实体匹配、关系和证据线索，不负责最终风险评分、告警优先级或调查任务。

#### C 调用 A 的标准流程

1. 用户监测目标确定后，C 调用 Agent 1 的 `POST /api/v1/monitoring/targets` 创建或更新监测目标。
2. C 调用 `POST /api/v1/monitoring/runs` 触发采集，接口返回 `202` 和 `run_id`。
3. C 轮询 `GET /api/v1/monitoring/runs/{run_id}`，检查 `success / partial / failed`，并处理失败来源和 `errors`。
4. C 通过 `GET /api/v1/documents` 获取标准化文档，保留 `source`、`revision_id` 和 `url`。
5. C 把完整 `MonitoringDocument` 传给 Agent 2 的 `POST /api/v1/entities/match`。
6. C 使用返回的：
   - `decision`：`direct / indirect / ambiguous / unmatched`；
   - `match_confidence`：匹配置信度；
   - `evidence`：引文和字符位置；
   - `relation_path`、`via_entity_ids`、`relationship_path`：间接关联路径；
   - `needs_human_review`、`review_reason`：是否要求人工确认。
7. C 再把文档、实体匹配、关系和证据交给 Agent 5/6，完成风险评分、业务影响和预警。

#### 两个 ID 不能混用

| ID 类型 | 示例 | 归属 |
|---|---|---|
| `target_id` | `target_xinghe` | Agent 1 的监测目标/WatchProfile |
| `target_entity_id` | `ent_xinghe_001` | Agent 2 的企业实体 |

C 的 Orchestrator 需要维护两者的映射。Agent 1 的 `/monitoring/runs` 接收的是 `target_ids`，Agent 2 的 `/entities/match` 接收的是 `target_entity_ids`，不能把 `target_xinghe` 直接当成企业 ID 传给 Agent 2。

#### C 的职责边界

- A 返回的 `needs_human_review` 由 C 的 Orchestrator/Agent 6 转成人工调查任务；A 不创建风险告警或调查任务。
- C 的 Risk Assessment 必须使用自己的确定性评分逻辑；A 不提供最终风险分数。
- 同一事件或同一企业的风险贡献由 C 汇总；A 只提供文档、实体匹配、关系和置信度。
- 关系图谱中 `accepted_only=true` 的结果适合高风险/自动处理路径；`pending` 关系只能作为候选，C 不应把待复核关系当作已验证证据。
- C 可以直接使用 A 的独立 Dashboard，也可以让集成前端调用 A 的 API；若集成前后端不同源，需要配置 `AGENT_DASHBOARD_ORIGINS`。
- 当前 A 的 Dashboard 是独立演示面板，尚未嵌入 C 的最终集成前端。

### 建议联调顺序

1. **C ↔ Agent 1**：C 能创建目标、触发运行、轮询状态、读取文档和来源健康；
2. **C ↔ Agent 2**：C 能把 Agent 1 文档传给 Agent 2，解析匹配和间接关系路径；
3. **B ↔ A**：B 能读取文档修订、实体匹配、关系证据和来源 URL；
4. **B ↔ C**：事件检测、证据验证结果进入风险评分和影响分析；
5. **人工确认闭环**：A 的 `ambiguous`/`needs_human_review` 由 C 落成任务，B 的证据状态不被 A 越权覆盖。

最小联调验收：

- C 不启动 A 的内部服务代码，只通过 HTTP API 完成“目标 → 采集 → 文档 → 实体匹配”；
- B 能在不导入 `member_a` 模块的情况下解析 A 的文档和实体匹配；
- C 能读取一条已接受关系和一条待复核关系，并正确区分二者；
- 文档更新后，B/C 的证据仍能定位到对应的 `revision_id`；
- 人工复核标记能够从 A 传到 C 的任务/告警流程。

当前 A 侧已经具备上述接口和独立数据链路；跨成员 E2E 测试仍需三个人在联调阶段共同完成。

## 架构与数据流

```text
Fixture / JSON Feed / RSS
          │
          ▼
Agent 1: 采集 → 标准化 → 去重/修订 → 目标检索关联 → 来源健康
          │
          │ MonitoringDocument / DocumentChange
          ▼
Orchestrator（成员 C）
          │
          │ 传入标准化文档，不直接访问 Agent 1 数据库
          ▼
Agent 2: 企业档案/别名/标识符 → 实体匹配 → 关系图谱 → 候选、证据与关系路径 → 人工复核标记
          │
          │ EntityMatchResult / Relationship
          ▼
成员 B / 成员 C
```

两个 Agent 没有运行时相互导入：

- Agent 1 不调用 Agent 2，只输出标准化文档。
- Agent 2 接收完整文档对象，Agent 1 停止时仍可独立运行和测试。
- 两个 FastAPI 服务默认使用独立的 SQLite 文件；可通过环境变量切换 PostgreSQL。

## 项目结构

```text
shared/
  common/                  # 时间、URL、文本、稳定 ID、通用异常
  schemas/                 # 统一 Pydantic 契约
  mock_data/
    sources.json
    watch_profiles.json
    entities.json
    ambiguous_cases.json
    evaluation_cases.json  # Day 9-10 指标评估标注集
    relationships.json     # 供应商、董事等关系 Seed
    feeds/
member_a/
  agents/
    information_monitoring/
      adapters.py
      normalizer.py
      models.py
      repository.py
      service.py
      scheduler.py
      factory.py
    entity_intelligence/
      alias_index.py
      matcher.py
      graph_service.py
      relationship_extraction.py
      models.py
      repository.py
      service.py
      factory.py
  api/
    agent1.py
    agent2.py
  dashboard/               # React + TypeScript + ECharts 独立演示面板
  reports/                 # Day 9-10 测试报告和指标 JSON
  tests/
scripts/
  demo_day1_5.py
  demo_day6_8.py
  prepare_dashboard_demo.py
  generate_day9_10_report.py
```

## 安装与运行

### 1. 安装依赖

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

如果本地已经有本仓库使用的 `.venv`，可以直接使用。使用 PostgreSQL 时安装可选依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-postgres.txt
```

### 2. 运行测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

当前测试包含 22 个用例，覆盖：

- 首次采集、重复运行幂等、内容更新修订、晚到条目；
- 部分来源失败、错误隔离、Source Coverage；
- 目标更新后的检索关联重建；
- 调度器仅为启用来源建立任务；
- JSON Feed 与 RSS 适配器；
- 同名企业歧义、标识符消歧、证据偏移、未确认别名；
- 标识符冲突；
- 关系 Seed、关系图谱子图、路径、关系类型与 `as_of` 时间过滤；
- 手动关系导入、拒绝复核、错误实体/自关联校验；
- 规则关系抽取、待复核关系不参与间接匹配、复核通过后产生 `indirect`；
- 图谱 API、关系抽取 API、关系复核 API 和间接匹配 API；
- 旧版 `entity_matches` 表的增量列迁移；
- 已有数据库的增量实体/关系种入且不覆盖人工复核状态；
- 运行历史列表、匹配历史列表和 Dashboard CORS；
- 评估标注集的 24 个目标判断对；
- 两个 Agent 的 API 响应、错误结构和 OpenAPI 入口；
- Mock 数据契约、Agent 1 → Agent 2 端到端数据流；
- URL 规范化、时间时区转换、HTML 文本清洗和键归一化。

### 3. 启动两个 Agent

在项目根目录分别执行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn member_a.api.agent1:app --port 8101
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn member_a.api.agent2:app --port 8102
```

接口文档：

- Agent 1：<http://127.0.0.1:8101/docs>
- Agent 2：<http://127.0.0.1:8102/docs>

直接访问服务根路径 `/` 会重定向到对应的 `/docs`；`/favicon.ico` 返回无内容的 `204`，避免浏览器日志出现无意义的 404。

首次启动时默认：

- Agent 1 创建 `data/agent1.db`，从 `shared/mock_data/sources.json` 注册来源，并从 `watch_profiles.json` 种入示例目标；
- Agent 2 创建 `data/agent2.db`，从 `shared/mock_data/entities.json` 种入示例企业，并从 `relationships.json` 种入供应商和董事关系。

Day 6–8 首次启动会对已有 `data/agent2.db` 做向后兼容的增量迁移：新增关系表，并为旧的 `entity_matches` 表补充 `via_entity_ids_json`、`relationship_path_json` 两列，不删除已有数据。

可通过环境变量覆盖：

```text
AGENT1_DATABASE_URL
AGENT1_SOURCES_FILE
AGENT1_WATCH_PROFILES_FILE
AGENT1_SEED_MOCK_TARGETS
AGENT2_DATABASE_URL
AGENT2_ENTITIES_FILE
AGENT2_RELATIONSHIPS_FILE
AGENT2_SEED_MOCK_ENTITIES
AGENT2_SEED_MOCK_RELATIONSHIPS
AGENT_DASHBOARD_ORIGINS
```

### 4. 启动定时采集

独立调度进程会为每个启用来源创建一个周期任务：

```powershell
.\.venv\Scripts\python.exe -m member_a.agents.information_monitoring.scheduler
```

当前是单进程调度，`max_instances=1`、`coalesce=true`。后续多实例部署需要增加数据库级来源锁或主从调度。

### 5. 运行无服务端演示

以下脚本在临时目录中运行，不会修改项目里的 Mock 数据或默认数据库：

```powershell
.\.venv\Scripts\python.exe scripts\demo_day1_5.py
```

演示流程：

1. 首次采集 6 篇 Mock 文档；
2. 替换为新增/更正后的 Fixture；
3. 第二次采集识别新增 2 篇、更新 1 篇、未变化 2 篇；
4. 对 8 篇存储文档执行 Agent 2 匹配，展示 `direct / ambiguous / unmatched` 和人工复核标记。

Day 6–8 的关系图谱、规则抽取和间接匹配演示：

```powershell
.\.venv\Scripts\python.exe scripts\demo_day6_8.py
```

该脚本在临时数据库中种入企业/关系、展示子图与路径、从“星河智能科技有限公司持有星河智能股份有限公司 5% 股权”抽取待复核关系、展示复核前后 `unmatched → indirect` 的变化。

### 6. 启动独立演示面板

面板使用 React + TypeScript + ECharts，四个视图直接调用 Agent 1/2 API。Node 版本要求 18+。

先在项目根目录启动 Agent 1 和 Agent 2，并准备演示数据：

```powershell
.\.venv\Scripts\python.exe scripts\prepare_dashboard_demo.py
```

该脚本使用与 API 相同的数据库配置：运行两次 Agent 1 采集（便于时间线展示），并为已有文档执行 Agent 2 匹配。

然后启动前端：

```powershell
cd member_a\dashboard
npm install
npm run dev
```

访问 <http://127.0.0.1:5173/>。

四个视图：

- `#coverage`：Source Coverage Dashboard
- `#timeline`：Monitoring Activity Timeline
- `#matching`：Entity Matching Confidence
- `#graph`：Corporate Relationship Graph

也可以构建并预览生产包：

```powershell
npm run build
npm run preview
```

访问 <http://127.0.0.1:4173/>。

默认允许本地 `5173`/`4173` 来源的跨域请求；如需修改，可通过 `AGENT_DASHBOARD_ORIGINS` 配置逗号分隔的来源列表。前端 API 地址默认是 `http://127.0.0.1:8101` 和 `http://127.0.0.1:8102`，可通过 `VITE_AGENT1_BASE_URL`、`VITE_AGENT2_BASE_URL` 覆盖。

#### 演示面板截图

以下截图使用临时 Mock 数据库生成，不代表生产真实数据。

| Source Coverage | Monitoring Activity Timeline |
|---|---|
| ![Source Coverage](member_a/dashboard/screenshots/source-coverage.png) | ![Monitoring Activity Timeline](member_a/dashboard/screenshots/monitoring-timeline.png) |

| Entity Matching Confidence | Corporate Relationship Graph |
|---|---|
| ![Entity Matching Confidence](member_a/dashboard/screenshots/entity-matching-confidence.png) | ![Corporate Relationship Graph](member_a/dashboard/screenshots/corporate-relationship-graph.png) |

### 7. 生成测试指标与测试报告

```powershell
.\.venv\Scripts\python.exe scripts\generate_day9_10_report.py
```

脚本会在临时数据库中运行采集、匹配和图谱场景，调用 `pytest`，并写出：

- [member_a/reports/day9_10_test_report.md](member_a/reports/day9_10_test_report.md)
- [member_a/reports/day9_10_metrics.json](member_a/reports/day9_10_metrics.json)

报告中的准确率和覆盖率来自本次合成测试集的实际计算；报告明确标注了样本范围和未测量的 B/C 指标。

## API 速览

所有业务接口返回统一结构：

```json
{
  "schema_version": "1.0",
  "task_id": null,
  "status": "success",
  "created_at": "2025-02-01T08:00:00Z",
  "data": {},
  "errors": []
}
```

错误响应同样使用该结构，`status="failed"`，错误位于 `errors[0]`。

### Agent 1

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/health` | 健康检查 |
| POST | `/api/v1/monitoring/targets` | 新增或更新监测目标/查询条件 |
| GET | `/api/v1/monitoring/targets` | 查看监测目标 |
| POST | `/api/v1/monitoring/runs` | 异步触发采集，返回 `202` 和 `run_id` |
| GET | `/api/v1/monitoring/runs` | 分页查看运行历史（Dashboard 时间线使用） |
| GET | `/api/v1/monitoring/runs/{run_id}` | 查看运行状态、错误、逐来源结果和变更列表 |
| GET | `/api/v1/documents` | 按目标、来源、分页查询文档 |
| GET | `/api/v1/documents/{document_id}` | 查看文档当前修订 |
| GET | `/api/v1/documents/{document_id}/revisions` | 查看文档完整修订历史 |
| GET | `/api/v1/sources` | 查看来源配置和健康状态 |
| GET | `/api/v1/sources/{source_id}` | 查看单个来源 |
| GET | `/api/v1/sources/{source_id}/health` | 同上的健康检查别名 |
| GET | `/api/v1/coverage` | 查看已配置来源覆盖率 |

### Agent 2

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/health` | 健康检查 |
| POST | `/api/v1/entities` | 新增/更新企业及其别名、标识符 |
| GET | `/api/v1/entities` | 查看企业列表 |
| GET | `/api/v1/entities/{entity_id}` | 查看企业详情 |
| POST | `/api/v1/entities/resolve` | 从文本中召回候选企业 |
| POST | `/api/v1/entities/match` | 对标准化文档和目标企业进行匹配（含 `indirect` 与关系路径） |
| GET | `/api/v1/matches` | 分页查看最近持久化匹配结果（Dashboard 置信度面板使用） |
| POST | `/api/v1/relationships` | 新增/更新手工关系及证据 |
| GET | `/api/v1/relationships` | 按实体、关系类型、时间点和状态查询关系 |
| GET | `/api/v1/relationships/{relationship_id}` | 查看单条关系 |
| POST | `/api/v1/relationships/{relationship_id}/review` | 接受或拒绝一条关系 |
| POST | `/api/v1/relationships/extract` | 从标准化文档抽取待复核关系 |
| GET | `/api/v1/entities/{entity_id}/relationships` | 查询实体邻域子图 |
| POST | `/api/v1/graph/query` | 按实体、深度、关系类型、时间点查询子图 |
| GET | `/api/v1/graph/path` | 查询两个实体之间的最短关系路径 |

## 快速调用示例

先启动两个服务。以下示例使用项目依赖里的 `httpx`，避免 Windows PowerShell 5.1 对 UTF-8 中文 JSON 的编码问题。

### 触发 Agent 1 采集并查看结果

```python
import time
import httpx

agent1 = httpx.Client(base_url="http://127.0.0.1:8101", timeout=20)
try:
    run = agent1.post(
        "/api/v1/monitoring/runs",
        json={"target_ids": ["target_xinghe"]},
    ).json()["data"]
    run_id = run["run_id"]
    for _ in range(40):
        current = agent1.get(f"/api/v1/monitoring/runs/{run_id}").json()["data"]
        if current["status"] not in {"queued", "running"}:
            break
        time.sleep(0.25)
    print("run:", current["status"], current["counts"])
    print("documents:", agent1.get("/api/v1/documents", params={"limit": 10}).json()["data"]["total"])
    print("coverage:", agent1.get("/api/v1/coverage").json()["data"]["coverage_ratio"])
finally:
    agent1.close()
```

### 触发 Agent 2 候选解析

```python
import httpx

agent2 = httpx.Client(base_url="http://127.0.0.1:8102", timeout=20)
try:
    resolved = agent2.post(
        "/api/v1/entities/resolve",
        json={"text": "星河智能（MOCK-0002.XSHG）发布公告", "limit": 5},
    ).json()["data"]
    print([(item["entity_id"], item["match_confidence"]) for item in resolved["candidates"]])
finally:
    agent2.close()
```

### 用 Agent 1 的文档调用 Agent 2

```python
import httpx

agent1 = httpx.Client(base_url="http://127.0.0.1:8101", timeout=20)
agent2 = httpx.Client(base_url="http://127.0.0.1:8102", timeout=20)
try:
    documents = agent1.get("/api/v1/documents", params={"limit": 20}).json()["data"]["items"]
    document = next(item for item in documents if item["source_item_id"] == "news-1002")
    matched = agent2.post(
        "/api/v1/entities/match",
        json={
            "document": document,
            "target_entity_ids": ["ent_xinghe_001", "ent_xinghe_002"],
        },
    ).json()["data"]
    for item in matched["results"]:
        print(item["target_entity_id"], item["decision"], item["needs_human_review"])
finally:
    agent1.close()
    agent2.close()
```

### 查询关系图、抽取关系并复核

```python
import httpx

agent2 = httpx.Client(base_url="http://127.0.0.1:8102", timeout=20)
try:
    graph = agent2.get(
        "/api/v1/entities/ent_xinghe_001/relationships",
        params={"depth": 1, "accepted_only": "true"},
    ).json()["data"]
    print([node["company_name"] for node in graph["nodes"]])

    path = agent2.get(
        "/api/v1/graph/path",
        params={
            "source_entity_id": "ent_xinghe_001",
            "target_entity_id": "ent_chen_xinghe_001",
            "max_depth": 1,
            "accepted_only": "true",
        },
    ).json()["data"]
    print(path["path_entity_ids"], path["relationships"])
finally:
    agent2.close()
```

典型结果（Agent 2 使用默认关系 Seed）：

- `news-1001`：`ent_xinghe_001=direct`，`ent_xinghe_002=unmatched`；
- `news-1002`（只出现共享简称“星河智能”）：两个目标均为 `ambiguous`，`needs_human_review=true`；
- `news-1003`（只有行业词）：两个目标均为 `unmatched`；
- `announcement-2001`：`ent_xinghe_002=direct`；
- `announcement-2002`（只提及关联供应商“远航供应链”）：`ent_xinghe_001=indirect`，关系路径经过已接受供应商关系；
- `regulator-3001`：`ent_xinghe_001=direct`。

## 关键契约说明

- **`match_confidence` 只放在 `EntityMatchResult.match_confidence`**，不作为企业档案的固定属性。
- **`document_id` 稳定、`revision_id` 标识修订**：成员 B 的证据可以引用文档、修订、URL 和引文。
- **Agent 1 的 `retrieval_target_ids` 只是检索提示**，不是已经完成的实体匹配。Agent 2 的 `decision` 才是实体级判断。
- **`ambiguous` 不会自动选择企业**：输出候选集合并要求人工复核。
- **关系抽取结果默认是 `pending`，不会直接进入间接匹配**：只有人工接受（`accepted`）的关系才参与 `indirect` 匹配；`rejected` 关系保留在数据库中但默认不进入图谱查询。
- **图谱查询与匹配使用不同严格度**：通用图谱查询可显示 `pending` 关系；间接匹配只使用有效期内且状态为 `accepted` 的关系。
- **间接匹配的可解释路径**：
  - `relation_path`：从目标企业到文档中直接提及的关联企业的实体 ID 路径；
  - `via_entity_ids`：触发间接匹配的直接提及关联企业；
  - `relationship_path`：每一步关系边的 ID、方向、类型、置信度、证据和复核状态；
  - `match_confidence` 为关联企业提配置信度与关系路径置信度的组合，并封顶 0.80。
- **规则抽取是保守的候选生成器**：只处理明确的“持有/股东/母子/董事/供应/客户/担保”等中文表达，两端实体必须为唯一可识别实体；抽取出的关系仍待人工确认。
- **来源可信度和最终证据验证**不在 Agent 1/2 的职责内，分别留给后续的 B/C 流程。
- 未知实体、未知目标或图谱路径不存在使用 `404`；未知 `target_ids`/`source_ids`、自关联关系和非法复核状态使用 `400`；校验错误使用 `422`；标识符冲突使用 `409`；错误均带统一 envelope。

## 已知范围与后续生产化事项

Day 1–10 的成员 A 独立开发范围已完成。以下是后续生产化与集成扩展事项，不是本次交付的缺陷：

1. **生产信息源**：
   - 当前已实现 Fixture、通用 JSON Feed、RSS/Atom；
   - 交易所、监管机构等专用适配器需要在确认公开接口、页面结构、访问限制后接入；
   - 当前每次采集源提供的可见窗口，再通过身份唯一键和内容哈希做增量/修订判断；如需要“断点续采 + 显式回溯”，在来源适配器中加入来源特定的游标/回溯参数。
2. **图谱规模与 LLM 增强**：
   - 当前每次图谱查询从数据库加载关系并用 NetworkX 构图，适合比赛 Demo 规模；更大规模时可引入缓存或 PostgreSQL 递归查询；
   - 关系抽取当前完全使用确定性规则，未引入 LLM；后续若使用模型抽取，仍必须保留来源、引文和人工复核状态。
3. **评估样本扩大**：
   - 当前 12 个合成案例、24 个目标企业判断对用于契约验证和回归；
   - 比赛材料中的最终准确率应在更大、更均衡、人工标注的真实测试集上重新测量，并注明样本量和标注口径。
4. **系统级集成**：
   - 与成员 C 的 Orchestrator、前端集成、全链路指标和部署仍需联合验证；
   - 当前独立报告不包含事件检测、证据验证、风险评分和告警指标。

当前实体匹配使用确定性的名称/别名/标识符字典匹配和可解释规则评分，不依赖 LLM，不使用模糊匹配或向量检索。图谱路径查询使用关系状态、时间有效期和路径置信度约束。这保证了可复现和可追溯，后续可在保持证据约束的前提下补充候选召回能力。
