from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import inspect, select

from member_a.agents.entity_intelligence.factory import (
    load_entities,
    load_relationships,
)
from member_a.agents.entity_intelligence.models import EntityMatchRecord
from member_a.agents.entity_intelligence.repository import EntityRepository
from member_a.agents.entity_intelligence.service import EntityIntelligenceService
from member_a.tests.helpers import PROJECT_ROOT, make_document
from shared.common.errors import BadRequestError, NotFoundError
from shared.schemas.entity import RelationshipCreate, RelationshipEvidence

UTC = timezone.utc
ENTITY_XINGHE = "ent_xinghe_001"
ENTITY_XINGHE_TECH = "ent_xinghe_002"
ENTITY_YUANHANG = "ent_yuanhang_001"
ENTITY_CHEN = "ent_chen_xinghe_001"


def _service(
    tmp_path: Path,
    closeables: list[object],
) -> EntityIntelligenceService:
    service = EntityIntelligenceService(
        EntityRepository(f"sqlite:///{(tmp_path / 'agent2.db').as_posix()}"),
        seed_entities=load_entities(PROJECT_ROOT / "shared/mock_data/entities.json"),
        seed_relationships=load_relationships(
            PROJECT_ROOT / "shared/mock_data/relationships.json"
        ),
    )
    closeables.append(service)
    return service


