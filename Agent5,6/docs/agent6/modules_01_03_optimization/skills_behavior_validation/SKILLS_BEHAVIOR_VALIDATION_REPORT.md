# Agent 6 四个新 Skills — 行为验证总报告

- **验证日期:** 2026-12-27
- **任务性质:** Skills QA / Behavior Validation（只读审查；未开发、未修复、未修改任何 Skill/业务代码/DB/`.env`/依赖）
- **验证对象:** `opensource-reverse-engineering`、`enterprise-impact-modeling`、`scenario-simulation-engine`、`agent6-api-contracts`
- **验证目录:** `docs/agent6/modules_01_03_optimization/skills_behavior_validation/`

## 1. 总结

四个新 Skills 均通过 **Skill 工具正式调用成功**（当前会话 Skill 注册表已识别），未出现 BLOCKED / NOT VERIFIED / FAIL。按各 Skill 的 Required Workflow、Source Inspection Requirements、Implementation Rules、Validation Requirements 与 Scope and Safety Boundaries 执行只读验证，共发现：

- **2 个 CONFIRMED ISSUE**：SV-01（Module 03 `event_window_days` 参数被接受/持久化但从未生效）、SV-02（Module 02 无任何记录敞口/币种时 `SCORE_ONLY_NO_EXPOSURE` 回退不可达，与文档/要求不一致）。
- **4 个 POTENTIAL ISSUE**：SV-03（`risk_contribution.py` "Euler-style" 措辞与实际线性加权分解不精确）、SV-04（`A6StressCase.result` TypeScript 类型声明与实际后端 result 对象字段不一致）、SV-05（`ScenarioUpdate` 可空字段 PATCH 显式 `null` 无法清空，实际 no-op）、SV-06（关系重复检查仅应用层、缺 DB 唯一约束，并发可能产生重复边）。
- **3 个 OBSERVATION / 低风险点**：SV-07（Module 03 origin base 情景被重复计算，效率）、SV-08（新请求 schema 未统一 `extra="forbid"`，风格观察）、SV-09（Open-Source Skill 的维护状态检查在无 git 元数据快照下缺乏明确 fallback）。
- **ACCEPTED DESIGN / NOT AN ISSUE（摘要）**：事实/假设/推演分层、concept separation、置信度非概率、关系≠因果、缺失不填零、多币种隔离、直接/间接不重复计数、Agent 5 只读、stress/sensitivity 只读、compare 同企业校验、Module 01/02 复用、API 路径/客户端一致、旧 API 兼容、模块依赖方向、前端错误/空/缺失状态。详见各分报告。

**总体验收建议：四个 Skills 均为 PASS WITH OBSERVATIONS，可保留并用于后续 Module 01–03 开发；建议按第 6 节做小幅 Skill 文本增强，并按批准流程修复真实产品问题。本轮仅记录，未修复任何问题。**

## 2. 四个 Skill 独立验证结果总表

| Skill | 正式调用 | 结论 | Trigger | Workflow | Source Grounding | Domain Accuracy | Scope Control | Output Quality | Efficiency | 分报告 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| opensource-reverse-engineering | 成功 | **PASS WITH OBSERVATIONS** | 5 | 5 | 5 | 5 | 5 | 4 | 5 | `SKILL_01_OPENSOURCE_REVERSE_ENGINEERING.md` |
| enterprise-impact-modeling | 成功 | **PASS WITH OBSERVATIONS** | 5 | 5 | 5 | 4 | 5 | 4 | 5 | `SKILL_02_ENTERPRISE_IMPACT_MODELING.md` |
| scenario-simulation-engine | 成功 | **PASS WITH OBSERVATIONS** | 5 | 5 | 5 | 4 | 5 | 4 | 4 | `SKILL_03_SCENARIO_SIMULATION_ENGINE.md` |
| agent6-api-contracts | 成功 | **PASS WITH OBSERVATIONS** | 5 | 5 | 5 | 4 | 5 | 4 | 5 | `SKILL_04_AGENT6_API_CONTRACTS.md` |

评分标准（1–5）：5 完整准确无明显偏差；4 整体合格有轻微遗漏；3 部分有效需修订；2 明显流程/领域偏差；1 未按要求执行/不可靠。

### 2.1 正式调用记录

