# CURisk 本机运行说明

## 当前推荐的六 Agent 模拟数据：ABC Trading

已在本地跑通：

- **Agent 1 信息监测**：10 个来源 → 40 篇文档
- **Agent 2 实体情报**：40 篇文档匹配；1 篇同名主体 `DOC-016` 转人工复核
- **Agent 3 事件检测**：17 个事件
- **Agent 4 证据验证**：36 条证据
  - `verified` 14
  - `partially_supported` 1（product recall）
  - `pending` 1（data breach）
  - `contradicted` 1（debt default）
- **Agent 5 风险评估**：`risk_score = 73.33`
  - financial 60 / legal 90 / reputation 75 / operational 90 / transaction 60 / cyber 65
  - `risk_level = PENDING_APPROVAL`
  - `evidence_confidence = 0.5772 (LIMITED)`
- **Agent 6 影响与预警**：`impact = CRITICAL`，`confidence = HIGH`
  - 生成 5 条 HIGH 优先级预警
  - 需要人工复核
- **C Orchestrator**：`Waiting for human review`

### 启动

在 `CURisk` 目录双击 `start_local_abc.cmd`，或者：

```powershell
cd D:\1A个人\比赛\CURisk
.\.venv\Scripts\python.exe -X utf8 start_local_abc.py
```

等终端出现：

```text
READY http://127.0.0.1:8000/?integration=1
```

打开 **http://127.0.0.1:8000/?integration=1**，点击 **Run full pipeline**。

按 `Ctrl+C` 或关闭终端停止全部服务。

## 这套数据放在哪里

- A 侧数据：`agent1,2/local_data/abc/`
  - `sources.json`：10 个来源
  - `watch_profiles.json`：ABC 监测目标
  - `entities.json`：ABC、ABC Cayman、XYZ Logistics、Lisa Chan
  - `relationships.json`：供应商和董事关系
  - `feeds/*.json`：40 篇文档
- 网关映射：`local_data/abc/entity_map.json`（`ENT-ABC`）
- C 侧银行敞口：`local_data/abc/c_exposure.json`
  - Corporate Banking 关系
  - 2 笔授信：USD 8m term loan + USD 1.5m revolving credit
  - 3 条交易/结算关系
- 启动脚本：`start_local_abc.py` / `start_local_abc.cmd`

## 原始星河 demo

原始整合 demo 仍然保留：

- 启动：`start_local_demo.cmd` 或 `start_local_demo.py`
- 数据：A 的默认 `星河智能股份有限公司`
- 状态：6 篇文档 → 1 个事件 / 1 条证据，`risk_score = 30.0`，Agent 6 因缺少敞口数据为 `Unknown`

两个启动脚本不能同时跑，端口会冲突。

## 验证结果

- `integration/scripts/e2e_check.py`：**E2E OK**（星河）
- `integration/tests`：**46 passed**
- ABC six-agent 浏览器运行：8 个步骤全部 `Success`
- ABC 当前结果：40 docs → 17 events / 36 evidence → Agent 5 73.33 → Agent 6 CRITICAL → 5 条 HIGH 预警 → 人工复核

## 已知情况

- `risk_level = PENDING_APPROVAL` 仍是 C 的阈值待批准状态，不是连接失败。
- 当前六 Agent 数据集正在本地运行。
- 个人 Vercel 独立部署已经可用：`https://curisk-abc.vercel.app/?integration=1`（项目 `akane-9366/curisk-abc`，ABC 六 Agent）。团队原有的 `https://curisk.vercel.app/?integration=1` 尚未重新部署，仍可能是旧的星河版本。
- A/B/C 的 Vercel seed 已经更新为 ABC：
  - `agent1,2/seed/agent1_seed.db.gz`
  - `agent1,2/seed/agent2_seed.db.gz`
  - `agent 3,4/member_b/seed/fraud_radar_seed.db.gz`
  - `Agent5,6/backend/seed/fraud_radar_seed.db.gz`
  - 旧星河 seed 备份在 `seed_backup_xinghe/`
- A 的 Vercel 入口已改为使用 ABC 的 sources/entities；integration Vercel 入口已改为使用 ABC 的 entity map。要公开演示 ABC，下一步需要把代码重新部署到 Vercel。
- C 的 Agent 6 影响分析现在能运行，是因为 `start_local_abc.py` 在启动时写入了 ABC 的银行关系、授信和交易数据；C 的 Vercel seed 也已包含这份 exposure。
- 公共站点：`https://curisk.vercel.app/?integration=1` 在重新部署前仍可能显示星河版本。
