# Skills Audit — CURisk Agent 6 (Modules 01–03 preparation)

- **审计日期:** 2026-12-27
- **检查范围:** `.claude/skills`、`.agents/skills`、`~/.claude/skills`、`~/.agents/skills`、superpowers 插件缓存（7.0.2 / 7.1.0）、bundled `dataviz`、当前会话 Skill 工具列表。
- **约束:** 只检查与新增 Skills/文档；未修改任何现有 Skill、业务代码、`.env`、依赖或生产数据。

## 1. 实际存在的 Skills

### 1.1 项目级 `.claude/skills`（实际目录/符号链接）

- 真实目录：`fastapi-architect`、`fastapi-rules`。
- 符号链接到 `.agents/skills`：`codebase-explorer`、`dev-dude`（含 agents/policies/references/skills，实际文件在 `.agents/skills/dev-dude`）、`dev-dude-architecture`、`dev-dude-feature-design`、`dev-dude-feature-implementation`、`dev-dude-validation`、`uw-*`（25 个：`uw-help`, `uw-start`, `uw-scan`, `uw-analyze`, 12 个 `uw-analyze-*`, `uw-graph`, `uw-grill`, `uw-grill-layer`, `uw-plan`, `uw-build`, `uw-build-layer`, `uw-verify`, `uw-complete`, `uw-dashboard`, `uw-publish`, `uw-refresh`）。
- 本次新增（真实目录）：`opensource-reverse-engineering`、`enterprise-impact-modeling`、`scenario-simulation-engine`、`agent6-api-contracts`。

### 1.2 Superpowers 插件级

- 位置 1：`~/.claude/plugins/cache/claude-plugins-official/superpowers/7.0.2/skills`（15 个：brainstorming, diagnosing-superpowers, dispatching-parallel-agents, executing-plans, finishing-a-development-branch, receiving-code-review, requesting-code-review, subagent-driven-development, systematic-debugging, test-driven-development, using-git-worktrees, using-superpowers, verification-before-completion, writing-plans, writing-skills）。
- 位置 2：`~/.claude/plugins/cache/superpowers-marketplace/superpowers/7.1.0/skills`（同 15 个，行数略更新）。
- 当前会话 Skill 工具可调用为 `superpowers:*`。

### 1.3 个人级

- `~/.claude/skills`：`cheatsheet-generator`、`find-skills`（均在当前 Skill 列表）。
- `~/.agents/skills`：`cheatsheet-generator`、`find-skills`、`design-mobile-apps`、`frontend-design`、`jimeng-drama`；其中后三个**不在当前 Skill 工具列表**，本会话不能按名称正式调用。

### 1.4 Bundled / 内置（由 Claude Code 提供）

- `dataviz`：bundled 目录（Temp bundled-skills/.../dataviz，含 `references/`、`scripts/`；通过 Skill 工具可调用）。
- 内置（无项目文件，Skill 工具提供）：`cheatsheet-generator`、`find-skills`、`code-review`、`simplify`、`security-review`、`workflow-authoring`、`update-config`、`keybindings-help`、`fewer-permission-prompts`、`loop`、`claude-api`、`run`、`init`。

## 2. 不存在或无法调用的 Skills

| Skill | 状态 | 说明 |
| --- | --- | --- |
| React Architect | **不存在** | 未在项目/个人/插件/bundled 目录或 Skill 列表中找到 |
| React Rules | **不存在** | 同上 |
| Frontend Design | 文件存在但**当前不可调用** | `~/.agents/skills/frontend-design` 存在（71 行，视觉设计指导），但当前 Skill 工具列表未暴露该名称；不能声称已可通过 Skill 调用。项目级无同名 Skill |
| Backend Guide | **不存在** | 未找到 |
| impact-alert-analysis | **不存在** | 未找到 |
| Unwind 核心插件/core helper | **未发现** | `.agents/skills/uw-*` 存在，但技能正文要求加载已安装 Unwind plugin 的 core helper；在项目、`~/.claude` 下未找到 `unwind` 插件/核心包（`find` 无结果）。确定性 scan/verify/coverage 步骤可能无法运行，只能作为流程参考或需要先安装插件；本次不安装 |
| Git 相关 skills（using-git-worktrees / finishing-a-development-branch） | 存在但**不适用** | 项目目录不是 Git 仓库（`git status` → not a git repository），不能依赖 worktree/branch 流程；`git diff` 验收不可用，改用文件清单与路径检查 |

## 3. 实际内容盘点要点（按文件，而非名称）

