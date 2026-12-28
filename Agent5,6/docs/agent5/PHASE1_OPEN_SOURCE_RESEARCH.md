# Agent 5 — Corporate Risk Assessment Agent
# Phase 1 Open Source Research & Technology Selection

> 生成日期：2026-12-25
> 状态：Phase 1 交付文档（只读调研，未改动任何项目代码/配置/数据库，未读取任何 `.env`）
> 版本：corporate_risk_v1（独立于 transaction_fraud_v1）

---

## 0. 调研方法与证据说明

本阶段为只读调研，未 clone、未 fork、未安装依赖、未修改代码。由于本机 `raw.githubusercontent.com` 无法解析，源码采用以下可复核方式读取：

- GitHub Contents API（固定提交 SHA）读取文件并 base64 解码；
- GitHub Repo API / Search API / Topics 页面读取元数据（stars/forks/language/license/updated/pushed）；
- `cdn.jsdelivr.net/gh` 镜像读取 LICENSE 原文；
- SQLAlchemy 官方文档读取 `version_id_col` 语义。

文内每条结论标注证据等级：**CONFIRMED**（有源码/文档直接证明）、**PROPOSED**（技术建议）、**REQUIRES APPROVAL**（需团队批准）、**NOT VERIFIED**（仅元数据/话题级，未深入源码）。

关键引用（提交 SHA，用于复核）：
- `robert-mcdermott/riskwren@8fe54a2d4890bef5165e269452e1248e346f9332`
- `virattt/ai-hedge-fund@4b9a91e472baa05fe7c6fed0804fee8370b2fdb0`
- `recharts/recharts@v2.15.4`（当前项目已锁定 `2.15.4`）
- `sqlalchemy-continuum/sqlalchemy-continuum@3d3c86bde8fcca29b7232f196ce7525f827c051d`
- `trungdong/prov@fedc6dc0797f21ce7b81523afa4e2babdccba15d`

---

## 1. Agent 5 Product Definition

Agent 5 是 Fraud Radar 2.0 中**独立的企业风险评估智能体**，面向银行 RM、投资机构与企业风险分析人员。它与既有 `transaction_fraud_v1`（交易欺诈检测）在 Registry、Schema、评分策略、测试四个层面完全隔离。

输入：Agent 3 风险事件、Agent 4 验证后的证据、企业画像/财务/公告/行业/监管等外部数据（缺失时明确 `unavailable`，不得默认零风险）。

输出：六维风险评分（0–100）+ 用户自定义权重综合分 + **独立** Evidence Confidence + 历史趋势 + 证据支撑的 LLM 风险解释 + 可视化 Dashboard，结构化结果交 Agent 6。

**关键设计约束（来自任务书，须遵守）：**
1. `Corporate Risk Score = Σ(w_i × s_i)`，`w_i` 为用户自定义权重、和为 1，`s_i` 为维度分 0–100。
2. Evidence Confidence 与 Corporate Risk Score **必须分开计算**。
3. LLM 只能生成解释，**绝不允许修改后端确定性评分**；DeepSeek 不可用时必须降级为规则化解释。
4. 缺数据/证据不足/证据矛盾必须有明确状态，不得自动填零风险。
5. 权重变化不得被解释为企业实际风险变化（历史快照要区分「评分变化」与「权重变化」）。

---

## 2. Full 8-Phase Development Roadmap（摘要）

| Phase | 目标 | 状态 |
|---|---|---|
| 1 | 开源发现与技术选型 | ✅ 当前阶段（本文档） |
| 2 | 架构与数据整合（Pydantic/Adapter/Mock/Agent3-4 契约） | 待开始 |
| 3 | 六维风险引擎（确定性规则 + 加权 + 版本化 Registry） | 待开始 |
| 4 | Evidence Confidence 引擎（质量/可靠性/时效/覆盖/矛盾/溯源） | 待开始 |
| 5 | 历史评估与趋势（不可变快照 + 时序列 + 权重变化隔离） | 待开始 |
| 6 | AI 风险解释（DeepSeek + 结构化输出 + 证据约束 + 降级） | 待开始 |
| 7 | Dashboard（雷达/贡献/趋势/置信/时间线/权重/解释，共 8 面板） | 待开始 |
| 8 | 测试、集成与交付（Pytest/回归/契约/演示） | 待开始 |

