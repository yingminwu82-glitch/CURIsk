# Skill 04 行为验证 — agent6-api-contracts

- **验证日期:** 2026-12-27
- **Skill 路径:** `.claude/skills/agent6-api-contracts/SKILL.md`（89 行，frontmatter 合法）
- **调用方式:** Skill 工具调用 `agent6-api-contracts`（成功；当前会话已识别）
- **验证对象:** Agent 6 Module 01–03 API / Schema / Model / Service 接口 / 前端 API client / TypeScript types / 页面调用
- **结论:** **PASS WITH OBSERVATIONS**
- **性质:** 只读静态验证；仅运行 `npx tsc --noEmit` 静态检查；未调用写业务数据的 API、未修改代码/配置/DB。

## 1. Trigger 与执行

- 在 Module 01–03 前后端契约审查任务中正式调用成功；Skill 返回 Workflow（确认授权模块 → 读 routes/schemas/models/service/frontend types/API client/tests → additive 设计/兼容 → `_errors` 映射 → 模型/DB → 跨模块依赖方向 → 前端/i18n 一致 → 文档）。
- 实际读取（只读）：`backend/app/agents/agent6/routes.py`（L1-L300 Module 01–03 路由 + `_errors` L50-L61）、`schemas.py`（L68-L176 新请求模型）、`models.py`（L352-L395 新表）、`services/relationships.py`、`services/risk_contribution.py`、`services/scenario_network.py`、`services/scenarios.py`、`frontend/src/agents/agent6/services/agent6Api.ts`（L58-L123）、`frontend/src/agents/agent6/types/agent6.ts`（Module 01–03 新接口）、`RelationshipExposurePage.tsx`/`RelationshipNetworkPanel.tsx`/`RiskContributionPanel.tsx`/`ImpactAssessmentPage.tsx`/`ScenarioAnalysisPage.tsx`/`ScenarioStudio.tsx`、`tests/test_agent6*.py`、`docs/agent6/integration_audit/AUDIT_EXECUTIVE_SUMMARY.md`、本次 Wave 2 文档。

## 2. API 契约矩阵（Module 01–03）

| Module | Method | Path（prefix `/api/agent6`） | 请求 | 响应（新增/兼容） | 主要错误 | 前端 client |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | GET | `/entities/{entity_id}/relationships?as_of=` | query `as_of` 日期 | `A6EntityRelationshipListResponse`（items/total/types/filters） | 422 非法日期 | `entityRelationships` L70 |
| 01 | POST | `/entities/{entity_id}/relationships` | `EntityRelationshipCreate`（target/type/direction/basis/confidence/refs/validity/status/notes） | 201 `A6EntityRelationship` | 422 校验/409 重复/自关联 | `addEntityRelationship` L71 |
| 01 | PATCH | `/relationships/{relationship_id}` | `EntityRelationshipUpdate`（全部可选） | 200 `A6EntityRelationship` | 404/422/409 | `updateEntityRelationship` L72 |
| 01 | DELETE | `/relationships/{relationship_id}` | — | `{deleted}` | 404 | `deleteEntityRelationship` L73 |
| 01 | GET | `/entities/{entity_id}/relationship-graph` | depth/types/basis/min_confidence/as_of/max_nodes | `A6EntityRelationshipGraph`（nodes/edges/paths/filter metadata） | 422 | `relationshipGraph` L74-L83 |
| 01 | GET | `/entities/{entity_id}/exposure-network` | 同上 | `A6ExposureNetwork`（origin/direct/indirect/concentration/direct_indirect/gaps） | 422 | `exposureNetwork` L84-L98 |
| 02 | GET | `/entities/{entity_id}/risk-contribution` | depth/types/basis/min_confidence/as_of/max_nodes/event_types | `A6RiskContribution`（concepts/entity_contributions/by_currency/by_event/gaps） | 422 | `riskContribution` L99-L110 |
| 03 | POST/GET | `/entities/{entity_id}/scenarios` | `ScenarioCreate`（含 network_*、exposure_change_pct、duration_months、confidence_scale、severity、event_types、event_window_days、user_assumptions） | `A6Scenario`（additive 字段） | 422/404(impact_id) | `createScenario`/`scenarios` L113-L114 |
| 03 | POST | `/entities/{entity_id}/scenarios/sensitivity`（旧） | `SensitivityRequest` | 旧结构不变 | 422 | `scenarioSensitivity` L120 |
| 03 | POST | `/entities/{entity_id}/scenarios/stress-test` | `StressTestRequest`（base_parameters/custom_cases） | `A6StressTestResponse` | 422 | `stressTestScenarios` L121 |
| 03 | POST | `/entities/{entity_id}/scenarios/sensitivity-analysis` | `SensitivityAnalysisRequest` | `A6SensitivityAnalysisResponse` | 422 | `sensitivityAnalysis` L122 |
| 03 | POST | `/entities/{entity_id}/scenarios/compare` | `ScenarioCompareRequest`（2–6 ids） | `A6ScenarioCompareResponse` | 404/422 | `compareScenarios` L123 |
| 03 | GET/PATCH/DELETE | `/scenarios/{scenario_id}` | `ScenarioUpdate` | `A6Scenario` | 404/422/409? | `scenario`/`updateScenario`/`deleteScenario` L115/L116/L? |
| 03 | POST | `/scenarios/{scenario_id}/duplicate` | `ScenarioDuplicateRequest` | 201 `A6Scenario` | 404/422 | `duplicateScenario` L117 |
| 03 | POST/GET | `/scenarios/{scenario_id}/run`、`/runs` | `ScenarioRunRequest` / — | `{scenario,run}` / `A6ScenarioRunListResponse` | 404/422 | `runScenario` L118、`scenarioRuns` L119 |

