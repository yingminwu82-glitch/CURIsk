# Fraud Radar 2.0 — Agent 5 Corporate Risk Assessment Agent
# Master Development Roadmap

> 独立模型版本：`corporate_risk_v1`（与 `transaction_fraud_v1` 完全隔离）
> 工作目录：`C:\Users\yingm\Desktop\FraudRadar-Agent5`
> 更新：2026-12-25

## 总览

| Phase | 目标 | 关键交付 | 状态 |
|---|---|---|---|
| 1 | Open Source Discovery & Technology Selection | `docs/agent5/PHASE1_OPEN_SOURCE_RESEARCH.md` | ✅ 完成 |
| 2 | Architecture & Data Integration | 独立包结构 / Schema / Adapter / Agent3-4 契约 / API | ✅ 完成（后端） |
| 3 | Six-Dimension Risk Engine | 确定性规则 + 加权 `Σw_i s_i` + 版本化 Registry | ✅ 后端完成（阈值待批用 PENDING_APPROVAL） |
| 4 | Evidence Confidence Engine | 独立置信分 / 覆盖 / 矛盾检测 | ✅ 后端完成 |
| 5 | Historical Assessment & Trend | 不可变快照 / 权重变化隔离 | ✅ 快照后端完成（趋势图表待前端） |
| 6 | AI Risk Explanation Agent | DeepSeek + 结构化输出 + 降级 | ✅ 完成（`CorporateDeepSeekAdapter` 复用现有 provider + 结构化校验 + 规则化降级；真实 API 验证待有 key 环境） |
| 7 | Risk Assessment Dashboard | 8 面板（概览/雷达/贡献/趋势/置信/时间线/权重/解释） | ✅ 完成（功能版，TS 构建通过，接真实 API + 明确 mock 标注） |
| 8 | Testing, Integration & Delivery | 全量回归 / 契约 / 演示 / 文档 | ✅ 完成（契约对齐 + 66 corporate 测试绿 + 前端构建通过；真实 Agent 联调待其他成员交付） |

## 全局约束（每个 Phase 均须遵守）

1. **模型隔离**：`corporate_risk_v1` 与 `transaction_fraud_v1` 各持独立 Registry、Schema、评分策略、测试；严禁把旧交易欺诈维度改名作企业风险维度。
2. **评分公式**：`Corporate Risk Score = Σ(w_i × s_i)`，`w_i` 用户自定义、和为 1，`s_i ∈ [0,100]`。
3. **置信独立**：Evidence Confidence 与 Corporate Risk Score 分开计算。
4. **LLM 边界**：LLM 只生成解释，绝不允许修改后端确定性评分；DeepSeek 不可用时降级为规则化解释。
5. **缺失语义**：数据缺失一律 `unavailable`，不得自动填零风险；证据不足/矛盾必须有明确状态。
6. **历史正确性**：权重调整不得被解释为企业实际风险变化。
7. **阈值待批**：Risk Level 阈值与事件严重度映射不得擅自编造，需团队批准。
8. **复用优先**：先复用现有 FraudRadar 可靠功能 → 再复用许可证允许、维护良好的开源项目 → 再二次开发 → 最后才自研；不为复用强行引入不兼容栈或重复框架。
9. **安全**：禁止读取/输出/复制/修改/移动任何 `.env`；不得输出 API Keys/Tokens/Secrets。
10. **共享文件变更**：若需修改现有共享文件，先说明理由与影响、等待批准。

## 复用选型（Phase 1 结论）

- **不 Fork 单一基础项目**（无同题成熟项目；最接近的 GRC `riskwren` 领域模型不符且 1★ 无维护承诺）。
- **优先基础** = 现有 FraudRadar 后端机制（隔离复用）。
- **架构参考** = `robert-mcdermott/riskwren`（Apache-2.0：config-as-data 评分、版本化评分方法、共享评分用例）。
- **辅助复用** = `recharts`（图表，已是依赖）、`virattt/ai-hedge-fund`（MIT：LLM 契约/置信分离范式）、`JerBouma/FinanceToolkit`（MIT：Altman Z 等财务指标公式）、`trungdong/prov`（MIT：溯源语义）。
- 完整证据见 `docs/agent5/PHASE1_OPEN_SOURCE_RESEARCH.md`。

## Phase 2 前置决策（阻塞项）

1. Risk Level 阈值表 + 事件严重度映射（团队给定）。
2. corporate 与 transaction 共享无状态工具的边界（共享 vs 完全复制）。
3. Phase 1 组合选型方向确认。

以上决策确认后进入 Phase 2。
