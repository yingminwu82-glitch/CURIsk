# Agent 5 — Corporate Risk Intelligence Workspace 增强计划（修订版 v2）

> 范围：仅 Agent 5 工作台。不改 Main Dashboard / 六 Agent / 其他 Agent / React Flow。
> 阶段：规划（修订）。未改代码、未装依赖。

## 一、数据真实性边界（严格分类）

| 数据项 | 分类 | 说明 |
|---|---|---|
| `risk_score` / `risk_level` | **CURRENT** | 后端直接返回 |
| `dimension_scores[]`（score / weight / effective_weight / weighted_contribution / status） | **CURRENT** | 后端返回 |
| 评分组成（各维贡献） | **CURRENT** | `weighted_contribution` 字段直接给出，Σ = risk_score |
| `evidence_confidence` 全部聚合（confidence_score/level、verified/unverified/contradictory/missing 计数、coverage_ratio、source_reliability_mean、freshness_days_mean、human_review_flags） | **CURRENT** | 后端返回 |
| `events[]`（event_id/type/time/dimension_id/evidence_ids/description/structured_attributes） | **CURRENT** | 后端返回 |
| `report`（executive_summary / key_risk_drivers / missing_information / recommended_attention） | **CURRENT** | 后端规则化报告 |
| `history[]` 快照（risk_score / risk_level / weights_snapshot / dimension_scores_snapshot） | **CURRENT** | 后端返回 |
| 维度排名 / 排序 | **DERIVED** | 排序 |
| 维度历史变化（快照间对比） | **DERIVED** | 对比 `dimension_scores_snapshot` |
| 权重 vs 分数变化归因 | **DERIVED** | 对比 `weights_snapshot` + `dimension_scores_snapshot` |
| 完整度变化检测（score null↔数值） | **DERIVED** | 对比快照 |
| 两次评估对比（Δ 分数 / Δ 维度 / Δ 权重） | **DERIVED** | diff |
| 企业画像（名称/行业/国家） | **FUTURE** | 后端无 |
| 逐条证据明细（单条来源/状态/时间/关联） | **FUTURE** | 后端仅返回聚合计数 |
| Event severity | **FUTURE** | severity mapping 为 PENDING_APPROVAL，后端不返回 |
| Event 矛盾标记 | **FUTURE** | 事件契约无 verification 字段 |
| per-dimension 证据数 / 证据→维度映射 | **FUTURE** | 后端无 |
| AI 上下文追问 | **FUTURE** | 无 corporate chat 端点 |
| Explanation Confidence | **FUTURE** | 无定义 |
| 演示数据（demo 实体 MOCK-CO） | **MOCK** | 明确标注，不伪装真实 |

> **特别核查结论**：Evidence Coverage（coverage_ratio）与 Reliability（source_reliability_mean）**已是 CURRENT**（在 evidence_confidence 内），可直接展示。Event Severity、逐条证据、per-dimension 证据映射为 FUTURE，**绝不显示为当前数据**。

## 二、修订后七模块功能清单

> 每个「新增」都标注分类；FUTURE 项不实现、仅占位显示「暂无/待接入」。

### 1. Corporate Risk Overview
- 现有：实体 ID、总分、等级、完整度、时间戳、关键信号、缺失维度、MOCK/PENDING 标注。
- 新增信息：
  - 评分计算组成（CURRENT：各维 score/weight/weighted_contribution 逐项）。
  - 总分公式说明（DERIVED 文案，见 §三）。
  - 缺失维度及其影响（CURRENT：missing_dimensions + weight_coverage）。
- 新增图表：评分组成堆叠/水平条（CURRENT）、权重分布（CURRENT）。
- 新增交互：点总分→OverviewDetail；点信号→DimensionDetail；点缺失→说明。
- 依赖：无新增。

### 2. Six-Dimension Risk Analysis
- 现有：雷达、贡献柱、维度明细行。
- 新增：维度排名（DERIVED）、权重分布（CURRENT）、维度历史变化（DERIVED，来自 history）。
- 图表：权重环形（CURRENT）、维度历史迷你线（DERIVED）。
- 交互：维度对比（DERIVED）、与历史对比（DERIVED）、点维联动（见 §六）。
- 依赖：无新增（可选 ECharts heatmap 见 §七）。

