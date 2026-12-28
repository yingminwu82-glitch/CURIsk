# Fraud Radar 2.0 接口对接 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用 HTTP 把成员 A（Agent 1/2）→ 成员 B（Agent 3/4）→ 成员 C（Agent 5/6 + Orchestrator）的真实服务串起来：新增 `integration/` 集成网关做全链路编排，并给 C 的 Orchestrator 加可选 `external` 模式。

**Architecture:** `CURisk/integration/` 下新建 FastAPI 网关（端口 8200），复用 B 的 `from_a` / `to_c` adapter，按 collect → match → detect → verify → C 入库 → assess → impact → alert 调各成员 HTTP API。C 的 `executor.py` 用分发函数在 `internal`（现有 pipeline，默认）与 `external`（走网关）间切换；C 侧新增 `external_agents.py` 负责行级落库与状态字典转换。C 的 `ingest_events/ingest_evidence` 改为幂等跳过已存在 ID。

**Tech Stack:** Python 3.14（系统 `py`，无 `.venv`）、FastAPI、httpx（`MockTransport` 做测试替身）、pydantic v2、SQLAlchemy、pytest。

**Spec:** `docs/superpowers/specs/2026-12-27-interface-integration-design.md`（相对 `C:\Users\yingm\Desktop\CURisk`）

## Global Constraints

- 根目录 `C:\Users\yingm\Desktop\CURisk` 及其子目录**不是 git 仓库**：跳过所有 `git commit` 步骤，用测试结果作为检查点。
- 不改 A、B 的源码；不引入新第三方依赖（只用已装：fastapi、httpx、pydantic、pydantic-settings、sqlalchemy、uvicorn、pytest、pytest-asyncio）。
- 默认开关向后兼容：`ORCHESTRATOR_AGENT_MODE` 默认 `internal`；internal 模式的行为、trace 输出与现有测试不变。
- 端口：A1 `8101`、A2 `8102`、B `8130`、C `8000`、网关 `8200`。
- 统一演示公司：`company_name="星河智能股份有限公司"`，`a_entity_id = c_entity_id = "ent_xinghe_001"`，别名 `["星河智能", "星河智造"]`；`c_entity_id != a_entity_id` 时 B→C payload 的 `entity_id` 必须改写为 `c_entity_id`，并在 `structured_attributes["a_entity_id"]` 保留 A 侧 ID。
- 网关镜像 C 的常量：临时维度分 `verified=30, partially_supported=15, pending=5, contradicted=0`，上限 100，0 分维度为 `None`；默认权重六维各 `1/6`；维度键 `financial_risk, legal_regulatory_risk, reputation_risk, operational_risk, transaction_risk, cyber_network_risk`。
- C 行内 `structured_attributes["b_event"]` 是顶层键（不是 `monitoring` 的子键），detect 写入、verify_existing 读取都用它。
- 回归基线（如实记录，不修既有问题）：A `py -m pytest` 17 passed（`test_agent1_monitoring.py` 5 个因缺 `apscheduler` 无法收集）；B `py -m unittest discover -s member_b/tests -t .` 25 passed；C 全量 269 passed + 2 个既有失败（`tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`、`tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`）。
- 运行命令目录约定：网关测试在 `CURisk/integration` 下运行（`py -m pytest tests -q`）；C 测试在 `CURisk/Agent5,6/backend` 下运行（`py -m pytest -q`）；A 在 `CURisk/agent1,2`；B 在 `CURisk/agent 3,4`。

## Review Focus

1. **上游服务挂了或超时**（A1/A2/B/C 任一不可达）：网关返回清晰的 502/`errors`，C external 步骤 `status="failed"` 且任务不崩；对应测试：Task 1 `test_clients_wrap_upstream_errors`、Task 3 `test_collect_unknown_entity_is_422`、Task 5 `test_run_records_partial_failure`、Task 8 `test_external_step_failure_is_traced`。
2. **重复执行**（同一 `/run` 跑两次、同一实体建第二个 external 任务）：C 入库幂等跳过、不撞主键、不重复事件/证据；对应测试：Task 6 `test_ingest_is_idempotent`、Task 8 `test_second_external_task_does_not_duplicate_rows`。
3. **B 事件缺 `event_subtype` 或缺 `document_ids`**：C 落库用 `event_subtype or event_type`、`dimension_id` 取 B 值；verify 在相关文档缺失时回退缓存全部文档并写 `warnings`；对应测试：Task 2 `test_payloads_to_c_rewrites_entity_id`（subtype None 时 `to_c_event` 默认子类）、Task 4 `test_verify_falls_back_to_cached_documents_with_warning`、Task 8 `test_detect_without_subtype_uses_event_type`。
4. **A1 的 run 轮询超时/仍在 running**：collect 不挂死，返回已取到的文档并带 `warnings`；对应测试：Task 3 `test_collect_run_poll_timeout_returns_documents_with_warning`。
5. **c_entity_id 与 a_entity_id 不同**：所有 B→C payload 与 C 写入都用 `c_entity_id`；对应测试：Task 2 `test_payloads_to_c_rewrites_entity_id`、Task 3 `test_collect_resolves_a_entity_id_from_company_name_when_ids_differ`。

---

### Task 1: 网关闭包、配置、实体映射表与上游客户端

**Files:**
- Create: `integration/__init__.py`（空）
- Create: `integration/config.py`
- Create: `integration/entity_map.json`
- Create: `integration/clients.py`
- Create: `integration/requirements.txt`（fastapi、uvicorn、httpx、pydantic、pydantic-settings、pytest）
- Create: `integration/tests/__init__.py`（空）
- Test: `integration/tests/test_clients.py`

**Interfaces:**
- Produces:
  - `config.GatewaySettings`（dataclass，字段 `agent1_url="http://127.0.0.1:8101"`, `agent2_url="http://127.0.0.1:8102"`, `member_b_url="http://127.0.0.1:8130"`, `member_c_url="http://127.0.0.1:8000"`, `member_b_project_dir=INTEGRATION_DIR.parent/"agent 3,4"`, `entity_map_path=INTEGRATION_DIR/"entity_map.json"`, `state_dir=INTEGRATION_DIR/".state"`, `timeout_seconds=30.0`, `run_poll_timeout_seconds=60.0`, `run_poll_interval_seconds=0.5`）；`GatewaySettings.from_env()` 读 env `AGENT1_URL, AGENT2_URL, MEMBER_B_URL, MEMBER_C_URL, MEMBER_B_PROJECT_DIR, INTEGRATION_ENTITY_MAP, INTEGRATION_STATE_DIR, INTEGRATION_TIMEOUT_SECONDS, INTEGRATION_RUN_POLL_TIMEOUT_SECONDS`。
  - `config.DIMENSION_KEYS: list[str]`、`config.PROVISIONAL_VERIFICATION_POINTS: dict[str, float]`、`config.DEFAULT_WEIGHTS: dict[str, float]`（按 Global Constraints 的值）。
  - `config.load_entity_map(path) -> list[dict]`；`config.resolve_entry(entries, *, c_entity_id=None, company_name=None) -> dict | None`：先按 `c_entity_id` 精确匹配，再按 `company_name` 或 `aliases` 忽略大小写匹配。
  - `clients.UpstreamError(RuntimeError)`；`clients.GatewayClients(settings, transport: httpx.BaseTransport | None = None)`，方法：
    `agent1_list_documents(limit=500) -> list[dict]`、`agent1_list_sources() -> list[dict]`、`agent1_list_targets() -> list[dict]`、`agent1_create_run(target_ids: list[str], mode="incremental") -> dict`、`agent1_get_run(run_id: str) -> dict`、`agent2_match(document: dict, target_entity_ids: list[str]) -> dict`、`member_b_detect(documents: list[dict], task_id: str | None = None) -> dict`、`member_b_verify(event: dict, documents: list[dict], task_id: str | None = None) -> dict`（返回 `result` 字段）、`member_c_ingest_events(events: list[dict]) -> dict`、`member_c_ingest_evidence(evidence: list[dict]) -> dict`、`member_c_assess(entity_id: str, weights: dict, dimension_scores: dict) -> dict`、`member_c_create_impact(entity_id: str) -> dict`、`member_c_evaluate_alerts(entity_id: str) -> dict`、`probe(url: str) -> bool`（GET `{url}/health` 或 C 的 `{url}/api/health`，2xx 即 True）。

- [ ] **Step 1: Write the failing test** `integration/tests/test_clients.py`

