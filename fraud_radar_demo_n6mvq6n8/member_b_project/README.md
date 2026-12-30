# Fraud Radar 2.0 · Member B Starter Kit

> B 的职责：**Event Detection（Agent 3）+ Evidence Verification（Agent 4）**。
> 这个 starter kit 是一个能离线跑通、能录 Demo、能继续接 A/C 的最小版本。

## 1. 现在有什么

- `shared/schemas/models.py`：统一 Pydantic Schema（Document / Event / Evidence / VerificationResult）
- `shared/schemas/taxonomy.py`：对齐 C 的 `event_subtype` → `dimension_id` 映射
- `shared/mock_data/`：20 条 mock 文档 + 3 个企业实体，覆盖重复报道、转载、单一来源、矛盾报道、低实体匹配
- **Agent 3**：LLM（或离线 Mock）抽取 → 事件分类 → 去重/聚类 → 事件时间线；同时输出 C 需要的 `event_subtype` / `dimension_id`
- **Agent 4**：来源独立性、来源可靠性、Claim 冲突检测、四种验证状态、人工复核标记；每条证据带 `evidence_id`、`revision_id` 和 evidence-level 状态
- **FastAPI**：`/events/detect`、`/evidence/verify`、事件/证据查询
- **SQLite**：保存事件与验证结果
- **Dashboard**：与 C 一致的深色 UI；顶部 KPI、紧凑 review strip、事件卡片、证据矩阵、每证据状态与 revision
- **Adapters**：`member_b/adapters/from_a.py`（A 的真实 `MonitoringDocument` + `EntityMatchResult`）、`member_b/adapters/to_c.py`（C 的 `RiskEventInput` / `EvidenceInput`）
- **Tests**：25 个 unittest（Agent 3、Agent 4、API、A/C adapter）
- **docs/B_INTERFACE.md**：给 A/C 的接口清单（可直接发群里）

## 2. 快速启动

要求 Python 3.10+（当前环境是 3.12）。

```powershell
cd fraud-radar-2.0
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn member_b.api:app --reload
```

打开：<http://127.0.0.1:8000/dashboard>

如果 PowerShell 不让激活虚拟环境，可以不用激活，直接：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn member_b.api:app --reload
```

跑测试：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s member_b/tests -t . -v
```

不想开浏览器时，可以跑一个纯终端 Demo（只依赖 Pydantic，不需要 FastAPI）：

```powershell
.\.venv\Scripts\python.exe scripts\run_demo.py
```

用 C 的真实 schema 校验 B 的输出（需要 C 的 backend 路径）：

```powershell
.\.venv\Scripts\python.exe scripts\check_c_contract.py `
  --c-backend "C:\path\to\Agent5,6\backend"
```

当前结果：`5 events, 13 evidence rows` 全部通过 C 的 `RiskEventInput` / `EvidenceInput`。

## 3. 默认 Demo 会看到什么

`/dashboard` 会自动加载 20 条 mock 文档并跑完整链路。每个事件同时带 B 的 6 大类 `event_type`、C 的 `event_subtype` 和 `dimension_id`；每条证据带 `evidence_id`、`revision_id` 和 evidence-level 状态。

![Member B Evidence Console](docs/screenshots/member_b_console.png)

| 事件 | 类型 | 验证结果 | 关键点 |
|---|---|---|---|
| ABC Trading defaulted on HK$5 million loan | financial | **contradicted** | 6 篇报道；官方公告否认违约；媒体说已违约；4 个独立来源组；需要人工确认 |
| ABC Trading announces change of director | operational | **verified** | HKEX + Reuters；但 Reuters 提到的“liquidity pressure”只有单一来源，作为 unverified claim 提示 |
| SFC fines ABC Trading HK$2 million | legal_regulatory | **verified** | SFC 官方 + Reuters；无矛盾 |
| ABC Trading faces supplier lawsuit | legal_regulatory | **verified** | 两家媒体独立报道；无矛盾 |
| ABC Trading hit by data breach | cyber | **pending** | 只有单一低可靠来源；标注待验证 |
| ABC Trading (Cayman) Limited winding-up | — | review | match_confidence=0.45，不建事件，转人工 |
| 6 条正常经营新闻 | — | ignored | 不生成风险事件 |

核心演示点：

- **事件去重**：6 篇关于 debt default 的报道合并为 1 个事件，而不是 6 个。
- **来源独立性**：FinanceAsia 转载 SCMP，两篇只算同一个来源组。
- **矛盾检测**：媒体说“已违约”，HKEX 公告说“未违约”，系统不选边，标 `contradicted` + 人工复核。
- **单一来源**：data breach 只有 blog，标 `pending`，不装作已确认。
- **低实体匹配**：同名但不同主体（Cayman）不进事件，转人工。

## 4. API

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/health` | 健康检查，返回当前 LLM 客户端 |
| GET | `/mock/documents` | 20 条 mock 文档 |
| POST | `/events/detect` | 输入文档，输出风险事件 |
| POST | `/evidence/verify` | 输入事件 + 文档，输出验证结果 |
| GET | `/events` | 查询已保存事件 |
| GET | `/events/{event_id}` | 查询单个事件 |
| GET | `/evidence/{event_id}` | 查询已保存验证结果 |
| GET | `/stats` | 事件/验证数量 |
| GET | `/playbook` | 给 A/C 的接口清单 |

