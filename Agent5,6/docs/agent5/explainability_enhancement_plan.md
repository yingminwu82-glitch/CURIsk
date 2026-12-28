# Agent 5 — Explainability & Methodology 增强方案（第一阶段：真实代码审计）

> 阶段：研究 + 设计。已逐文件读取真实后端代码提取公式。未改代码、未装依赖。

## 0. 需要你确认的口径不一致（重要）

- 你此前的边界要求写「Missing-Dimension Normalization 保持 PENDING_APPROVAL」，但**真实代码已实现**缺失维度权重重归一化（`scoring.py:69-70`），**并非 PENDING_APPROVAL**。
- 实际上 PENDING_APPROVAL 仅适用于两类：**Risk Level 阈值**（`thresholds.py`，空注册表）与 **Event Severity 映射**（`severity.py`，空注册表）。
- 缺失维度处理当前策略是「排除缺失维度 + 权重按可用维度重归一化 + 输出 weight_coverage/PARTIAL」，这是确定性且已测试的实现。
- **请确认**：A) 保留现有重归一化实现；还是 B) 把缺失维度归一化也改为 PENDING 占位（会导致缺失维度时无法计算分数）。我建议 A。

## 1. 完整公式清单（真实代码）

| Metric | Formula（代码实际） | Variables | 缺失数据处理 | Code Ref | Status |
|---|---|---|---|---|---|
| Overall Risk Score | `Σ(effective_wᵢ × sᵢ)`，对 available 维度 | effective_wᵢ, sᵢ | 缺失维度**排除**、不当作 0 | `scoring.py:71` | CURRENT |
| Effective Weight（缺失归一化） | `wᵢ / Σ(wⱼ)`，对 available 维度 | wᵢ=validated weight | — | `scoring.py:69-70` | CURRENT |
| Weight 校验 | 6 维齐全、各 ∈[0,1]、`Σ=1`（容差 1e-6） | wᵢ | 缺/越界/和≠1 → 422 | `weights.py:19-47` | CURRENT |
| Weight 宽松归一化 | 正值 `wᵢ/Σw`；全 0 → 1/6 等权 | wᵢ | 全 0 → 等权 | `weights.py:50-65` | DERIVED(前端 preview) |
| Weighted Contribution | `effective_wᵢ × sᵢ` | effective_wᵢ, sᵢ | 缺失 → None | `scoring.py:83` | CURRENT |
| Weight Coverage | `Σ(wᵢ)`，对 available 维度 | wᵢ | — | `scoring.py:49` | CURRENT |
| Completeness | 6 维全有→COMPLETE；部分→PARTIAL；全无→EMPTY | availability | — | `scoring.py:72` | CURRENT |
| Risk Level | `classify_risk(score)`；阈值空→`PENDING_APPROVAL` | score, thresholds | — | `thresholds.py:61-71` | CURRENT（**阈值 PENDING**） |
| Evidence Confidence | `(0.45·reliability + 0.30·freshness + 0.25·coverage) × penalty` | 三者 + penalty | 无证据→0/NONE | `confidence.py:71-72` | CURRENT |
| Evidence Reliability | `mean(source_reliability)`，**仅 verified** | source_reliability | 无 verified→0 | `confidence.py:65` | CURRENT |
| Evidence Freshness | `mean(1 − age_days/365)`，仅 verified；`age=(now−published_at).days` | age_days | 无 verified→0 | `confidence.py:24-27,66-67` | CURRENT |
| Evidence Coverage | `|covered dims|/|all dims|`，covered=有≥1 verified 的维度 | covered, dims | — | `confidence.py:68` | CURRENT |
| Contradiction Penalty | 有 contradicted→`0.7`，否则 `1.0` | contradicted | — | `confidence.py:70` | CURRENT |
| Key Risk Drivers | available 维度按 weighted_contribution 降序取前 3 | weighted_contribution | — | `report.py:39-48` | DERIVED |
| Executive Summary | 模板文案（risk_score + risk_level） | risk_score, risk_level | 无分数→固定文案 | `report.py:30-37` | DERIVED |

> 说明：凡代码直接返回的字段（risk_score、weighted_contribution、coverage_ratio 等）标注 CURRENT 且为「后端输出」，不伪造额外公式。

## 1.2 评分规则核查结论

1. 六维权重来源：用户通过 `/assess` body 提供，经 `validate_weights` 校验。
2. 权重自动归一化：**引擎不自动归一化**（和≠1 直接 422）；前端把百分比÷100 保证和≈1。宽松 `normalize_weights` 仅前端 preview 用。
3. 六维分数范围：**是，均校验 0–100**（`scoring.py:43`）。
4. 缺失维度：排除 + 权重按可用维度重归一化 + weight_coverage + PARTIAL/EMPTY。
5. 权重重新分配：**是**，effective_weight 在可用维度上重归一化。
6. Risk Level 阈值：**未批准**，返回 `PENDING_APPROVAL`。
7. weighted_contribution = effective_weight × score（`scoring.py:83`）。
8. 六维贡献之和 = Overall Risk Score（`Σ(effective_wᵢ·sᵢ)`，舍入到 2 位小数内一致）。

## 1.3 Evidence Confidence 核查结论