```python
import json
import httpx
import pytest
from integration.config import GatewaySettings, load_entity_map, resolve_entry
from integration.clients import GatewayClients, UpstreamError

def _settings(tmp_path):
    return GatewaySettings(state_dir=tmp_path / ".state")

def test_entity_map_loads_default_company():
    entries = load_entity_map(GatewaySettings().entity_map_path)
    assert entries == [{"c_entity_id": "ent_xinghe_001", "a_entity_id": "ent_xinghe_001",
                        "company_name": "星河智能股份有限公司", "aliases": ["星河智能", "星河智造"]}]

def test_resolve_entry_by_id_then_name_and_alias():
    entries = load_entity_map(GatewaySettings().entity_map_path)
    assert resolve_entry(entries, c_entity_id="ent_xinghe_001")["a_entity_id"] == "ent_xinghe_001"
    assert resolve_entry(entries, c_entity_id="mon-legacy", company_name="星河智能股份有限公司") is not None
    assert resolve_entry(entries, company_name="星河智造") is not None
    assert resolve_entry(entries, company_name="不存在的公司") is None

def test_agent1_list_documents_unwraps_envelope(tmp_path):
    def handler(request):
        assert request.url.path == "/api/v1/documents" and request.url.params["limit"] == "500"
        return httpx.Response(200, json={"status": "success", "data": {"total": 1, "limit": 500, "offset": 0, "items": [{"document_id": "d1"}]}})
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    assert c.agent1_list_documents() == [{"document_id": "d1"}]

def test_agent2_match_posts_document_and_targets(tmp_path):
    seen = {}
    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"status": "success", "data": {"document_id": "d1", "revision_id": "r1", "results": [{"match_id": "m1"}]}})
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    out = c.agent2_match({"document_id": "d1"}, ["ent_xinghe_001"])
    assert seen == {"document": {"document_id": "d1"}, "target_entity_ids": ["ent_xinghe_001"]}
    assert out["results"][0]["match_id"] == "m1"

def test_member_c_create_impact_then_evaluate(tmp_path):
    paths = []
    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(200, json={"ok": True})
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    c.member_c_create_impact("ent_xinghe_001")
    c.member_c_evaluate_alerts("ent_xinghe_001")
    assert paths == ["/api/agent6/entities/ent_xinghe_001/impact-assessments",
                     "/api/agent6/entities/ent_xinghe_001/alerts/evaluate"]

def test_clients_wrap_upstream_errors(tmp_path):
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    with pytest.raises(UpstreamError, match="agent1"):
        c.agent1_list_documents()
    def handler500(request):
        return httpx.Response(500, json={"detail": "boom"})
    c2 = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler500))
    with pytest.raises(UpstreamError, match="boom"):
        c2.member_b_detect([])

def test_member_b_verify_returns_result_field(tmp_path):
    def handler(request):
        assert request.url.path == "/evidence/verify"
        return httpx.Response(200, json={"task_id": "t", "result": {"event_id": "e1", "verification_status": "verified"}})
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    assert c.member_b_verify({"event_id": "e1"}, [])["verification_status"] == "verified"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd C:/Users/yingm/Desktop/CURisk/integration && py -m pytest tests/test_clients.py -q`
Expected: FAIL（`ModuleNotFoundError: No module named 'integration'`；在 `integration/` 下运行需要 `py -m pytest` 且 `sys.path` 含父目录——在 `integration/tests/conftest.py` 里加一行把 `CURisk` 与 `CURisk/integration` 加入 `sys.path`，或统一从 `CURisk` 根目录运行 `py -m pytest integration/tests -q`。**采用后者**：所有网关测试命令在 `CURisk` 根目录执行 `py -m pytest integration/tests/<file> -q`，并建一个空的 `integration/pyproject.toml` 不需要；`integration` 作为命名空间包可被导入。）

- [ ] **Step 3: Implement** `integration/config.py`、`integration/entity_map.json`、`integration/clients.py`

`entity_map.json` 内容：

```json
[{"c_entity_id": "ent_xinghe_001", "a_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司", "aliases": ["星河智能", "星河智造"]}]
```

`clients.py`：内部 `_request(method, url, *, json_body=None, upstream: str)` 统一 try/except `httpx.HTTPError` → `UpstreamError(f"{upstream} ...: {exc}")`；非 2xx → `UpstreamError(f"{upstream} {status}: {detail}")`；A 的响应解包 `data`（`data` 为 None 且有 `errors` 时 raise）；`member_c_ingest_*` 等直接返回 JSON；`probe` 用 3 秒超时并吞掉异常返回 False。A 接口路径：`/api/v1/documents`、`/api/v1/sources`、`/api/v1/monitoring/targets`、`/api/v1/monitoring/runs`、`/api/v1/monitoring/runs/{run_id}`、`/api/v1/entities/match`。

- [ ] **Step 4: Run test to verify it passes**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests/test_clients.py -q`
Expected: 7 passed

---

### Task 2: B adapter 桥接、entity_id 改写与文档缓存

**Files:**
- Create: `integration/adapters.py`
- Create: `integration/document_cache.py`
- Test: `integration/tests/test_adapters.py`

**Interfaces:**
- Produces:
  - `adapters.ensure_member_b_importable(member_b_project_dir: Path) -> None`（把 B 项目根加入 `sys.path`）
  - `adapters.b_documents_from_a(a_documents: list[dict], a_matches: list[dict], *, a_entity_id: str, company_name: str, member_b_project_dir: Path) -> list[dict]` → 调 B `documents_from_a(...)` 后 `model_dump(mode="json")` 列表。
  - `adapters.b_payloads_to_c(event: dict, verification: dict, *, c_entity_id: str, a_entity_id: str, member_b_project_dir: Path) -> dict` → `{"event": <RiskEventInput dict>, "evidence": [<EvidenceInput dict>...]}`；`event.entity_id = c_entity_id`；`event.structured_attributes["a_entity_id"] = a_entity_id`；`evidence` 原样。
  - `adapters.provisional_dimension_scores(c_events: list[dict], status_by_event: dict[str, str]) -> dict[str, float | None]`：c_events 为 `b_payloads_to_c` 的 `event` 列表，维度取 `structured_attributes["dimension_id"]`，点数取 `status_by_event.get(event_id, "pending")`，按维度累加、`min(100.0, sum)`、总和 0 为 `None`。
  - `document_cache.DocumentCache(path: Path)`：`put_many(documents: list[dict]) -> None`（按 `document_id` 覆盖并写 JSON 文件 `{document_id: doc}`）、`get_many(ids: list[str]) -> tuple[list[dict], list[str]]`（found, missing）、`all() -> list[dict]`；文件不存在视为空。

- [ ] **Step 1: Write the failing test** `integration/tests/test_adapters.py`

```python
import sys
from pathlib import Path
from integration.adapters import (b_documents_from_a, b_payloads_to_c, provisional_dimension_scores)
from integration.config import DEFAULT_WEIGHTS, GatewaySettings
from integration.document_cache import DocumentCache

B_DIR = GatewaySettings().member_b_project_dir
C_BACKEND = Path(__file__).resolve().parents[2] / "Agent5,6" / "backend"

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能公告", "content": "内容", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "language": "zh",
         "retrieval_target_ids": ["target_xinghe"], "availability_status": "active"}
A_MATCH = {"match_id": "m1", "document_id": "DOC-1", "revision_id": "REV-1",
           "target_entity_id": "ent_xinghe_001", "decision": "direct", "matched_entity_ids": ["ent_xinghe_001"],
           "match_confidence": 0.92, "relation_path": [], "via_entity_ids": [],
           "needs_human_review": False, "review_reason": None}

B_EVENT = {"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "financial",
           "event_subtype": "financial_distress", "dimension_id": "financial_risk",
           "event_title": "星河智能违约", "event_time": "2026-12-18", "event_status": "new",
           "event_severity": "critical", "description": "desc", "document_ids": ["DOC-1"],
           "timeline": [{"event_time": "2026-12-18", "document_id": "DOC-1", "note": None, "status": "new"}]}
B_VERIFICATION = {"event_id": "evt_1", "verification_status": "verified", "independent_sources": 2,
                  "independent_sources_total": 2, "supporting_evidence": ["evd_1"], "contradicting_evidence": [],
                  "unverified_claims": [], "contradictions": [], "needs_human_review": False, "review_reasons": [],
                  "created_at": "2026-12-18T10:00:00+00:00",
                  "evidence": [{"evidence_id": "evd_1", "document_id": "DOC-1", "revision_id": "REV-1",
                                "source": "示例财经新闻", "source_type": "mainstream_news", "url": "https://example.com/1",
                                "published_at": "2026-12-18T09:00:00+08:00", "independence_group": "grp_1",
                                "reliability_score": 0.8, "verification_status": "verified", "supports_event": True,
                                "claims": {}, "snippet": ""}]}

def test_b_documents_from_a_maps_document_and_match():
    docs = b_documents_from_a([A_DOC], [A_MATCH], a_entity_id="ent_xinghe_001",
                              company_name="星河智能股份有限公司", member_b_project_dir=B_DIR)
    d = docs[0]
    assert d["document_id"] == "DOC-1" and d["source"] == "示例财经新闻"
    assert d["source_type"] == "mainstream_news" and d["entity_id"] == "ent_xinghe_001"
    assert d["match_confidence"] == 0.92 and d["match_decision"] == "direct"
    assert d["metadata"]["a_relation_path"] == []