完整路线见仓库根目录 `ROADMAP.md`。

---

## 3. GitHub Search Strategy

搜索渠道：GitHub Repo Search（关键词）、GitHub Topics（`risk-management`、`enterprise-risk-management`、`credit-scoring`、`risk-assessment`、`financial-agents`）、GitHub Contents API 源码阅读、License 原文核对。

搜索关键词（任务书清单 + 扩展）：`enterprise risk management`、`corporate risk assessment`、`credit risk scoring`、`financial risk analytics`、`risk scorecard python`、`risk engine`、`evidence management`、`risk register`、`risk monitoring dashboard`、`risk intelligence agent`、`FastAPI risk assessment`、`React risk dashboard`、`GRC`、`provenance`、`multi-agent finance`。

结论（CONFIRMED）：与企业风险评估**直接同题**的成熟开源项目极少——绝大多数高分项目要么是交易欺诈检测、信贷评分卡（信用评分，非企业多维风险）、要么是纯前端 demo。最接近 Agent 5 需求的是一类 **GRC（治理/风险/合规）系统**（`riskwren`、`ciso-assistant` 等）与**多智能体金融投研**项目（`ai-hedge-fund`）。因此「单一基础项目直接 Fork」不可行，采用「架构参考 + 模块复用 + 现有代码优先」的组合策略。

---

## 4. Candidate Repositories（9 个深入 + 4 个话题级）

### 4.1 robert-mcdermott/riskwren — 优先架构参考（非 Fork）
- URL: https://github.com/robert-mcdermott/riskwren
- License: **Apache-2.0**（CONFIRMED，已读 LICENSE 原文）
- 技术栈: Python / FastAPI / SQLAlchemy 2.0 / 原生 JS（非 React）
- 元数据: 1★ / 0 fork / Python / pushed 2026-11-28（CONFIRMED）
- 核心功能: GRC 系统记录——风险登记册（risk register）、评分方法（scoring method）、评估（assessments）、证据（evidence）、指标（KRI）、事件、第三方、SSO、合规映射。
- 值得复用（源码级 CONFIRMED）：
  - `src/riskwren/core/scoring.py`：**评分即「方法文档」而非硬编码公式**，likelihood × impact 矩阵查表、控制措施按整级降低评级、`problems()` 单遍校验方法文档、**「此处绝不把任何东西当代码求值」**（config-as-data，可解释、可版本化）。这正是 Phase 3「可解释评分 + 版本化 Registry」需要的思想。
  - `src/riskwren/db/models/risk.py`：`ScoringMethod`「**一经发布永不再改，每条评估记录其采用的版本**」→ 直接解决 Phase 5「权重/规则变化 vs 实际风险变化」隔离。
  - `tests/test_scoring.py` + `tests/fixtures/scoring-cases.json`：**同一组评分用例同时驱动后端 Python 与前端 JS 并断言结果一致**（共享 fixtures + Node 并行测试）。这是「确定性后端评分 + 前端权重 Preview 实时一致」的最佳实践范式。
  - 评估类型 `inherent / residual / target`、证据状态机（`compliance/evidence.py`、`db/migrations/0010_evidence.py`）。
