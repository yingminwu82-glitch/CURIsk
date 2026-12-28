from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from member_a.agents.entity_intelligence.factory import (  # noqa: E402
    build_default_service as build_agent2_service,
)
from member_a.agents.information_monitoring.factory import (  # noqa: E402
    build_default_service as build_agent1_service,
)

TARGET_ENTITY_IDS = ["ent_xinghe_001", "ent_xinghe_002"]


def main() -> None:
    agent1 = build_agent1_service()
    agent2 = build_agent2_service()
    try:
        first = agent1.run_once()
        time.sleep(1.2)
        second = agent1.run_once()
        documents, total = agent1.list_documents(limit=200)
        match_count = 0
        for document in documents:
            result = agent2.match(document, TARGET_ENTITY_IDS)
            match_count += len(result.results)
        print(
            "Agent 1 first run:",
            first.status.value,
            f"new={first.counts.new_documents}",
            f"updated={first.counts.updated_documents}",
            f"unchanged={first.counts.unchanged_documents}",
        )
        print(
            "Agent 1 second run:",
            second.status.value,
            f"new={second.counts.new_documents}",
            f"updated={second.counts.updated_documents}",
            f"unchanged={second.counts.unchanged_documents}",
        )
        print("Agent 1 stored documents:", total)
        print("Agent 1 enabled sources:", len(agent1.list_sources(enabled_only=True)))
        print("Agent 2 match results added:", match_count)
        print("Agent 2 entities:", len(agent2.list_entities()))
        print("Agent 2 relationships:", len(agent2.list_relationships()))
    finally:
        agent1.close()
        agent2.close()


if __name__ == "__main__":
    main()