def test_payloads_to_c_rewrites_entity_id_and_keeps_a_entity_id():
    out = b_payloads_to_c(B_EVENT, B_VERIFICATION, c_entity_id="c-entity-9",
                          a_entity_id="ent_xinghe_001", member_b_project_dir=B_DIR)
    assert out["event"]["entity_id"] == "c-entity-9"
    assert out["event"]["event_type"] == "financial_distress"
    assert out["event"]["structured_attributes"]["a_entity_id"] == "ent_xinghe_001"
    assert out["event"]["structured_attributes"]["dimension_id"] == "financial_risk"
    assert [e["evidence_id"] for e in out["evidence"]] == ["evd_1"]
    # 通过 C 的真实输入 schema 校验
    c_dir = str(C_BACKEND)
    sys.path.insert(0, c_dir)
    try:
        from app.agents.agent5.schemas.corporate import EvidenceInput, RiskEventInput
        RiskEventInput.model_validate(out["event"])
        EvidenceInput.model_validate(out["evidence"][0])
    finally:
        sys.path.remove(c_dir)

def test_payloads_to_c_defaults_subtype_when_missing():
    ev = dict(B_EVENT, event_subtype=None, dimension_id=None)
    out = b_payloads_to_c(ev, B_VERIFICATION, c_entity_id="ent_xinghe_001",
                          a_entity_id="ent_xinghe_001", member_b_project_dir=B_DIR)
    assert out["event"]["event_type"] == "financial_distress"

def test_provisional_dimension_scores_mirror_c_pipeline():
    out = b_payloads_to_c(B_EVENT, B_VERIFICATION, c_entity_id="e", a_entity_id="e", member_b_project_dir=B_DIR)
    scores = provisional_dimension_scores([out["event"]], {"evt_1": "verified"})
    assert scores["financial_risk"] == 30.0
    assert scores["legal_regulatory_risk"] is None
    assert sum(DEFAULT_WEIGHTS.values()) == 1.0

def test_document_cache_roundtrip(tmp_path):
    cache = DocumentCache(tmp_path / "docs.json")
    cache.put_many([{"document_id": "A", "title": "a"}, {"document_id": "B", "title": "b"}])
    cache.put_many([{"document_id": "A", "title": "a2"}])
    found, missing = cache.get_many(["A", "Z"])
    assert [d["title"] for d in found] == ["a2"] and missing == ["Z"]
    assert len(DocumentCache(tmp_path / "docs.json").all()) == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests/test_adapters.py -q`
Expected: FAIL（`integration/adapters.py` 不存在）

- [ ] **Step 3: Implement** `adapters.py` 与 `document_cache.py`

`ensure_member_b_importable` 把 `str(member_b_project_dir.resolve())` 插到 `sys.path[0]`（不存在才插）。`b_documents_from_a` 里 `from member_b.adapters.from_a import documents_from_a`；`b_payloads_to_c` 里 `from member_b.adapters.to_c import to_c_payloads`、`from shared.schemas.models import Event, VerificationResult`，`Event.model_validate(event)`、`VerificationResult.model_validate(verification)`，调用 `to_c_payloads(event_model, verification_model)` 后改写。

- [ ] **Step 4: Run test to verify it passes**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests/test_adapters.py -q`
Expected: 5 passed

---

### Task 3: 网关业务编排 collect / match 与 API

**Files:**
- Create: `integration/pipeline.py`
- Create: `integration/api.py`
- Test: `integration/tests/test_gateway_collect_match.py`

**Interfaces:**
- Consumes: Task 1 `GatewaySettings`、`GatewayClients`、`UpstreamError`、`resolve_entry`、`load_entity_map`；Task 2 `b_documents_from_a`、`DocumentCache`。
- Produces:
  - `pipeline.IntegrationPipeline(settings: GatewaySettings, clients: GatewayClients, cache: DocumentCache | None = None)`：
    - `collect(c_entity_id: str, company_name: str | None = None, run_collection: bool = True) -> dict` → `{"a_entity_id": str, "documents": list[dict], "total": int, "sources": [{"source": str, "status": "ok"|"error", "items": int}], "warnings": list[str]}`。解析实体：`resolve_entry(entries, c_entity_id=c_entity_id, company_name=company_name)`，None 则 `raise ValueError(f"unknown entity: c_entity_id={c_entity_id} company_name={company_name}")`。`run_collection=True` 时：`targets = clients.agent1_list_targets()`，找 `company_name` 或任一别名出现在 `target["company_names"]` 的 `target_id`（找不到用 `[]`）；`run = clients.agent1_create_run(target_ids)`；每 `settings.run_poll_interval_seconds` 轮询 `agent1_get_run(run["run_id"])` 直到 `status not in {"queued", "running"}`；超过 `run_poll_timeout_seconds` 追加 warning 并继续。文档 `clients.agent1_list_documents()`；`sources` 来自 `clients.agent1_list_sources()`：`source=source_name`、`status = "error" if health_status == "failed" else "ok"`、`items = last_document_count`，只取 `enabled` 为真的。
    - `match(c_entity_id: str, company_name: str | None, documents: list[dict]) -> dict` → `{"documents": list[dict], "matches": list[dict], "a_entity_id": str}`；对每篇文档 `clients.agent2_match(doc, [a_entity_id])["results"]` 扁平汇总为 `matches`；`b_documents_from_a(...)`；`self.cache.put_many(b_documents)`。
  - `api.create_app(settings: GatewaySettings | None = None, transport: httpx.BaseTransport | None = None) -> FastAPI`；`api.app = create_app()`。
    请求模型：`CollectRequest{c_entity_id: str, company_name: str | None = None, run_collection: bool = True}`、`MatchRequest{c_entity_id: str, company_name: str | None = None, documents: list[dict]}`。
    路由：`POST /api/integration/collect`、`POST /api/integration/match`、`GET /api/integration/entities`（返回 `load_entity_map(settings.entity_map_path)`）、`GET /health`。`ValueError` → 422 `{"detail": str(exc)}`；`UpstreamError` → 502 `{"status": "failed", "errors": [str(exc)]}`。

- [ ] **Step 1: Write the failing test** `integration/tests/test_gateway_collect_match.py`（`TestClient` + 假 httpx handler 按 `(host, path)` 分发；`GatewaySettings(state_dir=tmp_path/".state")`）

```python
import json
import httpx
from fastapi.testclient import TestClient
from integration.api import create_app
from integration.config import GatewaySettings

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能公告", "content": "内容", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "language": "zh",
         "retrieval_target_ids": ["target_xinghe"], "availability_status": "active"}
A_MATCH = {"match_id": "m1", "document_id": "DOC-1", "revision_id": "REV-1", "target_entity_id": "ent_xinghe_001",
           "decision": "direct", "matched_entity_ids": ["ent_xinghe_001"], "match_confidence": 0.92,
           "relation_path": [], "via_entity_ids": [], "needs_human_review": False, "review_reason": None}

class FakeUpstreams:
    def __init__(self, run_statuses=("queued", "success"), sources_health="healthy"):
        self.run_statuses = list(run_statuses); self.sources_health = sources_health
        self.calls = []
    def __call__(self, request):
        self.calls.append((request.url.host, request.url.path))
        host, path = request.url.host, request.url.path
        if host == "agent1" and path == "/api/v1/monitoring/targets":
            return httpx.Response(200, json={"status": "success", "data": [{"target_id": "target_xinghe", "company_names": ["星河智能股份有限公司", "星河智能"]}]})
        if host == "agent1" and path == "/api/v1/monitoring/runs" and request.method == "POST":
            assert json.loads(request.content)["target_ids"] == ["target_xinghe"]
            return httpx.Response(202, json={"status": "success", "data": {"run_id": "run-1", "status": "queued"}})
        if host == "agent1" and path == "/api/v1/monitoring/runs/run-1":
            st = self.run_statuses.pop(0) if len(self.run_statuses) > 1 else self.run_statuses[0]
            return httpx.Response(200, json={"status": "success", "data": {"run_id": "run-1", "status": st}})
        if host == "agent1" and path == "/api/v1/documents":
            return httpx.Response(200, json={"status": "success", "data": {"total": 1, "limit": 500, "offset": 0, "items": [A_DOC]}})
        if host == "agent1" and path == "/api/v1/sources":
            return httpx.Response(200, json={"status": "success", "data": [
                {"source_id": "mock_news", "source_name": "示例财经新闻", "enabled": True, "health_status": self.sources_health, "last_document_count": 1}]})
        if host == "agent2" and path == "/api/v1/entities/match":
            return httpx.Response(200, json={"status": "success", "data": {"document_id": "DOC-1", "revision_id": "REV-1", "results": [A_MATCH]}})
        return httpx.Response(404, json={"detail": f"unexpected {host} {path}"})

def _client(tmp_path, fake, **kw):
    return TestClient(create_app(GatewaySettings(state_dir=tmp_path / ".state", run_poll_interval_seconds=0.0, **kw), transport=httpx.MockTransport(fake)))

def test_collect_runs_a1_and_maps_sources_status(tmp_path):
    fake = FakeUpstreams(sources_health="failed")
    r = _client(tmp_path, fake).post("/api/integration/collect", json={"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 200
    body = r.json()
    assert body["a_entity_id"] == "ent_xinghe_001" and body["total"] == 1 and body["documents"][0]["document_id"] == "DOC-1"
    assert body["sources"] == [{"source": "示例财经新闻", "status": "error", "items": 1}]

def test_collect_resolves_a_entity_id_from_company_name_when_ids_differ(tmp_path):
    fake = FakeUpstreams()
    r = _client(tmp_path, fake).post("/api/integration/collect", json={"c_entity_id": "mon-legacy", "company_name": "星河智造", "run_collection": False})
    assert r.status_code == 200 and r.json()["a_entity_id"] == "ent_xinghe_001"

def test_collect_unknown_entity_is_422(tmp_path):
    r = _client(tmp_path, FakeUpstreams()).post("/api/integration/collect", json={"c_entity_id": "nope", "company_name": "不存在"})
    assert r.status_code == 422 and "unknown entity" in r.json()["detail"]

def test_collect_upstream_down_is_502(tmp_path):
    def down(request): raise httpx.ConnectError("refused", request=request)
    r = _client(tmp_path, down).post("/api/integration/collect", json={"c_entity_id": "ent_xinghe_001"})
    assert r.status_code == 502 and r.json()["status"] == "failed" and r.json()["errors"]

def test_collect_run_poll_timeout_returns_documents_with_warning(tmp_path):
    fake = FakeUpstreams(run_statuses=("running",))
    app = create_app(GatewaySettings(state_dir=tmp_path / ".state", run_poll_interval_seconds=0.0, run_poll_timeout_seconds=0.0), transport=httpx.MockTransport(fake))
    r = TestClient(app).post("/api/integration/collect", json={"c_entity_id": "ent_xinghe_001"})
    assert r.status_code == 200 and r.json()["documents"][0]["document_id"] == "DOC-1"
    assert any("run" in w for w in r.json()["warnings"])

def test_match_returns_b_documents_and_caches_them(tmp_path):
    fake = FakeUpstreams()
    client = _client(tmp_path, fake)
    r = client.post("/api/integration/match", json={"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司", "documents": [A_DOC]})
    assert r.status_code == 200
    body = r.json()
    assert body["documents"][0]["document_id"] == "DOC-1" and body["documents"][0]["entity_id"] == "ent_xinghe_001"
    assert body["matches"][0]["match_id"] == "m1"
    assert json.loads((tmp_path / ".state" / "documents.json").read_text(encoding="utf-8"))["DOC-1"]["entity_id"] == "ent_xinghe_001"

def test_health_and_entities(tmp_path):
    fake = FakeUpstreams()
    client = _client(tmp_path, fake)
    assert client.get("/api/integration/entities").json()[0]["a_entity_id"] == "ent_xinghe_001"
    h = client.get("/health")
    assert h.status_code == 200 and set(h.json()["upstreams"]) == {"agent1", "agent2", "member_b", "member_c"}
```

