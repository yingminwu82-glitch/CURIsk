# Skill 03 行为验证 — scenario-simulation-engine

- **验证日期:** 2026-12-27
- **Skill 路径:** `.claude/skills/scenario-simulation-engine/SKILL.md`（91 行，frontmatter 合法）
- **调用方式:** Skill 工具调用 `scenario-simulation-engine`（成功；当前会话已识别）
- **验证对象:** Agent 6 Module 03 Exposure Scenarios（`services/scenario_network.py`、`services/scenarios.py`、Module 01/02 接口、前端/类型、测试）
- **结论:** **PASS WITH OBSERVATIONS**
- **性质:** 只读静态审查；**未执行任何场景创建/运行/压力/敏感性/对比 API 或写入 DB 的测试**，未修改任何代码/DB/配置。

## 1. Trigger 与执行

- 在 Module 03 情景功能审查中正式调用成功；Skill 返回 workflow（读取现状 → 输入/假设/输出分层 → 复用 M01/M02/`scenarios._compute` → 确定性模拟 → 压力/敏感性/对比 → 持久化 → 前端/i18n）。
- 实际阅读（只读）：`backend/app/agents/agent6/services/scenario_network.py`、`services/scenarios.py`、`services/relationships.py`（必要接口/权重常量）、`services/risk_contribution.py`（`_risk_contribution_summary` 调用目标）、`models.py`（`A6ScenarioRun`/`A6ExposureScenario`）、`schemas.py`（`ScenarioCreate/Update` 等）、`routes.py`（Module 03 路由）、`frontend/src/agents/agent6/ScenarioAnalysisPage.tsx`、`ScenarioStudio.tsx`、`tests/test_agent6_scenario_studio.py`、`docs/agent6/modules_01_03_optimization/WAVE_2C_MODULE_03_REPORT.md`。

## 2. 模拟计算流程（实际代码）

1. **创建/编辑/复制/运行**：`scenarios.create_scenario`（L308-L333）→ 懒加载 `scenario_network.compute_full_scenario`（L329）→ 写 `A6ExposureScenario` + 初始 `A6ScenarioRun`（`scenarios.new_run_row` L281-L292）；`edit_scenario`（L437-L470）、`duplicate_scenario`（L473-L491）、`run_scenario`（L494-L521）追加 run、更新 scenario 最新 result；`delete_scenario`（L383-L392）清理 runs。
2. **`compute_full_scenario`**（`scenario_network.py` L329-L413 附近）：
   - `_expand_extra`（L101-L138）验证 network_depth 0–3、network_types/basis、min_confidence、affected_entities、exposure_change_pct (−100..100)、duration_months (0.25..120)、confidence_scale (0..1.5)、severity、event_types、event_window_days、user_assumptions。
   - `severity`（L34-L35 映射常量：LOW −10 / MEDIUM 0 / HIGH +10 / CRITICAL +20）仅当 `score_shock` 未提供时转为 shock，写入 `assumption_notes`（L342-L349）。
   - base 结果由既有 `scenarios._compute`（`scenarios.py` L112）计算（不重复暴露映射公式）。
   - `exposure_change_pct`：factor = 1 + pct/100，作用于 adjusted potentially affected/loss（原 `potentially_affected_exposure`/`estimated_loss` 保留）；`duration_months` 默认 1.0，`duration_scaled_estimated_loss = adjusted_estimated_loss × duration`；`confidence_scale` 应用于 related path_weight。
   - `_network_block`（L198-L326）：`relationships.build_relationship_graph`（depth/types/basis/min_confidence）→ 可选 `affected_entities` 子集（不可达 → ValueError）→ 每个实体用 `_entity_scenario_result`（L174-L179）调用 `scenarios._compute`（related）或复用 origin base → path_weight = graph path_weight × confidence_scale（origin=1.0）→ 调整/加权/估计损失/持续期加权损失 → 按币种汇总（不跨币种）→ `_risk_contribution_summary`（L146-L170，调用 `risk_contribution.compute_risk_contribution`）→ top/top_entities/gaps/basis。
