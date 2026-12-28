# CURisk Dashboard Architecture（Stage 1.5 完整版）

> 研究阶段产物。本报告基于当前真实前端代码逐面板审计，给出信息与交互升级方案。未修改任何业务代码。

## A. 当前真实前端架构（已核实）

```
App.tsx（view state: 'main' | 'agent5'）
├─ 'main' → pages/MainDashboard.tsx（6 个静态 Agent 卡片 grid + 流水线文案）
│            + shared/components/AgentInfoDrawer.tsx（未完成 Agent 信息面板）
└─ 'agent5' → agents/agent5/Agent5Workspace.tsx（useCorporateRisk 数据源 + 7 模块 + DetailDrawer）
   ├─ agents/agent5/hooks/useCorporateRisk.ts（demoAssessment + corporateHistory + weights/preview）
   ├─ Sidebar（7 模块导航 + 返回按钮）/ Header
   ├─ agents/agent5/pages/{Overview,RiskAnalysis,EvidenceIntelligence,EventTimeline,
   │   HistoricalAnalysis,AIExplanation,RiskPreferences}.tsx
   ├─ agents/agent5/components/DetailDrawer.tsx（dimension/evidence/trend/event/overview 五类）
   └─ data/agents.ts（6 Agent 元数据）
```

- 数据源：`/api/corporate/demo`（mock）、`/entities/{id}/assess`、`/entities/{id}/history`。
- 图表：Recharts（Radar/Bar/Line/Pie）。
- 已有交互：7 模块内「点击行/图 → DetailDrawer」下钻；Agent 5 卡片 → 工作台；其他 Agent → 信息抽屉。
- 无：主面板的节点连线、MiniMap/Controls、跨图表联动、筛选/搜索、比较、上下文 AI 追问、Activity Timeline。

## B. 当前面板信息与交互审计（逐面板）

| 面板 | 当前已有内容 | 当前交互 | 数据真实度 |
|---|---|---|---|
| MainDashboard | 6 Agent 编号/名称/职责/状态徽章 | 点击 A5 进工作台；其他开信息抽屉 | 状态真实（仅 A5 COMPLETED） |
| Overview | 实体 ID、总分、等级、完整度、时间戳、关键信号、缺失维度 | 点总分卡/信号行 → 详情 | 真实（mock 数据，标注） |
| Risk Analysis | 雷达、贡献横向柱、维度明细行 | 点雷达/柱/行 → 维度详情 | 真实 |
| Evidence Intelligence | 置信度环形图、4 态计数、覆盖/可靠性、复核 flag | 点图/行 → 证据详情 | 真实（4 态聚合为 unverified） |
| Event Timeline | 事件时间线（类型/维度/时间/证据数） | 点行 → 事件详情 | 真实 |
| Historical Analysis | 趋势线、快照列表（权重变化标记） | 点线/行 → 快照详情 | 真实 |
| AI Explanation | 摘要、驱动、维度解释、建议、局限 | 点驱动/维度 → 维度详情 | 真实（规则化） |
| Risk Preferences | 六维权重滑块 + 100% 校验 + Preview | 调权重 → Preview | 真实 |

## C. 每个面板的信息缺口（FUTURE ENHANCEMENT 标记）

- **MainDashboard**：无节点连线、无运行状态、无 Activity Timeline、无依赖展示、无 MiniMap/选择交互。
- **Overview**：无企业画像/行业/国家（后端不返回）、无数据源状态、无评分计算组成拆解。
- **Risk Analysis**：无维度排名/对比、无维度历史变化、无「每维支持证据数」（后端不返回 per-dimension evidence count）。
- **Evidence Intelligence**：**无逐条证据详情**（后端仅返回聚合 counts，`partially_supported` 与 `pending` 聚合于 `unverified_count`）→ 需后端扩展。
- **Event Timeline**：无 severity、无矛盾标记（事件契约无 verification 字段）、无时间范围筛选。
- **Historical**：无两次评估对比、无维度变化拆解图。
- **AI Explanation**：无上下文 AI 追问、无 Explanation Confidence。
- **Risk Preferences**：无配置历史对比、无「设置对分数影响」的模拟预览（当前 Preview 是真实重算）。

## D. CURisk Main Dashboard 设计

三层：顶部 Agent Status Overview → 中部 Agent Network（交互式节点图）→ 底部 Workflow Overview + Activity Timeline。

- **Agent Status Overview**：6 张状态卡（开发状态 + 依赖），真实状态仅 A5=COMPLETED，其余 NOT IMPLEMENTED。
- **Agent Network**：用 React Flow 节点图，节点含图标/名称/状态/输入输出摘要，边表示 `A1→A2→…→A6` 数据流。节点可拖拽、选中、悬停看详情。
- **Workflow Overview**：用文字/流程条展示六阶段职责与流转（设计态，未实现节点显式标注）。
- **Activity Timeline**：仅在有真实执行记录时显示（当前无 → 显示「暂无运行记录」空态，不虚构）。

## E. 六 Agent 节点、连接与交互设计

每个节点卡片（React Flow 自定义节点）：
- Agent 编号 + 图标 + 名称 + 一句话职责
- 开发状态徽章（COMPLETED 绿 / NOT IMPLEMENTED 灰，图标+文字，不单用颜色）
- 输入 / 输出摘要（来自 `data/agents.ts` 契约字段）
- 上下游依赖
- 悬停 tooltip + 选中高亮 + 点击行为（A5 → 工作台；其他 → 信息抽屉）

