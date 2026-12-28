# Skills Guide — CURisk Agent 6 Module 01–03

**Date:** 2026-12-27
**Purpose:** define which installed Claude Code skills to use for Module 01–03 work, in what order, with which CURisk-specific rules, without duplicating work. Companion audit: `SKILLS_AUDIT.md`.

## 1. Installed skills and capability map

Legend: **来源** 项目级 = `.claude/skills`（多数符号链接到 `.agents/skills`）/ 插件级 = superpowers plugin / 个人级 = `~/.claude/skills` 或 `~/.agents/skills` / 内置 = Claude Code Skill 工具内置。**调用方式** 为 Skill 工具中的名称；项目技能中的新技能在下次会话/重载后出现，在此之前可直接读取对应 `SKILL.md` 执行。

| Skill | 来源 | 核心能力（按实际文件） | 适用模块 | 适用阶段 | 调用方式 | 是否保留 | 原因 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| codebase-explorer | 项目级（`.claude/skills` → `.agents/skills`） | 358 行；原型识别、I/O 边界、垂直切片、smell/风险画像、文档模板（`references/` 3 份） | 01/02/03 | Research | `codebase-explorer` | 保留（默认） | 最适合快速读懂 CURisk 现有模块；纯只读、无需额外工具 |
| dev-dude | 项目级（symlink 到 `.agents/skills/dev-dude`，含 agents/policies/references/skills） | 可恢复的 agent swarm 编排器（`arch/where`、`feature/write` 等），带策略/交接/哈希门禁 | 01/02/03 | Research/Design/Implementation/Validation（整条流水线） | `dev-dude` | 补充（仅大型任务，可选） | 需完整 handoff/policy 流程；重量级，小/中型改动不建议引入 |
| dev-dude-architecture | 项目级（dev-dude 内部 stage） | 仅作 dev-dude 控制器的架构调查/设计/批评 stage 加载器（30 行，需 handoff+policy snapshot） | 01/02/03 | Architecture（仅 dev-dude 内） | `dev-dude-architecture` | 保留但不单独调用 | 不能独立运行；只有走 dev-dude 时才由控制器派发 |
| dev-dude-feature-design | 项目级（dev-dude 内部 stage） | 特性调查、可信资料研究、设计选项/批评/用户选择 | 01/02/03 | Design（仅 dev-dude 内） | `dev-dude-feature-design` | 同上 | 与超能力 `brainstorming`/`writing-plans` 二选一 |
| dev-dude-feature-implementation | 项目级（dev-dude 内部 stage） | 基于已批准设计的实现澄清/计划/生产改动/强制配对测试 | 01/02/03 | Implementation（仅 dev-dude 内） | `dev-dude-feature-implementation` | 同上 | 与 TDD 同时使用时只作为 stage 流程，不重复写测试要求 |
| dev-dude-validation | 项目级（dev-dude 内部 stage） | 项目检查、语义验证、最终 validator 决策、限定范围修复 | 01/02/03 | Review/Validation（仅 dev-dude 内） | `dev-dude-validation` | 同上 | 仅 dev-dude 流程；普通 Flow 用 verification-before-completion |
| fastapi-rules | 项目级（真实目录 `.claude/skills/fastapi-rules`） | 198 行；布局识别、routes/services/models/utils/agents 规则（薄 route、服务层、SQLAlchemy 2 `Mapped` 等） | 01/02/03 | Implementation/Review | `fastapi-rules` | 保留（原则参考） | CURisk 实际路径（`backend/app/agents/agent6/...`）偏离通用 Path Map，取其分层原则而非硬套路径 |
| fastapi-architect | 项目级（真实目录） | 56 行；调用 fastapi-rules 做架构审计并按固定格式报告 | 01/02/03 | Review | `fastapi-architect` | 保留 | 与 fastapi-rules 配套；只做审计，不替代业务/数值测试 |
| uw-help / uw-start / uw-scan / uw-analyze / uw-analyze-*（12 个层/测试分析）/ uw-graph / uw-grill / uw-grill-layer / uw-plan / uw-build / uw-build-layer / uw-verify / uw-complete / uw-dashboard / uw-publish / uw-refresh | 项目级（symlink 到 `.agents/skills/uw-*`） | Unwind 逆向工程/重建流水线：架构扫描、分层文档（`docs/unwind/**`）、覆盖率校验、业务逻辑 grilling、重建计划、构建、仪表盘/发布。多个技能需 "installed Unwind plugin/core helper" 才能执行确定性步骤 | 01/02/03（仅当需要全量重建文档） | Research/Architecture（逆向重建） | `uw-help`, `uw-start`, `uw-scan`, `uw-analyze`, `uw-analyze-*`, `uw-verify` … | 补充（可选，默认不使用） | 当前环境未发现安装的 Unwind 插件/core helper（见审计），确定性扫描/验证 script 可能不可用；且它是“重建整库”工作流，与 Module 01–03 迭代式功能开发不匹配 |
| superpowers:brainstorming | 插件级（superpowers 7.0.2） | 写代码前的设计探索/方案选择/设计文档门禁 | 01/02/03 | Design | `superpowers:brainstorming` | 补充（设计不明确时） | 与 dev-dude-feature-design 二选一，不叠加 |
| superpowers:writing-plans | 插件级 | 把规格拆成可执行计划（含任务/测试/步骤） | 01/02/03 | Design/Planning | `superpowers:writing-plans` | 补充（多步任务） | 简单任务直接 TDD 即可 |
| superpowers:executing-plans | 插件级 | 在当前会话按计划逐任务执行 | 01/02/03 | Implementation | `superpowers:executing-plans` | 补充 | 与 subagent-driven-development 二选一 |
| superpowers:subagent-driven-development | 插件级 | 计划任务分派子代理+逐任务审查 | 01/02/03 | Implementation | `superpowers:subagent-driven-development` | 补充（大计划） | 小任务开销过大 |
| superpowers:test-driven-development | 插件级 | 铁律：先写失败测试→验证红→最小实现→验证绿→重构；每个行为有测试，完成前跑全量 | 01/02/03 | Implementation/Testing | `superpowers:test-driven-development` | **必须** | 保证数值/API/回归可信 |
| superpowers:systematic-debugging | 插件级 | 根因调查→模式分析→假设验证→修复 四阶段 | 01/02/03 | Debugging | `superpowers:systematic-debugging` | 必须（遇到 bug/失败时） | 防止猜测修补 |
| superpowers:verification-before-completion | 插件级 | 声明完成前必须运行验证命令并检查输出证据 | 01/02/03 | Review/Completion | `superpowers:verification-before-completion` | **必须** | 统一报告测试/构建结果，防虚报 |
| superpowers:requesting-code-review | 插件级 | 完成/合并前请求代码审查 | 01/02/03 | Review | `superpowers:requesting-code-review` | 补充（功能完成后） | 与内置 `code-review` 二选一或先后者再前者仅当需要额外视角 |
| superpowers:receiving-code-review | 插件级 | 对审查意见做技术核实后处理，不盲从 | 01/02/03 | Review | `superpowers:receiving-code-review` | 补充 | 有外部审查意见时 |
| superpowers:dispatching-parallel-agents | 插件级 | 多个互不依赖任务并行分派 | 01/02/03 | Implementation/Research | `superpowers:dispatching-parallel-agents` | 补充（仅独立子任务） | 注意本环境系统约束：默认不主动使用 Agent，除非用户/规范要求；本 Skill 仅作流程参考 |
| superpowers:using-git-worktrees / finishing-a-development-branch | 插件级 | 工作树隔离、分支收尾 | 01/02/03 | Setup/Finish | 对应名称 | 不使用 | 当前项目目录不是 Git 仓库（审计确认），不可依赖 git worktree/分支流程 |
| superpowers:using-superpowers | 插件级 | 会话开始时的 Skill 使用总则 | all | Meta | `superpowers:using-superpowers` | 保留 | 已作为会话规范加载 |
| superpowers:writing-skills | 插件级 | 如何编写/测试 Skill（TDD for skills、frontmatter/目录） | — | Meta（维护 Skills） | `superpowers:writing-skills` | 保留 | 修改 Skills 时参考 |
| superpowers:diagnosing-superpowers | 插件级 | 诊断 superpowers 会话问题 | — | Meta | `superpowers:diagnosing-superpowers` | 不使用 | 与业务开发无关 |
| cheatsheet-generator | 个人级（`~/.claude/skills`，也在 `~/.agents/skills`） | 生成 LaTeX 考试速查表 | — | — | `cheatsheet-generator` | 不使用 | 与 Agent 6 开发无关 |
| find-skills | 个人级（同） | 发现/安装外部 skills | — | Meta | `find-skills` | 不使用（本阶段） | 本阶段禁止安装依赖/未授权 skill；需要新 skill 时由用户批准 |
| dataviz | 内置 bundled（Temp bundled-skills/.../dataviz，含 references+scripts） | 图表设计/配色/交互规范与调色板校验脚本 | 01/02/03 | Design/UI Review | `dataviz` | 保留（涉及图表时） | 关系图/贡献条形图/敏感性图等可视化时按规范执行；不引入新 UI 框架 |
| code-review | 内置（Skill 工具提供，无项目文件） | 审查当前 diff/变更并报告问题 | 01/02/03 | Review | `code-review` | 保留 | 本目录非 git 仓库，审查时需提供变更文件清单/上下文 |
| simplify | 内置 | 对变更代码做质量/简化复用清理（不改变行为） | 01/02/03 | Review/Refactor | `simplify` | 补充 | 仅对较大实现改动，小改动可跳过 |
| security-review | 内置 | 安全审查（权限、输入、数据暴露） | 01/02/03 | Review | `security-review` | 补充（API/数据变更时） | 与既有平台级 auth 缺口（INT-15）区分：不自行扩大授权修改鉴权体系 |
| workflow-authoring | 内置 | 编写 Claude Code 工作流脚本 | — | Meta | `workflow-authoring` | 不使用 | 本阶段不编写 workflow |
| update-config / keybindings-help / fewer-permission-prompts / loop / claude-api / run / init | 内置 | 配置/快捷键/权限提示/循环/Claude API 参考/运行应用/初始化 | — | Tooling | 对应名称 | 按需（run 可用于启动应用；其余默认不使用） | 与 Module 01–03 领域能力无关；`run` 在需要启动前端/后端验证时可用 |