注：`GatewaySettings` 字段名用 `run_poll_interval_seconds` / `run_poll_timeout_seconds`（Task 1 已定义），`/health` 的 `probe` 对假 upstream 的 `/health`（A1/A2/B）和 `/api/health`（C）会拿到 404（FakeUpstreams 返回 404）→ `probe` 视为 False，不影响 200 返回。

- [ ] **Step 2: Run test to verify it fails**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests/test_gateway_collect_match.py -q`
Expected: FAIL（`integration.api` 不存在）

- [ ] **Step 3: Implement** `integration/pipeline.py`、`integration/api.py`

`create_app` 里把 `pipeline = IntegrationPipeline(settings, GatewayClients(settings, transport=transport), DocumentCache(settings.state_dir / "documents.json"))` 放进 `app.state`；路由函数从 `request.app.state.pipeline` 取。`/health` 对四个上游并行或顺序 `clients.probe(url)`（A1/A2/B 用 `{url}/health`，C 用 `{url}/api/health`）返回布尔。

- [ ] **Step 4: Run test to verify it passes**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests/test_gateway_collect_match.py -q`
Expected: 7 passed

---

### Task 4: 网关 detect / verify 端点（含 document_ids 与缓存回查）

**Files:**
- Modify: `integration/pipeline.py`（加 `detect`、`verify`）
- Modify: `integration/api.py`（加 `DetectRequest`、`VerifyRequest` 与路由）
- Modify: `integration/tests/test_gateway_collect_match.py` 里的 `FakeUpstreams`（加 B 的 `/events/detect`、`/evidence/verify` 响应）或新建 `integration/tests/test_gateway_detect_verify.py`（**新建**，自带独立 fake）
- Test: `integration/tests/test_gateway_detect_verify.py`

**Interfaces:**
- Produces（`IntegrationPipeline` 方法）：
  - `detect(documents: list[dict] | None = None, document_ids: list[str] | None = None, task_id: str | None = None) -> dict` → B 响应原样 `{events, review_items, ignored_documents, ...}` 外加 `warnings: list[str]`。有 `documents` 用它们并 `cache.put_many`；否则 `cache.get_many(document_ids)`，missing 写入 `warnings`；没有任何文档时 `documents=[]` 也照常调用（B 会 422 → 502）。
  - `verify(c_entity_id: str, events: list[dict], documents: list[dict] | None = None, task_id: str | None = None) -> dict` → `{"a_entity_id": str, "results": [{"event_id": str, "verification": dict, "c_event": dict, "c_evidence": list[dict]}], "warnings": list[str]}`。对每个事件：池 = `documents`（若提供）否则 `cache.all()`；相关 = 池中 `document_id in event.get("document_ids", [])`；相关为空则取整个池并追加 warning `f"event {event_id}: no related documents found; using all {len(pool)} documents"`；调 `clients.member_b_verify(event, related, task_id)` → `verification`；`b_payloads_to_c(event, verification, c_entity_id=c_entity_id, a_entity_id=a_entity_id, member_b_project_dir=...)`。
  - 请求模型：`DetectRequest{documents: list[dict] | None = None, document_ids: list[str] | None = None, task_id: str | None = None}`、`VerifyRequest{c_entity_id: str, events: list[dict], documents: list[dict] | None = None, task_id: str | None = None}`；路由 `POST /api/integration/detect`、`POST /api/integration/verify`。

- [ ] **Step 1: Write the failing test** `integration/tests/test_gateway_detect_verify.py`

```python
import json
import httpx
from fastapi.testclient import TestClient
from integration.api import create_app
from integration.config import GatewaySettings

B_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1, "source": "示例财经新闻",
         "title": "星河智能违约", "published_at": "2026-12-18T09:00:00+08:00", "url": "https://example.com/1",
         "content": "内容", "entity_id": "ent_xinghe_001", "entity_name": "星河智能股份有限公司",
         "match_confidence": 0.92, "match_decision": "direct", "needs_human_review": False,
         "source_type": "mainstream_news", "is_reprint": False, "metadata": {}}
B_EVENT = {"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "financial",
           "event_subtype": "financial_distress", "dimension_id": "financial_risk", "event_title": "星河智能违约",
           "event_time": "2026-12-18", "event_status": "new", "event_severity": "critical", "description": "desc",
           "document_ids": ["DOC-1"], "timeline": [{"event_time": "2026-12-18", "document_id": "DOC-1", "note": None, "status": "new"}]}
B_VERIFICATION = {"event_id": "evt_1", "verification_status": "verified", "independent_sources": 1,
                  "independent_sources_total": 1, "supporting_evidence": ["evd_1"], "contradicting_evidence": [],
                  "unverified_claims": [], "contradictions": [], "needs_human_review": False, "review_reasons": [],
                  "created_at": "2026-12-18T10:00:00+00:00",
                  "evidence": [{"evidence_id": "evd_1", "document_id": "DOC-1", "revision_id": "REV-1", "source": "示例财经新闻",
                                "source_type": "mainstream_news", "url": "https://example.com/1",
                                "published_at": "2026-12-18T09:00:00+08:00", "independence_group": "grp_1",
                                "reliability_score": 0.8, "verification_status": "verified", "supports_event": True,
                                "claims": {}, "snippet": ""}]}

def _fake(seen):
    def handler(request):
        host, path = request.url.host, request.url.path
        if host == "member_b" and path == "/events/detect":
            seen["detect_body"] = json.loads(request.content)
            return httpx.Response(200, json={"events": [B_EVENT], "review_items": [], "ignored_documents": []})
        if host == "member_b" and path == "/evidence/verify":
            seen["verify_body"] = json.loads(request.content)
            return httpx.Response(200, json={"task_id": "t", "result": B_VERIFICATION})
        return httpx.Response(404, json={"detail": f"unexpected {host} {path}"})
    return handler

def _client(tmp_path, seen):
    return TestClient(create_app(GatewaySettings(state_dir=tmp_path / ".state"), transport=httpx.MockTransport(_fake(seen))))

def test_detect_with_documents_caches_and_returns_b_response(tmp_path):
    seen = {}
    r = _client(tmp_path, seen).post("/api/integration/detect", json={"documents": [B_DOC], "task_id": "task-1"})
    assert r.status_code == 200 and r.json()["events"][0]["event_id"] == "evt_1"
    assert seen["detect_body"]["documents"][0]["document_id"] == "DOC-1" and seen["detect_body"]["task_id"] == "task-1"

def test_detect_with_document_ids_reads_cache_and_warns_missing(tmp_path):
    seen = {}
    client = _client(tmp_path, seen)
    client.post("/api/integration/detect", json={"documents": [B_DOC]})
    r = client.post("/api/integration/detect", json={"document_ids": ["DOC-1", "DOC-MISSING"]})
    assert r.status_code == 200 and [d["document_id"] for d in seen["detect_body"]["documents"]] == ["DOC-1"]
    assert any("DOC-MISSING" in w for w in r.json()["warnings"])

def test_verify_uses_related_documents_and_rewrites_entity(tmp_path):
    seen = {}
    client = _client(tmp_path, seen)
    r = client.post("/api/integration/verify", json={"c_entity_id": "c-9", "events": [B_EVENT], "documents": [B_DOC]})
    assert r.status_code == 200
    res = r.json()["results"][0]
    assert res["c_event"]["entity_id"] == "c-9"
    assert res["c_event"]["structured_attributes"]["a_entity_id"] == "ent_xinghe_001"
    assert res["c_event"]["event_type"] == "financial_distress"
    assert res["c_evidence"][0]["evidence_id"] == "evd_1"
    assert [d["document_id"] for d in seen["verify_body"]["documents"]] == ["DOC-1"]

def test_verify_falls_back_to_cached_documents_with_warning(tmp_path):
    seen = {}
    client = _client(tmp_path, seen)
    r = client.post("/api/integration/verify", json={"c_entity_id": "ent_xinghe_001", "events": [dict(B_EVENT, document_ids=[])]})
    # 缓存为空 → 池为空 → 用全部（0 篇）并带 warning；B 仍然被调用
    assert r.status_code == 200 and any("no related documents" in w for w in r.json()["warnings"])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests/test_gateway_detect_verify.py -q`