- 不适合复用：评分是 2 轴（likelihood×impact）风险登记模型，不是六维加权求和；带完整 SSO/第三方/多租户模块；前端非 React；1★ 社区小、无维护承诺。
- 匹配度: 高（架构思想与 Phase 3/5 高度对齐）；直接 Fork: **否**（领域模型与全量功能过重）。
- 改造成本: 高（Fork 全量）；低（仅借鉴 config-as-data 评分 + 版本化快照 + 共享评分用例三个范式）。
- 风险: 单维护者、0 fork、无 CI 承诺；许可证宽松可安全借鉴（Apache-2.0，需保留 NOTICE）。

### 4.2 virattt/ai-hedge-fund — 多智能体 + 评分卡 + 结构化输出范式
- URL: https://github.com/virattt/ai-hedge-fund
- License: **MIT**（CONFIRMED）
- 元数据: 65,273★ / 11,442 fork / Python / pushed 2026-12-08（CONFIRMED）
- 核心功能: AI 对冲基金团队——多个「分析师」LLM agent 各自给出观点与置信度，再按评分卡回测评级。
- 值得复用（源码级 CONFIRMED）：
  - `hedge_fund/scorecard/analysts.py`：**对每个 agent 的观点按时间维度评级**（hit rate / slugging / IC），并把「分析师置信度」与「盈利概率」严格区分——正是 Phase 4「证据置信度与风险分分开」的思想同构。
  - `hedge_fund/llm/contract.py`：**版本化的 LLM 输出契约**（`JEV_CONTRACT_VERSION`，强弱证据分级文本，非法响应抛 typed error、agent 负责弃权、中性结论不是错误）——Phase 6「结构化输出 + 输出校验 + 证据强弱分级」的现成模板。
- 不适合复用：投资组合/交易/券商/回测全套，与企业风险评估无关。
- 匹配度: 中高（Phase 4/6 范式）；直接 Fork: 否。
- 改造成本: 低（移植 contract/scorecard 思想，不引入其依赖）。
- 风险: 更新频繁、接口变动快；仅借鉴范式无风险。

### 4.3 recharts/recharts — Dashboard 图表库（复用，已是依赖）
- URL: https://github.com/recharts/recharts
- License: **MIT**（CONFIRMED，jsdelivr 已读原文）
- 元数据: 27,968★ / 2,190 fork / TypeScript / v2.15.4（当前 `frontend/package-lock.json` 已锁定 `2.15.4`，CONFIRMED）
- 核心功能: React + D3 图表库。
- 值得复用（源码级 CONFIRMED，源码树含组件+测试）：`RadarChart`/`Radar`（六维雷达）、`BarChart`（贡献横向柱）、`LineChart`+`ReferenceLine`（历史趋势+重大事件竖线标记）、`PieChart`/`RadialBarChart`（证据置信度环形/堆叠）。全部有 `test/chart/*.spec.tsx`。
- 结论（CONFIRMED）：**Phase 7 全部 8 个面板的图表需求当前 Recharts 依赖已覆盖，无需新增图表库**。

### 4.4 sqlalchemy-continuum/sqlalchemy-continuum — 历史版本化候选
- URL: https://github.com/kvesteri/sqlalchemy-continuum
- License: **BSD-3-Clause**（CONFIRMED）
- 元数据: 646★ / 142 fork / Python / pushed 2026-12-07（CONFIRMED）
- 核心功能: SQLAlchemy 版本化扩展（每行变更写入 `*_version` 表，事务分组）。
- 与 Phase 5 关系（PROPOSED）：官方 `version_id_col` **只是乐观锁/并发版本计数，不是历史快照存储**（CONFIRMED，SQLAlchemy 文档明示其不记录历史、只用于 UPDATE/DELETE 并发校验，且对 `Query.update/delete` 无效）。因此 Phase 5「不可变评估快照」应**自建 append-only `assessment_snapshot` 表**（SQLAlchemy 2.0 `Mapped`，与现有 `entities.py` 风格一致），continuum 仅作为「若需要全字段级审计」时的备选；默认不引入，避免额外依赖与迁移成本。
- 匹配度: 备选；直接 Fork: 否。

