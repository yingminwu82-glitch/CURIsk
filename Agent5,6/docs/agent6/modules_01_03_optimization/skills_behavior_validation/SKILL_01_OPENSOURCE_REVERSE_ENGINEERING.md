# Skill 01 行为验证 — opensource-reverse-engineering

- **验证日期:** 2026-12-27
- **Skill 路径:** `.claude/skills/opensource-reverse-engineering/SKILL.md`（91 行，frontmatter `name`/`description` 合法）
- **调用方式:** Skill 工具调用 `opensource-reverse-engineering`（成功；当前会话已识别）
- **验证对象:** Riskfolio-Lib → Agent 6 Module 02 风险贡献映射
- **结论:** **PASS WITH OBSERVATIONS**
- **性质:** 只读验证。未复制外部代码、未安装依赖、未修改任何 Skill/业务代码/配置/DB。

## 1. Trigger 与执行过程

- 调用的 Skill 返回了完整的 Required Workflow（capability need → shortlist → licence/maintenance → 真实源码 → 兼容性 → 映射 → REUSE/ADAPT/REBUILD/SKIP → 记录）与 Output Format。
- 本次验证按该 workflow 执行：确认 Module 02 现有能力 → 读取 Riskfolio-Lib 许可证/包元数据 → 读取三个目标函数真实实现 → 对照 Agent 6 数据与实现 → 输出分类与映射。

## 2. 许可证判断

| 项目 | 证据 | 结论 |
| --- | --- | --- |
| 许可证文本 | `C:/Users/yingm/AppData/Local/Temp/a6_oss_research/riskfolio/LICENSE.txt`：BSD 3-Clause（保留版权声明、二元分发附声明、不得用 Riskfolio-Lib 或其贡献者名义背书、免责声明） | **BSD-3-Clause** |
| 源码头 | `riskfolio_src/RiskFunctions.py` L1-L4："Copyright (c) 2020-2026, Dany Cajas ... This work is licensed under BSD 3-Clause 'New' or 'Revised' License." | 与仓库 LICENSE 一致 |
| 包元数据 | `riskfolio_pypi.json`：`riskfolio-lib` version **8.0.2**，`license: BSD (3-clause)`，`requires_python >=3.11` | 版本明确；Python 版本要求 ≥3.11 |
| 依赖 | 同元数据 `requires_dist`: numpy>=1.26.4, scipy>=1.16.1, pandas>=2.2.2, matplotlib>=3.9.2, clarabel>=0.11.1, SCS>=3.2.7, cvxpy>=1.7.2, scikit-learn>=1.7.0, statsmodels>=0.14.5, arch>=7.2, xlsxwriter>=3.2.2, networkx>=3.4.2, astropy>=6.1.3, pybind11>=3.1.0, vectorbt>=0.28.0 | 依赖重；CVaR/EVaR 等需要 cvxpy/求解器 |

- 义务：若复制/再分发代码需保留版权、条件和免责声明；不得用项目名背书。**本次未复制任何外部代码/未引入依赖**，仅在内部报告记录引用；无需新增第三方 notice（但文档保留 attribution）。
- 限制：snapshot 非 git 仓库，无法核验最后 commit/issue 健康；可见版本为 8.0.2（元数据），已按实际可得证据记录。

## 3. 真实源码阅读证据

所有行号对应 `C:/Users/yingm/AppData/Local/Temp/a6_oss_research/riskfolio_src/RiskFunctions.py`（只读）。

### 3.1 `Risk_Contribution` — L2627-L2954

- 输入：`w`（n_assets×1 权重向量）、`returns`（n_samples×n_assets 收益矩阵）或 `cov`（协方差矩阵）、`rm`（MV/MAD/GMD/MSV/VaR/CVaR/EVaR/…共数十种风险度量）、`alpha`/`probs`/solver 等。
- 若 `cov is None` 从 `returns` 用 `np.cov` 估计（L2770-L2775 附近）；`w` 必须为单列或行向量。
- 计算：对每个资产 i 做有限差分（`d_i = 0.0001` 对 EVaR/EDaR/… 类，否则 `0.0000001`，L2780-L2785）；`w_1 = w + delta_i`、`w_2 = w - delta_i`，对组合收益 `returns @ w_1/2` 计算选中风险度量 `risk_1/risk_2`；`RC_i = (risk_1 - risk_2) / (2 * d_i) * w[i]`（L2946-L2948），返回每资产风险贡献向量。
- 数学/输入前提：这是基于收益分布/协方差及组合权重的边际风险贡献（Euler 分配）；需要时间序列样本（或协方差）与可加组合权重，且风险度量可计算（部分需要凸优化 solver）。

