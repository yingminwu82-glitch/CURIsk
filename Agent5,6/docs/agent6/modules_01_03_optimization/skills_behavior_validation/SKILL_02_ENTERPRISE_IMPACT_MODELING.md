# Skill 02 行为验证 — enterprise-impact-modeling

- **验证日期:** 2026-12-27
- **Skill 路径:** `.claude/skills/enterprise-impact-modeling/SKILL.md`（90 行，frontmatter 合法）
- **调用方式:** Skill 工具调用 `enterprise-impact-modeling`（成功；当前会话已识别）
- **验证对象:** Agent 6 Module 02 Impact Assessment / `services/risk_contribution.py`
- **结论:** **PASS WITH OBSERVATIONS**
- **性质:** 只读静态审查；未修改公式/代码、未执行会写入 DB 的测试、未访问`.env`。

## 1. Trigger 与执行

- 在 Module 02 风险贡献/分解审查任务中调用成功；Skill 返回 Required Workflow（边界/输入溯源/确定性可加公式/缺失与置信度/防重复与防传导/复用/测试/文档）及领域约束。
- 按 workflow 阅读了：`backend/app/agents/agent6/services/risk_contribution.py` 全文、`relationships.py` 的路径权重/暴露摘要、`core.py` 的 snapshot/exposure 读取逻辑、`tests/test_agent6_risk_contribution.py`、`docs/agent6/modules_01_03_optimization/WAVE_2B_MODULE_02_REPORT.md` 与 `OPEN_SOURCE_INTEGRATION.md`（只读）。

## 2. 公式与调用链（实际代码）

调用链：
`GET /api/agent6/entities/{entity_id}/risk-contribution`（`routes.py` L208-L218）→ `risk_contribution.compute_risk_contribution`（L151）→ `relationships.build_relationship_graph`（L156；`relationships.py` L444，返回节点 `recorded_exposure` / `agent5_risk` / `path`）→ 逐节点构建（L163-L214）→ 按币种 breakdown（L224-L348）→ 事件贡献 `_event_contributions`（L105-L148）→ 汇总（L350-L390）。

**关键公式与出处：**

| 项 | 实现公式/逻辑 | 位置 |
| --- | --- | --- |
| 路径权重 `path_weight` | 关系图最短路径上最小 confidence weight × 最小 relation-basis weight（confidence HIGH 1.0/MEDIUM .75/LOW .5/UNKNOWN .25；basis CONFIRMED 1.0/INFERRED .5）；origin = 1.0 | `relationships.py` L46-L48、L504-L506；`risk_contribution.py` `_path_weight` L70-L75 |
| `risk_weighted_impact` | `outstanding × (risk_score / 100) × path_weight`（仅当 outstanding 与 risk_score 均非空） | `risk_contribution.py` L171-L183（L173） |
| `exposure_share` / `risk_weighted_share` | 值 / Σ同币种有效值；分母无有效值 → None；不使用缺失值零填充 | L64-L67、L231-L237 |
| 维度贡献 | `W_d = Σ_entity(outstanding_currency × dimension_score)`（origin+related 中有该币种有效 outstanding 与数值维度评分的实体）；`contribution_pct = W_d / Σ W` | `_dimension_weights` L78-L92；L239-L247；`_dimension_rows_from_weights` L95-L102 |
| `SCORE_ONLY_NO_EXPOSURE` 回退 | 当 `_dimension_weights` 为空且处于某个币种循环内时，取 origin 的 Agent 5 维度评分作权重 | L240-L247 |
| 关系类型/逐关系贡献 | 相关企业按最短路径上直接连接它的边（last hop）归类；sum weighted impact / related total | L250-L292 |
| 直接/间接层 | direct_layer = depth ≤ 1（origin + depth1）；indirect_layer = depth ≥ 2；按币种分别汇总 | L298-L342 |
| HHI | `Σ (contribution_pct/100)²`，按币种针对 related-entity weighted impact shares | L346-L347 |
| 事件贡献 | 最新快照 context events；权重 = 事件维度在快照中的 Agent 5 dimension score；份额 = 权重/Σ权重；无维度评分事件排除 | L105-L148（L121-L139） |
| 概念/依据/因果声明 | `CONCEPT_DEFINITIONS`、`WEIGHTED_IMPACT_BASIS`、`DIMENSION_BASIS`、`CAUSATION_NOTE` | L30-L49、L386；`relationships.py` L56-L60 |

## 3. 领域概念检查表