- 4 态：`verified`（唯一支持性）、`partially_supported`/`pending`（未确认）、`contradicted`（矛盾，或 contradiction_group 非空）。
- Confidence 与 Risk Score **完全独立**（不同引擎、不同字段）。
- 当前后端只提供**聚合**计数（verified/unverified/contradictory 数 + covered_dimensions + coverage_ratio + source_reliability_mean + freshness_days_mean + flags）；**不提供逐条证据明细**。

## 2. 统一 Explainability 数据结构（前端只读，不新增后端）

```
ExplanationBlock {
  metric_name, metric_value, unit, definition,
  formula, variables[], calculation_steps[],
  data_source, data_status,  // CURRENT | DERIVED | FUTURE | PENDING
  contributing_factors[], positive_drivers[], negative_drivers[],
  limitations[], related_dimension, related_events[], historical_comparison, code_reference
}
```
- 仅由真实 CURRENT 字段生成；DERIVED 必须有公式；FUTURE 不生成、显示「Not Available / Not Yet Implemented / Pending Approval / Insufficient Data」。
- 前端用一个 `explanation.ts` 工具函数，把 assessment/history 转成 ExplanationBlock 列表（纯前端、可测）。

## 3. 七模块专业分析内容（基于真实字段）

- **Overview**：评分组成逐项（weighted_contribution）、公式、Top drivers、缺失信息、覆盖/可靠性、风险等级为何成立（PENDING 说明）、限制。
- **Six-Dimension**：每维 Definition + Score + Weight + Contribution + 公式 + 历史变化 + 数据限制（**不编造细分指标**）。
- **Evidence Intelligence**：Confidence/Coverage/Reliability 三者定义区分 + 4 态语义 + 当前能/不能提供什么（逐条证据标 FUTURE）。
- **Event Timeline**：事件类别/时间/维度/证据数/风险相关性；severity 标 PENDING，不擅自生成。
- **Historical**：两评估总分差、六维分数变化、权重变化、归因 A/B/C（权重变化 ≠ 风险恶化）；不反推历史贡献值。
- **AI Explanation**：结构化 10 段（摘要/发现/逐维/支撑数据/证据依据/历史/缺失/矛盾/建议/限制），每项可追溯；LLM 不改分。
- **Risk Preferences**：权重定义、当前值、权重变化如何影响总分（用现有计算逻辑，不建第二套引擎）。

## 4. 开源项目复用（复用 Stage 1.5 结论，按「可解释性 UI」再筛选）

- **优先保留 Recharts**（雷达/柱/线/饼）；**不引入 ECharts/Tremor 等包装库**（避免重复图表依赖）。
- **shadcn/ui**：借鉴 Tabs/Accordion/Drawer/Tooltip 的交互模式（可复制个别组件，非整体替换）。
- **langfuse**：借鉴「Trace/详情抽屉」的**信息层级**设计（不提取，耦合后端）。
- **Flowise/xyflow**：本期不涉及（主面板/工作流不在范围）。
- 结论：**本阶段可零新增依赖**，用现有组件 + 前端 `explanation.ts` 实现。

## 5. Skills 核查（诚实）

- 已安装且相关：`dataviz`（数据可视化/配色/层级）、`superpowers:brainstorming`/`writing-plans`。
- **未安装**：你提到的「Product Design get-context / Product Design audit / Vercel React Best Practices」在可用列表中**不存在**，不假装已安装。
- 不引入新框架。

## 6. 三级信息架构

- **第一层 Dashboard Summary**：风险指标、主要发现、驱动、数据质量、关键限制（卡片）。
- **第二层 Analysis Panel**：图表 + 公式 + 指标定义 + 计算过程 + 维度对比 + 证据依据（Tabs/Accordion）。
- **第三层 Methodology / Evidence Detail**：变量定义、数据来源、原始字段、计算步骤、公式、证据状态、限制、历史（Drawer）。
- 重要解释不藏 Tooltip；用 Tabs/Accordion/Drawer。

## 7. Explainability 验证（自动化）

1. `Overall Score == Σ(weighted_contributionᵢ)`（按后端 2 位舍入规则）。
2. 权重改变不改变 Dimension Scores（前端仅改 weights）。
3. Evidence Confidence 不被 LLM 覆盖（既有测试已锁）。
4. 历史变化能从 history 快照找到依据（不反推贡献）。
5. 缺失数据正确标记（不显示 0）。
6. 每个 DERIVED 指标有公式、每个 Driver 对应真实数据。
7. MOCK 不伪装真实企业数据。

## 实施顺序（建议）

- **Phase X1**：前端 `explanation.ts`（ExplanationBlock 生成器）+ 单元测试。
- **Phase X2**：Overview + Six-Dimension 的解释面板（公式/组成/计算步骤）。
- **Phase X3**：Evidence Methodology 详情区 + Historical 归因 A/B/C。
- **Phase X4**：AI Explanation 结构化 10 段（规则化，可追溯）。
- **Phase X5**：三级 IA 统一（Tabs/Accordion/Drawer）+ 验证测试。

---

**结论**：本次核心是「把后端已确定的公式透明化 + 证据可追溯」，**零新增依赖、零后端改动**可实现大部分。唯一待你确认的是第 0 节的「缺失维度归一化是否 PENDING」口径。

已停止，等待你确认口径 + 批准实施顺序。