- `codebase-explorer`：358 行 + references 3 份（advanced-techniques, documentation-templates, smell-catalog）；四阶段纵向切片、I/O 边界、smell 检测、风险画像；输出模板（快速评估/架构/新手上手等）。
- `fastapi-rules`：198 行；Step 0 布局检测（Monorepo/Standalone）、Path Map、Route/Service/Model/Utils/Agent 规则。`fastapi-architect` 56 行，调用 `fastapi-rules` 做审计并输出固定报告。CURisk 实际结构（`backend/app/agents/agent6/...` + `frontend/src/agents/agent6/...`）不符合其通用 standalone `src/{project}` 路径，但分层原则适用。
- `dev-dude`：114 行编排器，agents/（9 个角色文件）、policies/（bootstrap/commands/handoff/install/manifest/metadata/models/orchestration 等 YAML）、references/、skills/；四个 `dev-dude-*` 均为 30 行 stage loader（版本 1.1.4，需 policy handoff/digest/root 校验；不能单独运行）。
- `uw-*`：各 85–421 行；面向“逆向现有代码→生成 `docs/unwind/**` 分层文档→覆盖率/gap→grill→重建计划→build→dashboard/publish”的完整重建流水线；多个技能含 `allowed-tools` 限制且要求 Unwind core；不是为增量功能开发设计的。
- superpowers：`brainstorming` 316 行、`writing-plans` 204、`executing-plans` 323、`subagent-driven-development` 339、`test-driven-development` 330（Iron Law/红绿重构）、`systematic-debugging` 283、`verification-before-completion` 120（证据闸门）、`requesting-code-review` 95、`receiving-code-review` 205、`writing-skills` 399（技能编写 TDD/格式/目录）、`dispatching-parallel-agents` 167 等。
- 个人 `cheatsheet-generator` 339 行（LaTeX 考试速查表，无业务关联）；`find-skills` 141 行（发现/安装外部 skills；本阶段禁止安装）。
- bundled `dataviz`：含选型/颜色/标记/交互/反模式/palette 参考与 `scripts/validate_palette.js`。
- 内置通用 skills 的具体文件不在项目/个人目录，按当前会话 Skill 列表可用名称记录；不对其内容做超出系统说明的推断。

## 4. 重复能力 / 互补能力 / 缺口

### 4.1 重复/重叠

1. **代码库理解重叠**：`codebase-explorer`（轻量、只读、纵向切片）≈ `uw-scan`+`uw-analyze-*`（重型、输出 docs/unwind 重建文档、需 core）≈ `dev-dude-architecture`（DevDude stage，需 controller handoff）。→ 默认用 `codebase-explorer`；不要在同一任务叠加三种。
2. **设计/计划流程重叠**：`superpowers:brainstorming` ≈ `superpowers:writing-plans`（顺序）与 `dev-dude-feature-design`（DevDude 内专题）；`superpowers:executing-plans` ≈ `superpowers:subagent-driven-development` ≈ `dev-dude-feature-implementation` 的部分实现流程。→ 每个任务只选一条流程（轻量 Superpowers 或 DevDude），不要混用。
3. **验证/测试重叠**：`superpowers:test-driven-development`（实现期红绿）、`dev-dude-validation`（DevDude 收尾 validator）、`verification-before-completion`（所有任务完成前实跑证据）、`superpowers:requesting-code-review`/内置 `code-review`（审查）。→ 职责不同：TDD 写测试；verification-before-completion 为强制收尾闸门；dev-dude-validation 仅 DevDude；code-review 只审查变更。
4. **审查三件套**：`code-review`（缺陷/正确性）、`simplify`（简化质量）、`security-review`（安全）有交叉但不是重复；可按改动类型选用。
5. **FastAPI**：`fastapi-architect` 与 `fastapi-rules` 是“审计器 vs 规则源”，互补且 architect 显式要求先加载 rules；只需一次 rules 加载。
6. **Skills 发现**：`find-skills` 与项目已有 skills 无功能重叠；本阶段禁止安装新 skills，未使用。

### 4.2 互补组合

- `codebase-explorer`（现状）→ `opensource-reverse-engineering`（外部能力评估）→ `agent6-api-contracts`（契约）→ `enterprise-impact-modeling`（Module 02/01 计算规则）→ `scenario-simulation-engine`（Module 03 模拟）→ `test-driven-development` → `fastapi-rules`/`fastapi-architect` → `dataviz`（可视化）→ `verification-before-completion` → `code-review`/`simplify`/`security-review`。
- `superpowers:systematic-debugging` 仅在 bug/失败时触发；`superpowers:writing-skills` 仅在维护 skills 时。

### 4.3 能力缺口（由四个新 Skills 填补）

