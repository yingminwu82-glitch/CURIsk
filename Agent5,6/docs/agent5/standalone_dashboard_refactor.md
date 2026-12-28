# Agent 5 — Standalone Dashboard Refactor Report

> 日期：2026-12-25 · 前端已重构为 Agent 5 独立工作台；后端与契约未改动。

## 1. Legacy UI 元素（已从可见体验中移除/隐藏）

以下旧交易反欺诈页面**不再被 `App.tsx` 引用**（保留在磁盘、不删除，后端 `transaction_fraud_v1` 完全未动）：

| 文件 | 原用途 |
|---|---|
| `pages/Dashboard.tsx` | 交易欺诈总览（KPI/趋势/风险分布） |
| `pages/TransactionAnalysis.tsx` | 交易分析（IP/交易评分） |
| `pages/RiskPreferences.tsx` | 交易风险偏好（IP 信誉等 6 类） |
| `pages/ApiMonitoring.tsx` | Provider 状态（FFraud/IP-DB/VirusTotal） |
| `pages/AIReports.tsx` | 交易 AI 报告 |
| `pages/ProviderEvidence.tsx` | Provider 证据详情 |
| `pages/Placeholder.tsx` | Settings 占位 |
| `shared/components/ContextChat.tsx` | 交易上下文问答 |
| `pages/CorporateRisk.tsx` | 旧单体 8 面板页（被拆分取代） |

Vite 产物从 654KB 降到 611KB，证明旧页面已从 bundle 中 tree-shaken。

## 2. Agent 5 模块（保留的 7 个）

| 导航模块 | 组件 | 内容 |
|---|---|---|
| Overview | `agents/agent5/pages/Overview.tsx` | 实体 ID、总分、等级、状态、时间戳、缺失维度、关键信号 |
| Risk Analysis | `agents/agent5/pages/RiskAnalysis.tsx` | 六维雷达 + 贡献横向柱 + 维度明细 |
| Evidence Intelligence | `agents/agent5/pages/EvidenceIntelligence.tsx` | 置信度 + 4 态分类 + 覆盖/可靠性 + 人工复核 flag |
| Event Timeline | `agents/agent5/pages/EventTimeline.tsx` | 事件时间线（维度/时间/证据数） |
| Historical Analysis | `agents/agent5/pages/HistoricalAnalysis.tsx` | 风险趋势 + 权重变化 vs 分数变化区分 |
| AI Explanation | `agents/agent5/pages/AIExplanation.tsx` | 摘要、驱动、维度解释、建议、局限 |
| Risk Preferences | `agents/agent5/pages/RiskPreferences.tsx` | 六维权重滑块 + 100% 校验 + Preview |

## 3. 组件合并/重组

- 旧单体 `CorporateRisk.tsx`（8 面板挤一页）→ **拆分为 7 个独立模块组件**。
- 数据加载与 preview 逻辑 → 抽到 `agents/agent5/hooks/useCorporateRisk.ts`（单一数据源，App 顶层调用）。
- 共享常量（维度/颜色）→ `agents/agent5/pages/shared.tsx`。
- `Sidebar`/`Header` 重品牌为 **Agent 5 · Corporate Risk**，去掉交易命名（Northstar Bank、Jamie Morgan、"Last 24 hours"、交易导航组）。

## 4. 文件改动清单

**新建**：
- `frontend/src/agents/agent5/hooks/useCorporateRisk.ts`
- `frontend/src/agents/agent5/pages/shared.tsx`
- `frontend/src/agents/agent5/pages/{Overview,RiskAnalysis,EvidenceIntelligence,EventTimeline,HistoricalAnalysis,AIExplanation,RiskPreferences}.tsx`（7 个）

**修改**：
- `frontend/src/App.tsx`（重写为 Agent 5 单一工作台 + 加载/错误态）
- `frontend/src/agents/agent5/components/Sidebar.tsx`（7 模块导航 + 重品牌）
- `frontend/src/agents/agent5/components/Header.tsx`（重品牌，移除交易日期按钮）
- `frontend/src/index.css`（新增模块布局样式）

**删除**：无（legacy UI 仅隐藏，未删除；后端未删除）。

## 5. API / Data Adapter 兼容性

- **后端零改动**。前端复用现有 `api.ts` 方法：`demoAssessment()`、`assessCorporate()`、`corporateHistory()`。
- 数据字段沿用冻结契约 v1.0.0：`entity_id`、`risk_score`、`dimension_scores`、`evidence_confidence`、信封字段。
- 未改动 `agents/agent5/schemas/corporate.py`、`agents/agent5/routes.py`、`agents/agent5/services/scoring.py`、`agents/agent5/services/confidence.py`、`CONTRACT_FREEZE.md`。

## 6. 测试结果

| 项 | 结果 |
|---|---|
| 前端 `tsc -b && vite build` | ✅ 通过（bundle 654KB→611KB，确认 legacy UI tree-shaken） |
| 后端契约/集成/API 测试 | ✅ 25 passed（`test_corporate_contract` + `integration` + `api`） |
| 后端全量 | 109 passed / 2 failed（2 个仍为 `transaction_fraud_v1` 既有问题） |
| 服务端静态包 | ✅ 已服务新 bundle（`index-CPWsZ5ve.js`） |

## 7. Remaining Limitations

1. **Evidence Intelligence 4 态细节**：冻结契约 v1.0.0 将 `partially_supported` 与 `pending` 聚合到 `unverified_count`，前端无法逐条展示这两者的区分（已在 UI 明确标注）。
2. **数据为 MOCK**：`/demo` 返回明确标注的 mock 数据，非真实企业评估。
3. **阈值/严重度 `PENDING_APPROVAL`**：`risk_level` 显示 `PENDING_APPROVAL`，UI 已醒目标注「待审批」。
4. 事件时间线不携带矛盾证据标记（事件契约无 `contradiction_group` 字段），矛盾信息仅体现在 Evidence Intelligence 模块。

---

**结论**：Agent 5 现已是前端唯一可见的产品体验，7 个模块完整保留其业务能力；后端与契约零改动。
