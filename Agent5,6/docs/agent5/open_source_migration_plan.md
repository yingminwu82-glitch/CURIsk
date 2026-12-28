# Agent 5 — 选择性开源代码迁移研究报告（Explainability & Methodology）

> 阶段：审计 + 规划。已用 GitHub 搜索 + jsdelivr 读源码核实。未改代码、未装依赖。

## A. 真实代码公式审计（摘要，详见 `explainability_enhancement_plan.md`）

核心公式（真实代码，已逐行核实）：
- Overall Risk Score = `Σ(effective_wᵢ × sᵢ)`，available 维度（`scoring.py:71`）。
- effective_wᵢ = `wᵢ / Σ(wⱼ over available)`（`scoring.py:69-70`）。
- weighted_contribution = `effective_wᵢ × sᵢ`（`scoring.py:83`）→ **精确分解已在后端输出**。
- Evidence Confidence = `(0.45·reliability + 0.30·freshness + 0.25·coverage) × penalty`（`confidence.py:71`）。
- Risk Level 阈值 PENDING_APPROVAL（`thresholds.py`）；Severity PENDING_APPROVAL（`severity.py`）。
- 缺失维度：排除 + 重归一化 + weight_coverage/PARTIAL（**已实现，非 PENDING**）。

## B. GitHub 扩大搜索（5 类方向）

| 方向 | 搜到候选（License / 星） |
|---|---|
| Risk Explainability | `shap/shap`(MIT,26k)、`MAIF/shapash`(Apache-2.0,3.3k)、`mmschlk/shapiq`(MIT,808) |
| Financial Analytics | `JerBouma/FinanceToolkit`(MIT,5.7k) |
| Evidence Intelligence | `superwesleyhys-ux/factcircuit`(MIT,811)、`pic-standard/pic-standard`(Apache-2.0,73)、`NingyuSUN/bioai-evidence-validator`(Apache-2.0,148) |
| Interactive Viz | `plouc/nivo`(MIT, radar/heatmap/network/sankey)、`KeyValueSoftwareSystems/react-waterfall-chart`(MIT,5)、echarts、tremor、shadcn |
| AI Traceability | `langfuse/langfuse`(MIT+EE)、`liaohch3/claude-tap`(MIT,3.4k，jsdelivr 未取到包，仅搜索层) |

> 搜索 API 中途触发限流；以上为已核实的候选，非穷举。

## C. 逐仓库源码级迁移可行性分析

| 项目 | License | 核实到的源码/依赖 | 结论 |
|---|---|---|---|
| shap/shap | MIT | Python，ML SHAP 库 | **方式三 仅参考**（算法不适用，见 D） |
| MAIF/shapash | Apache-2.0 | Python `pyproject.toml`（SHAP/Dash 系） | **方式三**（ML 解释 + 近似，不适用线性加权） |
| FinanceToolkit v2.4.5 | MIT | `financetoolkit/ratios/{liquidity,solvency,profitability,valuation}_model.py`、`financetoolkit/risk/risk_model.py`（**市场风险：波动率/VaR/回撤，非 Altman**） | **方式三/FUTURE**（有成熟比率公式，但 CURisk 维度分是输入、无原始财务数据源） |
| factcircuit v0.3.2 | MIT | Python `pyproject.toml`（claim-and-evidence 验证 + immutable provenance，纯 Python 无依赖） | **方式三**（数据结构可借鉴到前端 ExplanationBlock/证据溯源；后端冻结不能迁 Python） |
| pic-standard | Apache-2.0 | `README.md`（Provenance & Intent Contracts for AI agents） | **方式三**（证据溯源契约参考） |
| plouc/nivo | MIT | `packages/{radar,heatmap,network,sankey}/package.json` @0.99.0 | **方式一（可选）**：`@nivo/heatmap` 可用于维度×时间热力图；radar 已有 Recharts 无需重复 |
| react-waterfall-chart | MIT | `package.json`（5★，低成熟度） | **方式三**（瀑布图用 Recharts 堆叠条自建更可控） |
| langfuse | MIT+EE | 全栈 Next.js，耦合后端 | **方式三**（借鉴 Trace 信息层级） |
| shadcn/ui | MIT | registry 文案组件（可复制） | **方式二（可选）**：提取 Tabs/Accordion/Drawer/Tooltip 交互 |
| echarts | Apache-2.0 | `<script>`/npm，含 heatmap/graph/sankey | **方式一（可选）** 与 nivo 二选一 |
| tremor | Apache-2.0，停更 | Recharts 包装层 | **方式三** |

## D. 算法适用性比较（关键）

| 算法 | 适用性 | 说明 |
|---|---|---|
| **精确加权贡献分解** `effective_wᵢ × sᵢ` | ✅ **采用** | 后端 `weighted_contribution` 直接给出，精确、零近似 |
| SHAP (Shapley) | ❌ 不适用 | 通用近似解释器，需背景分布；线性模型下 SHAP=wᵢ(xᵢ−E[xᵢ])，CURisk 无背景分布、且有精确分解；引入只会增加复杂度与误差 |
| LIME | ❌ 不适用 | 局部代理近似；已有精确值，无需近似 |
| 瀑布图（Waterfall） | ✅ UI 模式 | 用 Recharts 堆叠条展示各维贡献之和=总分，无需新算法 |
| 财务比率（FinanceToolkit 公式） | ⏳ FUTURE | 公式成熟，但 CURisk 无原始财务输入数据 |

