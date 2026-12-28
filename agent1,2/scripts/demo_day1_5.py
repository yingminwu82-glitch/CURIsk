from __future__ import annotations

import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from member_a.agents.entity_intelligence.factory import load_entities  # noqa: E402
from member_a.agents.entity_intelligence.repository import EntityRepository  # noqa: E402
from member_a.agents.entity_intelligence.service import (  # noqa: E402
    EntityIntelligenceService,
)
from member_a.agents.information_monitoring.factory import (  # noqa: E402
    load_sources,
    load_watch_profiles,
)
from member_a.agents.information_monitoring.repository import (  # noqa: E402
    MonitoringRepository,
)
from member_a.agents.information_monitoring.service import MonitoringService  # noqa: E402

INITIAL_FEEDS = {
    "mock_news": "shared/mock_data/feeds/news_initial.json",
    "mock_announcements": "shared/mock_data/feeds/announcements_initial.json",
    "mock_regulator": "shared/mock_data/feeds/regulator_initial.json",
}
CHANGED_FEEDS = {
    "mock_news": "shared/mock_data/feeds/news_new.json",
    "mock_announcements": "shared/mock_data/feeds/announcements_changed.json",
}


def main() -> None:
    with TemporaryDirectory() as temporary:
        temp_dir = Path(temporary)
        feed_paths: dict[str, Path] = {}
        sources = []
        for source in load_sources(ROOT / "shared/mock_data/sources.json"):
            target = temp_dir / f"{source.source_id}.json"
            shutil.copyfile(ROOT / INITIAL_FEEDS[source.source_id], target)
            feed_paths[source.source_id] = target
            sources.append(source.model_copy(update={"endpoint": str(target)}))

        agent1 = MonitoringService(
            MonitoringRepository(f"sqlite:///{(temp_dir / 'agent1.db').as_posix()}"),
            project_root=ROOT,
            sources=sources,
            seed_targets=load_watch_profiles(
                ROOT / "shared/mock_data/watch_profiles.json"
            ),
        )
        agent2 = EntityIntelligenceService(
            EntityRepository(f"sqlite:///{(temp_dir / 'agent2.db').as_posix()}"),
            seed_entities=load_entities(ROOT / "shared/mock_data/entities.json"),
        )
        try:
            first = agent1.run_once()
            print(
                "First run:",
                first.status.value,
                f"new={first.counts.new_documents}",
                f"updated={first.counts.updated_documents}",
                f"unchanged={first.counts.unchanged_documents}",
            )

            for source_id, relative_path in CHANGED_FEEDS.items():
                shutil.copyfile(ROOT / relative_path, feed_paths[source_id])
            second = agent1.run_once()
            print(
                "Second run:",
                second.status.value,
                f"new={second.counts.new_documents}",
                f"updated={second.counts.updated_documents}",
                f"unchanged={second.counts.unchanged_documents}",
            )
            print("Changes:", [(item.change_type.value, item.changed_fields) for item in second.changes])

            documents, total = agent1.list_documents(limit=20)
            print("Stored documents:", total)
            target_ids = ["ent_xinghe_001", "ent_xinghe_002"]
            for document in sorted(documents, key=lambda item: item.source_item_id):
                batch = agent2.match(document, target_ids)
                decisions = {
                    item.target_entity_id: item.decision.value for item in batch.results
                }
                print(
                    document.source_item_id,
                    "|",
                    document.source.source_id,
                    "|",
                    decisions,
                    "| review:",
                    [(item.target_entity_id, item.needs_human_review) for item in batch.results],
                )
        finally:
            agent1.close()
            agent2.close()


if __name__ == "__main__":
    main()