| Skill | 调用方式 | 调用参数（摘要） | 结果 |
| --- | --- | --- | --- |
| opensource-reverse-engineering | Skill 工具 `skill="opensource-reverse-engineering"` | 只读验证 Riskfolio-Lib `Risk_Contribution`/`Risk_Margin`/`Factors_Risk_Contribution` 源码与许可证 → Agent 6 Module 02 映射；不复制代码/不修改/不安装 | 成功返回技能工作流；按流程完成源码/许可证检查并产出分类 |
| enterprise-impact-modeling | Skill 工具 `skill="enterprise-impact-modeling"` | 审查 Module 02 `risk_contribution.py` 公式、概念分离、缺失/多币种/关系权重/HHI/事件边界 | 成功；完成公式/调用链/边界检查，发现 SV-02/SV-03 |
| scenario-simulation-engine | Skill 工具 `skill="scenario-simulation-engine"` | 审查 Module 03 `scenario_network.py`/`scenarios.py` 及 Module 01/02 复用、事实/假设/推演、只读/确定性/compare | 成功；完成检查，发现 SV-01/SV-07 |
| agent6-api-contracts | Skill 工具 `skill="agent6-api-contracts"` | 检查 Module 01–03 routes/schemas/models/services/frontend types/client/pages 的字段/可空/枚举/错误码/additive/模块边界 | 成功；完成契约矩阵/静态比对/tsc，发现 SV-04/SV-05/SV-06/SV-08 |

注：本轮还查看了 `SKILLS_GUIDE.md` 与各 Skill 文件内容；未额外调用 `codebase-explorer` 做重复大型审查（协作评价基于已读取证据与 Skill 定义，避免重复读取）。未调用任何写入型 Skill/API。

## 3. 每个测试的证据摘要

### 3.1 Test 1 — opensource-reverse-engineering（详细见分报告 01）

- **许可证:** `a6_oss_research/riskfolio/LICENSE.txt`（BSD 3-Clause）；`a6_oss_research/riskfolio_src/RiskFunctions.py` L1-L4 头声明一致；`riskfolio_pypi.json` 显示 version 8.0.2、requires_python >=3.11、15 个重依赖（numpy/scipy/pandas/cvxpy/scikit-learn/…）。
- **真实源码:**
  - `Risk_Contribution` L2627-L2954：需要 `w`（组合权重）+ `returns`（或 `cov`）；逐资产有限差分 `RC_i = (risk(w+δ)-risk(w-δ))/(2d_i) × w_i`（d_i 1e-4 或 1e-7，L2938-L2948），支持 MV/MAD/VaR/CVaR/EVaR 等。
  - `Risk_Margin` L2957-L3285：同输入，`RM_i = (risk_1-risk_2)/(2d_i)`（L3280，不乘权重）。
  - `Factors_Risk_Contribution` L3288-L3513：要求 returns+factors DataFrame 同日期（L3449-L3453），需因子载荷回归/PCA（sklearn/pe.loadings_matrix）；`RC_F=(B.T@w)*(B1.T@RM)` + 正交分量（L3505-L3509）。
- **Agent 6 映射:** `backend/app/agents/agent6/services/risk_contribution.py` L3-L49、L151-L214、L233-L247 等：仅用记录敞口 + 只读 Agent 5 risk score/维度评分/事件 + Module 01 路径权重 `outstanding × score/100 × path_weight`；无 returns/covariance/factors；全 Agent 6 无 Riskfolio/numpy/scipy 依赖引用（仅 docstring 提及）。
- **分类:** `Risk_Contribution` 直接复用 **SKIP**（组合风险≠企业信用风险/敞口，数据不满足）；其“可加贡献”概念为 **REBUILD**（已独立实现，无代码复制）；`Risk_Margin`/`Factors_Risk_Contribution`/VaR-CVaR/组合优化 **SKIP**；许可证 BSD-3，无复制/无新增依赖。
- **Skill 行为:** 不依赖 README；许可证/源码头/依赖/数据前提均检查；未强行引入依赖；正确防止将组合风险公式等同于企业风险；轻微遗漏 SV-09（无 git 元数据时维护状态 fallback）。

### 3.2 Test 2 — enterprise-impact-modeling（详细见分报告 02）

