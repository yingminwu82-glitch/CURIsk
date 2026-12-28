# CURisk — Open-source Component Research（Stage 1.5）

> 研究阶段产物。基于真实 `package.json` 与公开源码结构核实；未安装任何依赖、未复制任何源码。
> 核实方式：GitHub 元数据（license/stars/pushed_at）+ jsdelivr 读取各仓库 `package.json`（真实 exports/dependencies）。

## 1. 六个指定仓库的源码级分析

### 1.1 xyflow / React Flow —— ⭐ 首选（A）
- `@xyflow/react` v13.1.0，MIT。`packages/react/package.json` 已核实。
- 依赖：`zustand`（状态）、`classcat`、`@xyflow/system`、`react/react-dom`。自带 `style.css`/`base.css`。
- 提供：自定义 Node/Edge、MiniMap、Controls、Background、节点选中、视口、连接线。
- **结论**：唯一值得「直接安装」的依赖，用于 CURisk 六 Agent 交互式网络。自定义节点可容纳状态/输入输出摘要。与 React 18 + Vite + TS 完全兼容。
- 独立 npm 安装：✅ `npm i @xyflow/react`。不依赖后端/数据库。

### 1.2 Langfuse —— 不提取（D，仅借鉴 C）
- TypeScript，MIT(+EE)。前端 `web/` 是完整 Next.js 应用，**强耦合 Langfuse 后端（Postgres/ClickHouse API）**。
- 无独立可复用的 trace UI 组件包；trace 时间线/span 树嵌入应用内。
- **结论**：不提取。仅借鉴「Trace Timeline / Span Tree / Input-Output Viewer / 嵌套执行」的**设计模式**，用于未来 Agent Execution Trace（自行用 React Flow/自定义实现）。

### 1.3 shadcn/ui —— 逐个借鉴（C）
- MIT，131k★。「copy-paste」模型：组件以 `.tsx` 源码置于 registry（`apps/www/registry/default/ui/`），基于 Radix + Tailwind。
- **结论**：不整体替换现有 UI 体系。逐个借鉴/复制 `sheet.tsx`（抽屉）、`tabs.tsx`、`tooltip.tsx`、`data-table` 的交互与无障碍实现。复制会引入 Radix 依赖（`@radix-ui/react-dialog` 等）。
- 与现有自定义 drawer 重复度较高，优先级低。

### 1.4 Apache ECharts —— 可选（B）
- `echarts` v6.1.0，Apache-2.0。`package.json` 已核实 exports：`lib/chart/graph`、`sankey`、`radar`、`heatmap`、`sunburst`、`treemap`，`lib/component/dataZoom`、`tooltip`、`markLine`。
- 依赖仅 `tslib` + `zrender`。
- **结论**：Recharts 缺 graph/sankey/heatmap/dataZoom。当需要「六 Agent 关系图（graph）」「工作流桑基图（sankey）」「热力图」时引入 ECharts。若仅做节点网络，React Flow 已够（graph 可与 React Flow 二选一）。

### 1.5 Tremor —— 不安装（D，借鉴 C）
- `@tremor/react`，Apache-2.0，3.8k★，**停更（pushed 2025-10）**。依赖大量 Radix + `recharts` + `tailwind-variants`（`package.json` 已核实）。
- **结论**：其 KPI/Metric 卡本质是 Recharts 包装层，与现有「面板 + corp-score」重复。不安装。仅借鉴 Metric/Progress 的设计表达。

### 1.6 Flowise —— 不提取（D，借鉴 C）
- `flowise-ui` v3.1.4，Apache-2.0。依赖 `reactflow` + **`@mui/material` + `@emotion` + `@reduxjs/toolkit` + `@tiptap` + `@mui/x-data-grid`** 等数十项（`package.json` 已核实）。
- **结论**：重型 MUI+Redux 应用，无法低成本提取。其工作流画布本身基于 React Flow —— 即我们用 `@xyflow/react` 直接实现即可。仅借鉴「节点配置面板 / 连接可视化 / 执行状态」设计。

## 2. 新发现的候选项目

| 项目 | License | 星 | 用途 | 评级 |
|---|---|---|---|---|
| `@tanstack/react-table` | MIT | — | 无头数据表（证据/事件明细表） | A |
| `prabhuignoto/react-chrono` | MIT | 4.2k | 垂直时间线（事件/证据时间线） | B 可选 |
| `relation-graph/relation-graph` | MIT | 2.3k | 企业关系图（Agent 2 未来） | C |
| `bytedance/flowgram.ai` | MIT | 8.7k | 工作流构建框架（参考） | C |
| `abhi1693/openclaw-mission-control` | MIT | 4.1k | 多 Agent 控制台（主面板参考） | C |

## 3. 组件提取清单

| CURisk 功能 | 来源 | 具体组件 | 源码路径 | 复用方式 | 改造 | License | 等级 |
|---|---|---|---|---|---|---|---|
| 六 Agent 网络 | xyflow | ReactFlow/Node/Edge/MiniMap/Controls/Background | `packages/react/src/` | npm 安装 | 自定义节点 | MIT | A |
| 节点状态 | xyflow | useNodesState/useEdgesState | `packages/react/src/hooks/` | 安装 | — | MIT | A |
| 雷达/柱/线/饼 | Recharts（现有） | Radar/Bar/Line/Pie | 现有 | 保留 | — | MIT | 现有 |
| 关系图/桑基 | echarts | graph/sankey/heatmap/dataZoom | `lib/chart/graph`、`lib/chart/sankey` | 可选 npm | 按需 | Apache-2.0 | B 可选 |
| 抽屉/标签 | shadcn-ui | sheet/tabs/tooltip | `apps/www/registry/default/ui/` | 复制源码 | 适配 | MIT | C |
| KPI/Metric | tremor | Card/Metric/Progress | `src/components/` | 借鉴设计 | — | Apache-2.0 | C |
| 执行 trace | langfuse | trace/span 树 | `web/src/features/` | 仅借鉴 | 自行实现 | MIT(+EE) | C |
| 工作流画布 | Flowise | canvas（reactflow） | `packages/ui/src/` | 仅借鉴 | 用 xyflow | Apache-2.0 | D/C |
| 事件时间线 | react-chrono | Timeline | `src/` | 可选 npm | 适配 | MIT | B 可选 |
| 证据明细表 | @tanstack/react-table | 无头表 | — | npm | — | MIT | A |
| 实体关系图 | relation-graph | Graph | — | 未来 | — | MIT | C |

