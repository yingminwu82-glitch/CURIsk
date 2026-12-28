# Agent 5 — Explainability Enhancement Audit Report (X1–X5 + Freshness Fix)

> 审计范围：X1–X5 前端可解释性增强文件 + 相关后端只读审计；含 HIGH 问题 #1 的修复与回归。
> 未修改 Risk Engine 评分规则、API Contract v1.0.0、transaction_fraud_v1；未装依赖；未碰 `.env`。

## 1. 检查文件清单
**前端**：`explanation.ts`、`FormulaExplorer.tsx`、`ContributionWaterfall.tsx`、`Overview.tsx`、`RiskAnalysis.tsx`、`EvidenceIntelligence.tsx`、`HistoricalAnalysis.tsx`、`AIExplanation.tsx`、`RiskPreferences.tsx`、`DetailDrawer.tsx`、`index.css`（+ `Agent5Workspace.tsx`）
**后端（只读审计）**：`scoring.py`、`weights.py`、`confidence.py`、`thresholds.py`、`severity.py`、`report.py`

## 2. 发现的问题及严重程度
| # | 严重度 | 问题 | 状态 |
|---|---|---|---|
| 1 | 🔴 HIGH（后端） | `confidence.py` freshness 符号写反：`(published_at − now).days` → 恒≤0 → clamp 0 → freshness 恒 1.0、`freshness_days_mean` 恒 0。 | ✅ **已修复**（本轮批准） |
| 2 | 🟠 MEDIUM | Historical「attribution」易误读为精确归因；未说明权重与分数同时变化的交互项。 | ✅ 已修（改名 summary + caveat） |
| 3 | 🟡 LOW | `.fx-limits` 标签列太窄。 | ✅ 已修（`.wide`） |
| 4 | 🟡 LOW | `ContributionWaterfall` 无可用维度时空态。 | ✅ 已修 |
| 5 | 🟡 LOW | 权重 `?? 0` 可能掩盖缺失权重。 | ✅ 已修（改 null） |
| 6 | 🟡 LOW | 空维度时显示「Σ=0.00」。 | ✅ 已修 |
| 7 | ⚪ INFO | `/favicon.ico` 404（控制台 1 条）。 | 未修（范围外） |
| 8 | ⚪ INFO | 重复 demo/re-assess 累积快照、无分页。 | FUTURE |

## 3. 公式验证结果
| 检查 | 结果 |
|---|---|
| DEMO：Σ weighted_contribution == risk_score | ✅ 57.67 == 57.67，Σ effective_weight = 1.0 |
| PARTIAL（缺 operational） | ✅ PARTIAL、missing、risk 63.6=Σ、Σew=1.0（0.2=1/5）、op unavailable |
| EMPTY（全缺） | ✅ EMPTY、risk None、6 missing |
| Evidence Confidence（修复后） | ✅ 与逐项公式一致（见 §4 对比） |
| 历史重评估→新增快照、旧不覆盖 | ✅ 2→3 条、首条不变、权重变化 detect |
| AI Traceability | ✅ 映射 report 真实字段，空值 None |
| Risk Preferences | ✅ 改名为「Re-assess with new weights」+ 副作用提示 |

## 4. HIGH #1 修复记录

### 修复范围（仅允许项）
- `backend/app/agents/agent5/services/confidence.py`：两处 `(published_at − reference).days` → `(reference − published_at).days`（line 66/91 所在 freshness 与 freshness_days_mean 计算）。
- `backend/tests/test_corporate_confidence.py`：新增 10 个回归测试。

### 修复前后同一组输入对比
输入：REF=2026-06-01 UTC；verified evidence age 0/182/500（rel 0.9/0.7/0.8）+ contradicted age 10（rel 0.5）。

| metric | before | after |
|---|---|---|
| reliability | 0.8000 | 0.8000 |
| freshness | 1.0000 | 0.5005 |
| freshness_days_mean | 0.0000 | 173.0000 |
| coverage | 0.5000 | 0.5000 |
| penalty | 0.7000 | 0.7000 |
| evidence_confidence | 0.5495 | 0.4446 |

单证据（rel 0.8, age 100）：before 0.7017 → after **0.6195**，`freshness_days_mean 100.0`。

### 端到端（demo，重启服务后）
- `risk_score` 57.67 **不变**（确认只改 confidence）。
- `evidence_confidence`：0.4911 **LIMITED**（修前 78% SUFFICIENT）；`freshness_days_mean` 348.0（修前 0）。

### 回归测试覆盖（10 个新增）
0 天、182 天、365 天、>365 天（不 <0）、未来日期（不 >1）、published_at 缺失（schema 拒绝，不默认最新）、多条证据聚合、contradicted penalty(×0.7)、逐项公式一致、_freshness_factor 边界。

## 5. 数据真实性
✅ 全部来自 CURRENT 字段；DERIVED 带状态徽章/公式；FUTURE 明确标注；MOCK 徽章保留；无虚构证据/AI Trace。
⚠️ 修复后 demo 的 Evidence Confidence 从 SUFFICIENT 变为 LIMITED（因 MOCK 证据日期是 2026-01、距当前约 348 天）。这是修复的正确结果，不是回归。

## 6. 交互与视觉验收（Playwright + Edge 实测）
- 6 气泡/1 completed → Agent 5 工作台 ✅；7 模块可导航 ✅
- Overview formula-explorer + waterfall ✅；Evidence 方法论 4 态 ✅；AI trace 4 项 ✅
- 点维度 → 抽屉 + 选中 chip ✅；ESC 同时关闭并清空 ✅
- 无旧 Fraud Detector / IP / Transaction 文本 ✅；暗色主题可读 ✅
- 控制台仅 favicon 404（范围外）

## 7. 测试结果
| 项 | 结果 |
|---|---|
| Corporate Confidence Tests | **16 passed** |
| Corporate Contract + Integration + API + Confidence + Scoring + Report | **53 passed** |
| 后端全量 | **119 passed, 2 failed** |
| `npm run build` | ✅ 通过 |

**单独列出（既有、与本次无关）**：
- `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`（transaction_fraud_v1，latency_ms 时序 flaky）
- `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`（transaction_fraud_v1，Mock 文案大小写）

## 8. 未完成事项
1. `/favicon.ico` 404（范围外）。
2. 历史快照分页/上限（UX，FUTURE）。
3. X6 nivo 热力图（未开始，不在本次批准范围）。
4. `published_at` 缺失当前由 schema 拒绝（contract 要求必填）；若未来要「缺失时按 freshness 0 处理」需契约变更（FUTURE）。