Expected: FAIL（404 / 方法不存在）

- [ ] **Step 3: Implement** `detect`、`verify` 方法与两个路由（错误映射同 Task 3）

- [ ] **Step 4: Run test to verify it passes**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests/test_gateway_detect_verify.py -q`
Expected: 4 passed

---

### Task 5: 网关 `/run` 全链路、README 与 requirements

**Files:**
- Modify: `integration/pipeline.py`（加 `run`）
- Modify: `integration/api.py`（加 `RunRequest`、`POST /api/integration/run`）
- Create: `integration/README.md`
- Test: `integration/tests/test_gateway_run.py`

**Interfaces:**
- Consumes: Task 1–4 全部。
- Produces: `IntegrationPipeline.run(c_entity_id: str, company_name: str | None = None, run_collection: bool = True, weights: dict[str, float] | None = None) -> dict`：
  - 依次 `steps`：`collect`、`match`、`detect`、`verify`、`ingest`、`assess`、`impact`、`alert`；每步 `{"name", "status": "success"|"failed"|"skipped", "duration_ms", "summary": dict}`。
  - collect 失败/未知实体 → 其余步骤 `skipped`，`status="failed"`，返回。match/detect/verify 失败 → 记错并 `partial`（跳过依赖步骤：match 失败则 detect/verify/ingest/assess/impact/alert skipped；verify 失败仍可 ingest 已产出事件但 assess/impact/alert 仍执行；不需要处理 verify 部分结果）。
  - ingest：`clients.member_c_ingest_events([r["c_event"] for r in results])` 与 `member_c_ingest_evidence([e for r in results for e in r["c_evidence"]])`；`summary={"events": len, "evidence": len, "response": {...}}`。
  - assess：`dimension_scores = provisional_dimension_scores(c_events, status_by_event)`，`status_by_event = {r["event_id"]: r["verification"]["verification_status"] for r in results}`，`weights = weights or DEFAULT_WEIGHTS`；`clients.member_c_assess(c_entity_id, weights, dimension_scores)`。
  - impact：`clients.member_c_create_impact(c_entity_id)`。
  - alert：`clients.member_c_evaluate_alerts(c_entity_id)`。
  - 返回 `{"task_id": "int-" + uuid4().hex[:10], "status": "ok"|"partial"|"failed", "entity_id": c_entity_id, "documents": len(documents), "events": events, "evidence": [e["evidence_id"] for ...], "ingest": ..., "assessment": ..., "impact": ..., "alerts": ..., "steps": steps, "errors": errors, "warnings": warnings}`。
  - `RunRequest{c_entity_id: str, company_name: str | None = None, run_collection: bool = True, weights: dict[str, float] | None = None}`。

- [ ] **Step 1: Write the failing test** `integration/tests/test_gateway_run.py`：一个 `StatefulFake` handler 覆盖上一步所有上游（复用 Task 3/4 的 A_DOC/A_MATCH/B_DOC/B_EVENT/B_VERIFICATION 常量，直接复制定义），C 端记录请求并返回 `{"risk_score": 30.0, ...}`、`{"impact_id": "imp-1"}`、`{"alerts": []}`。断言：

```python
def test_run_happy_path_calls_steps_in_order(tmp_path):
    seen = {}
    r = client.post("/api/integration/run", json={"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司"})
    body = r.json()
    assert r.status_code == 200 and body["status"] == "ok"
    assert [s["name"] for s in body["steps"]] == ["collect", "match", "detect", "verify", "ingest", "assess", "impact", "alert"]
    assert all(s["status"] == "success" for s in body["steps"])
    assert seen["c_calls"] == [
        ("POST", "/api/corporate/events"), ("POST", "/api/corporate/evidence"),
        ("POST", "/api/corporate/entities/ent_xinghe_001/assess"),
        ("POST", "/api/agent6/entities/ent_xinghe_001/impact-assessments"),
        ("POST", "/api/agent6/entities/ent_xinghe_001/alerts/evaluate"),
    ]
    assert body["assessment"]["risk_score"] == 30.0
    assess_body = seen["bodies"]["/api/corporate/entities/ent_xinghe_001/assess"]
    assert assess_body["dimension_scores"]["financial_risk"] == 30.0
    assert assess_body["dimension_scores"]["legal_regulatory_risk"] is None
    assert assess_body["weights"] == {
        "financial_risk": 1/6, "legal_regulatory_risk": 1/6, "reputation_risk": 1/6,
        "operational_risk": 1/6, "transaction_risk": 1/6, "cyber_network_risk": 1/6}