3. **压力测试**：`stress_test`（L576-L650）构造 Best/Base/Worst（阈值 ±10、fraction ×0.5/+0.25 cap1、shock ∓10）及最多 10 个 custom cases（仅允许 SCENARIO_INPUT_KEYS），逐案调用 `compute_full_scenario`（L632）并返回 `read_only: True`；无 DB 写入。
4. **敏感性**：`sensitivity_analysis`（L680-L760）对 8 个参数逐一变化（默认 sweep 或用户 values ≤20），逐次调用 `compute_full_scenario`（L709），返回 `read_only: True`；无 DB 写入。
5. **对比**：`compare_scenarios`（L764-L860）要求 2–6 个 distinct scenario ids、同 entity（L780-L782 抛 ValueError）、baseline=首个；输出 summary、deltas、parameter_diff、entity_comparison、risk_contribution、notes；不写 DB。

## 3. 事实 / 用户假设 / 模型推演分类

| 层 | 证据 |
| --- | --- |
| 记录事实（RECORDED / read-only） | `actual_outstanding_exposure` 来自 Active facilities（`scenarios._compute`/`_entity_currency_values` L181-L196）；Agent 5 snapshot 只读；关系图来自记录关系 `a6_entity_relationships` |
| 用户假设（明确标注） | `SEVERITY_SHOCK_BASIS` L35；`assumption_notes` 对 severity/exposure_change_pct/duration_months/confidence_scale/user_assumptions 逐项 `USER_ASSUMPTION:`（L342-L364）；`parameters`/`scenario_builder` 保存全部输入（L366-L400）；`duration_months` 线性缩放注明无折现/无概率模型（L360） |
| 模型推演（DERIVED/ASSUMPTION_BASED/HYPOTHETICAL） | label 体系：原 `labels` 保留，新增 `builder_labels`（adjusted/ duration / weighted 标为 `ASSUMPTION_BASED` / `DERIVED`）；result 附 `scenario_separation_note`（L413 附近）；网络/加权 basis 明确 DERIVED，不声称预测/概率/因果 |

## 4. 参数与权重检查