### 4.5 trungdong/prov — 证据溯源数据模型
- URL: https://github.com/trungdong/prov
- License: **MIT**（CONFIRMED，jsdelivr 已读原文）
- 元数据: 149★ / 57 fork / Python / pushed 2026-12-25（CONFIRMED）
- 核心功能: W3C PROV 溯源数据模型（Entity/Activity/Agent/Derivation/Usage）。
- 值得复用（PROPOSED）：Phase 4 证据 provenance 用 `wasDerivedFrom / used / wasAttributedTo` 语义为 Schema 参考；**不引入运行时依赖**（Agent 4 已给出 `source_url/verification_status/contradiction_group_id` 等字段，自建轻量 provenance 列即可覆盖）。

### 4.6 JerBouma/FinanceToolkit — 财务风险维度公式来源
- URL: https://github.com/JerBouma/FinanceToolkit
- License: **MIT**（CONFIRMED）
- 元数据: 5,674★ / 677 fork / Python / pushed 2026-12-25（CONFIRMED）
- 核心功能: 1400+ 财务指标（比率、估值、风险模型、Altman Z、Piotroski 等）。
- 值得复用（PROPOSED）：Phase 3 财务风险维度的 Altman Z-score / 杠杆 / 偿债覆盖率**公式**作为纯函数移植，**不引入 NumPy/Pandas 重依赖**（当前后端 `requirements.txt` 极轻，无 NumPy）。
- 匹配度: 单一维度数据源；直接 Fork: 否。

### 4.7 fastapi/full-stack-fastapi-template — 脚手架参考（不采用）
- URL: https://github.com/fastapi/full-stack-fastapi-template
- License: **MIT**（CONFIRMED）
- 元数据: 46,540★ / 9,278 fork / TypeScript / pushed 2026-12-24（CONFIRMED）
- 差异（CONFIRMED）：其栈为 **SQLModel + shadcn/ui + TanStack Router + Alembic**，而当前 FraudRadar 为 **纯 SQLAlchemy 2.0 + 自定义 Tailwind + 简单路由 + `create_all`**。强行迁移会「为复用而引入不兼容技术栈」，违反任务书复用原则。**结论：不采用，仅作分层命名参考。**

### 4.8 wai-kwan/enterprise-risk-management — ERM 技能（Prompt 参考）
- URL: https://github.com/wai-kwan/enterprise-risk-management
- License: **Apache-2.0**（CONFIRMED，元数据）
- 元数据: 4★ / 0 fork / 单文件 `erm.skill`（Claude Agent Skill，pushed 2026-11-29）
- 值得复用（PROPOSED）：其「战略/运营/财务/合规/声誉/技术」风险识别提示词结构可作为 Phase 6 风险解释 Prompt 的领域语料参考；体量极小，仅参考不引入。

### 4.9 mnds18/credit-risk-assistant — **排除**
- URL: https://github.com/mnds18/credit-risk-assistant
- License: **无（None）**（CONFIRMED，元数据）
- 结论（CONFIRMED）：任务书明确「不得将没有明确许可证的项目视为可自由复用」，**直接排除**。LLM+ML 信用评分 + RAG + SHAP 的方向有参考价值，但许可缺失不可用。

### 4.10 话题级候选（NOT VERIFIED，仅名称/星标，未读源码）
- `guillermo-navas-palencia/optbinning`（credit-scoring 话题，评分卡分箱）——NOT VERIFIED
- `ShichenXie/scorecardpy`（credit-scoring 话题）——NOT VERIFIED
- `intuitem/ciso-assistant-community`（risk-management 话题，GRC）——NOT VERIFIED，且其 Community 版许可证为强 copyleft（CCI/AGPL 系），引入前须专门核实（REQUIRES APPROVAL）
- `hankkuang/creditRiskCScoreCard`、`ayhandis/creditpy`（信贷评分卡，搜索命中）——NOT VERIFIED

---

## 5. Repository Architecture Comparison