> 说明：内置 skill 由 Claude Code Skill 工具提供，未在项目/个人 Skills 目录找到独立文件；调用名称以当前会话 Skill 列表为准（`code-review`, `simplify`, `security-review`, `workflow-authoring`, `update-config`, `keybindings-help`, `fewer-permission-prompts`, `loop`, `claude-api`, `run`, `init`, `dataviz` 等）。个人 `~/.agents/skills` 中的 `frontend-design`、`design-mobile-apps`、`jimeng-drama` 当前会话 Skill 列表未暴露，不能按名称直接调用。

## 2. 四个新增项目 Skills

| Skill | 路径 | 用途 | 何时读/调用 |
| --- | --- | --- | --- |
| `opensource-reverse-engineering` | `.claude/skills/opensource-reverse-engineering/SKILL.md` | 外部开源项目真实源码阅读、许可证/维护核实、兼容性评估、REUSE/ADAPT/REBUILD/SKIP 分类和 CURisk 映射 | 任务考虑引入/参考外部项目或算法时（OpenCTI、DFIR-IRIS、NetworkX、Riskfolio-Lib 等） |
| `enterprise-impact-modeling` | `.claude/skills/enterprise-impact-modeling/SKILL.md` | 企业风险影响量化、贡献度/边际影响/分解、多因素聚合、缺失数据与置信度、可解释性规则 | 设计/实现/审查 Module 02 计算，或 Module 03 消费/展示这些计算时 |
| `scenario-simulation-engine` | `.claude/skills/scenario-simulation-engine/SKILL.md` | 情景构建、单/多事件模拟、敞口冲击、关系网络路径权重、Base/Best/Worst/Custom 压力测试、敏感性、对比、What-if 及运行历史 | 设计/实现/审查 Module 03 情景功能时 |
| `agent6-api-contracts` | `.claude/skills/agent6-api-contracts/SKILL.md` | Agent 6 API/数据契约边界、additive 兼容、错误码、模块授权、前后端类型一致、DB/部署回滚注意 | 任何新增/修改 Agent 6 endpoint、schema、model、前端类型或跨模块调用之前 |

