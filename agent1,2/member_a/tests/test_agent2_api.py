from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from member_a.agents.entity_intelligence.factory import load_entities
from member_a.agents.entity_intelligence.repository import EntityRepository
from member_a.agents.entity_intelligence.service import EntityIntelligenceService
from member_a.api.agent2 import create_app
from member_a.tests.helpers import PROJECT_ROOT, make_document


def test_entity_api_resolve_match_and_errors(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = EntityIntelligenceService(
        EntityRepository(f"sqlite:///{(tmp_path / 'agent2.db').as_posix()}"),
        seed_entities=load_entities(PROJECT_ROOT / "shared/mock_data/entities.json"),
    )
    closeables.append(service)
    app = create_app(service)

    with TestClient(app) as client:
        root = client.get("/", follow_redirects=False)
        assert root.status_code == 307
        assert root.headers["location"] == "/docs"
        assert client.get("/favicon.ico").status_code == 204
        assert client.get("/health").json()["data"]["service"] == "agent2"

        entities = client.get("/api/v1/entities")
        assert entities.status_code == 200
        assert len(entities.json()["data"]) == 4

        resolved = client.post(
            "/api/v1/entities/resolve",
            json={"text": "星河智能（MOCK-0002.XSHG）发布公告", "limit": 5},
        )
        assert resolved.status_code == 200
        resolved_data = resolved.json()["data"]
        assert resolved_data["candidates"][0]["entity_id"] == "ent_xinghe_002"
        assert resolved_data["ambiguous"] is False

        document = make_document(
            title="公告",
            content="星河智能科技有限公司与示例银行签署战略合作协议。",
        )
        matched = client.post(
            "/api/v1/entities/match",
            json={
                "document": document.model_dump(mode="json"),
                "target_entity_ids": ["ent_xinghe_001", "ent_xinghe_002"],
            },
        )
        assert matched.status_code == 200
        results = matched.json()["data"]["results"]
        assert results[0]["decision"] == "unmatched"
        assert results[1]["decision"] == "direct"
        assert results[1]["evidence"][0]["mention_type"] == "legal_name"

        match_list = client.get("/api/v1/matches", params={"limit": 10})
        assert match_list.status_code == 200
        match_list_data = match_list.json()["data"]
        assert match_list_data["total"] == 2
        assert {item["decision"] for item in match_list_data["items"]} == {
            "unmatched",
            "direct",
        }

        created = client.post(
            "/api/v1/entities",
            json={
                "entity_id": "ent_api_created",
                "company_name": "新增测试企业有限公司",
                "aliases": [
                    {
                        "name": "新增测试",
                        "alias_type": "short_name",
                        "is_confirmed": True,
                    }
                ],
            },
        )
        assert created.status_code == 200
        assert created.json()["data"]["entity_id"] == "ent_api_created"

        conflict = client.post(
            "/api/v1/entities",
            json={
                "entity_id": "ent_api_conflict",
                "company_name": "标识冲突企业有限公司",
                "identifiers": [
                    {
                        "identifier_type": "stock_code",
                        "value": "MOCK-0001.XSHG",
                    }
                ],
            },
        )
        assert conflict.status_code == 409
        assert conflict.json()["errors"][0]["code"] == "conflict"

        missing = client.post(
            "/api/v1/entities/match",
            json={
                "document": document.model_dump(mode="json"),
                "target_entity_ids": ["not-an-entity"],
            },
        )
        assert missing.status_code == 404
        assert missing.json()["errors"][0]["code"] == "unknown_target_entity"

        not_found = client.get("/api/v1/entities/not-an-entity")
        assert not_found.status_code == 404
        assert not_found.json()["status"] == "failed"