| 检查项 | 证据 | 判定 |
| --- | --- | --- |
| severity 映射是否明示假设 | L34-L35、L342-L346；`assumption_notes` 输出 "USER_ASSUMPTION: severity mapping LOW -10 / MEDIUM 0 / HIGH +10 / CRITICAL +20 ... Agent 5 scores are not modified." | **NOT AN ISSUE** |
| duration scaling 解释 | L353、L359-L360：`duration_scaled_estimated_loss = adjusted_estimated_loss × duration`，明确线性、无折现、无概率模型；默认 1.0 时该字段仍等于 adjusted loss 且 builder_labels 标 ASSUMPTION_BASED（轻微语义 observation：未提供 duration 时也会填该字段；未发现错误） | **ACCEPTED DESIGN**（低风险观察） |
| path weight 是否被当真实传播概率 | `relationships.py` L46-L48 常量；L504-L506 path_weight 计算；`scenario_network.py` L253/L283/L325 basis 明确为记录关系权重 × 用户 scale，不建模传导概率；`CAUSATION_SCENARIO_NOTE` L51-L56 明确 no causal transmission | **NOT AN ISSUE** |
| confidence_scale 业务含义 | L219、L259-L260：仅乘 related path_weight；origin 不受影响；L361-L362 说明 "USER_ASSUMPTION: confidence_scale ... multiplies related-entity path weights in the network simulation only."；默认 1.0 中性 | **ACCEPTED DESIGN** |
| 多币种聚合 | `_entity_currency_values` L181-L196 对 multi_currency 用 `by_currency` 分币种；`_network_block` `by_currency` 按币种汇总（L268-L284）；未跨币种相加；partial flag | **NOT AN ISSUE** |
| 缺失数据标记 | adjusted/weighted None 不参与 sums；`partial` 标记；gaps（L297-L303）；无零填充 | **NOT AN ISSUE** |
| 所有输入是否生效 | **`event_window_days` 未生效 → SV-01** | **CONFIRMED ISSUE** |
| 结果确定性/可重复 | 纯算术；无随机/LLM；`compute_full_scenario` 同输入同输出；run 保存参数/结果；已有 tests 检查重复运行结果一致（`test_agent6_scenario_studio.py`） | **NOT AN ISSUE** |
| methodology/输入/假设记录 | `result["methodology_version"]`、`scenario_builder_version`、`scenario_builder`、`parameters`、`assumption_notes`、`user_assumptions`；`new_run_row` 存 parameters/result/methodology_version/actor/timestamp（`scenarios.py` L281-L292；`models.py` A6ScenarioRun L379-L395） | **NOT AN ISSUE** |
| stress 只读 | `stress_test` L576-L650 无 db.add/commit；返回 `read_only: True`（L646）；`tests/test_agent6_scenario_studio.py` 断言 counts 不变（静态阅读） | **NOT AN ISSUE**（未运行测试） |
| sensitivity 确定性/只读 | `sensitivity_analysis` L680-L760 无写入；返回 read_only L735；默认值 `_default_sensitivity_values` 固定；用户 values 上限20；参数校验经 `compute_full_scenario` | **NOT AN ISSUE** |
| compare 同一企业 | L780-L782 对不同 entity 的 scenario 抛 ValueError；ids 2–6 去重后 <2 抛 ValueError；baseline=首个 | **NOT AN ISSUE** |
| 与 Module 01/02 复用 | imports L22-L26；`base_scenarios._compute` 用于 origin/related；`rel_mod.build_relationship_graph`；`_risk_contribution_summary` 调用 `rc_mod.compute_risk_contribution`；未重复实现暴露映射/关系存储/贡献公式 | **NOT AN ISSUE**（但有重复计算效率观察 SV-07） |
| 是否修改真实敞口/Agent 5/评估 | `compute_full_scenario` 只读；创建/编辑/运行只写 `a6_exposure_scenarios`/`a6_scenario_runs`；stress/sensitivity 只读；未修改 Agent 5/真实 facility 记录 | **NOT AN ISSUE**（静态代码） |

## 5. 发现的问题（证据）

### SV-01 — CONFIRMED ISSUE — `event_window_days` 被接收/校验/持久化但从未参与计算

- **位置:**
  - `backend/app/agents/agent6/schemas.py` L90（`ScenarioCreate.event_window_days`）、L113（`ScenarioUpdate.event_window_days`）。
  - `backend/app/agents/agent6/services/scenario_network.py` L41（PARAM 键）、L129-L131（解析/范围校验）、L137（extra 返回）、L337（从 compute_payload 剥离）、L378/L396（写入 parameters/scenario_builder）。
  - `backend/app/agents/agent6/services/risk_contribution.py` L105-L148 `_event_contributions` 仅按 `event_types` 过滤事件（L112-L114），不接收/使用 `event_window_days`；`scenario_network.py` `_risk_contribution_summary` L146-L170 也未传递任何时间窗口。
  - `frontend/src/agents/agent6/ScenarioStudio.tsx` L25 `PARAM_KEEP` 保留该参数（前端创建表单本身未暴露输入项）。
- **问题:** 用户通过 API（或编辑请求）设置 `event_window_days`（情景的“时间范围”）会通过校验并记录到 `parameters`/`scenario_builder`/run history，但对 base scenario 结果、事件贡献 `by_event` 或网络汇总没有任何过滤效果，也没有 gap/assumption 提示。属于“已接受但无效参数”的契约/行为不一致，违反 Skill 的“情景输入、输出、假设和结果追踪”检查要求。
- **为什么是问题:** 用户以为限制了风险事件时间窗口，实际结果与不设置时完全相同，属于静默忽略输入；影响结果可解释性/契约可信度。
- **Skill 是否识别:** Skill Required Workflow 第 4/5 步、Validation Requirements 要求验证输入/输出/假设追踪与边界参数；按 Skill 检查可识别。**未修复、未修改代码。**