| 检查项 | 证据 | 判定 |
| --- | --- | --- |
| Agent 5 Risk Score 只读、不重新计算/覆盖 | `risk_contribution.py` L168 读取图节点 `agent5_risk`（来自 `relationships.entity_risk_summary` 的 `AssessmentSnapshot.risk_score`）；L208-L211 原样输出；无写入/重算 | **NOT AN ISSUE** |
| Risk Score / Impact / Exposure / Confidence 分离 | L30-L35 `CONCEPT_DEFINITIONS` 明确定义四者；输出 `concepts` 字段；前端 `RiskContributionPanel.tsx` 展示 `Concept separation` | **ACCEPTED DESIGN** |
| 关系 confidence 是否为违约概率 | confidence/basis 仅作确定性权重（relationships L46-L48）；basis 文本 L42、L387 明示 "not probabilities"；UI/接口标注 path weight 为 DERIVED；无违约概率字段/措辞（除否定声明外） | **NOT AN ISSUE** |
| 风险贡献是否被解释为预期损失 | `risk_contribution.py` L17、L42、L387 明确不是 expected loss；Module 03 的 `estimated_loss` 仅在用户 supply `loss_rate` 时另算，独立字段 | **NOT AN ISSUE** |
| 关系关联是否被说成因果 | `relationships.py` L56-L60 `CAUSATION_NOTE`；`risk_contribution.py` L386 输出 causation_note；L147/L347 事件/ HHI 均标注非因果/非传导 | **NOT AN ISSUE** |
| 缺失数据是否被默认为零 | `by_currency` 缺失 outstanding/risk score → None（L173、L231-L234）；`_dimension_weights` 跳过 None（L78-L92）；事件无维度评分排除（L143-L145）；`gaps` 记录（L350-L370 附近） | **NOT AN ISSUE**（见下方 SCORE_ONLY 边界问题） |
| 多币种是否被直接加总 | `currencies` 收集（L216-L222）；breakdown 按 `cur` 循环（L225）；各指标按币种；无跨币种总求和；HHI/关系贡献均按币种 | **NOT AN ISSUE** |
| 直接与间接敞口是否重复计算 | `direct_layer` 条件 `depth <= 1`（含 origin），`indirect_layer` 条件 `depth >= 2`；互斥划分；份额在各自层内计算 | **NOT AN ISSUE** |
| HHI 口径 | 仅 related entity 的 `risk_weighted_impact` 份额（L346-L347），明确 `DERIVED`、非风险传导；与 Module 01 exposure HHI（origin+related 记录敞口）口径不同但分开标注 | **ACCEPTED DESIGN** |
| 事件贡献归因边界 | 权重为 Agent 5 维度评分；basis/gap 明确不是因果归因或事件概率（L134、L147、L383）；未按事件时间窗口过滤（见 Skill 03 的 `event_window_days` 问题） | **ACCEPTED DESIGN**（边界限制已声明） |
| 无敞口时 `SCORE_ONLY_NO_EXPOSURE` | **见 SV-02** | **CONFIRMED ISSUE** |
| 风险贡献表述是否与“Euler 分解”混淆 | **见 SV-03** | **POTENTIAL ISSUE**（文档措辞） |

## 4. 发现的问题（含证据）

### SV-02 — CONFIRMED ISSUE — 无任何记录敞口/币种时 `SCORE_ONLY_NO_EXPOSURE` 回退不可达

- **文件/位置:** `backend/app/agents/agent6/services/risk_contribution.py` L216-L247（`currencies` 从各节点的 `exposure_by_currency` 收集；`by_currency` 仅遍历 `currencies`；`SCORE_ONLY_NO_EXPOSURE` 位于 `for cur in currencies` 循环内部 L242-L246）。
- **关联文档/测试:** `docs/agent6/modules_01_03_optimization/WAVE_2B_MODULE_02_REPORT.md` 与 `risk_contribution.py` L44-L47 的 `DIMENSION_BASIS` 宣称当没有敞口时回退到 origin 的 Agent 5 维度评分份额；`backend/tests/test_agent6_risk_contribution.py` L217 断言无设施实体 `by_currency == []`（未覆盖/断言 score-only 维度输出）。
- **问题:** 当实体及其关系网络没有任何已记录设施（`currencies == []`）时，`for cur in currencies` 不执行 → `by_currency == []`，没有任何 dimension decomposition/`SCORE_ONLY_NO_EXPOSURE` 输出；该回退只在“存在某币种槽位但无有效敞口加权”时（如某币种 outstanding 为 None）才触发。与 Skill 的明确检查点“无敞口时的 SCORE_ONLY_NO_EXPOSURE”和产品文档声明不一致。
- **为什么是问题:** 有 Agent 5 维度评分但无授信记录的企业，Module 02 风险贡献界面无法看到“仅评分”的维度分解；用户/文档预期有 fallback，实际结果为空（gaps 有说明但维度贡献缺失）。
- **Skill 是否识别:** Skill Required Workflow 第 3/4/5 步与 Validation Requirements 明确要求该回退与边界测试；按 Skill 检查代码可发现此缺口（已识别/记录）。**未修改代码。**