**结论**：按照你的要求「优先精确数学贡献分解，不要为用 SHAP 改算法」——**不迁移 SHAP/LIME**。

## E. 可迁移模块清单（迁移证据表）

| CURisk 功能 | 来源项目 | 可迁移模块 | 原始文件 | 迁移方式 | CURisk 目标文件 | 改造工作 | License | 价值 |
|---|---|---|---|---|---|---|---|---|
| 贡献瀑布图 | Recharts(现有) | BarChart 堆叠 | 现有 | 自建 | `agents/agent5/pages/RiskAnalysis.tsx` | 用 weighted_contribution 画瀑布 | MIT | 高 |
| 维度×时间热力图 | plouc/nivo `@nivo/heatmap` | HeatMap | `packages/heatmap` | 方式一 可选 | `components/DimensionHeatmap.tsx` | 数据适配 | MIT | 中 |
| 抽屉/Tab 交互 | shadcn/ui | Tabs/Accordion/Tooltip | `apps/www/registry/default/ui/` | 方式二 可选 | `components/detail/*` | 适配 Tailwind | MIT | 中 |
| 证据溯源结构 | factcircuit | claim/evidence/provenance 模型 | `pyproject.toml`（Python） | 方式三 借鉴 | 前端 `explanation.ts` 类型 | 转 TS 设计 | MIT | 中 |
| 财务比率公式 | FinanceToolkit | ratios/*_model.py | `financetoolkit/ratios/*` | 方式三/FUTURE | 未来 DERIVED 模块 | 需原始财务输入 | MIT | 低(现) |
| 执行 Trace 层级 | langfuse | trace/span 信息架构 | `web/src/` | 方式三 借鉴 | Explanation Detail 结构 | 设计 | MIT | 中 |
| SHAP/LIME | shap / shapash | — | — | ❌ 方式三拒绝 | — | — | MIT/Apache | 无 |

## F. 迁移后的 CURisk 组件架构（前端只读）

```
ExplanationLayer
├─ explanation.ts        // ExplanationBlock 生成器（CURRENT/DERIVED/FUTURE 标注）
├─ FormulaExplorer       // 维度公式 + 计算步骤（Overview / Six-Dimension）
├─ ContributionWaterfall // Recharts 堆叠条：Σ weighted_contribution = risk_score
├─ EvidenceMethodology   // 4 态语义 + coverage/reliability/freshness 公式
├─ HistoricalAttribution // 两次快照对比 + A/B/C 归因（分数/权重/完整度）
├─ AiExplanationTrace    // 结构化报告 → 可追溯到 report 字段
└─ RiskPreferenceImpactSimulator // 权重→按现有公式重算（注意 /assess 副作用）
```

## G. 依赖与许可证风险

| 依赖 | 决策 | 风险 |
|---|---|---|
| 现有 Recharts | 保留 | 无 |
| `@nivo/heatmap` | 可选 | MIT；新增 d3 依赖 + bundle；仅在需要热力图时引入 |
| `echarts` | 可选（与 nivo 二选一） | Apache-2.0；较重 |
| `@radix-ui/react-dialog` | 可选 | MIT |
| FinanceToolkit / shap / shapash / factcircuit | 不安装 | 仅参考；避免引入 Python 后端依赖（后端冻结） |

**最小集：零新增依赖**（FormulaExplorer / ContributionWaterfall / EvidenceMethodology / HistoricalAttribution / AiExplanationTrace 均可用现有 Recharts + 前端 TS 实现）。可选：`@nivo/heatmap`（或 echarts）一个热力图库。

## H. 分阶段实施计划与测试标准

| Phase | 内容 | 依赖 | 验收/测试 |
|---|---|---|---|
| X1 | `explanation.ts` + FormulaExplorer（Overview/Six-Dimension） | 无 | 公式与代码一致；Σ贡献=总分 |
| X2 | ContributionWaterfall（Recharts 堆叠条） | 无 | 各段之和 == risk_score（2dp 舍入内） |
| X3 | EvidenceMethodology + HistoricalAttribution（A/B/C） | 无 | 4 态语义正确；归属取自快照不反推 |
| X4 | AiExplanationTrace（结构化 10 段，可追溯） | 无 | 每条结论对应真实字段；LLM 不改分 |
| X5 | RiskPreferenceImpactSimulator | 无 | 仅用现有公式/`/assess`（标注副作用） |
| X6 | （可选）维度×时间热力图 | `@nivo/heatmap` | 数据来自 history 快照 |
| X7 | 测试 + 视觉 | 无 | build 通过、契约 25 项绿、缺失不显示 0、MOCK 标注 |

**测试标准（Explainability Validation）**：① 总分=Σ贡献；② 权重改动不改 Dimension Scores；③ Evidence Confidence 不被 LLM 覆盖；④ 历史变化可溯源于快照；⑤ 缺失数据标「暂无」；⑥ DERIVED 有公式、Driver 对应真实数据；⑦ MOCK 不伪装真实。

---

**结论**：本轮确认 **SHAP/LIME 不适用于确定性加权模型**（已有精确分解）；真正可迁移的是 UI/交互/数据结构（nivo 热力图可选、shadcn 交互可选、factcircuit/pic-standard 溯源结构可借鉴）。最小集零新增依赖即可完成 Explainability 主体。

已停止，等待批准。