- 所有 Module 01–03 旧 endpoint/旧响应字段保留；新增字段均 additive/optional（`ScenarioCreate` L68-L92 原字段保持不变，追加可选字段；响应保留原 `labels`，新增 `builder_labels` 等）。
- 错误映射：`routes._errors` L50-L61：`LookupError→404`、`ValueError→422`、`ClusterEscalationFailure→503`、`RuntimeError→409`；新服务校验使用 ValueError/LookupError/RuntimeError（重复关系 409；跨企业 compare 422；不存在 404）。

## 3. 实际执行的只读检查

| 检查 | 命令/方式 | 结果 |
| --- | --- | --- |
| TypeScript 类型检查 | `npx tsc --noEmit -p tsconfig.json`（frontend；tsconfig `noEmit: true`） | **exit 0，无错误输出** |
| 前端 API 路径 vs 后端路由（静态比对） | 读取 `agent6Api.ts` 模板路径 + `routes.py` `@router.*` 路径，归一化 `{param}`/query `${...}` 后比较 | Module 01–03 新增/相关 client 方法（`entityRelationships`, `addEntityRelationship`, `updateEntityRelationship`, `deleteEntityRelationship`, `relationshipGraph`, `exposureNetwork`, `riskContribution`, `scenarios`, `createScenario`, `scenario`, `deleteScenario`, `updateScenario`, `duplicateScenario`, `runScenario`, `scenarioRuns`, `scenarioSensitivity`, `stressTestScenarios`, `sensitivityAnalysis`, `compareScenarios`）均对应存在的后端路由（query 参数 `${asOf}`/`${qs}` 为查询串模板；无缺失/路径拼写不匹配） |
| 跨模块依赖静态检查 | `grep` `services/*.py` imports | `relationships` → `core`；`risk_contribution` → `core`, `relationships`；`scenario_network` → `core`, `relationships`, `risk_contribution`, `scenarios`；`scenarios` 仅在 `create_scenario` 内部懒加载 `scenario_network`（`scenarios.py` L320）。无 Module 01→02/03、无 04–07/Agent 5 service 反向依赖；`routes.py` L53 导入新 service |
| 新表约束静态检查 | 读 `models.py` L352-L395 | `A6EntityRelationship` 仅 `relationship_id` unique；无 (source,target,type) 唯一约束；`A6ScenarioRun` `run_id` unique；两表均无外键（沿用项目 SQLite 风格） |
| 前端调用面检查 | 读 `types/agent6.ts`、页面组件 | 新类型与响应大多一致；发现下述 SV-04/SV-05 等 |
| 未执行 | 任何 pytest/API 写入测试/生产 DB 查询写入 | 遵守“不得执行会修改数据库或业务数据的测试” |