| 项目 | 后端 | ORM/模型 | 前端 | 评分 | 证据 | 历史 | 测试 |
|---|---|---|---|---|---|---|---|
| riskwren | FastAPI | SQLAlchemy 2.0 | 原生 JS | 矩阵查表+控制降级 | evidence 状态机 | 版本化 ScoringMethod | 共享用例 Python/JS 一致 |
| ai-hedge-fund | 纯 Python | dataclass/自有 | TUI | scorecard 评级 | 置信度分离 | 会话账本 | pytest 覆盖全模块 |
| FraudRadar(现) | FastAPI | SQLAlchemy 2.0 | React+TS+Recharts | 加权贡献 | evidence_coverage | 无快照 | pytest 全覆盖 |
| recharts | — | — | React 图表 | — | — | — | vitest 组件测试 |
| sqlalchemy-continuum | — | SQLAlchemy 插件 | — | — | — | 全字段版本化 | pytest |
| FinanceToolkit | 纯 Python | — | — | 财务指标/Altman | — | — | pytest |
| full-stack-template | FastAPI | SQLModel | React+shadcn | — | — | Alembic | pytest |

关键洞察（CONFIRMED）：**现有 FraudRadar 后端已经具备 Agent 5 所需的大部分「评分机制」**（见 §9），是复用第一优先级的来源；外部项目提供的是「架构思想」而非可直接 drop-in 的模块。

---

## 6. License Comparison

| 项目 | License | 复用许可 | 备注 |
|---|---|---|---|
| riskwren | Apache-2.0 | ✅ 可借鉴（保留 NOTICE/版权） | CONFIRMED |
| ai-hedge-fund | MIT | ✅ | CONFIRMED |
| recharts | MIT | ✅ | CONFIRMED（已是依赖） |
| sqlalchemy-continuum | BSD-3-Clause | ✅ | CONFIRMED |
| prov | MIT | ✅ | CONFIRMED |
| FinanceToolkit | MIT | ✅ | CONFIRMED |
| full-stack-template | MIT | ✅ | CONFIRMED |
| wai-kwan/enterprise-risk-management | Apache-2.0 | ✅ | CONFIRMED |
| mnds18/credit-risk-assistant | **无** | ❌ 禁止 | CONFIRMED |
| ciso-assistant-community | 强 copyleft（CCI/AGPL 系） | ⚠️ 引入前专项核实 | NOT VERIFIED |

---

## 7. Reusable Backend Components

**第一优先级 — 复用现有 FraudRadar（CONFIRMED，已读源码）：**
- 加权归一化：`backend/app/services/risk_engine/preferences.py::normalize_preferences`（权重和为 1、全零回退等权）。
- 评分主流程：`backend/app/services/risk_engine/scoring.py::score_signals`（分组/聚合/贡献/解释/缺失信号）。
- 风险分级：`backend/app/services/risk_engine/thresholds.py::classify_risk`。
- 证据覆盖：`backend/app/services/risk_engine/category_mapping.py::evidence_coverage`（available/missing/coverage 状态）。
- LLM 抽象与降级：`backend/app/shared/llm/deepseek.py`（`DeepSeekProvider`、`LLMServiceError` 状态码、超时/限流）+ `mock.py`（确定性 fallback）+ `api.py` 中 `/ai/report` 的 503 降级与「评分由引擎写入、LLM 不得覆盖」。
- 结构化输出校验：`backend/app/schemas/ai.py::AIReportContent`（`model_validator` 强制六维 section 齐全 + 尺寸上限）。

**外部范式（PROPOSED）：**
- riskwren config-as-data 评分 + 版本化评分方法（Phase 3/5）。
- ai-hedge-fund 版本化 LLM 契约 + 置信度分离（Phase 4/6）。

