# CURisk — 六 Agent 企业风险情报系统

CURisk 是一个面向银行客户经理/风险条线的企业风险情报系统，覆盖「信息监测 → 实体识别 → 事件检测 → 证据验证 → 风险评分 → 银行业务影响与预警」的完整链路。

当前仓库是 **A/B/C 三人整合后的 ABC 演示版**，使用模拟数据跑通六个 Agent；真实数据接入前，A/B/C 的接口契约和外部 Gateway 已经就位。

## 当前版本

- 演示公司：**ABC Trading Limited**（`ENT-ABC`）
- 数据规模：40 篇文档 → 17 个风险事件 → 36 条证据
- Agent 5 风险评分：**73.33**，风险等级仍为 `PENDING_APPROVAL`（阈值待团队确认）
- Agent 6：银行影响 **CRITICAL**，5 条 HIGH 预警（使用合成银行敞口）
- 个人 Vercel 演示：<https://curisk-abc.vercel.app/?integration=1>
- 本地整合入口：<http://127.0.0.1:8000/?integration=1>

> 旧的 B 独立 Dashboard 和旧版 4 页 PPT 数字不再作为本版本的数据口径；以 Integration Workspace 的 17/36 数据为准。

## 六个 Agent

1. **Agent 1 — 信息监测**：新闻、公告、监管信息采集与增量监测
2. **Agent 2 — 实体智能**：企业识别、消歧、关系图谱
3. **Agent 3 — 事件检测**：风险事件抽取、分类、去重与演化
4. **Agent 4 — 证据验证**：多源交叉验证、来源独立性、矛盾识别、人工复核
5. **Agent 5 — 企业风险评估**：六维风险评分、等级、趋势与证据置信度
6. **Agent 6 — 影响与预警**：银行业务影响、敞口情景、预警、跟进建议与调查案件

## 架构

```text
A: Agent 1/2
      ↓
B: Agent 3/4
      ↓
C: Agent 5/6
      ↑
C Orchestrator + Integration Gateway
```

- A/B/C 各自保留可独立启动的服务。
- Integration Gateway 负责六 Agent 串联，默认使用 `external` 模式。
- Agent 3/4 新增能力：
  - Agent 3 内容级风险兜底检测
  - Agent 4 验证历史 `GET /member-b/evidence/{event_id}/history`
  - Agent 4 证据图来源组汇总 `GET /member-b/evidence/{event_id}/graph`
  - Agent 4 claim 冲突接口 `GET /member-b/evidence/{event_id}/claims`
- C 的 A3/A4 主页面计数已改为读取同一张 `CorporateRiskEvent` / `Evidence` 表，避免 integration 写入的 `evt_*` 事件被 `mon-evt-*` 过滤掉。

## 本地启动

Windows：

```bat
start_local_abc.cmd
```

启动后打开：

```text
http://127.0.0.1:8000/?integration=1
```

启动脚本会用 `start_local_abc.py` 设置 A/B/C 的 ABC seed 和环境变量，并启动：
- Agent 1: 8101
- Agent 2: 8102
- Agent B: 8130
- Agent C: 8000
- Gateway: 8200

更多说明见 `LOCAL_START.md`。

## 测试

```powershell
# A
cd agent1,2
python -m pytest -q

# B
cd "agent 3,4"
python -m pytest member_b/tests -q

# Integration Gateway
cd integration
python -m pytest -q

# C
cd Agent5,6/backend
python -m pytest -q
```

## 文档

- `LOCAL_START.md`：本地 ABC 启动
- `PERSONAL_VERCEL.md`：个人 Vercel 项目地址/重新部署
- `DEPLOY_VERCEL.md`：Vercel 部署说明
- `docs/FRONTEND_API.md`：前端 API 契约
- `integration/README.md`：Gateway 说明

## 已知边界

- 当前是模拟数据 + MockLLM；真实数据接入后再替换 A 的数据源、B 的 LLM 和 Agent 6 的真实银行敞口。
- Agent 5 的 LOW/MEDIUM/HIGH 阈值尚未最终确认，因此 `risk_level` 保持 `PENDING_APPROVAL`；风险分数和证据置信度是分开的。
- 旧 B Dashboard、旧版截图和旧 4 页 PPT 不是本版本最终口径。
- 不要把 `.env`、Vercel token、API key 或真实银行数据提交到仓库。