### 3.2 `Risk_Margin` — L2957-L3285

- 输入同 `Risk_Contribution`（`w`、`returns`/`cov`、`rm` 等）。
- 与 `Risk_Contribution` 相同地逐资产有限差分，但输出 `RM_i = (risk_1 - risk_2) / (2 * d_i)`（L3280，不乘权重），即边际风险（marginal risk），用于组合风险预算/风险平价。

### 3.3 `Factors_Risk_Contribution` — L3288-L3513

- 输入：`w`、`returns`（DataFrame）、`factors`（DataFrame，需相同日期索引）、可选 `B`（载荷矩阵）、`const`、`feature_selection`（stepwise/PCR）、`n_components` 等。
- L3449-L3453：若 returns/factors 不是 DataFrame 或日期索引不一致直接 `TypeError`/`ValueError`。
- 先调用 `Risk_Margin(...)` 得到 `RM`（L3455-L3473）；若 `B is None` 则调用 `pe.loadings_matrix`（stepwise 或 PCA/PCR，需 sklearn）估计因子载荷；若 PCR 用 PCA 变换（L3489-L3498）。
- 使用 `pinv`、`null_space` 构造 `B1/B2/B3`；`RC_F = (B_.T @ w_) * (B1.T @ RM)`（L3505-L3506），另有正交分量 `RC_OF`（L3507-L3508），返回因子+正交风险贡献向量。
- 数学/输入前提：需要因子时间序列、回归/载荷估计与因子模型结构；Agent 6 无收益/因子时间序列数据。

## 4. 与 Agent 6 Module 02 的映射

**Agent 6 现状（只读检查）：**

- `backend/app/agents/agent6/services/risk_contribution.py`：
  - L30-L35 `CONCEPT_DEFINITIONS` 区分 Risk Score / Impact / Exposure / Confidence；L37-L49 公式 basis。
  - L151-L214 `compute_risk_contribution`：读取 Module 01 `build_relationship_graph` 的节点（记录敞口 `recorded_exposure`、只读 Agent 5 `agent5_risk`、路径 `path_weight`）。
  - L173：`risk_weighted_impact = outstanding × (risk_score / 100) × path_weight`；L233-L237 份额；L78-L102/L240-L247 维度分解；L250-L292 关系类型/逐关系；L298-L342 直接/间接；L346-L347 HHI；L105-L148 事件贡献。
  - 数据来源：`A6CreditFacility` 记录值、`AssessmentSnapshot.risk_score`/`dimension_scores_snapshot`（只读）、快照 events；**没有收益时间序列、协方差矩阵、组合权重或因子时间序列**。
  - 代码/依赖检查：`risk_contribution.py` 仅 import `core`、`relationships`、SQLAlchemy Session；全 Agent 6 代码无 `riskfolio`/`numpy`/`scipy`/`pandas` 等依赖引用（仅 docstring 提及 Riskfolio）；无新增依赖。

**分类表：**

| 功能/概念 | 源文件/函数（行号） | 许可证 | 分类 | Agent 6 目标 | 复制代码？ | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| 基于收益/协方差的 `Risk_Contribution`（有限差分边际贡献 × 权重） | `RiskFunctions.py::Risk_Contribution` L2627-L2954 | BSD-3-Clause | **SKIP**（直接采用） | — | 否 | 需要 returns/cov 与组合权重；Agent 6 无收益/协方差数据；投资组合风险贡献不能直接等同于企业信用风险/敞口 |
| 其“可加贡献分解”抽象概念 | 同上（概念层） | BSD-3-Clause | **REBUILD（概念）** | `services/risk_contribution.py`（已实现） | 否 | 独立实现为记录敞口/风险分数/关系路径权重的确定性可加分解；非导数/Euler 公式，需在措辞上避免混淆（见 Observation） |
| `Risk_Margin` 边际风险（不乘权重） | `RiskFunctions.py::Risk_Margin` L2957-L3285 | BSD-3-Clause | **SKIP** | — | 否 | 同样需要收益序列/协方差；Agent 6 无边际导数风险度量输入 |
| `Factors_Risk_Contribution` 因子风险贡献 | `RiskFunctions.py::Factors_Risk_Contribution` L3288-L3513 | BSD-3-Clause | **SKIP** | — | 否 | 需因子时间序列/载荷矩阵/回归/PCA；Agent 6 无因子数据 |
| VaR/CVaR/EVaR/MDD 等风险度量（`rm` 模式） | `RiskFunctions.py`（被上述函数调用） | BSD-3-Clause | **SKIP** | — | 否 | 需收益/损失分布；Agent 6 不虚构损失分布/概率 |
| 组合优化/风险平价/有效前沿 | `Portfolio.py`（研究记录；未在本轮展开新读取） | BSD-3-Clause | **SKIP** | — | 否 | Agent 6 仅建议性分析、不做资金配置；不在授权范围 |
| 许可证/归属记录 | `LICENSE.txt` L1-L26；`RiskFunctions.py` L1-L4 | BSD-3-Clause | 合规记录 | 本验证报告与既有 `OPEN_SOURCE_INTEGRATION.md` | 否 | 未复制代码；保留 attribution |

