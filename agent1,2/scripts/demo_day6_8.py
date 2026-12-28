from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from member_a.agents.entity_intelligence.factory import (  # noqa: E402
    load_entities,
    load_relationships,
)
from member_a.agents.entity_intelligence.repository import EntityRepository  # noqa: E402
from member_a.agents.entity_intelligence.service import (  # noqa: E402
    EntityIntelligenceService,
)
from shared.schemas.monitoring import (  # noqa: E402
    MonitoringDocument,
    SourceMetadata,
    SourceType,
)

NOW = datetime(2025, 2, 1, 8, 0, tzinfo=timezone.utc)


def make_document(document_id: str, title: str, content: str) -> MonitoringDocument:
    return MonitoringDocument(
        document_id=document_id,
        revision_id=f"rev_{document_id}",
        revision_no=1,
        source=SourceMetadata(
            source_id="demo_source",
            source_name="Demo source",
            source_type=SourceType.ANNOUNCEMENT,
        ),
        title=title,
        content=content,
        published_at=NOW,
        fetched_at=NOW,
        url=f"https://example.invalid/demo/{document_id}",
        canonical_url=f"https://example.invalid/demo/{document_id}",
        source_item_id=document_id,
        content_hash="demo",
        language="zh",
        created_at=NOW,
        updated_at=NOW,
    )


def main() -> None:
    with TemporaryDirectory() as temporary:
        service = EntityIntelligenceService(
            EntityRepository(
                f"sqlite:///{(Path(temporary) / 'agent2.db').as_posix()}"
            ),
            seed_entities=load_entities(ROOT / "shared/mock_data/entities.json"),
            seed_relationships=load_relationships(
                ROOT / "shared/mock_data/relationships.json"
            ),
        )
        try:
            subgraph = service.get_subgraph("ent_xinghe_001", depth=1)
            print(
                "Graph nodes:",
                [node.company_name for node in subgraph.nodes],
            )
            print(
                "Graph relationships:",
                [
                    (item.relationship_type, item.source_entity_id, item.target_entity_id)
                    for item in subgraph.relationships
                ],
            )
            path = service.get_graph_path(
                "ent_xinghe_001",
                "ent_chen_xinghe_001",
                max_depth=1,
            )
            print("Path:", path.path_entity_ids, "confidence:", path.path_confidence)

            extraction_document = make_document(
                "demo_relationship",
                "权益变动公告",
                "星河智能科技有限公司持有星河智能股份有限公司 5% 股权。",
            )
            extracted = service.extract_relationships(
                extraction_document,
                persist=True,
            )
            claim = extracted.relationships[0]
            print(
                "Extracted claim:",
                claim.relationship_id,
                claim.relationship_type,
                claim.review_status,
            )

            related_document = make_document(
                "demo_indirect",
                "公告",
                "星河智能科技有限公司发布公告。",
            )
            before = service.match(
                related_document,
                ["ent_xinghe_001", "ent_xinghe_002"],
            )
            print(
                "Before review:",
                [(item.target_entity_id, item.decision.value) for item in before.results],
            )
            service.review_relationship(claim.relationship_id, "accepted")
            after = service.match(
                related_document,
                ["ent_xinghe_001", "ent_xinghe_002"],
            )
            print(
                "After review:",
                [
                    (
                        item.target_entity_id,
                        item.decision.value,
                        item.via_entity_ids,
                        item.relation_path,
                    )
                    for item in after.results
                ],
            )
        finally:
            service.close()


if __name__ == "__main__":
    main()