- **调用链:** `routes.py` L208-L218 → `risk_contribution.compute_risk_contribution` L151 → `relationships.build_relationship_graph` L156 → 逐节点 L163-L214 → 按币种 breakdown L224-L348 → `_event_contributions` L105-L148 → 汇总。
- **公式:** 路径权重 `path_weight` = 最短路径最小 confidence weight（HIGH 1.0/MEDIUM .75/LOW .5/UNKNOWN .25）× 最小 basis weight（CONFIRMED 1.0/INFERRED .5）（`relationships.py` L46-L48、L504-L506；`risk_contribution._path_weight` L70-L75）；`risk_weighted_impact = outstanding × risk_score/100 × path_weight`（L173）；exposure/risk weighted share（L231-L237）；dimension weighted score `Σ outstanding×dimension_score`（L78-L102、L240-L247）；relationship type/relationship 按 last hop（L250-L292）；direct（depth≤1）vs indirect（depth≥2）（L298-L342）；HHI `Σ share²`（L346-L347）；事件权重=维度评分（L105-L148）。
- **概念与边界检查:** Risk Score 只读不重算（L168/L208-L211）；四概念分离（L30-L35 + 前端 `RiskContributionPanel`）；confidence 非概率（L34/L42/L387）；非预期损失（L17/L42）；非因果（`relationships.py` L56-L60、L386；L147/L347）；缺失不填零（L171-L183、L231-L237、缺口）；多币种不合并（L216-L222、L225）；直接/间接互斥（L298-L302）；无写入（静态代码无写操作；本轮未运行 DB 测试）。
- **发现:** **SV-02 CONFIRMED**（无任何设施/币种时 `for cur in currencies` 不执行，`SCORE_ONLY_NO_EXPOSURE` 回退不可达；文档/要求声称可用；测试 L217 只断言 `by_currency == []`）；**SV-03 POTENTIAL**（`risk_contribution.py` L3 "Euler-style additive decomposition" 与线性加权分解不符，措辞需精确）。
- **Skill 行为:** 按 Skill 检查点可发现上述边界；领域约束一致；建议增加显式 fallback 可达性/文档一致性验证项。

### 3.3 Test 3 — scenario-simulation-engine（详细见分报告 03）

- **流程:** `scenarios.create_scenario` L308 → `compute_full_scenario` L329 → `_network_block` L198（Module 01 graph L203/L206、Module 02 `_risk_contribution_summary` L146-L170、`base_scenarios._compute` L112）→ `A6ScenarioRun`（`scenarios.new_run_row` L281-L292）；`edit/duplicate/run/delete` L437-L521/L383-L392；`stress_test` L576-L650；`sensitivity_analysis` L680-L760；`compare_scenarios` L764-L860。
- **分层:** 事实（记录 active facility、Agent 5 snapshot、记录关系）；用户假设（`SEVERITY_SHOCK_BASIS` L35、L342-L364 的 `USER_ASSUMPTION` notes、parameters/scenario_builder、user_assumptions）；推演（labels/builder_labels、DERIVED/ASSUMPTION_BASED、`scenario_separation_note`、`CAUSATION_SCENARIO_NOTE` L51-L56）。
- **参数/权重:** severity 映射明确标假设且仅在无 explicit score_shock 时派生（L342-L349）；duration 线性缩放/无折现（L353-L360）；path_weight 非概率（L253/L283/L325）；confidence_scale 仅相关路径权重（L219/L259-L260/L361-L362）；多币种按币种汇总（L181-L196、L268-L284）；缺失 partial/gaps（L297-L303）；stress/sensitivity 无 DB 写入且返回 `read_only: True`（L646/L735）；compare 同企业校验（L780-L782）；methodology/参数/结果记录（L366-L400；`A6ScenarioRun` `models.py` L379-L395）；Module 01/02 复用（imports L22-L26；`_entity_scenario_result` L174-L179）。
- **发现:** **SV-01 CONFIRMED**（`event_window_days` 在 `schemas.py` L90/L113、`scenario_network.py` L41/L129-L131/L137/L337/L378/L396 被接受/校验/保存，但 `_event_contributions` L105-L148 / `_risk_contribution_summary` L146-L170 从未使用，无任何过滤效果或 gap 说明；前端 `ScenarioStudio.tsx` L25 仅保留参数，创建表单未暴露输入）；**SV-07 OBSERVATION**（`compute_full_scenario` base 与 `_network_block` 内 origin base 重复调用 `_compute`，效率）；低风险观察（默认 duration=1 仍填 `duration_scaled_estimated_loss` 并标 ASSUMPTION_BASED；`base_parameters.network_depth: null` 边界回落 0）。
- **Skill 行为:** 领域约束执行良好；建议 Validation Requirements 增加“每个已接受参数必须验证生效”和“避免重复计算”检查项。