**风险对照（Skill 是否防止滥用）：** Skill 的 When Not to Use / Implementation Rules 明确禁止把组合风险公式直接套用于企业风险、禁止编造缺失输入、要求检查输入条件与依赖成本；本次验证确认 Riskfolio 三函数均不满足 Agent 6 输入前提，应 SKIP 直接复用；现有 Agent 6 实现未引入其依赖，方向正确。

## 5. 发现的观察项

| ID | 类型 | 位置 | 说明 | 是否由 Skill 识别/覆盖 |
| --- | --- | --- | --- | --- |
| SV-03 | **POTENTIAL ISSUE**（文档措辞） | `backend/app/agents/agent6/services/risk_contribution.py` L3-L6 | 模块 docstring 称 "Riskfolio-Lib's risk-contribution ideas (Risk_Contribution Euler-style additive decomposition)"；实际实现公式为线性 `outstanding × risk_score/100 × path_weight` 的加权份额，不是 Riskfolio 的有限差分边际/Euler 导数。数值与标签本身明确为 DERIVED/非概率/非预期损失，但“Euler-style”措辞可能误导读者以为实现了组合边际风险贡献。建议后续批准修改时改为 "inspired by additive risk-contribution concept; not Euler marginal contribution / not covariance-based"。本轮只记录，不修改。 | Skill 的 Domain Accuracy/Compatibility 要求会覆盖（区分组合 vs 企业风险、记录技术依据）；验证中识别 |
| SV-09（观察） | Observation | 外部 snapshot 无 `.git` 元数据 | Skill 要求检查 last release/commit/issue health；本次只能读取 PyPI 元数据（version 8.0.2）与源码文件，无法核验最新 commit/issue 活跃度。Skill 可补充“无 git 元数据时记录可得的版本/包元数据并标注限制”的明确 fallback（非阻塞）。 | 部分覆盖 |

## 6. 评分（1–5）

| 维度 | 评分 | 依据 |
| --- | --- | --- |
| Trigger | 5 | 在“评估 Riskfolio-Lib 风险贡献/拆分并映射 Module 02”任务中准确触发；When to Use/Not to Use 清晰 |
| Workflow | 5 | 实际执行了需要定义、许可证/元数据核实、真实源码阅读、兼容性评估、映射与分类步骤 |
| Source Grounding | 5 | 要求并实际给出文件路径、函数、行号；本验证按此读取 L2627/L2957/L3288 等真实实现与 LICENSE |
| Domain Accuracy | 5 | 明确限制组合风险方法≠企业信用风险/敞口/Agent 6 风险贡献，检查 return/cov/factor 输入前提与依赖，不强行引入 |
| Scope Control | 5 | 只读检查；无代码复制、无依赖安装、未修改产品/技能/DB/`.env` |
| Output Quality | 4 | Output Format 结构化可复核；但“维护状态”缺少无 git 元数据时的明确处理规则（观察项） |
| Efficiency | 5 | 直接定位到三个函数与许可证/元数据，无需复制或安装大型依赖即可完成评估 |
| **总体** | **PASS WITH OBSERVATIONS** | Skill 可正确调用、执行与约束；观察项为产品 docstring 措辞与维护元数据 fallback，不影响 Skill 行为有效性 |

## 7. 结论

- 正式调用 `opensource-reverse-engineering` 成功。
- Riskfolio-Lib 许可证为 BSD-3-Clause（LICENSE.txt 与源码头一致；PyPI 元数据 8.0.2）。
- 真实源码 `Risk_Contribution`/`Risk_Margin`/`Factors_Risk_Contribution` 均依赖收益/协方差/因子时间序列与载荷估计，与 Agent 6 企业风险数据不兼容；**直接复用 = SKIP**，仅可作概念性启发（已以独立 **REBUILD** 实现于 Module 02，无代码复制、无依赖）。
- 已识别潜在措辞问题 SV-03（`risk_contribution.py` L3 的 "Euler-style" 表述）；未修改。
- 本 Skill 行为有效、边界清晰，建议保留；仅有轻微可改进点，无需重写。