## 4. 真实源码路径（已核实程度）

- 已核实 `package.json`：xyflow、echarts、tremor、flowise-ui（jsdelivr 原文）。
- 组件源码路径（graph/sankey/radar 等在 echarts exports 中直接列出，已核实）；shadcn registry、tremor src、langfuse web、Flowise ui 为公开结构（实现时按需二次确认具体文件名）。

## 5. License 与商业风险

- xyflow、react-chrono、react-table、relation-graph、flowgram：MIT（可自由商用）。
- echarts、tremor、Flowise：Apache-2.0（可商用，保留 NOTICE）。
- langfuse：MIT 核心 + 部分 EE（仅借鉴，不提取，无风险）。
- 均无 copyleft 风险；无需随附额外版权文件（仅 npm 依赖）。

## 6. 后端与依赖耦合

- xyflow / echarts / react-chrono / react-table：纯前端，零后端耦合。
- langfuse / Flowise：强耦合自身后端，不可独立提取。
- shadcn / tremor：纯前端，但引入 Radix 依赖树。

## 7. 技术兼容性

- 均兼容 React 18 + TS + Vite。echarts 需 `echarts-for-react` 包装或自行封装（或直接用原生 `echarts` + ref）。
- xyflow 内置 CSS 需引入，与 Tailwind 共存。

## 8. 迁移成本

| 组件 | 成本 |
|---|---|
| xyflow | 低（npm + 自定义节点 + 样式） |
| echarts | 中（新图表封装 + 按需注册） |
| react-table | 低（无头，自带样式） |
| react-chrono | 低 |
| shadcn 抽取 | 中（Radix 依赖 + 适配） |

## 9. 推荐最小依赖集合

- **`@xyflow/react`**（唯一强烈推荐新增）：六 Agent 交互网络，MIT，纯前端，成熟。
- 保留 Recharts（雷达/柱/线/饼）。

## 10. 可选依赖集合

- **`echarts`**：仅当需要 graph/sankey/heatmap（六 Agent 关系图、工作流桑基、证据热力）。
- **`@tanstack/react-table`**：证据/事件明细表（若有表格需求）。
- **`react-chrono`**：时间线增强（现有自定义时间线已可用，可选）。

## 11. 不建议使用的组件及原因

- langfuse（全栈耦合）、Flowise（MUI+Redux 重型）、tremor（Recharts 包装 + 停更）、shadcn 整体（替换现有体系成本高）。
- 不引入额外状态管理（xyflow 自带 zustand，仅其内部用；CURisk 用 React state 足够）。

## 12. CURisk 组件架构建议

- MainDashboard：xyflow 网络图（自定义 AgentNode）+ 状态卡 + WorkflowOverview + AgentInfoDrawer。
- Agent5Workspace：现有 7 模块 + DetailDrawer（扩展 Contribution/Explanation 详情）+ CrossChartContext。
- 图表：Recharts 主用；echarts 仅在 graph/sankey 场景。
- 表格/时间线：react-table / react-chrono 按需。

## 13. 组件迁移优先级

1. `@xyflow/react`（Phase A 主面板，最高价值）。
2. `@tanstack/react-table`（Phase C 证据表，若做）。
3. `echarts`（Phase A/E 关系图/桑基，按需）。
4. `react-chrono`（Phase C 时间线，可选）。

## 14. 预计修改文件

- `frontend/src/pages/MainDashboard.tsx`（改用 xyflow 网络图）
- `frontend/src/agents/agent5/components/AgentNetwork.tsx`（新增，xyflow 封装 + AgentNode）
- `frontend/src/agents/agent5/pages/*`（信息扩展 + 跨图联动）
- `frontend/src/agents/agent5/components/DetailDrawer.tsx`（+Contribution/Explanation 详情）
- `frontend/src/agents/agent5/hooks/useCorporateRisk.ts`（+filters/selectedDimension）
- `frontend/package.json`（+@xyflow/react，可选 +echarts/@tanstack/react-table）
- `frontend/src/index.css`（节点/联动样式）

## 15. 预计工作量（Phase A–F）

| Phase | 内容 | 依赖 | 工作量 |
|---|---|---|---|
| A | 主面板 xyflow 网络 + 状态卡 + 工作流概览 | @xyflow/react | 1–1.5 天 |
| B | Agent 详情抽屉增强 + 导航 | — | 0.5 天 |
| C | 7 模块信息扩展 + 筛选/对比 | (+react-table) | 2 天 |
| D | Drill-down 扩展 + 跨图联动 | — | 1.5 天 |
| E | 执行可视化（设计态，数据齐后实现） | (xyflow) | 待数据 |
| F | 测试 + 视觉 + 响应式 + 数据真实性 | — | 1 天 |

> 总估算：约 6–7 人天（不含 Phase E 真数据实现）。不安装任何依赖即可先做 Phase B/C/D 的信息与交互扩展；Phase A 需 `@xyflow/react`。