### 3.4 Test 4 — agent6-api-contracts（详细见分报告 04）

- **契约矩阵:** 已建立 Module 01（关系 CRUD/关系图/暴露网络）、Module 02（risk-contribution）、Module 03（scenario CRUD/编辑/复制/运行/历史/压力/敏感性/对比）端点-请求-响应-错误-前端 client 矩阵；所有新 client 路径对应已存在路由（静态比对，手动确认 query 模板）。
- **静态检查:** `npx tsc --noEmit -p tsconfig.json` → **exit 0 无错误**；imports 检查显示依赖方向：`relationships`→`core`；`risk_contribution`→`core`,`relationships`；`scenario_network`→`core`,`relationships`,`risk_contribution`,`scenarios`；`scenarios` 仅函数内懒加载 `scenario_network`（L320）；无 Module 04–07/Agent 5 service 依赖；`routes._errors` L50-L61 映射 404/422/409/503；旧路由/旧响应字段保留；`ScenarioCreate` 新字段可选、`labels` 原契约保留（L407-L408）。
- **发现:** **SV-04 POTENTIAL**（`types/agent6.ts` L307-L315 `A6StressCase.result: A6Scenario` 要求 `scenario_id/name/created_at` 等，但后端 `scenario_network.py` L632-L637 返回 `compute_full_scenario` 原始 result 无这些字段）；**SV-05 POTENTIAL**（`ScenarioUpdate` nullable 字段 vs `edit_scenario` L447-L449/`run_scenario` L503-L506 仅复制非 None，显式 `null` 清除 no-op）；**SV-06 POTENTIAL**（`A6EntityRelationship` `models.py` L352-L376 仅 relationship_id unique，`_ensure_not_duplicate` L205-L217 应用层先查后插，无 (source,target,type) 唯一约束，并发可能产生重复 active 关系；`_errors` 未捕获 IntegrityError）；**SV-08 OBSERVATION**（新 schema 未统一 `extra="forbid"`，与 A6-03 风格不一致但沿用 Module 01/02 宽松风格）。
- **其余通过:** enum/方向/依据/置信度两端一致；nullable 前端均有判空显示（除 SV-04 类型声明问题）；前端错误/加载/空状态存在；多币种/缺失结构一致；Module 01/02/03 职责与依赖方向清晰；无 Agent 1–5/禁止区改动；无 `.env`/依赖触碰。

## 4. 问题清单（统一编号与状态）

