# Member B · Interface Playbook

> 更新：2026-12-27  
> B 已经按 A 的实际交付和 C 的 Agent 5 冻结契约做了两个 adapter。  
> 目标：A 的文档能被 B 直接消费；B 的事件/证据能被 C 的 `/api/corporate/*` 直接接收。

## 1. 当前状态

- **A → B**：`member_b/adapters/from_a.py`
  - 输入：A 的 `MonitoringDocument` + `EntityMatchResult`（JSON dict）
  - 输出：B 的 `Document`
  - 已用 A 的实际 mock 导出验证：6 篇文档 / 12 条 match → 6 篇映射成功，B 产出 1 个 `regulatory_investigation` 事件、4 篇低置信度进 review、1 篇 ignored
- **B → C**：`member_b/adapters/to_c.py`
  - `to_c_event()` → C 的 `RiskEventInput`（8 字段）
  - `to_c_evidence()` → C 的 `EvidenceInput`（9 字段）
- **契约验证**：`scripts/check_c_contract.py` 已经用 C 的真实 schema 验证：
  - 5 个 B 事件、13 条证据全部通过 `RiskEventInput` / `EvidenceInput`
  - B 的细分类别也通过 C 的 `event_dimension()` 映射
  - 在 C 的真实 `CorporateRiskService`（throwaway SQLite）里实际 ingest：`risk_score=31.67`、`evidence_confidence=0.5587 (LIMITED)`；`risk_level` 仍是 `PENDING_APPROVAL`
- B 当前 25 个测试通过。

## 2. B 需要 A 提供的（使用 A 的实际字段）

B 不导入 `member_a`，只接收 A 的 API JSON。A 现有字段已经足够，不需要为 B 改代码。

### Agent 1：`MonitoringDocument`

B 使用：

| A 字段 | B 用途 |
|---|---|
| `document_id` | 证据主键、去重 |
| `revision_id` / `revision_no` | 证据可追溯到具体修订 |
| `source.source_name` / `source.source_type` | 来源名称与来源等级 |
| `title` / `content` | 事件抽取 |
| `published_at` / `fetched_at` | 事件时间、证据时间（A 没有 published_at 时用 fetched_at） |
| `url` / `canonical_url` | 证据原文链接 |
| `language` | 语言 |
| `source_item_id` | 来源内部 ID |
| `retrieval_target_ids` | 仅作检索提示，不作为实体结论 |

`source_type` 映射：

- `regulator` → B 的 `regulator`
- `news` → B 的 `mainstream_news`
- `announcement` → `exchange`（来源名含 HKEX / Exchange / 交易所）否则 `company_official`
- `other` → `unknown`

### Agent 2：`EntityMatchResult`

B 使用：

| A 字段 | B 用途 |
|---|---|
| `document_id` / `revision_id` | 与文档对应 |
| `target_entity_id` | B 的 `entity_id` |
| `decision` | `direct / indirect / ambiguous / unmatched` |
| `match_confidence` | 低于 0.6 进入 review queue |
| `needs_human_review` / `review_reason` | 直接进入 review queue |
| `matched_entity_ids` / `relation_path` | 存入 B 的 metadata，暂不参与事件判定 |

B 的 Agent 3 不会把 A 的 `ambiguous` / `needs_human_review` 当作正常匹配；这些文档不会进入事件抽取，而是进入人工确认队列。

### 建议的 A → B 调用

A 提供两组数据即可：

1. `GET /api/v1/documents` 的 `MonitoringDocument` 列表；
2. 对目标企业调用 Agent 2 的 `EntityMatchResult` 列表（按 `document_id` 对齐）。

B 侧示例：

```python
from member_b.adapters.from_a import documents_from_a

documents = documents_from_a(
    monitoring_documents,          # A 的 MonitoringDocument JSON
    entity_matches,                # A 的 EntityMatchResult JSON
    target_entity_id="ent_abc",
    entity_name="ABC Trading Limited",
)
```

> A 的 `document_id + revision_id + url` 会被保留。B 的证据结果里也会带 `revision_id`，这样公告更正后还能追到当时的版本。

## 3. B 输出给 C 的（按 C 的冻结契约）

### 3.1 B 的 Event 新增了两个 C 需要的字段

```json
{
  "event_type": "financial",
  "event_subtype": "financial_distress",
  "dimension_id": "financial_risk"
}
```

- `event_type`：B 的 6 大类，保留给 B 的 dashboard。
- `event_subtype`：C 的细分类别，C 的 Agent 5 用它映射 6 维。
- `dimension_id`：已经映射好的 C 维度 ID，供 C 直接核对。

B 的 5 个 demo 事件映射：