## 4. 前后端字段差异 / 问题

### SV-04 — POTENTIAL ISSUE — `A6StressCase.result` TS 类型声明比后端实际对象“更完整”

- **位置:**
  - 前端 `frontend/src/agents/agent6/types/agent6.ts` L307-L315：`A6StressCase { ... result: A6Scenario }`；`A6Scenario`（L192-L230）要求 `scenario_id`、`name`、`created_at` 等字段为非可选。
  - 后端 `backend/app/agents/agent6/services/scenario_network.py` L632-L637：`result = compute_full_scenario(db, entity_id, case_params)` → `cases.append({... "result": result})`。`compute_full_scenario` 返回的是计算 result（含 `entity_id`、`parameters`、`data_nature`、`actual_outstanding_exposure`、`potentially_affected_exposure` 等），**不包含** `scenario_id`、`name`、`description`、`created_at`（这些由 `scenarios.scenario_dict` L270-L277 为已保存 scenario 合并）。
- **问题:** TypeScript 契约声称每个 stress `result` 是完整 `A6Scenario`，实际运行时缺少 `scenario_id`/`name`/`created_at`（`description` 也可能缺）。当前 `ScenarioStudio.tsx` 只访问 `c["result"]["network"]["enabled"]` 等字段，故未发现现有运行时错误；但任何未来代码读取 `result.scenario_id`/`name` 会通过类型检查却得到 `undefined`。属于类型比后端实际声明更宽/更窄中的“声明字段多于实际”。
- **Skill 是否识别:** `agent6-api-contracts` Workflow 第 7 步（前端/后端类型一致性）及 Validation（contract check）明确覆盖；按此检查发现。**未修改类型/后端。**

### SV-05 — POTENTIAL ISSUE — `ScenarioUpdate` 可空字段在 PATCH 中无法显式清空

- **位置:** `backend/app/agents/agent6/schemas.py` L94-L121（`ScenarioUpdate` 多个字段 `float | None`/`list | None`/`int | None` 声明 nullable）；`backend/app/agents/agent6/services/scenario_network.py` `edit_scenario` L447-L449（`for k in SCENARIO_INPUT_KEYS: if k in data and data[k] is not None: merged[k] = data[k]`）；`run_scenario` L503-L506 同样忽略 None；`ScenarioCreate` 字段可缺省。
- **问题:** API schema 将 `loss_rate`、`score_shock`、`duration_months`、`confidence_scale` 等标为 nullable，调用方发送 `{"loss_rate": null}` 意图清除覆盖值时，服务端将其视为未提供（保留旧值），响应成功但语义是 no-op；前端编辑表单也无清空入口。属于契约可空语义与实现不一致（不是崩溃）。
- **Skill 是否识别:** Skill 要求 request 字段 required/optional/nullable 一致与兼容；按此检查发现。记录待未来批准决定（例如区分“未提供”与“显式 null 清除”，或更新 schema/文档）。**未修改。**

### SV-06 — POTENTIAL ISSUE — 关系重复检查仅应用层，缺 DB 唯一约束（并发/契约）

- **位置:** `backend/app/agents/agent6/models.py` L352-L376（`A6EntityRelationship` 仅 `relationship_id` unique，无 `(source_entity_id,target_entity_id,relationship_type,status)` 唯一约束）；`backend/app/agents/agent6/services/relationships.py` `_ensure_not_duplicate` L205-L217（先查后插）与 `create_relationship` L220 起；`routes._errors` L50-L61 未映射 `IntegrityError`。
- **问题:** 顺序调用时重复关系由应用层检查返回 409；但并发两个相同请求可能同时通过 `_ensure_not_duplicate` 并分别成功创建两条相同 active 关系（模型无唯一约束阻止），造成重复边/网络/暴露路径重复。即便未来添加唯一约束，当前 `_errors` 未捕获 `IntegrityError` 也可能返回 500 而非 409。属于契约/数据完整性潜在风险（未在现有 E2E/测试覆盖）。
- **Skill 是否识别:** Skill 要求 enterprise/data contract、additive DB、错误映射与测试覆盖；按 Source/Implementation/Validation 审查可发现。**未修改模型/服务。**