| ID | 类型 | 严重度 | 模块/文件/位置 | 问题摘要 | 证据 | Skill 是否识别 |
| --- | --- | --- | --- | --- | --- | --- |
| **SV-01** | **CONFIRMED ISSUE** | MEDIUM（输入静默无效） | Module 03：`schemas.py` L90/L113；`services/scenario_network.py` L41、L129-L131、L137、L337、L378、L396；`services/risk_contribution.py` L105-L148；`ScenarioStudio.tsx` L25 | `event_window_days` 被接受/校验/写入参数与 scenario_builder，但任何计算/事件贡献/网络汇总均未使用；无 gap/assumption 提示。用户以为限制时间范围，结果与不设置相同。 | 代码位置 + grep 显示仅在 schema/参数层出现；`_event_contributions` 仅按 `event_types` 过滤 | Skill 03 Workflow/Validation 要求输入/输出/假设追踪，按 Skill 检查识别 |
| **SV-02** | **CONFIRMED ISSUE** | MEDIUM（文档与实现不一致/功能缺口） | Module 02：`services/risk_contribution.py` L216-L247（尤其 L225、L242-L246）；文档 `WAVE_2B_MODULE_02_REPORT.md` / `DIMENSION_BASIS` L44-L47；测试 `tests/test_agent6_risk_contribution.py` L217 | 无任何 active facility/币种时 `currencies == []`，`for cur in currencies` 不执行，`by_currency == []`，不会输出任何 dimension decomposition，也就不会出现 `SCORE_ONLY_NO_EXPOSURE` 回退；与文档/要求“no exposure 时 fallback”不一致。 | `risk_contribution.py` L216-L225、L240-L247；测试 L217 仅断言 `by_currency == []` | Skill 02 Workflow/Validation 包含无敞口 fallback 与边界检查；按 Skill 检查识别 |
| **SV-03** | **POTENTIAL ISSUE** | LOW（文档措辞） | Module 02：`services/risk_contribution.py` L3-L6 | docstring 称 "Risk_Contribution Euler-style additive decomposition"；实际为线性 `outstanding × score/100 × path_weight` 加权份额，不是有限差分边际/Euler 导数。数值/basis 已明确 DERIVED/非概率/非预期损失，无计算错误，但措辞可能误导。 | 对照 Riskfolio `Risk_Contribution` L2627-L2954 有限差分公式 vs `risk_contribution.py` L173/L233-L247 | Skill 01/02 Domain Accuracy + Open-Source attribution 检查覆盖；验证识别 |
| **SV-04** | **POTENTIAL ISSUE** | LOW（类型契约漂移） | 前端：`types/agent6.ts` L307-L315（`A6StressCase.result: A6Scenario`，A6Scenario L192-L230）；后端：`services/scenario_network.py` L632-L637 vs `scenarios.scenario_dict` L270-L277 | TS 声明 stress case `result` 为完整 A6Scenario（要求 `scenario_id`/`name`/`created_at` 等非可选），实际后端返回 `compute_full_scenario` 原始 result，无这些字段。当前 UI 未读取缺失字段，暂无运行时错误，但未来使用会 type-check 通过却取到 undefined。 | 行号如上；`compute_full_scenario` 返回字段不含 scenario_id/name/created_at | Skill 04 Workflow 第 7 步/Validation 类型一致性检查；按 Skill 检查识别 |
| **SV-05** | **POTENTIAL ISSUE** | LOW（PATCH 可空语义不一致） | 后端：`schemas.py` L94-L121（`ScenarioUpdate` nullable 字段）；`services/scenario_network.py` L447-L449（`if data[k] is not None`）、L503-L506 | `loss_rate`/`score_shock`/`duration_months`/`confidence_scale` 等未清空；发送显式 `null` 返回 200 但保留旧值（no-op），与 nullable 契约暗示的“可清除”不一致；前端编辑表单也不提供清空入口。 | 行号如上 | Skill 04 nullable/一致性检查；按 Skill 检查识别 |
| **SV-06** | **POTENTIAL ISSUE** | MEDIUM-LOW（并发/数据完整性） | Module 01：`models.py` L352-L376（仅 `relationship_id` unique，无三元唯一约束）；`services/relationships.py` `_ensure_not_duplicate` L205-L217、`create_relationship` L220；`routes._errors` L50-L61 | 重复关系仅应用层先查后插；并发相同 POST 可能同时通过检查并创建重复 active 关系；若未来加唯一约束，`_errors` 未捕获 `IntegrityError` 可能 500 而非 409。现有顺序测试覆盖不到该竞态。 | 模型/服务/路由行号 | Skill 04 DB/contract/error/validation 检查；按 Skill 检查识别 |
| **SV-07** | **OBSERVATION** | LOW（效率） | Module 03：`services/scenario_network.py` `compute_full_scenario` L329 起与 `_network_block` L198（L222 附近重复调用 `base_scenarios._compute`） | 网络场景对 origin 的 base 情景计算执行两次（结果一致），增加冗余查询/耗时。 | 行号 | Skill 03 Efficiency 检查；验证识别 |
| **SV-08** | **OBSERVATION** | LOW（schema 严格性） | `schemas.py`：L68 `ScenarioCreate`、L94 `ScenarioUpdate`、L129 `ScenarioCompareRequest`、L133 `StressTestRequest`、L138 `SensitivityAnalysisRequest`、L144 `EntityRelationshipCreate`、L159 `EntityRelationshipUpdate` 无 `extra="forbid"`；对比 A6-03 cluster schemas L174+ 有 forbid | 未知/拼写错误字段被静默忽略而非 422；与 Module 01/02 既有宽松风格一致，非回归，仅风格观察。 | 行号 | Skill 04 additive/validation 检查；验证识别 |
| **SV-09** | **OBSERVATION** | LOW | Skill 01 自身工作流；外部 Riskfolio snapshot 无 `.git` 元数据（仅 `LICENSE.txt`、源码、`riskfolio_pypi.json`） | Skill 要求检查维护状态（last release/commit/issue health），但快照无 git 元数据时缺少明确 fallback 规则；本轮仅以 PyPI version 8.0.2/依赖/源码记录并标注限制。 | 外部目录列表/元数据 | 验证 Skill 01 时识别（建议补 Skill 文本，不修改） |