请求示例（`POST /events/detect`）：

```json
{
  "documents": [
    {
      "document_id": "DOC-001",
      "source": "Reuters",
      "title": "ABC Trading defaulted on HK$5 million loan",
      "published_at": "2026-12-18T09:00:00+08:00",
      "url": "https://example.com/1",
      "content": "ABC Trading Limited has defaulted ...",
      "entity_id": "ENT-ABC",
      "match_confidence": 0.95
    }
  ]
}
```

请求示例（`POST /evidence/verify`）：

```json
{
  "event": { "...": "POST /events/detect 返回的某个 event" },
  "documents": ["该 event 相关的 Document"]
}
```

## 5. 规则（比赛/答辩时要能解释）

### 事件类型（与 C 对齐）

B 保留 6 大类 `event_type`：

`financial` / `legal_regulatory` / `reputational` / `operational` / `transaction` / `cyber`

同时输出 C 的 Agent 5 需要的细分类别和维度：

- `event_subtype`：`financial_distress`、`regulatory_fine`、`lawsuit`、`key_person_departure`、`data_breach` 等
- `dimension_id`：`financial_risk`、`legal_regulatory_risk`、`reputation_risk`、`operational_risk`、`transaction_risk`、`cyber_network_risk`

C 的 `event_dimension()` 只认细分类别；所以给 C 的 `RiskEventInput.event_type` 要用 B 的 `event_subtype`，不要用 6 大类。`member_b/adapters/to_c.py` 已经做了这个转换。

`event_severity` 只是事件本身的初步严重度，**不是** C 的最终 `risk_score`。

### 验证状态

| 状态 | 判定 |
|---|---|
| `verified` | 有官方/监管来源支持，或 ≥2 个独立可靠来源且关键事实一致 |
| `partially_supported` | 只有 1 个独立可靠来源 |
| `pending` | 只有单一低可靠来源 |
| `contradicted` | 独立来源之间关键事实冲突 |

事件级状态是 B 的主输出。为了喂 C 的 Agent 5，B 还会给每条 evidence 生成 evidence-level 状态：

- 与事件矛盾的证据 → `contradicted`
- verified / partially_supported / pending 事件的支持证据 → 继承事件状态
- contradicted 事件：官方/高可靠支持证据 → `verified`，其他支持证据 → `partially_supported`

### 来源可靠性（可在 `evidence_verification/rules.py` 修改）

| 来源类型 | 分数 |
|---|---|
| regulator | 1.00 |
| exchange | 0.95 |
| company_official | 0.90 |
| mainstream_news | 0.75 |
| financial_media | 0.70 |
| self_media | 0.35 |
| unknown | 0.40 |

### 独立来源

- 同一原始域名 → 同一组
- 有 `original_source_url` → 按原始链接归组
- 正文相似度 ≥ 0.85 → 视为转载/同源

### 人工复核

以下情况 `needs_human_review=true`：

- 验证状态不是 `verified`
- 存在 claim 冲突
- 存在 unverified claim
- 事件关联文档缺失
- 文档 `match_confidence < 0.6`
- A 的 `needs_human_review=true` 或 `decision=ambiguous` / `unmatched`

## 6. 接真实 LLM（DeepSeek）

默认不需要 API key，自动使用离线 `MockLLMClient`。

要接真实模型：

```powershell
Copy-Item .env.example .env
# 编辑 .env，填写 DEEPSEEK_API_KEY
```

`.env` 示例：

```dotenv
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-chat
```

重启 uvicorn。API 的 `/health` 会显示当前客户端。

- `LLM_PROVIDER=auto`：有 key 用 DeepSeek，没有用 mock
- `LLM_PROVIDER=mock`：强制离线
- `LLM_PROVIDER=deepseek`：强制真实模型

LLM 只负责“抽取事件”；**验证状态仍然由 Agent 4 的规则算**，LLM 不改验证结论。

## 7. 和 A / C 怎么接

先看 [docs/B_INTERFACE.md](docs/B_INTERFACE.md)，里面是给 A/C 的字段清单、映射表，以及希望他们在群里直接回复的问题。