连接：固定 `1→2→3→4→5→6` 有向边；A5 边高亮。MiniMap + Controls + 节点选择状态。

## F. Agent 5 工作台设计

保留 7 模块 + 现有 DetailDrawer，新增跨图表联动与筛选（见 I）。

## G. 七模块信息扩展方案

| 模块 | 新增信息 | 新增交互 | 数据来源 | 状态 |
|---|---|---|---|---|
| Overview | 评分计算组成拆解（Σwᵢ·sᵢ 明细）、Risk Level 阈值依据提示 | 点分数→组成详情；点缺失→影响说明 | 现有 dimension_scores/weights | 可实现 |
| | 企业画像/行业/数据源状态 | — | 后端无 | FUTURE |
| Risk Analysis | 维度排名、权重分布、维度历史变化 | 维度对比、与历史评估对比 | 现有 + history 快照 | 可实现 |
| Evidence Intelligence | 逐条证据表（来源/状态/时间/关联事件） | 按状态/维度/事件筛选；点证据→事件/维度 | 后端仅聚合 → 需扩展 | FUTURE |
| Event Timeline | severity、矛盾标记 | 时间范围/类别筛选 | 契约无 severity → 需扩展 | FUTURE |
| Historical | 两次评估对比、维度变化拆解 | 选择两点对比 | history 快照 | 可实现 |
| AI Explanation | 上下文 AI 追问入口 | 在各详情内追问 | 需 AI 上下文隔离（前端态） | 设计态 |
| Risk Preferences | 配置对比、生效配置展示 | 重置、对比、Preview（真实重算） | 现有 | 可实现 |

## H. Drill-down System 设计（扩展）

现有 DetailDrawer 已覆盖 5 类。扩展为 7 类：新增 `ContributionDetail`（贡献计算公式）与 `ExplanationDetail`（AI 解释+依据）。追溯链：

`Risk Score → Dimension → Driver → Event → Evidence → Verification`

每个详情内提供「关联」跳转（如维度详情 → 关联事件列表 → 事件详情 → 关联证据）。全部只读现有数据。

## I. Cross-chart Interaction 设计

在 Agent 5 工作台顶层加「选中维度」共享状态（React context 或 App 内 state）：

- 点某维度（雷达/柱/行）→ 全局 `selectedDimension`。
- Radar 高亮该维、Contribution 高亮对应柱、Evidence 显示该维证据（现有数据无 per-dimension evidence → 标注「该维证据详情需后端扩展」）、Timeline 过滤该维事件、Historical 高亮该维历史线。

> 仅当真实数据存在关联时实现；Evidence 按维度过滤当前缺 per-dimension 映射 → FUTURE。

## J. Agent Execution Visualization 设计

当前无真实执行数据（仅 A5 有评估/快照，无 Agent 间任务流转记录）→ 本阶段只**设计**，不虚构：
- 若未来接入真实执行，用 React Flow 的节点+边展示 trace，节点状态（running/success/error）。
- 当前以「Workflow Overview」设计态呈现，明确标注 PLANNED。

## K. 页面导航与状态管理

- 顶层：`view`（main | agent5）保持。新增 `selectedDimension`、`filters`（时间/维度/状态）、`detail` 放入一个轻量 workspace context（避免 prop drilling）。
- 不引入 redux/zustand（xyflow 自带 zustand，仅其内部使用）。

## L. 数据来源与真实性约束

- 全部来自现有 `/api/corporate/*`。不得虚构：企业画像、执行记录、逐条证据、severity、成功率。
- Mock 数据继续标注 MOCK；`PENDING_APPROVAL` 继续标注。
- 缺失数据显示「缺失/暂无」，不显示为 0。

## M. 完整组件树

```
App
├─ MainDashboard
│  ├─ AgentStatusOverview（6 状态卡）
│  ├─ AgentNetwork（React Flow：AgentNode ×6 + edges + MiniMap + Controls）
│  ├─ WorkflowOverview
│  ├─ ActivityTimeline（空态）
│  └─ AgentInfoDrawer
└─ Agent5Workspace
   ├─ Sidebar / Header
   ├─ 7 模块（Overview / RiskAnalysis / EvidenceIntelligence / EventTimeline /
   │   HistoricalAnalysis / AIExplanation / RiskPreferences）
   └─ DrillDownSystem
      ├─ DetailDrawer（Overview / Dimension / Contribution / Evidence / Event / Historical / Explanation 详情）
      └─ CrossChartContext（selectedDimension / filters）
```

## N. 各项功能业务价值

- 主面板节点图 → 一眼看懂系统架构与进度。
- 追溯链 → 让结论可解释、可审计（银行/风控刚需）。
- 跨图联动 → 减少跨模块来回查找，提升分析效率。
- 筛选/对比 → 支持真正的多主体、多时段分析。
- 上下文 AI 追问 → 精准解释，而非通用聊天。

## O. 实施顺序、修改文件、技术风险

Phase A–F（见下）。修改文件集中在 `frontend/src/agents/agent5/{pages,components,hooks,data}`、`frontend/src/App.tsx`、`frontend/src/index.css`；后端/契约零改动。风险：xyflow 引入后需核对 bundle 与 SSR；跨图联动的 per-dimension evidence 依赖后端（标记 FUTURE）。