每个 Skill 均包含：Trigger、When to Use / Not to Use、Required Workflow、Source Inspection Requirements、Implementation Rules、Validation Requirements、Output Format、Scope and Safety Boundaries。内容为可执行工作规范，不复制其他 Skill 的整段内容，只引用/组合其工作方式（如 TDD、verification）。

## 3. 推荐调用顺序

### Module 01 — Relationship & Exposure

1. **Research/现状**：`codebase-explorer` 阅读 Module 01 现有 services/core/models/frontend/tests；若考虑引入外部能力，再调用 `opensource-reverse-engineering`（如 OpenCTI/DFIR-IRIS/NetworkX 评估）。
2. **契约设计**：`agent6-api-contracts` 定义关系模型/CRUD/图谱/暴露网络 additive API 与模块边界。
3. **领域规则（仅当涉及敞口/网络权重聚合）**：`enterprise-impact-modeling`。
4. **实现**：`test-driven-development`（先写失败回归/单元测试）→ 参考 `fastapi-rules`（薄 route/服务层/SQLAlchemy 2）→ 若走 DevDude 流水线则 `dev-dude` 负责各 stage（不另行单独调用 stage）。
5. **可视化**：新增/修改关系图或暴露网络图时使用 `dataviz` 规范。
6. **收尾**：`verification-before-completion` 实跑测试/tsc/build/E2E；`code-review`（可按需再加 `simplify` / `security-review`；需要额外审查时 `superpowers:requesting-code-review`）。