### 3. Evidence Intelligence
- 现有：置信环形、4 态计数、覆盖/可靠性/时效、复核 flag。
- 新增：覆盖度具、可靠性进度条（均 CURRENT）；逐条证据表（FUTURE，仅占位）。
- 交互：状态筛选（FUTURE 需逐条数据）；点证据→EvidenceDetail（FUTURE）。
- 依赖：可选 `@tanstack/react-table`（未来证据表）。

### 4. Risk Event Timeline
- 现有：事件行（类型/维度/时间/证据数）。
- 新增：维度筛选（CURRENT，events 有 dimension_id）、时间排序（CURRENT）；severity（FUTURE）。
- 交互：维度筛选联动、点事件→EventDetail、点维度→联动。
- 依赖：可选 `react-chrono`（时间线增强）。

### 5. Historical Risk Analysis
- 现有：趋势线、快照列表（权重标记）。
- 新增：两次评估完整对比（DERIVED，见 §四）、维度级变化拆解（DERIVED）、变化归因 A/B/C（DERIVED）。
- 图表：维度×时间热力（DERIVED，可选 ECharts）、维度变化对比条（DERIVED）。
- 交互：选两点对比、点维看历史、区分权重 vs 分数变化。

### 6. AI Risk Explanation
- 现有：摘要、驱动、维度解释、建议、局限。
- 新增：驱动依据引用（CURRENT，report）、结构化解释（CURRENT）；上下文追问（FUTURE）。
- 交互：点驱动→DimensionDetail；追问（FUTURE）。
- 依赖：可选 shadcn Accordion/Tooltip。

### 7. Risk Preferences
- 现有：六维滑块 + 100% 校验 + Preview（真实重算）。
- 新增：重置默认（DERIVED，1/6）、预设方案（DERIVED 常量）、配置对比（DERIVED）、生效配置展示（CURRENT）。
- 交互：重置/对比/真实 Preview。
- 依赖：无新增（可选 shadcn Slider）。

## 三、Risk Score 与 Risk Level 计算依据（Overview）

- 逐项展示 6 维：`score`（0–100）、`weight`（用户权重）、`effective_weight`（缺失维度重归一化后）、`weighted_contribution = effective_weight × score`。
- 明确公式：**Risk Score = Σ(weighted_contributionᵢ)**；其中 available 维度 `effective_weightᵢ = weightᵢ / Σ(weight_j over available)`，unavailable 维度不计入（**不作为 0 分**）。
- **Risk Level 一律沿用后端 `risk_level` 结果**（当前为 `PENDING_APPROVAL`），前端不重算、不新增阈值。
- 不修改 Thresholds / Severity Mappings / Missing-dimension Normalization（保持 PENDING_APPROVAL）。

## 四、深化 Historical Risk Analysis

两次评估（快照 A → B）完整对比：

| 对比项 | 计算 | 分类 |
|---|---|---|
| Overall Risk Score Change | `B.risk_score − A.risk_score` | DERIVED |
| Risk Level Change | `A.risk_level → B.risk_level` | CURRENT |
| Six Dimension Score Changes | 逐维 `B.dim_snapshot − A.dim_snapshot` | DERIVED |
| Weight Changes | 逐维 `B.weights − A.weights` | DERIVED |
| Dimension Contribution Changes | 需重算 effective_weight（见下） | DERIVED（解释性） |
| Risk Change Attribution | 见 A/B/C | DERIVED |

**归因三分法**：
- **A 企业风险分数变化**：`dimension_scores_snapshot` 中某维 score 数值变化（DERIVED）。
- **B 权重变化**：`weights_snapshot` 差异（DERIVED）。
- **C 缺失/完整度变化**：某维 score 在 null↔数值间变化（DERIVED）。

> **限制（明确标注）**：快照仅存 `weights_snapshot` 与 `dimension_scores_snapshot`（输入），**不存 per-snapshot 的 effective_weight / weighted_contribution**。故「贡献变化」需前端按后端归一化公式重算，仅作**解释性拆解**，权威分数/等级一律以后端 `risk_score`/`risk_level` 为准。若需后端精确给出每快照贡献值 → **FUTURE**（快照补 effective_weight/contribution 字段）。