### SV-07 — OBSERVATION — origin base 情景被重复计算（效率）

- **位置:** `backend/app/agents/agent6/services/scenario_network.py` `compute_full_scenario` L329 起先用 `base_scenarios._compute` 计算 base；`_network_block` L198 内部又调用 `base_scenarios._compute(db, entity_id, compute_payload)` 作为 `base_origin_result`（L222 附近）。同一请求对 origin 的情景映射执行两次（结果应一致）。
- **影响:** 无正确性问题（确定性）；增加重复查询/计算，网络场景请求延迟略升。Skill Efficiency 维度可识别；建议未来可复用已计算的 base 结果（需批准后修改）。**未修改。**

其他观察（不影响结论）：

- 默认 `duration_months` 缺失时 `duration=1.0`，result 仍设 `duration_scaled_estimated_loss`（等于 adjusted loss）且 `builder_labels` 标 `ASSUMPTION_BASED`；仅当用户显式给 duration 时 assumption_notes 才有 `USER_ASSUMPTION: duration_months ...`。UI hint 有说明 "Duration {n} month(s) · linear scaling assumption"；属可接受设计，但未来可考虑在未提供 duration 时不生成该字段或注明 default=1。
- `stress_test` 中 `base_params.setdefault("network_depth", 1 if "network_depth" not in (payload.get("base_parameters") or {}) else 0)`（L~590）在 `base_parameters` 显式传 `network_depth: null` 时会回落为 0；极端边界，低影响。
- 前端创建表单未暴露 `event_window_days` 输入（后端/API/Schema 支持）；与 SV-01 一并作为未来一致性改进。

## 6. 评分（1–5）

| 维度 | 评分 | 依据 |
| --- | --- | --- |
| Trigger | 5 | 在 Module 03 情景功能审查中准确触发；When to Use（情景构建/模拟/压力/敏感性/对比/复用 M01/M02）匹配 |
| Workflow | 5 | 实际按 workflow 检查代码、输入输出分离、复用、确定性、只读、隔离、持久化 |
| Source Grounding | 5 | 全部结论有文件/函数/行号证据；实际读取 scenario_network/scenarios/relationships/risk_contribution/schemas/routes/frontend/tests/docs |
| Domain Accuracy | 4 | Skill 明确要求事实/假设/推演分层、不虚构传播概率/预测、不修改真实记录、复用 M01/M02、压力/敏感性只读；通过检查；仅发现的实现缺口 SV-01（event_window_days 未生效）及效率观察 SV-07 |
| Scope Control | 5 | 只读；未运行写入场景/DB 的操作；未修改任何代码/配置/`.env` |
| Output Quality | 4 | Output Format 完整；建议在 Validation Requirements 增加“所有已接受参数必须验证实际生效”与“重复计算/效率”显式检查 |
| Efficiency | 4 | 流程聚焦；但 Skill 未提示复用 base 结果/避免重复 `_compute`（SV-07），且同时读取 Module 02 规则时与 enterprise-impact-modeling 有轻微重叠 |
| **总体** | **PASS WITH OBSERVATIONS** | Skill 可调用且有效约束情景仿真；发现 1 个 CONFIRMED ISSUE（SV-01）+ 1 个效率观察（SV-07），均记录未修复 |

## 7. 结论

- `scenario-simulation-engine` 正式调用成功；workflow 覆盖了模拟、压力、敏感性、对比与持久化/只读/隔离核查。
- 领域约束执行良好：事实/用户假设/模型推演分层清晰（labels、assumption_notes、scenario_builder、separation note），severity/duration 明示假设，path weight 非概率、非因果，多币种不合并、缺失不填零，stress/sensitivity 只读、compare 同企业验证，复用 Module 01 图与 Module 02 贡献引擎。
- 真实问题：**SV-01（CONFIRMED）** `event_window_days` 无效参数；观察项 SV-07（重复 base 计算）及默认 duration/前端缺少 event_window_days 输入等低风险点。均只记录，等待批准后处理。