### SV-08 — OBSERVATION — 新请求 schema 未统一 `extra="forbid"`

- **位置:** `backend/app/agents/agent6/schemas.py`：`ScenarioCreate` L68、`ScenarioUpdate` L94、`ScenarioCompareRequest` L129、`StressTestRequest` L133、`SensitivityAnalysisRequest` L138、`EntityRelationshipCreate` L144、`EntityRelationshipUpdate` L159 均未设置 `ConfigDict(extra="forbid")`；而 A6-03 的 `Cluster*` schema（L174 起）均有 `extra="forbid"`。`ScenarioDuplicateRequest` L122 有 `extra="forbid"`。
- **问题:** 未知/拼写错误请求字段会被 Pydantic 默认忽略（而非 422），与 A6-03 严格风格不一致；与 Module 01/02 既有 schema 宽松风格一致，因此不构成回归/确认 bug，仅记录为契约严格性观察。Skill 的 “reject unknown fields where existing style does” 支持将此列为可选改进。
- **未修改。**

## 5. 向后兼容 / 模块边界 / 前端错误状态检查

| 检查项 | 证据/结论 |
| --- | --- |
| 旧 API 行为保留 | `routes.py` 列表显示所有既有 Module 01–07 路由与 `_errors` 未被删除/改路径；`ScenarioCreate` 原字段（`dimension_threshold/affected_fraction/loss_rate/score_shock/thresholds/impact_id/created_by` 等）保留；`scenarios.sensitivity_preview`（旧 `/scenarios/sensitivity` L232）保持原样；`create_scenario` 仍调用 `<base_scenarios._compute>` 并保留 `labels`（`scenario_network.py` L407-L408 仅复制原 labels，新标签另放 `builder_labels`）。 |
| 新字段 additive | `ScenarioCreate` 新字段均可选默认（L78-L92）；响应新增 `adjusted_*`、`duration_scaled_estimated_loss`、`network*`、`assumption_notes`、`scenario_builder`、`builder_labels` 等；Module 01/02 新接口均为新增路径/新模型；无重命名/删除既有响应字段。 |
| Enum / 方向 / 类型一致性 | 后端 relationship type whitelist 在 `relationships.py` L31-L43，前端 `RelationshipNetworkPanel.tsx` `RELATION_TYPES` 与 `relationshipMeta.ts` 英文/字典标签覆盖同一列表（9 类 + UNKNOWN fallback）；`direction` OUTBOUND/BIDIRECTIONAL、`relation_basis` CONFIRMED/INFERRED、`confidence` HIGH/MEDIUM/LOW/UNKNOWN 两端一致；backend service 负责大写归一化/校验（422）。 |
| 错误状态前端 | `RelationshipNetworkPanel.tsx` 对 graph/network/rels error 用 `ErrorBox`；`RiskContributionPanel.tsx` 有 `ErrorBox`；`ScenarioStudio.tsx` 对 `runsErr/stressErr/sensErr/compareErr` 均有 `ErrorBox`；`ScenarioAnalysisPage.tsx` 原有 error/err 处理保留；新组件 loading/empty 分支存在。未发现遗漏错误展示路径。 |
| nullable 前端处理 | `fmtMoney/fmtNum` 对 null 返回占位；`RelationshipNetworkPanel` 以 `row.actual_outstanding_exposure !== null` 判断；`RiskContributionPanel` 对 null share/score 显示 `—`/Not available；`ScenarioStudio` 对 null `adjusted_*`/`duration_scaled` 判空显示 `Not available/Not calculated`。未见“后端 nullable 前端假设必有值”导致崩溃的静态证据（除 SV-04 类型声明问题）。 |
| 多币种/缺失结构一致 | 后端 exposure/risk/scenario 按币种数组/字典；TS 类型 `currencies: string[]`、`by_currency`/`exposures_by_currency`/`network_by_currency` 对应；UI 遍历 currency 展示；无跨币种合并。 |
| Module 01/02/03 职责清晰 | Module 01 `relationships.py` 只依赖 `core`/models；Module 02 `risk_contribution.py` 读 `relationships`+`core`；Module 03 `scenario_network.py` 读 `relationships`+`risk_contribution`+`scenarios`；无反向依赖；`scenarios.py` lazy import 避免顶层循环。`routes.py` 仅新增 Module 01–03 路由，未修改 Module 04–07 路由/服务。 |
| 是否触摸 Agent 5 / 禁止区 | 无新代码修改 Agent 5（只读 `core.latest_snapshot`/`snapshot_inputs` 等既有读模型）；无 Orchestrator/Main Dashboard/Shared/transaction_fraud_v1 修改（本轮只读验证无任何修改）。 |
| 前端/后端字段命名 | 新接口命名一致（snake_case 双方；前端类型使用 snake_case 与后端 JSON 对齐；client 仅 query 传 camelCase 参数名后转换为 snake_case query key：`minConfidence→min_confidence`、`asOf→as_of`、`eventTypes→event_types`），路径参数 `enc(entityId)` 等；未发现字段名/路径错配。 |
| `.env`/依赖 | 没有读取/修改 `.env`；未安装依赖。 |