## 五、七类 Drill-down 设计

| 详情 | 触发入口 | 展示字段 | 数据来源 | 关联模块 | 返回 |
|---|---|---|---|---|---|
| OverviewDetail | 点总分卡 | 总分、等级、评分组成逐项、完整度、缺失维度、阈值状态 | CURRENT | → DimensionDetail | 关闭抽屉 |
| DimensionDetail | 点雷达点/柱/行/驱动 | 维名、分数、权重、effective_weight、贡献、状态、历史对比、关联事件 | CURRENT + DERIVED | → EventDetail / ContributionDetail | 关闭 |
| ContributionDetail | 点贡献柱 | 公式解释（contribution=effective_weight×score）、权重、分数、合计=总分校验 | CURRENT（公式 DERIVED） | → DimensionDetail | 关闭 |
| EvidenceDetail | 点置信图/行 | 置信分/级、4 态计数、覆盖、可靠性、时效、复核 flag；逐条明细标 FUTURE | CURRENT | → EventDetail（FUTURE） | 关闭 |
| EventDetail | 点时间线行 | 事件类型/ID/维度/时间/描述/证据数 | CURRENT | → DimensionDetail | 关闭 |
| HistoricalDetail | 点趋势点/历史行 | 快照分数/等级/时间/维度快照/权重快照/权重变化标记 | CURRENT | → DimensionDetail | 关闭 |
| ExplanationDetail | 点解释驱动/摘要 | 摘要、驱动、维度解释、缺失、建议、LLM 边界说明 | CURRENT | → DimensionDetail | 关闭 |

**追溯链**：`Risk Score → Dimension → (Driver=同维) → Event → Evidence`。其中 Event→Evidence 仅能显示证据**数量**（CURRENT：`events[].evidence_ids.length`），逐条证据详情为 FUTURE。

## 六、跨模块联动设计

**共享状态**（Agent5Workspace 内 state，随页面导航持久）：
- `selectedDimension: string | null`
- `eventDimensionFilter: string | null`（时间线维度筛选）

**联动规则（仅真实数据）**：
- 点维度 → 雷达高亮该维 + 贡献图高亮对应柱 + 时间线按 `events[].dimension_id` 过滤 + 历史高亮该维线。
- 点事件 → EventDetail；其 `dimension_id` 可反查维度。
- 点证据 → EvidenceDetail（FUTURE 逐条）；当前仅聚合层。
- 选历史评估 → HistoricalDetail 展示对应快照 + 更新维度历史对比。

**状态清理**：进入 Risk Preferences 或返回主面板时清空 `selectedDimension`/filter；提供「清除选择」入口。
**缺失行为**：选中维度无事件 → 显示「该维度暂无事件」；per-dimension 证据映射缺失 → 显示「该维度证据明细待接入（FUTURE）」，不显示 0。

## 七、依赖决策（按业务价值，非为引入而引入）

| 依赖 | 解决的问题 | 分类 | 引入时机 |
|---|---|---|---|
| Recharts（现有） | 雷达/柱/线/饼 | 保留 | 现有 |
| `@radix-ui/react-dialog`（shadcn Sheet 底座） | DetailDrawer 无障碍（焦点陷阱/ESC） | 可选 B | Phase 7 |
| `echarts`（heatmap） | 维度×时间历史热力（Recharts 无） | 可选 B | Phase 5 |
| `@tanstack/react-table` | 事件表/未来证据表 | 可选 B | Phase 3（证据表 FUTURE） |
| `react-chrono` | 时间线增强 | 可选 C | Phase 4（现有够用可跳过） |

**最小集：零新增**（Phase 2/3/6 全部可用现有 Recharts + 数据完成）。

## 八、Phase 实施顺序与验收标准

### Phase 2 — 跨模块联动基础设施
- 文件：`Agent5Workspace.tsx`、新增 `CrossChartContext.tsx`（或 workspace state）、7 模块传入 `selectedDimension`。
- 新增：`selectedDimension`/`eventDimensionFilter` 状态 + 清除入口。
- 信息/图表/交互：点维度→雷达/贡献/时间线联动。
- 依赖：无。
- 测试：`npm run build`；契约 25 项绿；数据真实性（联动仅用 events.dimension_id）。
- 验收：点任一维度，雷达+贡献高亮、时间线过滤正确、选中维度无事件时显示「暂无」。