| 事件 | `event_subtype` | C 的 `dimension_id` |
|---|---|---|
| Debt default | `financial_distress` | `financial_risk` |
| SFC fine | `regulatory_fine` | `legal_regulatory_risk` |
| Supplier lawsuit | `lawsuit` | `legal_regulatory_risk` |
| Director change | `key_person_departure` | `operational_risk` |
| Data breach | `data_breach` | `cyber_network_risk` |

### 3.2 C 的 `RiskEventInput`（8 字段）

`to_c_event()` 的输出：

```json
{
  "event_id": "evt_xxx",
  "entity_id": "ENT-ABC",
  "event_type": "financial_distress",
  "event_time": "2026-12-18T00:00:00+00:00",
  "description": "ABC Trading defaulted on HK$5 million loan, sources say",
  "event_cluster_id": "evt_xxx",
  "evidence_ids": ["evd_xxx"],
  "structured_attributes": {
    "original_event_type": "financial",
    "event_subtype": "financial_distress",
    "dimension_id": "financial_risk",
    "event_status": "update",
    "event_severity": "critical",
    "event_title": "...",
    "description": "...",
    "timeline": [],
    "source_document_ids": ["DOC-001"],
    "verification_status": "contradicted",
    "needs_human_review": true,
    "review_reasons": ["verification_status=contradicted"],
    "independent_sources": 2,
    "contradictions": []
  }
}
```

说明：

- C 的 `event_type` 用 B 的 `event_subtype`，不是 B 的 6 大类。
- B 的 `event_time` 是 `date`；adapter 转成 UTC 零点 datetime。
- `event_cluster_id` 使用 B 的 `event_id`（B 已经做完去重，一个事件就是一个 cluster）。
- B 的 `event_status`、`event_severity`、时间线、矛盾信息放在 `structured_attributes`，不污染 C 的冻结字段。

### 3.3 C 的 `EvidenceInput`（9 字段）

`to_c_evidence()` 为每条证据输出：

```json
{
  "evidence_id": "evd_xxx",
  "event_id": "evt_xxx",
  "source_url": "https://...",
  "verification_status": "contradicted",
  "source_reliability": 0.75,
  "published_at": "2026-12-18T09:00:00+08:00",
  "verified_at": null,
  "contradiction_group_id": "contradiction:evt_xxx",
  "verification_notes": "supports_event=false; origin_group=grp_1; claims={...}"
}
```

B 的 event-level 状态如何变成 C 的 evidence-level 状态：

- 与事件矛盾的证据 → `contradicted`
- 事件为 `verified` / `partially_supported` / `pending` 时，支持证据继承事件状态
- 事件为 `contradicted` 时：
  - 官方/高可靠支持证据 → `verified`
  - 其他支持证据 → `partially_supported`
- 矛盾证据的 `contradiction_group_id` 非空，C 的 Agent 5 会据此计入 contradiction。

### 3.4 直接调用方式

C 的两个端点：

```text
POST /api/corporate/events
POST /api/corporate/evidence
```

B 侧生成 payload：

```python
from member_b.adapters.to_c import to_c_payloads

payloads = to_c_payloads(event, verification_result)
# payloads["events"]   -> POST /api/corporate/events
# payloads["evidence"] -> POST /api/corporate/evidence
```

C 的 schema 验证脚本：

```powershell
.\.venv\Scripts\python.exe scripts\check_c_contract.py `
  --c-backend "C:\path\to\Agent5,6\backend"
```

当前验证结果：**5 events / 13 evidence rows 全部通过 C 的 `RiskEventInput` / `EvidenceInput`**。

## 4. 需要 A / C 提供或确认的内容

### A

- **统一 demo 公司**：如同意 ABC Trading Limited，请把 ABC 加进 A 的 `entities.json` 和 feeds，并给 10–20 条标准化文档 + `EntityMatchResult` 样例。
- 如坚持星河智能：请说明；B 的“媒体说违约 vs HKEX 官方说没违约” contradiction 场景需要重做。

### C

- **最终 Agent 3/4 用谁的**：最终 Orchestrator 是否调用 B 的 `/events/detect` + `/evidence/verify`？如调用，请确认使用 `member_b/adapters/to_c.py` 的 `to_c_payloads()` 输出（已验证通过你的 `RiskEventInput` / `EvidenceInput`，并在你的 Agent 5 里实际 ingest 成功）。
- **确认映射**：B 的 5 个 demo 事件 `event_subtype` → `dimension_id` 映射（见第 3.1 节）是否可以直接用。
- **阈值/severity**：`risk_level` 阈值和 event severity 映射目前是 `PENDING_APPROVAL`，请确认你们的处理方式，以及最晚什么时候能给结论。