> ⚠️ 隔离要求（CONFIRMED）：现有 `scoring.py::CATEGORIES` 是 6 个**交易欺诈**维度（ip_reputation / network_anonymity / malicious_infrastructure / geographic_risk / transaction_behavior / account_characteristics）。任务书严禁改名复用。`corporate_risk_v1` 必须新建**独立的 Registry / Schema / 评分策略 / 测试**，仅复用「机制」，不复用「交易维度语义」。

---

## 8. Reusable Frontend Components

**现有（CONFIRMED，已读源码）：**
- 图表：Recharts 2.15.4（`frontend/src/pages/Dashboard.tsx` 已用 AreaChart；库自带 Radar/Bar/Line/Pie/ReferenceLine，Phase 7 全覆盖）。
- 权重 UI：`frontend/src/pages/RiskPreferences.tsx` 滑块偏好编辑模式（可改造为「六维权重百分比 + 总和 100% 校验 + Preview」）。
- 布局/组件：`Header`/`Sidebar`/`Panel` 样式体系、`shared/services/api.ts` fetch 封装、`shared/types/index.ts`。

> 差异（CONFIRMED）：现有偏好是 0–100 语义滑块再归一化，而 Agent 5 要求「权重显式百分比且和为 100% + Preview Assessment」。Phase 7 需新建 `CorporateRiskPreferences`，不改动现有交易偏好页。

---

## 9. Reusable Scoring Algorithms

- **现有加权贡献算法**（`scoring.py`）：`contribution = score × coefficient / Σcoefficient`，且用「跨因子取 max + 跨厂商去重」防重复计分（`normalization.py::aggregate_signals` 同思路）。**机制可复用，公式不能直接套**——任务书指定 `Corporate Risk Score = Σ(w_i × s_i)`，比现有「证据强度加权贡献」更简单、可解释性更强，因此 `corporate_risk_v1` 采用**规范直给的加权求和**，`w_i` 由用户显式百分比、和为 1（CONFIRMED 规范；实现 PROPOSED）。
- riskwren「评分即数据、永不求值」（PROPOSED，防注入/防越权改分）。
- FinanceToolkit Altman Z / Piotroski / 偿债覆盖率（PROPOSED，作为 Financial Risk 维度的确定性指标公式）。

---

## 10. Evidence Management Options

Agent 4 已提供结构化证据字段（`evidence_id/event_id/source_url/verification_status/source_reliability/published_at/verified_at/contradiction_group_id/verification_notes`）。方案对比：

| 方案 | 说明 | 结论 |
|---|---|---|
| 自建轻量 provenance 列 | 按 Agent4 字段建表，加 `derived_from` 溯源 | **推荐（PROPOSED）**，够用、零新依赖 |
| prov 库 W3C PROV 语义 | Entity/Activity/Agent/Derivation | 仅作 Schema 语义参考（PROPOSED） |
| riskwren evidence 状态机 | 证据生命周期 | 参考其状态枚举（CONFIRMED 存在） |

Evidence Confidence 独立计算（Phase 4）：基于 source_reliability + freshness + coverage + contradiction，输出 Verified/Unverified/Contradictory/Missing 四类 + human-review flags，**与风险分物理分离**。

---

## 11. Dashboard & Visualization Options

全部由现有 Recharts 满足（CONFIRMED）：
- 六维雷达 → `RadarChart`
- 贡献横向柱 → `BarChart`（layout vertical）
- 历史趋势 + 事件标记 → `LineChart` + `ReferenceLine`
- 证据置信度 → `PieChart` 或堆叠 `BarChart`
- 权重偏好 → 现有滑块模式改造
- AI 解释 → 现有 `AIReports` 卡片风格

**结论：不新增图表库**（满足任务书「不要重复安装其他图表库」）。

---

## 12. Recommended Base Project

**结论：不选择单一基础项目 Fork（CONFIRMED 依据 + PROPOSED 决策）。**