### Module 02 — Impact Assessment

1. **Research/现状**：`codebase-explorer` 阅读 `core.exposure_context`、`impact.py`、Module 01 输出及已有测试。
2. **外部算法研究**：`opensource-reverse-engineering`（Riskfolio-Lib 真实源码/许可证/迁移边界；明确不套用组合优化）。
3. **领域建模（核心）**：`enterprise-impact-modeling` — 公式、数据来源、缺失/置信度、非因果声明、分解口径。
4. **契约设计**：`agent6-api-contracts`（risk-contribution API、additive 字段、前后端类型）。
5. **实现**：`test-driven-development` → `fastapi-rules` → `dataviz`（贡献度图/条形图）。
6. **收尾**：`verification-before-completion` → `code-review`（/ `simplify` / `security-review` 按需）。

### Module 03 — Exposure Scenarios

1. **Research/现状**：`codebase-explorer` 阅读 `scenarios.py`、Module 01/02 消费点、现有 scenario 页面/测试。
2. **领域建模（核心）**：`scenario-simulation-engine`（输入/假设/输出分层、网络加权、压力/敏感性/对比、持久化与运行历史）；必要时 `opensource-reverse-engineering` 评估外部情景分析项目（不符合则 SKIP）；引用 `enterprise-impact-modeling` 以确保复用 Module 02 贡献分解。
3. **契约设计**：`agent6-api-contracts`（情景扩展字段、PATCH/duplicate/run/runs/stress/sensitivity/compare API、类型）。
4. **实现**：`test-driven-development` → `scenario-simulation-engine` → `fastapi-rules` → `dataviz`（压力/敏感性/对比图表）。
5. **收尾**：`verification-before-completion` → `code-review` / `simplify` / `security-review`；`superpowers:requesting-code-review` 可选。

### 横切规则

- 任何 bug/测试失败：先 `superpowers:systematic-debugging`。
- 需求或设计需要选型：`superpowers:brainstorming`（与 dev-dude-feature-design 二选一）→ `superpowers:writing-plans`；大计划可用 `superpowers:subagent-driven-development` 或 `executing-plans`（二选一）。
- 修改/新增 Skills：参考 `superpowers:writing-skills`。

## 4. 组合与避免重复调用

| 组合 | 结论 |
| --- | --- |
| `codebase-explorer` + `uw-analyze` + `dev-dude-architecture` | 三者都做“理解代码库”。默认只用 `codebase-explorer`；`uw-analyze` 仅在明确要求生成 Unwind 重建文档且 Unwind 插件/core 可用时使用；`dev-dude-architecture` 仅通过 `dev-dude` 控制器 stage 调用。同一任务不要三者叠加。 |
| `uw-scan` + `uw-analyze-*` + `opensource-reverse-engineering` | `uw-*` 面向本项目全库逆向/重建文档；`opensource-reverse-engineering` 面向外部开源仓库筛选/许可/源码映射。对象不同，不互相替代；外部项目通常无需 `uw-scan` 全量重建。 |
| `dev-dude-feature-design` + `dev-dude-feature-implementation` | 仅在 `dev-dude` 流水线中按顺序由控制器派发；与 superpowers `brainstorming`/`writing-plans`/`executing-plans` 二选一，不要混用两套流程。 |
| `fastapi-rules` + `fastapi-architect` | 互补：rules 是规范，architect 是按其审计的清单与报告。先加载 rules（一次），再用 architect 审计；不要重复做两次相同扫描；CURisk 实际目录结构不等于通用 Path Map，审计时应按实际架构解释。 |
| `test-driven-development` + `dev-dude-validation` + `verification-before-completion` | TDD 在实现阶段写“先失败后通过”的测试；`dev-dude-validation` 只在 DevDude 流水线收尾使用；`verification-before-completion` 是所有任务完成前必须的证据闸门（实跑命令并核对输出）。三者可共存但不要用文档流程替代真实测试运行。 |
| `code-review` + `simplify` + `security-review` | 三个视角：正确性/缺陷审查、质量简化、安全审查。实质性代码/API 变更可依次执行；文档/文案类小改动可跳过；不要用它们替代 TDD/verification。 |
| `dataviz` | 只涉及图表/可视化时使用；与 `fastapi-rules`/领域 skills 不重复。 |