当前的对接状态：

- **A → B**：`from_a.py` 读取 A 的 `MonitoringDocument` + `EntityMatchResult`，保留 `revision_id`、`match_confidence`、`decision`、`needs_human_review`。A 不需要改 schema；B 不导入 `member_a`。
  - 已用 A 的实际 mock 导出验证：6 篇文档 / 12 条 entity match → 6 篇成功映射、6 个 revision；B 产出 1 个 `regulatory_investigation` 事件，4 篇低置信度进 review，1 篇 ignored。
- **B → C**：`to_c.py` 输出 C 冻结的 `RiskEventInput` / `EvidenceInput`；B 的 `event_subtype` / `dimension_id` 已按 C 的 `event_dimension()` 映射。C 的 schema 校验通过：5 个事件 / 13 条证据。
  - 进一步在 C 的真实 `CorporateRiskService`（throwaway SQLite）里跑过：5 events + 13 evidence 成功 ingest，`risk_score=31.67`，`evidence_confidence=0.5587 (LIMITED)`；`risk_level` 仍是 `PENDING_APPROVAL`（阈值待团队批准）。
- **C 的 Agent 5**：`POST /api/corporate/events` + `POST /api/corporate/evidence`。B 的 `to_c_payloads()` 直接给这两组 payload。
- **仍然需要决策**：最终 demo 公司（B 建议 ABC Trading）、最终 Orchestrator 调 B 的 API 还是继续用 C 的简化版 Agent3/4、C 的 `risk_level` 阈值 / severity 映射。

不需要等 A/C 才能做的：B 的 dashboard、B 的 4 页 PPT、B 的 30 条标注集都可以继续。

## 8. 接下来一周怎么用这个仓库

1. **12/27 晚**：把 `docs/B_INTERFACE.md` 和“统一用 ABC Trading”发群里；确认 C 的接入方式。
2. **12/28**：用 A 的真实 ABC 文档 + entity match 跑 `from_a`；把 B 的 `to_c` 输出喂 C 的 `/api/corporate/events` + `/evidence`；用 DeepSeek 跑真实/模拟新闻。
3. **12/29–31**：做 30 条人工标注测试集，算 Event Detection Precision/Recall、Evidence Verification Accuracy；做 B 的 4 页 PPT（第 4–7 页）。
4. **1/1–2**：和 C 联调 A→B→C；用 dashboard 录 B 的 1 分钟片段；PPT 定稿；视频链接。
5. **1/3 23:59**：提交 PPT + demo（≤10 页、≤10MB）到指定邮箱。

## 9. 已知限制（答辩时主动说）

- 当前 `MockLLMClient` 用标题关键词，只用于离线演示；真实效果要看 DeepSeek + 标注测试集。
- 事件聚类目前是“topic 关键词 + 文本相似度”，不是 embedding；复赛前可升级。
- Claim 抽取目前只覆盖 default / liquidity / lawsuit / penalty / director change / data breach 几类。
- 来源可靠性是硬编码表，不是学习出来的；可解释，但需要按真实数据校准。
- `verification_score` 是规则启发式分数，**不是校准概率**；Evidence Confidence 由 C 或双方共同定义。
- 没有鉴权、没有生产级日志/监控；这是 Demo 级代码。
- A/C 的服务还没有合并进 B 的运行时；当前用 adapter + C 的 schema 校验来保证契约兼容。C 的真实 Agent 1–4 联调仍是团队级任务。
- C 的 `risk_level` / 事件严重度映射目前是 `PENDING_APPROVAL`；B 的 `event_severity` 只是 event-level input，不能替代 C 的最终评分。
- B 的 B→C adapter 已用 C 的 schema 验证；但 C 的 Orchestrator 是否实际调用 B，仍要 C 在整合时确认。

## 10. 目录

```
fraud-radar-2.0/
├── README.md
├── requirements.txt
├── scripts/
│   ├── run_demo.py
│   └── check_c_contract.py
├── docs/
│   ├── B_INTERFACE.md
│   └── screenshots/
│       ├── member_b_console.png
│       └── member_b_console_full.png
├── shared/
│   ├── schemas/
│   │   ├── models.py
│   │   └── taxonomy.py
│   └── mock_data/
│       ├── documents.json
│       └── entities.json
└── member_b/
    ├── api.py
    ├── llm.py
    ├── storage.py
    ├── adapters/
    │   ├── from_a.py
    │   └── to_c.py
    ├── agents/
    │   ├── event_detection/
    │   │   ├── rules.py
    │   │   └── service.py
    │   └── evidence_verification/
    │       ├── rules.py
    │       └── service.py
    ├── dashboard/index.html
    └── tests/
```