def test_run_records_partial_failure_when_b_detect_fails(tmp_path):
    # member_b /events/detect 返回 503
    body = client.post("/api/integration/run", json={"c_entity_id": "ent_xinghe_001"}).json()
    assert body["status"] == "partial"
    assert any("member_b" in e for e in body["errors"])
    assert [s["status"] for s in body["steps"]][:4] == ["success", "success", "failed", "skipped"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests/test_gateway_run.py -q`
Expected: FAIL（404）

- [ ] **Step 3: Implement** `run` 与路由；`integration/README.md` 写清端口、启动顺序（A1/A2/B/C/网关的 uvicorn 命令）、env 变量、`curl` 示例（`/api/integration/run` 与 C external 模式的 `POST /api/orchestrator/tasks`）

- [ ] **Step 4: Run test to verify it passes**

Run: `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests -q`
Expected: 全部通过（7+5+7+4+2 = 25 passed）

---

### Task 6: C 配置开关 + Agent 5 入库幂等

**Files:**
- Modify: `Agent5,6/backend/app/shared/core/config.py`（`Settings` 加 `orchestrator_agent_mode: Literal["internal","external"] = "internal"`、`integration_gateway_url: str = "http://127.0.0.1:8200"`、`integration_timeout_seconds: float = 30.0`）
- Modify: `Agent5,6/backend/app/agents/agent5/services/service.py`（`ingest_events`、`ingest_evidence`）
- Create: `Agent5,6/backend/tests/test_integration_ingest_idempotent.py`

**Interfaces:**
- Produces: `ingest_events` 返回 `{"ingested": [...], "skipped_existing": [...], "dropped_duplicates": [...], "dropped_cluster_members": [...]}`；`ingest_evidence` 返回 `{"ingested": int, "skipped_existing": [...]}`。已存在判定在查库（`CorporateRiskEvent.event_id` / `Evidence.evidence_id`）与同批次内去重；首次写入语义不变。
- `settings.orchestrator_agent_mode`、`settings.integration_gateway_url`、`settings.integration_timeout_seconds` 供 Task 7/8 在调用时读取（不要 import 成模块常量）。

- [ ] **Step 1: Write the failing test** `Agent5,6/backend/tests/test_integration_ingest_idempotent.py`

```python
def test_ingest_is_idempotent(client):
    from app.agents.agent5.services.service import CorporateRiskService
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.schemas.corporate import RiskEventInput
    event = {"event_id": "evt-idem-1", "entity_id": "ent_xinghe_001", "event_type": "financial_distress",
             "event_time": "2026-12-18T00:00:00+00:00", "description": "d", "event_cluster_id": "evt-idem-1",
             "evidence_ids": [], "structured_attributes": {}}
    evidence = {"evidence_id": "evd-idem-1", "event_id": "evt-idem-1", "source_url": "https://example.com/1",
                "verification_status": "verified", "source_reliability": 0.8,
                "published_at": "2026-12-18T09:00:00+08:00", "verified_at": None,
                "contradiction_group_id": None, "verification_notes": "n"}
    RiskEventInput.model_validate(event)
    with SessionLocal() as db:
        svc = CorporateRiskService(db)
        first = svc.ingest_events([event, event])
        second = svc.ingest_events([event])
        assert first["ingested"] == ["evt-idem-1"] and first["dropped_duplicates"] == ["evt-idem-1"]
        assert second["ingested"] == [] and second["skipped_existing"] == ["evt-idem-1"]
        ev1 = svc.ingest_evidence([evidence])
        ev2 = svc.ingest_evidence([evidence])
        assert ev1 == {"ingested": 1, "skipped_existing": []}
        assert ev2 == {"ingested": 0, "skipped_existing": ["evd-idem-1"]}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd C:/Users/yingm/Desktop/CURisk/Agent5,6/backend && py -m pytest tests/test_integration_ingest_idempotent.py -q`
Expected: FAIL（第二次 ingest `ingested` 非空 / 主键报错 / 缺 `skipped_existing`）

- [ ] **Step 3: Implement** 幂等跳过（`ingest_events` 在 `dedup.kept` 基础上过滤已存在 ID；`ingest_evidence` 逐条查已存在）

- [ ] **Step 4: Run test to verify it passes + 回归既有 Agent 5 测试**

Run: `py -m pytest tests/test_integration_ingest_idempotent.py tests/test_corporate_scoring.py tests/test_corporate_contract.py tests/test_corporate_integration.py -q`
Expected: 全部 passed

---

### Task 7: C `external_agents.py`（GatewayClient + collect / match）

**Files:**
- Create: `Agent5,6/backend/app/services/orchestrator/external_agents.py`
- Test: `Agent5,6/backend/tests/test_external_agents_collect_match.py`

**Interfaces:**
- Produces:
  - `external_agents.GatewayError(RuntimeError)`
  - `external_agents.GatewayClient(base_url: str, timeout: float, transport: httpx.BaseTransport | None = None)`：`get_entities() -> list[dict]`、`collect(c_entity_id, company_name, run_collection=True) -> dict`、`match(c_entity_id, company_name, documents) -> dict`、`detect(document_ids, task_id=None) -> dict`、`verify(c_entity_id, events, task_id=None) -> dict`（后两个在 Task 8 用，类先在 `GatewayClient` 里预留方法签名）；非 2xx/网络错误 → `GatewayError(f"integration gateway {base_url}: ...")`。
  - `external_agents.build_gateway_client() -> GatewayClient`（读 `settings.orchestrator_agent_mode` 无关，读 `settings.integration_gateway_url/timeout`；测试 `monkeypatch.setattr(external_agents, "build_gateway_client", lambda: GatewayClient("http://gw", 5.0, transport=MockTransport(...)))`）。
  - `external_agents.is_external_mode() -> bool`（`settings.orchestrator_agent_mode == "external"`）。
  - `external_agents.find_entity_entry(company_name: str) -> dict | None`（GET `/api/integration/entities`，按 `company_name`/`aliases` 忽略大小写匹配）。
  - `external_agents.collect(db, target, state, run_collection: bool = True) -> tuple[list[dict], list[MonitorDocument], str]`：调 `client.collect(target.entity_id, target.company_name, run_collection)`；把 `resp["documents"]`（A 的 MonitoringDocument JSON）存 `state["a_documents"]`；每篇落库 `MonitorDocument(document_id, source_name=doc["source"]["source_name"], title=doc["title"], content=doc["content"], url=doc.get("canonical_url") or doc["url"], published_at=datetime.fromisoformat(...) if present, fetched_at=datetime.fromisoformat(doc["fetched_at"]), content_hash=doc["content_hash"])`，按 `document_id` 或 `content_hash` 已存在则跳过；`db.commit()`；返回 `(resp["sources"], new_docs, run_status)`，`run_status` = 全部来源 `error` 时 `"failed"`，部分 error 时 `"partial"`，否则 `"completed"`（sources 为空 → `"completed"`）。
  - `external_agents.match(db, target, state, docs: list[MonitorDocument]) -> list[MonitorDocument]`：`client.match(target.entity_id, target.company_name, state.get("a_documents") or [])`；用 `resp["matches"]` 按 `document_id` 建索引（同一文档多条结果时优先 `target_entity_id == target.entity_id`，否则取第一条）；决策映射 `_map_match_status(match) -> str`：`needs_human_review` 为真或 `decision == "ambiguous"` 或 `match_confidence < 0.6` → `"needs_review"`；`decision in ("direct", "indirect")` → `"matched"`；其余（含无 match）→ `"unmatched"`。对 `docs` 逐篇更新 `entity_id`（matched/needs_review 设为 `target.entity_id`）、`match_status`、`match_confidence`（无则 0.0）、`matched_on`（`decision` 或 `review_reason`）；`db.commit()`；返回 matched + needs_review 的文档列表。

- [ ] **Step 1: Write the failing test** `Agent5,6/backend/tests/test_external_agents_collect_match.py`

```python
import httpx
from app.services.orchestrator import external_agents
from app.services.monitoring.service import MonitoringService

def _fake_gateway(responses, seen):
    def handler(request):
        seen.append((request.method, request.url.path, request.content))
        return httpx.Response(200, json=responses[request.url.path])
    return httpx.MockTransport(handler)

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能公告", "content": "内容", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "content_hash": "h1", "language": "zh"}
A_DOC_2 = dict(A_DOC, document_id="DOC-2", title="无关新闻", content_hash="h2", canonical_url="https://example.com/2", url="https://example.com/2")
COLLECT = {"a_entity_id": "ent_xinghe_001", "documents": [A_DOC, A_DOC_2], "total": 2,
           "sources": [{"source": "示例财经新闻", "status": "ok", "items": 2}], "warnings": []}
MATCHES = {"a_entity_id": "ent_xinghe_001", "documents": [], "matches": [
    {"match_id": "m1", "document_id": "DOC-1", "target_entity_id": "ent_xinghe_001", "decision": "direct", "match_confidence": 0.92, "needs_human_review": False, "review_reason": None},
    {"match_id": "m2", "document_id": "DOC-2", "target_entity_id": "ent_xinghe_001", "decision": "ambiguous", "match_confidence": 0.55, "needs_human_review": True, "review_reason": "same name"}]}

def _patch(monkeypatch, transport):
    monkeypatch.setattr(external_agents, "build_gateway_client", lambda: external_agents.GatewayClient("http://gw", 5.0, transport=transport))

def test_collect_persists_monitor_documents_and_is_idempotent(client, monkeypatch):
    seen = []
    _patch(monkeypatch, _fake_gateway({"/api/integration/collect": COLLECT}, seen))
    from app.shared.core.database import SessionLocal
    with SessionLocal() as db:
        target = MonitoringService(db).create_target("星河智能股份有限公司", entity_id="ent_xinghe_001")
        state = {}
        out = external_agents.collect(db, target, state)
        assert out[0] == COLLECT["sources"] and out[2] == "completed"
        assert [d.document_id for d in out[1]] == ["DOC-1", "DOC-2"] and state["a_documents"][0]["document_id"] == "DOC-1"
        again = external_agents.collect(db, target, state)
        assert again[1] == []
        assert db.query(type(target)).count() == 1

def test_match_maps_decisions_to_c_statuses(client, monkeypatch):
    seen = []
    _patch(monkeypatch, _fake_gateway({"/api/integration/collect": COLLECT, "/api/integration/match": MATCHES}, seen))
    from app.shared.core.database import SessionLocal
    with SessionLocal() as db:
        target = MonitoringService(db).create_target("星河智能股份有限公司", entity_id="ent_xinghe_001")
        state = {}
        _, docs, _ = external_agents.collect(db, target, state)
        matched = external_agents.match(db, target, state, docs)
        assert {d.document_id: d.match_status for d in matched} == {"DOC-1": "matched", "DOC-2": "needs_review"}
        assert all(d.entity_id == "ent_xinghe_001" for d in matched)

def test_gateway_client_raises_gateway_error_with_url():
    def handler(request): raise httpx.ConnectError("refused", request=request)
    c = external_agents.GatewayClient("http://gw:8200", 1.0, transport=httpx.MockTransport(handler))
    try:
        c.get_entities()
    except external_agents.GatewayError as exc:
        assert "http://gw:8200" in str(exc)
    else:
        raise AssertionError("expected GatewayError")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd C:/Users/yingm/Desktop/CURisk/Agent5,6/backend && py -m pytest tests/test_external_agents_collect_match.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: Implement** `GatewayClient`、`collect`、`match`（及 Task 8 会用到的 `detect`、`verify` 方法）

- [ ] **Step 4: Run test to verify it passes**

Run: `cd C:/Users/yingm/Desktop/CURisk/Agent5,6/backend && py -m pytest tests/test_external_agents_collect_match.py -q`
Expected: 3 passed

---

### Task 8: C `external_agents` detect / verify / verify_existing + executor 分发 + resolve_target

**Files:**
- Modify: `Agent5,6/backend/app/services/orchestrator/external_agents.py`
- Modify: `Agent5,6/backend/app/services/orchestrator/executor.py`
- Modify: `Agent5,6/backend/app/services/orchestrator/service.py`（`resolve_target`）
- Test: `Agent5,6/backend/tests/test_external_orchestrator.py`

**Interfaces:**
- Produces（`external_agents`）：
  - `detect(db, target, state, docs: list[MonitorDocument], task_id: str | None = None) -> tuple[list[CorporateRiskEvent], list[dict]]`：`document_ids=[d.document_id for d in docs]`；`resp = client.detect(document_ids, task_id)`；对 `resp["events"]` 中每个事件（按 `event.get("entity_id")` 属于 `target.entity_id` 或 A 侧 ID 的都收；若事件 `entity_id` 既不等于 `target.entity_id` 且 map 无对应则收下并在 dict 标注——简化：全部收下，因为网关只返回该实体的文档产生的事件）落库 `CorporateRiskEvent`（`event_id` 已存在跳过）：`event_type = event.get("event_subtype") or event["event_type"]`、`dimension_id = event.get("dimension_id")`、`event_time = datetime.fromisoformat(event["event_time"])`（date 串 `"2026-12-18"` 也兼容：`datetime.fromisoformat("2026-12-18")` 得到午夜 naive，需 `.replace(tzinfo=timezone.utc)` 当 naive）、`description = event["event_title"]`、`event_cluster_id = event["event_id"]`、`evidence_ids = []`、`structured_attributes = {"monitoring": {<首篇文档 document_id、source_name=B 文档 source（需从 event 的首个文档映射？不可得时用 "member_b"）、url、reported_at=event_time iso、collected_at=now iso、event_time_source="published_at"、is_duplicate_report=False、duplicate_of=None、matched_keywords=[]、match_status="matched">}, "b_event": event}`。`new_event_dicts` 每项：`event_id, event_type, dimension_id, event_time (iso), title=event["event_title"], source_name, document_id=event["document_ids"][0] if any else None, match_status="matched", b_event=event`。`db.commit()`；返回 `(rows, dicts)`。`document_ids` 为空时 `rows, dicts = [], []`。
  - `verify(db, target, rows: list[CorporateRiskEvent], dicts: list[dict]) -> list[dict]`：`events=[d["b_event"] for d in dicts if d.get("b_event")]`；空则返回 `[]`；`resp = client.verify(target.entity_id, events)`；建立 `by_event`；对每个结果：`c_evidence` 中已存在 `evidence_id` 跳过否则 `db.add(Evidence(evidence_id, event_id, source_url, verification_status, source_reliability, published_at=datetime.fromisoformat(...), verified_at=parse or None, contradiction_group_id, verification_notes))`；找到 `CorporateRiskEvent` 行（event_id 匹配）追加 `evidence_ids` 与 `structured_attributes` 副本写回：`row.structured_attributes = {**row.structured_attributes, "verification": {k: verification.get(k) for k in ("verification_status","needs_human_review","review_reasons","independent_sources","contradictions")}}`；为 `new_evidence_dicts` 追加 `{evidence_id, event_id, verification_status, source_name=item["source"], source_reliability, independent_sources=<支持该事件的独立来源名列表>, is_reprint=<同 independence_group 出现多次>}`（`source_name` 从 verification.evidence 中按 evidence_id 匹配；`independent_sources` = 该事件 verification.evidence 中 `supports_event=True` 的不同 `source` 名列表，无则 `[]`）；对 `dicts` 每项写入 `verification_status`（`by_event.get(event_id, {}).get("verification_status", "pending")`）、`needs_human_review`、`review_reasons`、`independent_sources`（int）。`db.commit()`；返回 `new_evidence_dicts`。
  - `verify_existing(db, target) -> tuple[list[dict], list[dict]]`：`rows = db.query(CorporateRiskEvent).filter(entity_id==target.entity_id).all()`；`existing_ev = {e.event_id for Evidence rows of these events}`；`pending = [r for r in rows if r.event_id not in existing_ev and (r.structured_attributes or {}).get("b_event")]`；`dicts = [{"event_id": r.event_id, "event_type": r.event_type, "dimension_id": r.dimension_id, "event_time": r.event_time.isoformat() if r.event_time else None, "title": r.description, "source_name": ((r.structured_attributes or {}).get("verification") or {}).get("source_name") or ((r.structured_attributes or {}).get("monitoring") or {}).get("source_name"), "b_event": r.structured_attributes["b_event"]} for r in pending]`；`ev = verify(db, target, pending, dicts)`；返回 `(dicts, ev)`。
  - `run_resume_step_*` 不需要；executor 直接调上述函数。
- `executor.py`：
  - 顶部 `from app.services.orchestrator import external_agents` 与 `from app.shared.core.config import settings`。
  - 新增模块级分发函数（签名与 pipeline 对应函数一致）：
    `_collect(db, target, state, fetch_fn=None)` / `_match(db, target, state, docs)` / `_detect(db, target, state, docs, task_id=None)` / `_verify(db, target, state, rows, dicts)`：`external_agents.is_external_mode()` 为真时调 `external_agents.collect/match/detect/verify`，否则调 `pipeline.agent1_collect/agent2_match/agent3_detect/agent4_verify`。
  - `_run_step(db, target, state, action, fetch_fn=None, task_id=None)`：collect/match/detect/verify 四个分支改调分发函数；external 模式下 out 加 `out["via"] = "external"`（仅当 `external_agents.is_external_mode()`）；`verify_existing` 分支最前加：external 时 `pending_dicts, ev = external_agents.verify_existing(db, target)`，设 `state["new_event_dicts"] = pending_dicts`、`state["new_evidence_dicts"] = ev`，out 同现有字段并加 `via="external"`，返回 `out, "success"`。`run_task` 里调用处改为 `_run_step(db, target, state, action, fetch_fn, task_id=task.task_id)`。
  - 自动补证循环（`run_task` 内 `pipeline.agent1_collect/agent2_match/agent3_detect/agent4_verify`）与 `resume_task` 内 3 处直接调用（confirmed entity reviews 的 `agent3_detect`；more_evidence 的 `agent1_collect/agent2_match/agent3_detect`；unverified 的 `agent4_verify`）全部改为分发函数。
- `service.py` `resolve_target`：在 `for t in ms.list_targets(): if 名称相同: return t` 之后、`return ms.create_target(name)` 之前插入：若 `external_agents.is_external_mode()`，`entry = external_agents.find_entity_entry(name)`；非空则 `existing = ms.get_target(entry["c_entity_id"])`，存在返回之，否则 `return ms.create_target(entry["company_name"], aliases=entry.get("aliases"), entity_id=entry["c_entity_id"])`。

- [ ] **Step 1: Write the failing test** `Agent5,6/backend/tests/test_external_orchestrator.py`

```python
import json
import httpx
import pytest
from app.services.orchestrator import external_agents

def _gw_responses():
    return {
        "/api/integration/entities": [{"c_entity_id": "ent_xinghe_001", "a_entity_id": "ent_xinghe_001",
                                       "company_name": "星河智能股份有限公司", "aliases": ["星河智能"]}],
        "/api/integration/collect": {"a_entity_id": "ent_xinghe_001", "total": 1, "warnings": [],
                                     "sources": [{"source": "示例财经新闻", "status": "ok", "items": 1}],
                                     "documents": [{"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
                                                    "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
                                                    "title": "星河智能面临诉讼", "content": "……", "published_at": "2026-12-18T09:00:00+08:00",
                                                    "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
                                                    "canonical_url": "https://example.com/1", "source_item_id": "s1", "content_hash": "h1"}]},
        "/api/integration/match": {"a_entity_id": "ent_xinghe_001", "documents": [],
                                   "matches": [{"match_id": "m1", "document_id": "DOC-1", "target_entity_id": "ent_xinghe_001",
                                                "decision": "direct", "match_confidence": 0.92, "needs_human_review": False, "review_reason": None}]},
        "/api/integration/detect": {"events": [{"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "legal_regulatory",
                                                "event_subtype": "lawsuit", "dimension_id": "legal_regulatory_risk",
                                                "event_title": "星河智能面临诉讼", "event_time": "2026-12-18", "event_status": "new",
                                                "event_severity": "high", "description": "desc", "document_ids": ["DOC-1"],
                                                "timeline": [{"event_time": "2026-12-18", "document_id": "DOC-1", "note": None, "status": "new"}]}],
                                    "review_items": [], "ignored_documents": []},
        "/api/integration/verify": {"a_entity_id": "ent_xinghe_001", "warnings": [], "results": [{
            "event_id": "evt_1",
            "verification": {"event_id": "evt_1", "verification_status": "verified", "independent_sources": 2, "independent_sources_total": 2,
                             "supporting_evidence": ["evd_1", "evd_2"], "contradicting_evidence": [], "unverified_claims": [],
                             "contradictions": [], "needs_human_review": False, "review_reasons": [], "created_at": "2026-12-18T10:00:00+00:00",
                             "evidence": [
                                 {"evidence_id": "evd_1", "document_id": "DOC-1", "source": "示例财经新闻", "source_type": "mainstream_news", "url": "https://example.com/1", "published_at": "2026-12-18T09:00:00+08:00", "independence_group": "g1", "reliability_score": 0.8, "verification_status": "verified", "supports_event": True, "claims": {}, "snippet": ""},
                                 {"evidence_id": "evd_2", "document_id": "DOC-2", "source": "示例监管公告", "source_type": "regulator", "url": "https://example.com/2", "published_at": "2026-12-18T09:30:00+08:00", "independence_group": "g2", "reliability_score": 0.9, "verification_status": "verified", "supports_event": True, "claims": {}, "snippet": ""}]},
            "c_event": {"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "lawsuit", "event_time": "2026-12-18T00:00:00+00:00", "description": "星河智能面临诉讼", "event_cluster_id": "evt_1", "evidence_ids": ["evd_1", "evd_2"], "structured_attributes": {}},
            "c_evidence": [
                {"evidence_id": "evd_1", "event_id": "evt_1", "source_url": "https://example.com/1", "verification_status": "verified", "source_reliability": 0.8, "published_at": "2026-12-18T09:00:00+08:00", "verified_at": "2026-12-18T10:00:00+00:00", "contradiction_group_id": None, "verification_notes": "x"},
                {"evidence_id": "evd_2", "event_id": "evt_1", "source_url": "https://example.com/2", "verification_status": "verified", "source_reliability": 0.9, "published_at": "2026-12-18T09:30:00+08:00", "verified_at": "2026-12-18T10:00:00+00:00", "contradiction_group_id": None, "verification_notes": "x"}]}]},
    }

def _install_fake(monkeypatch, responses):
    def handler(request):
        return httpx.Response(200, json=responses[request.url.path])
    monkeypatch.setattr(external_agents, "build_gateway_client",
                        lambda: external_agents.GatewayClient("http://gw", 5.0, transport=httpx.MockTransport(handler)))

def test_full_external_task_runs_a_b_and_c_steps(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    _install_fake(monkeypatch, _gw_responses())
    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201
    task = r.json()
    assert task["entity_id"] == "ent_xinghe_001"
    steps = task["steps"]
    assert [s["action"] for s in steps] == ["collect", "match", "detect", "verify", "assess", "alert"]
    assert all(s["status"] == "success" for s in steps)
    assert all(s["output_summary"].get("via") == "external" for s in steps[:4])
    assert task["result"]["events"][0]["event_id"] == "evt_1"
    assert task["result"]["events"][0]["verification_status"] == "verified"
    assert task["result"]["assessment"]["risk_score"] == 30.0
    assert len(task["result"]["evidence"]) == 2

def test_second_external_task_does_not_duplicate_rows(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    _install_fake(monkeypatch, _gw_responses())
    client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
    from app.models.monitoring_entities import MonitorDocument
    with SessionLocal() as db:
        assert db.query(MonitorDocument).filter(MonitorDocument.document_id == "DOC-1").count() == 1
        assert db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == "evt_1").count() == 1
        assert db.query(Evidence).filter(Evidence.evidence_id.in_(["evd_1", "evd_2"])).count() == 2

def test_detect_without_subtype_uses_event_type(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    responses = _gw_responses()
    responses["/api/integration/detect"]["events"][0].update(event_subtype=None, dimension_id=None)
    responses["/api/integration/verify"]["results"] = []
    _install_fake(monkeypatch, responses)
    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201
    assert r.json()["result"]["events"][0]["event_type"] == "legal_regulatory"

def test_external_step_failure_is_traced(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    def handler(request):
        if request.url.path == "/api/integration/entities":
            return httpx.Response(200, json=_gw_responses()["/api/integration/entities"])
        raise httpx.ConnectError("gateway down", request=request)
    monkeypatch.setattr(external_agents, "build_gateway_client",
                        lambda: external_agents.GatewayClient("http://gw:8200", 1.0, transport=httpx.MockTransport(handler)))
    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201
    task = r.json()
    assert task["steps"][0]["status"] == "failed" and "http://gw:8200" in task["steps"][0]["output_summary"]["error"]
    assert task["status"] == "completed"  # 与 internal 的一致：单步失败不崩任务；具体状态以 executor 现状为准
```

注：`test_external_step_failure_is_traced` 里 `task["status"]` 的断言以 executor 现有逻辑为准——collect 失败时 `state["sources"]` 为空，`all_failed` 为 False → `completed`；若实现后发现不同，按真实行为修正该断言并在报告里说明。

- [ ] **Step 2: Run test to verify it fails**

Run: `cd C:/Users/yingm/Desktop/CURisk/Agent5,6/backend && py -m pytest tests/test_external_orchestrator.py -q`
Expected: FAIL（external 模式未实现，unknown company / 旧 pipeline 被调用）

- [ ] **Step 3: Implement** `external_agents` 其余函数、executor 分发、`resolve_target`

- [ ] **Step 4: Run test to verify it passes + 回归既有 Orchestrator 测试**

Run: `py -m pytest tests/test_external_orchestrator.py tests/test_orchestrator.py -q`
Expected: 全部 passed

---

### Task 9: 真实端到端脚本与全量回归

**Files:**
- Create: `integration/scripts/e2e_check.py`
- Modify: `integration/README.md`（补 e2e 脚本用法与预期输出）

**Interfaces:**
- `e2e_check.py`（只用标准库 + httpx）：以子进程启动 5 个 uvicorn，使用临时目录里的 SQLite（`AGENT1_DATABASE_URL=sqlite:///{tmp}/agent1.db`、`AGENT2_DATABASE_URL=...`、C 的 `DATABASE_URL=sqlite:///{tmp}/fraud_radar.db`；B 无 env，写它自己的库属预期）；端口 A1 8101、A2 8102、B 8130、C 8000、网关 8200；C 以 `ORCHESTRATOR_AGENT_MODE=external`、`INTEGRATION_GATEWAY_URL=http://127.0.0.1:8200` 启动。工作目录分别为 `agent1,2`（`py -m uvicorn member_a.api.agent1:app --port 8101`）、`agent1,2`（`member_a.api.agent2:app --port 8102`）、`agent 3,4`（`py -m uvicorn member_b.api:app --port 8130`）、`Agent5,6/backend`（`py -m uvicorn app.main:app --port 8000`）、`CURisk`（`py -m uvicorn integration.api:app --port 8200`）。轮询各 `/health`（C 用 `/api/health`）就绪；结束时终止全部子进程。
- 断言：
  1. `POST 网关 /api/integration/run {"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司"}` → `status == "ok"`，`assessment.risk_score is not None`，`assessment.evidence_confidence` 存在，`alerts` 无错误。
  2. `POST C /api/orchestrator/tasks {"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"}` → 201，`entity_id == "ent_xinghe_001"`，steps 前四步 `output_summary.via == "external"` 且 status 为 success（允许 assess/alert 后任务 `waiting_review`，即出现人工复核暂停属正常），`result.assessment.risk_score is not None`。
  3. 打印每一步的真实指标（documents、events、evidence、risk_score、evidence_confidence、risk_level、alerts 数），失败时打印响应并退出码 1。

- [ ] **Step 1: 写脚本并运行**：

Run: `cd C:/Users/yingm/Desktop/CURisk && py integration/scripts/e2e_check.py`
Expected: 退出码 0，输出两次链路的关键指标。若某步失败，按真实输出修复（不改 A/B 源码；修复范围限 `integration/` 与 C 的本次新增/修改文件），修完重跑直到通过。

- [ ] **Step 2: 全量回归**

Run:
- `cd C:/Users/yingm/Desktop/CURisk && py -m pytest integration/tests -q` → 全部 passed
- `cd C:/Users/yingm/Desktop/CURisk/Agent5,6/backend && py -m pytest -q` → 预期 269+ 新增测试 passed，只有 §Global Constraints 记录的 2 个既有失败
- `cd "C:/Users/yingm/Desktop/CURisk/agent 3,4" && py -m unittest discover -s member_b/tests -t . -v` → 25 passed
- `cd C:/Users/yingm/Desktop/CURisk/agent1,2 && py -m pytest -q` → 预期 17 passed、5 个因 `apscheduler` 未安装的收集错误（如实记录；不为此改 A 代码，如需跑满可 `py -m pip install APScheduler`，在最终报告里说明是否安装）

- [ ] **Step 3: 收尾**：把 e2e 跑出的真实数字写入 `integration/README.md` 的“验证结果”一节；确认 `integration/.state/` 不进任何提交物（无 git，仅说明）。

---

## Self-Review 结论（写计划时已做的检查）

- 规格覆盖：§5.1 目录/文件 → Task 1–9；§5.2 全部端点 → Task 3/4/5；§5.3 字段流 → Task 2；§5.4 external 模式（配置、collect/match/detect/verify/verify_existing、executor 分发、resolve_target）→ Task 6/7/8；§5.5 幂等 → Task 5/6/8；§5.6 错误处理 → Task 3/5/8；§5.7 测试与 e2e → 各 Task 与 Task 9。
- 类型一致：网关 `collect()` 返回 dict 字段（`a_entity_id/documents/sources/warnings`）在 Task 3 定义、Task 7 C 侧按同名字段读取；`GatewayClient` 方法名 Task 7/8 一致；C 行字段形状与 executor 现有报告代码（`e['event_type']`、`e['verification_status']`、`e['independent_sources']`）一致。
- Review Focus 5 条均已在对应 Task 的测试中覆盖。