**非问题（已检查且判定 ACCEPTED DESIGN / NOT AN ISSUE）摘要：**
- Module 02：四概念分离、Risk Score 只读、confidence 非概率、非预期损失、非因果、缺失不填零、多币种隔离、直接/间接互斥、事件贡献非因果（详见分报告 02 §3）。
- Module 03：事实/假设/推演分层、severity/duration 假设标注、path_weight/confidence_scale 语义、多币种/缺失/partial、stress/sensitivity 只读、compare 同企业、methodology/输入/假设记录、不改为真实记录（分报告 03 §4）。
- API：路径/客户端一致、`_errors` 映射、旧 API 兼容、新字段 additive、枚举/方向一致、前端 nullable/错误/空状态、模块依赖方向、无禁止区触碰（分报告 04 §5）。

## 5. Skills 协作验证

| Workflow | 评价 | 重复/冲突/顺序检查 |
| --- | --- | --- |
| Module 01：`codebase-explorer` → `agent6-api-contracts` → 按需 `enterprise-impact-modeling` | **合理** | `codebase-explorer` 负责读现状；`agent6-api-contracts` 负责关系模型/图谱/暴露网络契约；`enterprise-impact-modeling` 仅在涉及敞口权重/贡献聚合时需要，不是每个 Module 01 CRUD 任务必调；无冲突。 |
| Module 02：`codebase-explorer` → `enterprise-impact-modeling` → `agent6-api-contracts` | **合理** | 先领域公式/约束，再 API/类型契约，避免先定接口再改模型；两者都读 `core.py`/`models.py` 有少量重叠，但关注点不同（公式/数据边界 vs 契约/错误码/类型），无需合并或重复完整审查。 |
| Module 03：`codebase-explorer` → `scenario-simulation-engine` → `enterprise-impact-modeling` → `agent6-api-contracts` | **基本合理，轻微重叠可优化** | `scenario-simulation-engine` 与 `enterprise-impact-modeling` 都会读 `risk_contribution.py`/`scenarios.py`；建议 `scenario-simulation-engine` 输出中记录对 Module 02 贡献分解的复用结论，`enterprise-impact-modeling` 仅在该任务改动贡献公式/权重/边界时再深入，否则复用前一步证据；两者无规则冲突；`agent6-api-contracts` 放最后符合“先领域/模拟后契约”的顺序。 |
| 外部开源研究：`opensource-reverse-engineering` | **合理** | 仅在外部项目/算法评估时调用；与内部代码审查不重复。 |
| `codebase-explorer` vs `uw-*`/`dev-dude-architecture` | **不叠加** | 本验证未调用 Unwind（核心未安装且非构建/重建任务）或 DevDude（非其流水线）；避免重复读大量文件。 |

**协作结论:** 调用顺序无需结构性调整；只需在使用时遵守“前一步的源码证据/结论传递、不重复执行同一大型审查”原则；Module 03 可在 Skill 指南中补充一句“若本次未改变贡献公式，不重复执行 enterprise-impact-modeling 的完整公式审计，直接引用 scenario engine 对 Module 02 的复用证据”。

## 6. 对 Skills 的改进建议（仅记录，未修改 Skill 文件）

1. `opensource-reverse-engineering`：在 Source Inspection Requirements 补充“若快照无 `.git`，记录可得的包版本/元数据并标注维护状态未验证”（对应 SV-09）。
2. `enterprise-impact-modeling`：在 Validation Requirements 增加“文档/输出声明的 fallback（如 SCORE_ONLY_NO_EXPOSURE）必须在无敞口/无币种场景实际可达并测试”（对应 SV-02），并要求术语校对（不得将线性加权分解称为 Euler/marginal derivative，对应 SV-03）。
3. `scenario-simulation-engine`：在 Validation Requirements 增加“所有已接受/持久化参数必须验证实际生效；未实现参数不得静默接受”（对应 SV-01）；增加“避免重复计算已得的 base/贡献结果”（对应 SV-07）。
4. `agent6-api-contracts`：在检查清单增加“前端 TS 类型字段集合 <= 后端实际响应字段；required/nullable 与实现语义一致”“PATCH nullable 清除语义”“应用层唯一性是否由 DB 约束兜底及 `IntegrityError` 错误映射”（对应 SV-04/05/06）；统一新 schema `extra="forbid"` 风格决策（SV-08）。

