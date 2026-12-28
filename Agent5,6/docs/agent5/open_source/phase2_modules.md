# Agent 5 — Phase 2 Module Open-Source Research Log

> 原则：每个模块单独调研，不依赖 Phase 1 全局调研。分类：A DIRECT REUSE / B EMBED / C EXTRACT & ADAPT / D REFERENCE ONLY / E REJECT / NO SUITABLE OPEN SOURCE。

| 模块 | 检索方向 | 候选 | 分类 | 说明 |
|---|---|---|---|---|
| 六维维度注册 `dimensions.py` | risk registry / config-driven scoring | `robert-mcdermott/riskwren`（Apache-2.0，已源码核实） | D | 借鉴「版本化、发布后不可变」的 config-as-data 思想，无直接代码复用 |
| 权重注册 `weights.py` | dynamic weighting | 现有 FraudRadar `risk_engine/preferences.py` | D | 加权归一化机制参考现有代码；`Σw=1` 严格校验为规范驱动 |
| 阈值注册 `thresholds.py` | risk scorecard thresholds | 无合适实现 | NO SUITABLE | 需 PENDING_APPROVAL 状态，自研（版本化 registry + 边界约定） |
| 事件严重度映射 `severity.py` | event severity | 无合适实现 | NO SUITABLE | 结构分类（事件→维度）+ 待批严重度，自研 |
| 评分引擎 `scoring.py` | enterprise risk scoring | `riskwren`、`virattt/ai-hedge-fund`（MIT，已源码核实） | D | 参考 config-as-data 与「确定性评分与 LLM 分离」；公式 `Σw_i·s_i` 由任务书给定 |
| 证据置信 `confidence.py` | evidence provenance / credibility | `ai-hedge-fund`、`trungdong/prov`（MIT） | D | 参考置信与风险分分离、PROV 溯源语义；评分公式自研 |
| 事件归一化/去重 `events.py` | event dedup / entity resolution | 通用实体解析库（规模过大） | NO SUITABLE | 按 event_id + cluster 去重，自研轻量实现 |
| 报告构建 `report.py` | explainable AI / report template | 无合适实现 | NO SUITABLE | 规则化模板，自研 |
| LLM 解释 `llm_explainer.py` | structured LLM report | `ai-hedge-fund`（`llm/contract.py` 版本化契约） | D | 参考「LLM 只出叙述、评分由引擎注入、非法输出弃权」契约模式 |
| DB 模型/快照 `corporate_entities.py` | versioned records / audit trail | `sqlalchemy-continuum`（BSD-3-Clause，已核实） | D | 官方 `version_id_col` 仅并发计数非历史；选 append-only 快照表，不引入整套库 |
| API 路由 `api/routes/corporate.py` | FastAPI contract | `fastapi/full-stack-fastapi-template`（MIT） | D | 仅参考分层；按项目 fastapi-rules 自研薄路由 |
| Mock 数据 `mock_data.py` | fixtures | 无合适实现 | NO SUITABLE | 明确标注 mock，自研 |
| Dashboard `CorporateRisk.tsx` | Recharts components | `recharts`（MIT，已是依赖） | A | 直接复用 Radar/Bar/Line/Pie 组件，零新增图表库 |

## 结论
Phase 2–7 后端与 Dashboard 无「整库引入」——多数模块复用现有 FraudRadar 机制、参考成熟项目设计思想（D），仅 Dashboard 图表对 recharts 为 DIRECT REUSE（A），其余标记 NO SUITABLE 后自研。符合「不强行引入不兼容技术栈」约束。上游引用均记录在 Phase 1 报告（含 commit SHA）。