| 缺口 | 新 Skill |
| --- | --- |
| 外部 OSS 源码级核查、许可证（OpenCTI CE/EE、IRIS LGPL/AGPL、Riskfolio BSD-3）、维护状态、技术兼容性与 REUSE/ADAPT/REBUILD/SKIP 映射到 Agent 6 | `opensource-reverse-engineering` |
| 企业影响/风险贡献建模领域规则：区分 Risk Score/Impact/Exposure/Confidence、不乱套组合风险公式、不编造数据、可解释/确定性/可测试、LLM 不覆盖计算 | `enterprise-impact-modeling` |
| 情景仿真领域规则：输入/假设/输出分层、确定性模拟、网络权重、压力/敏感性/对比、运行历史与真实记录隔离、不虚构传播概率、复用 Module 01/02 | `scenario-simulation-engine` |
| Agent 6 API 契约与模块边界：Module 01–03 授权、04–07 只读、Agent 1–5/Orchestrator/Main Dashboard/frozen contract 禁止修改、additive 兼容、错误码、前后端类型与 i18n 一致、DB 部署/回滚说明 | `agent6-api-contracts` |

## 5. 最终保留方案

- **默认核心链（Module 01–03）：** `codebase-explorer` →（外部评估时）`opensource-reverse-engineering` →（契约）`agent6-api-contracts` →（领域）`enterprise-impact-modeling` / `scenario-simulation-engine` → `test-driven-development` →（按需 `fastapi-rules`/`fastapi-architect`、`dataviz`）→ `verification-before-completion` →（按需 `code-review`/`simplify`/`security-review`、`superpowers:requesting-code-review`）。
- **条件使用：** `superpowers:brainstorming`/`writing-plans`/`executing-plans`/`subagent-driven-development`（设计或大任务）、`superpowers:systematic-debugging`（bug）、`superpowers:receiving-code-review`（收到外部意见）。
- **保留但默认不使用：** 全部 `uw-*`（缺 Unwind core 且属重建流水线）、`dev-dude-*` stages（仅经 dev-dude 控制器）、`cheatsheet-generator`、`find-skills`、git 相关 superpowers（非 Git 仓库）、workflow/配置类内置（与业务无关）。
- **不可用/不存在：** React Architect、React Rules、Backend Guide、impact-alert-analysis（不存在）；Frontend Design（个人 `.agents` 有文件但本会话 Skill 列表未暴露，不可正式调用）；Unwind core helper 未安装。
- 详细矩阵与调用顺序见 `SKILLS_GUIDE.md`。

## 6. 新建文件

| 路径 | 说明 |
| --- | --- |
| `.claude/skills/opensource-reverse-engineering/SKILL.md` | 新增 CURisk Skill |
| `.claude/skills/enterprise-impact-modeling/SKILL.md` | 新增 CURisk Skill |
| `.claude/skills/scenario-simulation-engine/SKILL.md` | 新增 CURisk Skill |
| `.claude/skills/agent6-api-contracts/SKILL.md` | 新增 CURisk Skill |
| `docs/agent6/modules_01_03_optimization/SKILLS_GUIDE.md` | 能力映射、调用顺序与规范 |
| `docs/agent6/modules_01_03_optimization/SKILLS_AUDIT.md` | 本审计报告 |

未修改任何既有 Skill、业务代码、配置、测试、`.env`、依赖或数据库；未运行 Wave 2A/2B/2C 开发。临时盘点脚本仅置于 Temp（`skills_inventory.py`, `skills_inventory_out.txt`）。

## 7. 未完成事项 / 后续

- 四个新 Skill 已被本会话运行环境动态发现（当前 Skill 工具列表已列出 `opensource-reverse-engineering`、`enterprise-impact-modeling`、`scenario-simulation-engine`、`agent6-api-contracts`）；本阶段只验证了文件结构与内容（frontmatter、必需章节、触发描述、边界）通过静态检查，未进行真实 subagent 压力测试（受本阶段“不执行业务开发”范围约束，且本次未通过 Skill 工具正式调用新 Skill）。旧会话/其他环境若未刷新注册表，重载 Claude Code 即可。
- Frontend Design 虽在个人 `~/.agents/skills` 有文件但当前未暴露；如需在 CURisk 使用，需要在会话/插件层面启用或经批准复制/引用（本阶段未做）。
- Unwind 插件/core 未安装；若后续需要 `uw-*` 全量逆向重建流程，需另行批准安装/配置。
- 当前目录不是 Git 仓库，无法提供 `git diff`；改为文件清单/目录核对（见最终报告）。若后续纳入 Git，建议将 `.claude/skills` 与 `docs/agent6/modules_01_03_optimization` 纳入版本管理。