理由：
1. 无单一开源项目同时覆盖「六维加权企业风险 + 独立证据置信度 + Agent3/4 契约 + FastAPI/SQLAlchemy/React 同栈 + DeepSeek 解释降级」。
2. 最接近的 riskwren 是完整 GRC，Fork 会带入 ~90 文件、SSO/多租户/第三方模块与 2 轴风险登记模型，领域模型不符且 1★ 无维护承诺。
3. 现有 FraudRadar 已实现约七成的「评分机制」，正确路径是**隔离复用机制**，而非引入外来评分引擎。

**优先基础 = 现有 FraudRadar 后端（隔离复用的机制层）**；
**架构参考 = riskwren**（config-as-data 评分、版本化方法、共享评分用例）。

---

## 13. Recommended Supporting Projects（2–4 个）

| 项目 | 复用模块 | 用途 |
|---|---|---|
| recharts | Radar/Bar/Line/Pie/ReferenceLine | Phase 7 图表（已是依赖） |
| ai-hedge-fund | `llm/contract.py` 版本化契约、`scorecard` 置信度分离 | Phase 4/6 范式 |
| FinanceToolkit | Altman Z / Piotroski / 偿债覆盖率公式 | Phase 3 财务维度指标 |
| prov | W3C PROV 溯源语义 | Phase 4 证据溯源 Schema 参考 |

---

## 14. Reuse vs Rebuild Matrix

| 能力 | 复用来源 | 方式 | 结论 |
|---|---|---|---|
| 权重归一化（和为 1/回退等权） | 现有 `preferences.py` | 隔离复用机制 | CONFIRMED |
| 加权贡献/聚合/防重复计分 | 现有 `scoring.py`/`normalization.py` | 新 Registry + 新公式 `Σw_i s_i` | PROPOSED |
| 风险分级阈值 | 现有 `thresholds.py` | 独立 corporate 阈值，不共用交易阈值 | REQUIRES APPROVAL |
| 证据覆盖状态 | 现有 `evidence_coverage` | 扩展为独立置信引擎 | PROPOSED |
| LLM 抽象/降级/评分不可改 | 现有 `llm/*` + `ai.py` 报告 | 复用 provider 模式，新建 corporate schema | CONFIRMED |
| 结构化输出校验 | 现有 `AIReportContent` + ai-hedge-fund 契约 | 移植 | PROPOSED |
| 版本化评分/快照 | riskwren 范式 + 自建 append-only 表 | 重建（轻量） | PROPOSED |
| 六维雷达/贡献/趋势图表 | recharts | 直接复用 | CONFIRMED |
| 财务风险指标 | FinanceToolkit 公式 | 纯函数移植（不引入重依赖） | PROPOSED |
| 企业画像/财务/公告/监管数据接入 | 无现成 | 自建 Adapter + Mock | 需自建 |
| Agent3/4 输入契约 | 无现成 | 自建 Pydantic + Adapter + Mock | 需自建 |
| 权重变化 vs 风险变化隔离 | 无现成 | 自建（快照含 weight 快照 + change 归因） | 需自建 |

---

## 15. Proposed Agent 5 Architecture

沿用当前项目 **Standalone** 布局（CONFIRMED：根目录无 `pyproject.toml`/`apps`/`packages`，属 standalone，符合 `fastapi-rules` 检测）与「路由薄、逻辑入 service、模型入 models/schemas、依赖注入」分层。

```
backend/app/
  api/routes/
    corporate.py          # 新增 corporate 路由（薄，仅 Depends service）
    api.py                # 不动（transaction_fraud_v1）
  schemas/
    corporate.py          # 新增 corporate_risk_v1 输入/输出 schema
  models/
    corporate_entities.py # 新增 corporate ORM（Company/Assessment/AssessmentSnapshot/Evidence/Event）
    entities.py           # 不动
  services/
    corporate_risk/       # 新增：registry.py, scoring.py, confidence.py, history.py, adapters/, llm_explainer.py
    risk_engine/          # 不动（transaction_fraud_v1）
    llm/                  # 复用 provider 模式，新增 corporate prompt
frontend/src/
  pages/CorporateRisk/    # 新增 8 面板
  pages/*                 # 不动
```