### Phase 3 — Overview + Risk Analysis 信息扩展
- 文件：`Overview.tsx`、`RiskAnalysis.tsx`、`DetailDrawer.tsx`（+ContributionDetail）。
- 新增：评分组成拆解、权重分布、维度排名、维度历史对比。
- 图表：评分组成条、权重环形、维度历史迷你线。
- 交互：点总分→组成、点贡献→ContributionDetail。
- 依赖：无。
- 验收：评分组成 Σ=risk_score；维度排名/历史对比与快照一致；公式解释与后端一致。

### Phase 4 — Evidence + Event Timeline 增强
- 文件：`EvidenceIntelligence.tsx`、`EventTimeline.tsx`。
- 新增：覆盖度具、可靠性进度、事件维度筛选、时间排序。
- 图表：覆盖条、可靠性进度（CURRENT）。
- 交互：维度筛选联动、点事件→详情。
- 依赖：无（可选 react-chrono）。
- 验收：筛选/排序正确；逐条证据表显示「待接入（FUTURE）」，不显示假数据。

### Phase 5 — Historical + AI Explanation 增强
- 文件：`HistoricalAnalysis.tsx`、`AIExplanation.tsx`。
- 新增：两快照完整对比、A/B/C 归因、驱动依据引用。
- 图表：维度×时间热力（可选 echarts）、维度变化对比条。
- 交互：选两点对比、点驱动→维度。
- 依赖：可选 `echarts`。
- 验收：A/B/C 归因与快照一致；权重变化与分数变化明确区分；权威分数以后端为准。

### Phase 6 — Risk Preferences 增强
- 文件：`RiskPreferences.tsx`。
- 新增：重置默认、预设、配置对比、生效配置展示。
- 交互：重置/对比/真实 Preview。
- 依赖：无。
- 验收：重置回 1/6 等权；Preview 走真实 `/assess` 重算；不新增阈值/严重度。

### Phase 7 — Drill-down 系统完善
- 文件：`DetailDrawer.tsx`（7 类详情）+ 可选 radix。
- 新增：Overview/Contribution/Explanation 详情 + 无障碍（ESC/焦点）。
- 依赖：可选 `@radix-ui/react-dialog`。
- 验收：7 类详情字段/来源/关联正确；ESC/遮罩关闭；追溯链完整；FUTURE 项标注。

### Phase 8 — 测试与视觉质量
- 文件：`index.css` + 全模块。
- 验证：`npm run build`、契约 25 项绿、数据真实性核查（无虚构、缺失显「暂无」、MOCK/PENDING 标注）、响应式（desktop/tablet）、加载/空/错误态。

## 九、文件修改清单

- `frontend/src/agents/agent5/hooks/useCorporateRisk.ts`（+selectedDimension/filter 或迁到 workspace）
- `frontend/src/agents/agent5/Agent5Workspace.tsx`（+联动状态）
- `frontend/src/agents/agent5/components/CrossChartContext.tsx`（新增，可选）
- `frontend/src/agents/agent5/pages/*`（7 模块增强）
- `frontend/src/agents/agent5/components/DetailDrawer.tsx`（扩 7 类）
- `frontend/src/index.css`
- `frontend/package.json`（仅可选依赖：radix/echarts/react-table）

## 十、仍存在的技术限制（FUTURE，明确不实现）

1. 逐条证据明细、per-dimension 证据映射、证据→事件反查。
2. Event severity、事件矛盾标记。
3. 企业画像（名称/行业/国家）。
4. AI 上下文追问（需 corporate chat 端点）。
5. 快照级 effective_weight/contribution（精确贡献归因）。
6. Explanation Confidence。

## 十一、项目边界（严格不修改）

Main Dashboard、六 Agent 气泡与连接、Agent 1/2/3/4/6、Backend、Risk Engine、Pydantic Schema、API Contract v1.0.0、transaction_fraud_v1、任何 `.env`。Thresholds/Severity/Normalization 保持 PENDING_APPROVAL。