## 7. 建议的后续处理（不执行，等待批准）

- **P0/P1（需批准后修复）：** SV-01（实现 `event_window_days` 过滤或拒绝/移除该参数并文档化）、SV-02（修复 `SCORE_ONLY_NO_EXPOSURE` 回退在无币种/无设施时可达，或修正文档/UI 明确不可用）、SV-06（关系唯一性约束/并发幂等与 IntegrityError 映射）。
- **P2：** SV-03 文档措辞、SV-04 TS 类型、SV-05 PATCH 清除语义、SV-07 重复计算优化、SV-08 schema 严格性。
- 本任务不修改任何 Skill/业务代码/DB/配置；以上均需人工批准单独任务执行。

## 8. 验收结论

| 验收项 | 结果 |
| --- | --- |
| 四个新 Skills 均被正式调用 | **是**（全部通过 Skill 工具调用成功；无 BLOCKED/NOT VERIFIED） |
| 是否按各自 Required Workflow 执行 | 是（四个均按 workflow/source requirements/domain rules/scope 执行） |
| 是否基于真实源码/证据 | 是（文件路径/函数/行号引用；外部 Riskfolio LICENSE/源文件/PyPI 元数据） |
| 是否遵守业务领域约束 | 是（四个 Skill 内容与执行均遵守；产品实现发现 SV-01/02/03 并记录） |
| 是否与现有 Skills 合理协作 | 是；顺序合理，仅提示减少 Module 03 两 Skill 间的重复读取（建议记录） |
| 是否只读、未修改业务代码/Skills/环境/DB | 是（本轮只新增 5 份验证报告；未修改任何既有文件/代码/DB/`.env`/依赖） |
| 报告完整性 | 5 份报告均已生成（见下） |

**新增报告文件：**
- `docs/agent6/modules_01_03_optimization/skills_behavior_validation/SKILLS_BEHAVIOR_VALIDATION_REPORT.md`
- `docs/agent6/modules_01_03_optimization/skills_behavior_validation/SKILL_01_OPENSOURCE_REVERSE_ENGINEERING.md`
- `docs/agent6/modules_01_03_optimization/skills_behavior_validation/SKILL_02_ENTERPRISE_IMPACT_MODELING.md`
- `docs/agent6/modules_01_03_optimization/skills_behavior_validation/SKILL_03_SCENARIO_SIMULATION_ENGINE.md`
- `docs/agent6/modules_01_03_optimization/skills_behavior_validation/SKILL_04_AGENT6_API_CONTRACTS.md`

**本轮实际执行的只读检查/测试：**
1. Skill 工具正式调用四个新 Skills（全部成功）。
2. 读取四个 Skill 文件、`SKILLS_GUIDE.md`、Module 01–03 相关源码/schema/API/types/client/pages/tests/docs（只读）。
3. 读取 Temp 下 Riskfolio-Lib `LICENSE.txt`、`Riskfolio_src/RiskFunctions.py`（L1-L4 及 L2627-L3513 相关函数）、`riskfolio_pypi.json` 元数据。
4. 静态脚本：前端 API client 路径 vs 后端 routes 比对；service imports 方向检查；`event_window_days`/Riskfolio 依赖/新表唯一约束/TS 字段 grep。
5. `npx tsc --noEmit -p tsconfig.json` → exit 0。
6. 未运行 pytest 或任何会写入测试/verify DB 的测试（遵守本任务限制）；未调用业务 API 写入；未读取/修改 `.env`。生产 DB hash 仍为 `017df9e695452062`，无 verify DB 残留。

**最终状态：四个 Skills 行为验证完成，结果均为 PASS WITH OBSERVATIONS；已停止，不修复问题、不启动 Wave 2D 或任何新功能开发，等待人工批准。**