def test_relationship_seed_graph_and_path_queries(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = _service(tmp_path, closeables)
    relationships = service.list_relationships()
    assert {item.relationship_id for item in relationships} == {
        "rel_mock_supplier_001",
        "rel_mock_director_001",
    }
    assert all(item.review_status == "accepted" for item in relationships)
    assert all(item.evidence for item in relationships)

    subgraph = service.get_subgraph(
        ENTITY_XINGHE,
        depth=1,
        accepted_only=True,
        as_of=datetime(2025, 1, 20, tzinfo=UTC),
    )
    assert {node.entity_id for node in subgraph.nodes} == {
        ENTITY_XINGHE,
        ENTITY_YUANHANG,
        ENTITY_CHEN,
    }
    assert {item.relationship_id for item in subgraph.relationships} == {
        "rel_mock_supplier_001",
        "rel_mock_director_001",
    }

    filtered = service.get_subgraph(
        ENTITY_XINGHE,
        depth=1,
        relationship_types=["supplier_of"],
        accepted_only=True,
        as_of=datetime(2025, 1, 20, tzinfo=UTC),
    )
    assert {node.entity_id for node in filtered.nodes} == {
        ENTITY_XINGHE,
        ENTITY_YUANHANG,
    }
    assert [item.relationship_type for item in filtered.relationships] == [
        "supplier_of"
    ]

    path = service.get_graph_path(
        ENTITY_XINGHE,
        ENTITY_CHEN,
        max_depth=1,
        accepted_only=True,
        as_of=datetime(2025, 1, 20, tzinfo=UTC),
    )
    assert path.path_entity_ids == [ENTITY_XINGHE, ENTITY_CHEN]
    assert path.path_confidence == pytest.approx(0.85)
    assert path.relationships[0].relationship_type == "director_of"
    assert path.relationships[0].source_entity_id == ENTITY_CHEN

    with pytest.raises(NotFoundError) as missing:
        service.get_graph_path(ENTITY_XINGHE, ENTITY_XINGHE_TECH)
    assert missing.value.code == "graph_path_not_found"

    with pytest.raises(NotFoundError):
        service.get_graph_path(
            ENTITY_XINGHE,
            ENTITY_YUANHANG,
            accepted_only=True,
            as_of=datetime(2024, 12, 31, tzinfo=UTC),
        )

    validated = service.get_graph_path(
        ENTITY_XINGHE,
        ENTITY_YUANHANG,
        accepted_only=True,
        as_of=datetime(2025, 1, 20, tzinfo=UTC),
    )
    assert validated.path_entity_ids == [ENTITY_XINGHE, ENTITY_YUANHANG]


def test_rule_extraction_patterns(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = _service(tmp_path, closeables)
    document = make_document(
        title="公告",
        content=(
            "远航供应链有限公司持有星河智能股份有限公司 12% 股权。"
            "陈星河是星河智能股份有限公司的董事。"
            "远航供应链有限公司是星河智能股份有限公司的母公司。"
            "星河智能股份有限公司为远航供应链有限公司提供原材料供应服务。"
        ),
    )
    result = service.extract_relationships(document, persist=False)
    by_type = {item.relationship_type: item for item in result.relationships}
    assert "shareholder_of" in by_type
    assert by_type["shareholder_of"].ownership_pct == pytest.approx(12.0)
    assert by_type["shareholder_of"].source_entity_id == ENTITY_YUANHANG
    assert by_type["shareholder_of"].target_entity_id == ENTITY_XINGHE
    assert "director_of" in by_type
    assert by_type["director_of"].source_entity_id == ENTITY_CHEN
    assert "supplier_of" in by_type
    assert "subsidiary_of" in by_type
    subsidiary = by_type["subsidiary_of"]
    assert subsidiary.source_entity_id == ENTITY_XINGHE
    assert subsidiary.target_entity_id == ENTITY_YUANHANG
    assert all(
        item.review_status == "pending" and item.extraction_method == "rule_extraction"
        for item in result.relationships
    )
    assert all(item.evidence and item.evidence[0].quote for item in result.relationships)


def test_pending_relationship_review_controls_indirect_matching(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = _service(tmp_path, closeables)
    extraction_document = make_document(
        title="权益变动公告",
        content="星河智能科技有限公司持有星河智能股份有限公司 5% 股权。",
        document_id="doc_relationship_claim",
        revision_id="rev_relationship_claim",
    )
    extracted = service.extract_relationships(extraction_document, persist=True)
    assert extracted.created_count == 1
    assert extracted.existing_count == 0
    claim = extracted.relationships[0]
    assert claim.source_entity_id == ENTITY_XINGHE_TECH
    assert claim.target_entity_id == ENTITY_XINGHE
    assert claim.relationship_type == "shareholder_of"
    assert claim.ownership_pct == pytest.approx(5.0)
    assert claim.review_status == "pending"

    pending_graph = service.get_subgraph(
        ENTITY_XINGHE,
        depth=1,
        accepted_only=False,
        as_of=datetime(2025, 2, 1, tzinfo=UTC),
    )
    assert claim.relationship_id in {
        item.relationship_id for item in pending_graph.relationships
    }
    accepted_graph = service.get_subgraph(
        ENTITY_XINGHE,
        depth=1,
        accepted_only=True,
        as_of=datetime(2025, 2, 1, tzinfo=UTC),
    )
    assert claim.relationship_id not in {
        item.relationship_id for item in accepted_graph.relationships
    }

    related_document = make_document(
        title="公告",
        content="星河智能科技有限公司发布公告。",
    )
    before_review = service.match(
        related_document,
        [ENTITY_XINGHE, ENTITY_XINGHE_TECH],
    )
    before = {item.target_entity_id: item for item in before_review.results}
    assert before[ENTITY_XINGHE].decision.value == "unmatched"
    assert before[ENTITY_XINGHE_TECH].decision.value == "direct"

    reviewed = service.review_relationship(claim.relationship_id, "accepted")
    assert reviewed.review_status == "accepted"

    after_review = service.match(
        related_document,
        [ENTITY_XINGHE, ENTITY_XINGHE_TECH],
    )
    after = {item.target_entity_id: item for item in after_review.results}
    indirect = after[ENTITY_XINGHE]
    assert indirect.decision.value == "indirect"
    assert indirect.match_confidence == pytest.approx(0.6624)
    assert indirect.via_entity_ids == [ENTITY_XINGHE_TECH]
    assert indirect.relation_path == [ENTITY_XINGHE, ENTITY_XINGHE_TECH]
    assert [
        item.relationship_id for item in indirect.relationship_path
    ] == [claim.relationship_id]
    assert indirect.relationship_path[0].source_entity_id == ENTITY_XINGHE_TECH
    assert indirect.needs_human_review is False

    repeated = service.extract_relationships(extraction_document, persist=True)
    assert repeated.created_count == 0
    assert repeated.existing_count == 1
    assert repeated.relationships[0].relationship_id == claim.relationship_id

    with service.repository.Session() as session:
        saved = session.scalars(
            select(EntityMatchRecord).where(
                EntityMatchRecord.document_id == related_document.document_id,
                EntityMatchRecord.target_entity_id == ENTITY_XINGHE,
            )
        ).all()
    assert any(item.decision == "indirect" for item in saved)
    assert any(item.via_entity_ids_json for item in saved)


def test_manual_relationship_validation_and_review(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = _service(tmp_path, closeables)
    created = service.upsert_relationship(
        RelationshipCreate(
            relationship_id="rel_manual_shareholder",
            source_entity_id=ENTITY_YUANHANG,
            target_entity_id=ENTITY_XINGHE,
            relationship_type="shareholder_of",
            ownership_pct=9.0,
            valid_from=datetime(2025, 2, 1, tzinfo=UTC),
            valid_to=datetime(2026, 1, 1, tzinfo=UTC),
            confidence=0.7,
            evidence=[
                RelationshipEvidence(
                    source_url="https://example.invalid/relationships/manual",
                    quote="远航供应链持有星河智能股份有限公司 9% 股权",
                )
            ],
            extraction_method="manual_import",
            review_status="pending",
        )
    )
    assert created.relationship_id == "rel_manual_shareholder"

    with pytest.raises(NotFoundError):
        service.upsert_relationship(
            RelationshipCreate(
                source_entity_id=ENTITY_YUANHANG,
                target_entity_id="missing_entity",
                relationship_type="supplier_of",
            )
        )
    with pytest.raises(BadRequestError):
        service.upsert_relationship(
            RelationshipCreate(
                source_entity_id=ENTITY_XINGHE,
                target_entity_id=ENTITY_XINGHE,
                relationship_type="supplier_of",
            )
        )

    rejected = service.review_relationship(created.relationship_id, "rejected")
    assert rejected.review_status == "rejected"
    assert created.relationship_id not in {
        item.relationship_id for item in service.list_relationships(accepted_only=True)
    }
    with pytest.raises(NotFoundError):
        service.get_graph_path(
            ENTITY_XINGHE,
            ENTITY_YUANHANG,
            relationship_types=["shareholder_of"],
            accepted_only=True,
            as_of=datetime(2025, 2, 10, tzinfo=UTC),
        )


def test_additive_seeding_upgrades_existing_database(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    entities = load_entities(PROJECT_ROOT / "shared/mock_data/entities.json")
    relationships = load_relationships(
        PROJECT_ROOT / "shared/mock_data/relationships.json"
    )
    database_url = f"sqlite:///{(tmp_path / 'existing.db').as_posix()}"

    first = EntityIntelligenceService(
        EntityRepository(database_url),
        seed_entities=entities[:3],
        seed_relationships=relationships,
    )
    closeables.append(first)
    assert len(first.list_entities()) == 3
    assert [item.relationship_id for item in first.list_relationships()] == [
        "rel_mock_supplier_001"
    ]
    first.review_relationship("rel_mock_supplier_001", "rejected")
    first.close()

    second = EntityIntelligenceService(
        EntityRepository(database_url),
        seed_entities=entities,
        seed_relationships=relationships,
    )
    closeables.append(second)
    assert len(second.list_entities()) == 4
    all_relationships = second.list_relationships(include_rejected=True)
    assert {item.relationship_id for item in all_relationships} == {
        "rel_mock_supplier_001",
        "rel_mock_director_001",
    }
    supplier = next(
        item
        for item in all_relationships
        if item.relationship_id == "rel_mock_supplier_001"
    )
    assert supplier.review_status == "rejected"


def test_legacy_entity_match_table_is_extended(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE entity_matches (
                match_id VARCHAR(128) PRIMARY KEY,
                document_id VARCHAR(128),
                revision_id VARCHAR(128),
                target_entity_id VARCHAR(128),
                decision VARCHAR(32),
                match_confidence FLOAT,
                matched_entity_ids_json JSON,
                evidence_json JSON,
                relation_path_json JSON,
                candidates_json JSON,
                needs_human_review BOOLEAN,
                review_reason VARCHAR(1024),
                algorithm_version VARCHAR(64),
                created_at DATETIME
            )
            """
        )
    repository = EntityRepository(f"sqlite:///{db_path.as_posix()}")
    try:
        columns = {
            item["name"] for item in inspect(repository.engine).get_columns("entity_matches")
        }
    finally:
        repository.close()
    assert "via_entity_ids_json" in columns
    assert "relationship_path_json" in columns
