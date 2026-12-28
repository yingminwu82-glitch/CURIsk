from __future__ import annotations

import json
from pathlib import Path

from member_a.agents.entity_intelligence.factory import (
    load_entities,
    load_relationships,
)
from member_a.agents.entity_intelligence.repository import EntityRepository
from member_a.agents.entity_intelligence.service import EntityIntelligenceService
from member_a.agents.information_monitoring.factory import (
    load_sources,
    load_watch_profiles,
)
from member_a.agents.information_monitoring.repository import MonitoringRepository
from member_a.agents.information_monitoring.service import MonitoringService
from member_a.tests.helpers import PROJECT_ROOT, make_document
from shared.schemas.monitoring import (
    MonitoringDocument,
    SourceConfig,
    WatchProfileCreate,
)


def test_mock_data_matches_shared_schemas() -> None:
    sources = load_sources(PROJECT_ROOT / "shared/mock_data/sources.json")
    profiles = load_watch_profiles(PROJECT_ROOT / "shared/mock_data/watch_profiles.json")
    entities = load_entities(PROJECT_ROOT / "shared/mock_data/entities.json")
    assert sources and all(isinstance(item, SourceConfig) for item in sources)
    assert profiles and all(isinstance(item, WatchProfileCreate) for item in profiles)
    assert entities
    assert len({item.entity_id for item in entities}) == len(entities)
    assert "星河智能" in {alias.name for item in entities for alias in item.aliases}


def test_agent1_document_round_trips_into_agent2(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    sources = load_sources(PROJECT_ROOT / "shared/mock_data/sources.json")
    profiles = load_watch_profiles(PROJECT_ROOT / "shared/mock_data/watch_profiles.json")
    agent1 = MonitoringService(
        MonitoringRepository(f"sqlite:///{(tmp_path / 'agent1.db').as_posix()}"),
        project_root=PROJECT_ROOT,
        sources=sources,
        seed_targets=profiles,
    )
    agent2 = EntityIntelligenceService(
        EntityRepository(f"sqlite:///{(tmp_path / 'agent2.db').as_posix()}"),
        seed_entities=load_entities(PROJECT_ROOT / "shared/mock_data/entities.json"),
        seed_relationships=load_relationships(
            PROJECT_ROOT / "shared/mock_data/relationships.json"
        ),
    )
    closeables.extend([agent1, agent2])

    run = agent1.run_once()
    assert run.status.value == "success"
    assert run.counts.new_documents == 6

    documents, total = agent1.list_documents(limit=20)
    assert total == 6
    by_item = {doc.source_item_id: doc for doc in documents}

    # The industry-only article is a retrieval hit but not an entity match.
    assert "target_xinghe" in by_item["news-1003"].retrieval_target_ids
    assert isinstance(by_item["news-1001"], MonitoringDocument)

    target_ids = ["ent_xinghe_001", "ent_xinghe_002"]

    def matching(item_id: str) -> dict[str, str]:
        batch = agent2.match(by_item[item_id], target_ids)
        return {
            item.target_entity_id: item.decision.value
            for item in batch.results
        }

    assert matching("news-1001") == {
        "ent_xinghe_001": "direct",
        "ent_xinghe_002": "unmatched",
    }
    assert matching("news-1002") == {
        "ent_xinghe_001": "ambiguous",
        "ent_xinghe_002": "ambiguous",
    }
    assert matching("news-1003") == {
        "ent_xinghe_001": "unmatched",
        "ent_xinghe_002": "unmatched",
    }
    assert matching("announcement-2001") == {
        "ent_xinghe_001": "unmatched",
        "ent_xinghe_002": "direct",
    }
    assert matching("regulator-3001") == {
        "ent_xinghe_001": "direct",
        "ent_xinghe_002": "unmatched",
    }
    assert matching("announcement-2002") == {
        "ent_xinghe_001": "indirect",
        "ent_xinghe_002": "unmatched",
    }


def test_mock_ambiguous_cases_match_expected_decisions(
    tmp_path: Path,
    closeables: list[object],
) -> None:
    service = EntityIntelligenceService(
        EntityRepository(f"sqlite:///{(tmp_path / 'agent2.db').as_posix()}"),
        seed_entities=load_entities(PROJECT_ROOT / "shared/mock_data/entities.json"),
    )
    closeables.append(service)
    payload = json.loads(
        (PROJECT_ROOT / "shared/mock_data/ambiguous_cases.json").read_text(
            encoding="utf-8"
        )
    )
    for case in payload["cases"]:
        document = make_document(title="测试案例", content=case["text"])
        batch = service.match(document, case["target_entity_ids"])
        actual = {
            item.target_entity_id: item.decision.value
            for item in batch.results
        }
        assert actual == case["expected_decisions"], case["case_id"]


def test_evaluation_cases_match_expected_decisions(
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
    payload = json.loads(
        (PROJECT_ROOT / "shared/mock_data/evaluation_cases.json").read_text(
            encoding="utf-8"
        )
    )
    for case in payload["cases"]:
        document = make_document(title="评估案例", content=case["text"])
        batch = service.match(document, case["target_entity_ids"])
        actual = {
            item.target_entity_id: item.decision.value
            for item in batch.results
        }
        assert actual == case["expected_decisions"], case["case_id"]