### SV-03 — POTENTIAL ISSUE — “Euler-style” 表述与线性加权分解不一致

- **文件/位置:** `backend/app/agents/agent6/services/risk_contribution.py` L3-L6（模块 docstring："Riskfolio-Lib's risk-contribution ideas (``Risk_Contribution`` Euler-style additive decomposition of a risk measure into components)"）。
- **问题:** 实际实现为 `outstanding × risk_score/100 × path_weight` 的确定性线性加权占优份额（L173、L233-L237），不是 Riskfolio `Risk_Contribution` 的有限差分边际风险/Euler 导数。结果标签与 basis 已明确 DERIVED/非概率/非预期损失，数值本身无错；但 “Euler-style additive decomposition” 措辞可能使读者误认为实现了组合风险贡献/Euler 边际分解。
- **为什么是问题:** 与 Skill 的领域准确性目标（明确区分组合风险方法与企业影响建模）及 Open-Source attribution 的“REBUILD concept, not copied”表述存在措辞张力。
- **建议（仅记录）:** 后续批准修改时改为“inspired by the additive component-contribution concept; implemented as deterministic linear exposure-weighted shares, not covariance/Euler marginal contribution”。本轮未修改。
- **Skill 是否识别:** Skill Domain Accuracy/Implementation Rules 要求区分组合与企业方法、记录技术依据；按 Skill 检查可识别。

## 5. 数据边界检查总结

- 缺失设施/缺失 outstanding/缺失 snapshot/缺失 dimension score：均返回 None/unavailable 并在 gaps/missing 标注，无零填充（已检查 L171-L188、L231-L247、L350-L370 附近）。
- 多币种：按币种独立，未合并；UI 按币种展示。
- 跨企业隔离：调用 `relationships.build_relationship_graph` 从请求 entity 出发；无跨企业读取（基于 Module 01 图服务）。
- 关系路径权重：标注为 min confidence × min basis；非概率。
- 事件贡献：权重为快照维度评分；明确非因果/非概率；`event_types` 过滤生效；时间窗口参数在 Module 03 未生效（见 SKILL_03 的 SV-01）。
- 无写入：`compute_risk_contribution` 只读（静态代码无 add/commit/update）；本轮未执行 DB 测试。

## 6. 评分（1–5）

| 维度 | 评分 | 依据 |
| --- | --- | --- |
| Trigger | 5 | 在 Module 02 风险贡献审查中准确触发；When to Use/Not to Use 匹配（纯 CRUD 不触发、Agent 5 只读） |
| Workflow | 5 | 按 workflow 逐项检查了输入溯源、公式、缺失/置信度、防重复、复用、边界 |
| Source Grounding | 5 | 所有判断引用真实文件/函数/行号；实际读取 risk_contribution/relationships/tests/docs |
| Domain Accuracy | 4 | 领域约束整体清晰并被 skill 明确要求（四概念分离、非概率/非预期损失/非因果、缺失不填零、多币种隔离、不套用组合方法）；发现文档“Euler-style”措辞偏差及 SCORE_ONLY 声明与实现不一致（后者为产品实现/文档问题，Skill 成功指出检查点） |
| Scope Control | 5 | 只读；未改公式/代码/DB/`.env`；未运行写入测试 |
| Output Quality | 4 | Output Format 完整可复核；建议增加“实际输出 fallback 可达性/文档声明一致性”的显式验证项 |
| Efficiency | 5 | 直接定位核心服务与调用链，未重复无关检查 |
| **总体** | **PASS WITH OBSERVATIONS** | Skill 能被正式调用并有效指导领域审查；1 个 CONFIRMED ISSUE（SV-02）+ 1 个 POTENTIAL ISSUE（SV-03）记录待后续批准修复，不影响 Skill 本身可用性 |

## 7. 结论

- `enterprise-impact-modeling` 调用成功、workflow 可执行、领域边界与 CURisk 约束一致；概念分离、非因果、不编造数据、不套用组合风险公式、复用 Module 01 等要求均被明显遵守。
- 发现 **SV-02（CONFIRMED, Medium/Low）**：无任何设施/币种时 `SCORE_ONLY_NO_EXPOSURE` 回退不可达，与文档/检查要求不一致；**SV-03（POTENTIAL, Low）**：`risk_contribution.py` L3 “Euler-style”措辞不精确。均只记录，未修复。
