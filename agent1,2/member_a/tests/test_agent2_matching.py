from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select

from member_a.agents.entity_intelligence.factory import load_entities
from member_a.agents.entity_intelligence.models import EntityMatchRecord
from member_a.agents.entity_intelligence.repository import EntityRepository
from member_a.agents.entity_intelligence.service import EntityIntelligenceService
from member_a.tests.helpers import PROJECT_ROOT, make_document
from shared.common.errors import ConflictError
from shared.schemas.entity import EntityAlias, EntityCreate, EntityIdentifier


def _service(
    tmp_path: Path,
    closeables: list[object],
) -> EntityIntelligenceService:
    service = EntityIntelligenceService(
        EntityRepository(f"sqlite:///{(tmp_path / 'agent2.db').as_posix()}"),
        seed_entities=load_entities(PROJECT_ROOT / "shared/mock_data/entities.json"),
    )
    closeables.append(service)
    return service


def test_direct_ambiguous_and_unmatched_matching(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = _service(tmp_path, closeables)

    shared_alias = make_document(
        title="星河智能发布公告",
        content="星河智能发布公告。",
    )
    batch = service.match(
        shared_alias,
        ["ent_xinghe_001", "ent_xinghe_002"],
    )
    by_target = {item.target_entity_id: item for item in batch.results}
    assert by_target["ent_xinghe_001"].decision.value == "ambiguous"
    assert by_target["ent_xinghe_002"].decision.value == "ambiguous"
    assert by_target["ent_xinghe_001"].needs_human_review is True
    assert by_target["ent_xinghe_001"].match_confidence == pytest.approx(0.55)
    assert by_target["ent_xinghe_001"].matched_entity_ids == [
        "ent_xinghe_001",
        "ent_xinghe_002",
    ]

    unique_legal = make_document(
        title="公告",
        content="星河智能科技有限公司与示例银行签署战略合作协议。",
    )
    batch = service.match(unique_legal, ["ent_xinghe_001", "ent_xinghe_002"])
    by_target = {item.target_entity_id: item for item in batch.results}
    assert by_target["ent_xinghe_001"].decision.value == "unmatched"
    assert by_target["ent_xinghe_001"].match_confidence == 0.0
    assert by_target["ent_xinghe_002"].decision.value == "direct"
    assert by_target["ent_xinghe_002"].match_confidence >= 0.85
    assert by_target["ent_xinghe_002"].needs_human_review is False

    resolved_by_code = make_document(
        title="星河智能（MOCK-0002.XSHG）发布公告",
        content="星河智能（MOCK-0002.XSHG）发布公告。",
    )
    batch = service.match(
        resolved_by_code,
        ["ent_xinghe_001", "ent_xinghe_002"],
    )
    by_target = {item.target_entity_id: item for item in batch.results}
    assert by_target["ent_xinghe_001"].decision.value == "ambiguous"
    assert by_target["ent_xinghe_002"].decision.value == "direct"
    assert by_target["ent_xinghe_002"].match_confidence >= 0.95

    industry_only = make_document(
        title="公告",
        content="智能制造行业观察：供应链数字化进入新阶段。",
    )
    batch = service.match(industry_only, ["ent_xinghe_001", "ent_xinghe_002"])
    assert [item.decision.value for item in batch.results] == [
        "unmatched",
        "unmatched",
    ]

    with service.repository.Session() as session:
        match_count = session.scalar(
            select(func.count()).select_from(EntityMatchRecord)
        )
    assert match_count == 8


def test_evidence_offsets_and_unconfirmed_alias_review(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = _service(tmp_path, closeables)
    document = make_document(
        title="公告",
        content="公告：星河智能发布。",
    )
    batch = service.match(document, ["ent_xinghe_001"])
    result = batch.results[0]
    assert result.decision.value == "ambiguous"
    evidence = result.evidence[0]
    assert evidence.field == "content"
    assert evidence.term == "星河智能"
    assert evidence.quote == "星河智能"
    assert evidence.start == 3
    assert evidence.end == 7
    assert document.content[evidence.start : evidence.end] == evidence.quote
    assert evidence.candidate_entity_ids == [
        "ent_xinghe_001",
        "ent_xinghe_002",
    ]

    service.upsert_entity(
        EntityCreate(
            entity_id="ent_beichen_001",
            company_name="北辰数据有限公司",
            aliases=[
                EntityAlias(
                    name="北辰数据",
                    alias_type="short_name",
                    is_confirmed=False,
                    source="test",
                )
            ],
            identifiers=[
                EntityIdentifier(
                    identifier_type="stock_code",
                    value="MOCK-0004.XSHG",
                    exchange="MOCK",
                    is_primary=True,
                )
            ],
        )
    )
    unconfirmed_doc = make_document(
        title="公告",
        content="北辰数据发布年度公告。",
    )
    batch = service.match(unconfirmed_doc, ["ent_beichen_001"])
    result = batch.results[0]
    assert result.decision.value == "ambiguous"
    assert result.match_confidence == pytest.approx(0.78)
    assert result.needs_human_review is True
    assert result.review_reason is not None
    assert "未确认别名" in result.review_reason


def test_resolve_and_identifier_conflict(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = _service(tmp_path, closeables)
    resolved = service.resolve("星河智能（MOCK-0002.XSHG）发布公告")
    assert resolved.candidates
    assert resolved.candidates[0].entity_id == "ent_xinghe_002"
    assert resolved.candidates[0].match_confidence >= 0.95
    assert resolved.ambiguous is False
    assert {item.entity_id for item in resolved.candidates} == {
        "ent_xinghe_001",
        "ent_xinghe_002",
    }

    with pytest.raises(ConflictError):
        service.upsert_entity(
            EntityCreate(
                entity_id="ent_conflict",
                company_name="冲突标识企业有限公司",
                identifiers=[
                    EntityIdentifier(
                        identifier_type="stock_code",
                        value="MOCK-0001.XSHG",
                        exchange="MOCK",
                    )
                ],
            )
        )
