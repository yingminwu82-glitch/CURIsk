from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from member_a.agents.entity_intelligence.factory import (
    load_entities,
    load_relationships,
)
from member_a.agents.entity_intelligence.repository import EntityRepository
from member_a.agents.entity_intelligence.service import EntityIntelligenceService
from member_a.api.agent2 import create_app
from member_a.tests.helpers import PROJECT_ROOT, make_document

UTC = timezone.utc
ENTITY_XINGHE = "ent_xinghe_001"
ENTITY_XINGHE_TECH = "ent_xinghe_002"
ENTITY_CHEN = "ent_chen_xinghe_001"


def test_relationship_and_graph_api(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = EntityIntelligenceService(
        EntityRepository(f"sqlite:///{(tmp_path / 'agent2.db').as_posix()}"),
        seed_entities=load_entities(PROJECT_ROOT / "shared/mock_data/entities.json"),
        seed_relationships=load_relationships(
            PROJECT_ROOT / "shared/mock_data/relationships.json"
        ),
    )
    closeables.append(service)
    app = create_app(service)

    with TestClient(app) as client:
        listed = client.get("/api/v1/relationships")
        assert listed.status_code == 200
        assert len(listed.json()["data"]) == 2

        supplier_only = client.get(
            "/api/v1/relationships",
            params={"relationship_types": "supplier_of"},
        )
        assert [item["relationship_type"] for item in supplier_only.json()["data"]] == [
            "supplier_of"
        ]

        subgraph = client.get(
            f"/api/v1/entities/{ENTITY_XINGHE}/relationships",
            params={"depth": 1, "accepted_only": True},
        )
        assert subgraph.status_code == 200
        subgraph_data = subgraph.json()["data"]
        assert {node["entity_id"] for node in subgraph_data["nodes"]} == {
            ENTITY_XINGHE,
            "ent_yuanhang_001",
            ENTITY_CHEN,
        }
        assert len(subgraph_data["relationships"]) == 2

        query = client.post(
            "/api/v1/graph/query",
            json={
                "entity_id": ENTITY_XINGHE,
                "depth": 1,
                "relationship_types": ["director_of"],
                "accepted_only": True,
                "as_of": "2025-01-20T00:00:00Z",
            },
        )
        assert query.status_code == 200
        assert [item["relationship_type"] for item in query.json()["data"]["relationships"]] == [
            "director_of"
        ]

        path = client.get(
            "/api/v1/graph/path",
            params={
                "source_entity_id": ENTITY_XINGHE,
                "target_entity_id": ENTITY_CHEN,
                "max_depth": 1,
                "accepted_only": True,
                "as_of": "2025-01-20T00:00:00Z",
            },
        )
        assert path.status_code == 200
        path_data = path.json()["data"]
        assert path_data["path_entity_ids"] == [ENTITY_XINGHE, ENTITY_CHEN]
        assert path_data["path_confidence"] == 0.85

        missing_path = client.get(
            "/api/v1/graph/path",
            params={
                "source_entity_id": ENTITY_XINGHE,
                "target_entity_id": ENTITY_XINGHE_TECH,
            },
        )
        assert missing_path.status_code == 404
        assert missing_path.json()["errors"][0]["code"] == "graph_path_not_found"

        extraction_document = make_document(
            title="权益变动公告",
            content="星河智能科技有限公司持有星河智能股份有限公司 5% 股权。",
            document_id="doc_api_relationship",
            revision_id="rev_api_relationship",
        )
        extracted = client.post(
            "/api/v1/relationships/extract",
            json={
                "document": extraction_document.model_dump(mode="json"),
                "persist": True,
            },
        )
        assert extracted.status_code == 200
        extraction_data = extracted.json()["data"]
        assert extraction_data["created_count"] == 1
        claim = extraction_data["relationships"][0]
        assert claim["review_status"] == "pending"
        relationship_id = claim["relationship_id"]

        related_document = make_document(
            title="公告",
            content="星河智能科技有限公司发布公告。",
            document_id="doc_api_indirect",
            revision_id="rev_api_indirect",
        )
        before = client.post(
            "/api/v1/entities/match",
            json={
                "document": related_document.model_dump(mode="json"),
                "target_entity_ids": [ENTITY_XINGHE, ENTITY_XINGHE_TECH],
            },
        )
        before_results = {
            item["target_entity_id"]: item for item in before.json()["data"]["results"]
        }
        assert before_results[ENTITY_XINGHE]["decision"] == "unmatched"

        reviewed = client.post(
            f"/api/v1/relationships/{relationship_id}/review",
            json={"decision": "accepted"},
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["data"]["review_status"] == "accepted"

        after = client.post(
            "/api/v1/entities/match",
            json={
                "document": related_document.model_dump(mode="json"),
                "target_entity_ids": [ENTITY_XINGHE, ENTITY_XINGHE_TECH],
            },
        )
        after_results = {
            item["target_entity_id"]: item for item in after.json()["data"]["results"]
        }
        indirect = after_results[ENTITY_XINGHE]
        assert indirect["decision"] == "indirect"
        assert indirect["via_entity_ids"] == [ENTITY_XINGHE_TECH]
        assert indirect["relation_path"] == [ENTITY_XINGHE, ENTITY_XINGHE_TECH]
        assert indirect["relationship_path"][0]["relationship_id"] == relationship_id
        assert indirect["relationship_path"][0]["review_status"] == "accepted"

        missing_relationship = client.get("/api/v1/relationships/missing")
        assert missing_relationship.status_code == 404
        assert missing_relationship.json()["errors"][0]["code"] == "not_found"