### 能力缺口（由四个新 Skills 填补）

- 现有 skills 没有 CURisk 开源许可证/真实源码→Agent 6 映射规范 → **opensource-reverse-engineering**。
- 现有 skills 没有企业风险影响/贡献分解的领域约束（防止组合风险公式误用、虚构数据、概念混淆）→ **enterprise-impact-modeling**。
- 现有 skills 没有情景/压力/敏感性/对比规则与确定性与假设标注规范 → **scenario-simulation-engine**。
- 现有 skills 没有 Agent 6 模块授权边界、additive 契约和前后端类型一致性规范 → **agent6-api-contracts**。

## 5. 如何在 Claude Code 中正式调用

- 通过 **Skill 工具**按准确名称调用（名称见上表“调用方式”列）：
  - 项目 skill：`codebase-explorer`、`fastapi-rules`、`fastapi-architect`、`dev-dude`、`uw-*`；本次新增：`opensource-reverse-engineering`、`enterprise-impact-modeling`、`scenario-simulation-engine`、`agent6-api-contracts`。
  - 插件 skill：使用 `superpowers:<name>`（例如 `superpowers:test-driven-development`、`superpowers:verification-before-completion`、`superpowers:systematic-debugging`、`superpowers:requesting-code-review`）。
  - 内置 skill：`dataviz`、`code-review`、`simplify`、`security-review`、`run` 等。
- 本会话的 Skill 注册表在创建文件后已识别四个新 Skill（当前会话 Skill 列表已出现 `opensource-reverse-engineering`、`enterprise-impact-modeling`、`scenario-simulation-engine`、`agent6-api-contracts`，可通过 Skill 工具按名称调用）。若在其他环境/旧会话中未出现，请重载 Claude Code 或直接读取 `.claude/skills/<name>/SKILL.md` 并按内容执行；未实际通过 Skill 工具调用时不要在报告中声称已调用。
- 每次任务只调用为解决当前问题真正需要的 skills；调用后按 skill 的 workflow/output format 执行并把结果写入对应报告。
- 无法按名称调用的（例如当前未暴露的 `~/.agents/skills/frontend-design`）不得虚构调用；只能说明其存在于个人目录但本会话不可调用。

## 6. 开发完成后的验证与报告规范

每个 Module 开发任务结束前：

1. **遵循 `verification-before-completion`**：实际运行并核对：
   - 后端新增/相关测试 + 全量 `pytest -q`（记录历史基线 2 个失败是否存在，不能归因于本次）；
   - `npx tsc --noEmit`、`npm run build`；
   - 受影响页面 Playwright E2E、i18n 检查；
   - 若涉及 DB：只使用临时/一次性 DB（verify 副本或 pytest 临时 DB），生产数据库 hash 不变，清理临时 DB/服务。
2. **报告固定字段**：
   - Scope compliance（只改授权模块；未改 Agent 1–5/Module 04–07/Orchestrator/Main Dashboard/Shared/`transaction_fraud_v1`/`.env`；未装依赖；生产 DB 未变）；
   - Implementation / API / DB / Frontend / i18n changes；
   - Tests（命令 + 实际数字，区分历史基线失败）；
   - Open-source attribution（若使用）与 limitations / remaining issues；
   - 新 Skills 引用情况（实际使用了哪些、如何遵循；未正式调用的不要声称调用）。
3. **文档**：按任务要求将模块报告写入 `docs/agent6/modules_01_03_optimization/`（或指定目录），不覆盖已有历史文档。
4. **停止条件**：完成当前授权任务后停止；未经明确批准不要自动进入下一 Wave 或扩大模块范围。