隔离原则（REQUIRES APPROVAL，交由 Phase 2 固化）：corporate 与 transaction 各持 Registry/Schema/评分/测试，**只读共享** `preferences` 归一化、`classify_risk`、`llm provider` 等无状态工具（若共享需在 Phase 2 说明影响，等待批准，见任务书 Part 5）。

---

## 16. Risks & Technical Blockers

1. **无现成同题项目**（CONFIRMED）：六维企业风险 + 独立置信度无单一开源实现，需自建核心引擎。
2. **强 copyleft 依赖**（NOT VERIFIED）：若引入 ciso-assistant 等 GRC，须专项核实许可证，默认回避。
3. **现有公式差异**（CONFIRMED）：现有交易引擎为「证据强度加权贡献」，与任务书 `Σw_i s_i` 不同，必须新建 corporate 公式，不能直接复用。
4. **权重 vs 风险语义混淆**（PROPOSED 风险点）：历史快照必须同时存 `weight_snapshot`，趋势图区分「评分变化」与「权重变化」，否则违反任务书硬约束。
5. **LLM 越权改分**（CONFIRMED 已有防护，需在 corporate 复刻）：现有 `test_llm.py::test_model_cannot_supply_official_score_field` 已保证，corporate 需等价测试。
6. **阈值未定**（REQUIRES APPROVAL）：任务书明确「不得擅自编造事件严重度映射与 Risk Level 阈值」，Phase 3 前需团队确认阈值表。
7. **外部项目维护风险**：riskwren(1★)、wai-kwan(4★) 单维护者，仅借鉴范式、不依赖其运行。

---

## 17. Phase 2 Implementation Plan（概要，待批准后细化）

1. 固化 `corporate_risk_v1` 独立包结构（schemas/models/services/routes/tests 各一），确认共享工具边界（REQUIRES APPROVAL）。
2. Pydantic 输入 Schema：Agent3 `RiskEvent`、Agent4 `Evidence`、`CompanyProfile`/`FinancialData`/`Announcement`/`Industry`/`RegulatoryRecord`，缺失字段显式 `unavailable`。
3. Adapter 层：`EventAdapter`/`EvidenceAdapter`/`DataSourceAdapter` + 数据归一化 + Validation Layer。
4. Mock Dataset + Fixtures（模拟 Agent3/4 与外部源，保留真实接口契约）。
5. API 接口 + OpenAPI + Agent3/4 Integration Contract 文档。
6. PostgreSQL 建表（`create_all` 起步，沿用现有模式）。

---

## 18. 阶段总结

- 当前阶段：**Phase 1**
- 总阶段数：**8**
- Phase 1 完成情况：✅ 完成（9 个深入候选 + 4 个话题级候选，License 逐一核实，源码级复用清单，组合选型结论已给出）。
- Phase 2 是否可以开始：**可以**，但有两个前置决策需你确认（见下）。

**尚待你确认的决策：**
1. **Risk Level 阈值 + 事件严重度映射**：任务书要求「不得擅自编造」，Phase 3 前需要团队给定阈值表与映射（REQUIRES APPROVAL）。
2. **共享工具边界**：corporate 与 transaction 之间只读共享 `preferences/thresholds/llm provider` 等无状态工具是否可接受，还是要求 corporate 完全复制一份（任务书 Part 5 要求改动共享文件先报批，需你明确）。
3. **选型方向确认**：「不 Fork 单一基础项目，以现有 FraudRadar 机制隔离复用 + riskwren/ai-hedge-fund/FinanceToolkit/prov 范式 + Recharts 图表」这一组合方案是否批准（REQUIRES APPROVAL）。

收到你的确认后，进入 Phase 2。