## 6. 评分（1–5）

| 维度 | 评分 | 依据 |
| --- | --- | --- |
| Trigger | 5 | 在 Module 01–03 API/类型契约审查中准确触发；与纯内部重构/纯 UI 文案明确区分 |
| Workflow | 5 | 按 workflow 读取 routes/schemas/models/service/types/client/pages/tests，检查 `_errors`、模块方向、兼容性、前端一致性与 DB 注意项 |
| Source Grounding | 5 | 结论均引用实际文件/行号（routes L50-L61、L139-L284；schemas；models；types；client；service） |
| Domain Accuracy | 4 | 模块授权、additive 兼容、错误映射原则明确；发现真实契约问题 SV-04、SV-05、SV-06（需更显式要求检查 TS 与后端响应形状/可空 PATCH/数据库唯一性）；整体领域规则正确 |
| Scope Control | 5 | 只读；未改 API/Schema/TS/代码/DB/`.env`；未执行写业务测试 |
| Output Quality | 4 | Output Format（API 矩阵/兼容/边界/测试）完整；本轮按此产出；建议增加“前端类型与实际响应对象字段完备性”“DB 唯一约束/并发”固定检查项（记录建议，不改 Skill） |
| Efficiency | 5 | 静态比对 + tsc + grep 快速定位问题，无需启动服务器/写数据 |
| **总体** | **PASS WITH OBSERVATIONS** | Skill 可调用、工作流与边界有效；发现 1 个 TypeScript 契约漂移、1 个 nullable PATCH 语义问题、1 个 DB 唯一性并发潜在问题及 1 个 schema 严格性观察，均记录未修改 |

## 7. 结论

- `agent6-api-contracts` 正式调用成功；Skill 的执行顺序（授权边界 → 读契约文件 → additive → 错误映射 → DB → 跨模块方向 → 前端一致性）合理且可操作。
- 新 API 路径/客户端方法匹配；`tsc --noEmit` 通过；旧 API 与响应字段保持兼容；Module 01–03 依赖方向清晰，没有触碰 Module 04–07/Agent 1–5/禁止区域。
- 真实/潜在问题：**SV-04**（`A6StressCase.result` TS 类型与后端对象不一致，POTENTIAL）、**SV-05**（`ScenarioUpdate` nullable 字段 PATCH 清除无效，POTENTIAL）、**SV-06**（关系重复检查无 DB 唯一约束，POTENTIAL）、**SV-08**（新 schema 未统一 forbid extra，OBSERVATION）。均在报告中记录，**本轮未修改任何 API/Schema/TypeScript/代码/Skill**。
