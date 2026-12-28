from __future__ import annotations

from datetime import datetime

import networkx as nx

from shared.common.errors import NotFoundError
from shared.common.time import ensure_utc
from shared.schemas.entity import (
    EntityKind,
    EntityProfile,
    GraphNode,
    GraphPath,
    GraphSubgraph,
    Relationship,
)


class GraphService:
    """In-memory NetworkX view over persisted relationships.

    PostgreSQL/SQLite remains the source of truth. A graph is rebuilt from
    relationship and entity records for each query, which is simple and
    deterministic for the graph sizes expected in the competition demo.
    """

    def __init__(
        self,
        relationships: list[Relationship],
        profiles: list[EntityProfile],
        *,
        as_of: datetime,
    ) -> None:
        self.as_of = ensure_utc(as_of)
        self.profiles = {profile.entity_id: profile for profile in profiles}
        self.graph: nx.MultiDiGraph = nx.MultiDiGraph()
        for profile in profiles:
            self.graph.add_node(profile.entity_id)
        for relationship in relationships:
            self.graph.add_edge(
                relationship.source_entity_id,
                relationship.target_entity_id,
                key=relationship.relationship_id,
                relationship=relationship,
            )
        self.undirected = self.graph.to_undirected()

    def _node(self, entity_id: str) -> GraphNode:
        profile = self.profiles.get(entity_id)
        if profile is None:
            return GraphNode(
                entity_id=entity_id,
                company_name=entity_id,
                entity_kind=EntityKind.OTHER,
            )
        industry = None
        raw_industry = profile.registration.get("industry")
        if isinstance(raw_industry, str):
            industry = raw_industry
        return GraphNode(
            entity_id=profile.entity_id,
            company_name=profile.company_name,
            entity_kind=profile.entity_kind,
            aliases=[alias.name for alias in profile.aliases],
            industry=industry,
        )

    def get_subgraph(self, root_entity_id: str, *, depth: int) -> GraphSubgraph:
        if root_entity_id not in self.graph:
            raise NotFoundError(
                f"Entity not present in relationship graph: {root_entity_id}",
                code="entity_not_in_graph",
            )
        distances = nx.single_source_shortest_path_length(
            self.undirected,
            root_entity_id,
            cutoff=depth,
        )
        node_ids = set(distances)
        relationships: list[Relationship] = []
        for source, target, _key, data in self.graph.edges(keys=True, data=True):
            if source in node_ids and target in node_ids:
                relationships.append(data["relationship"])
        relationships.sort(key=lambda item: item.relationship_id)
        return GraphSubgraph(
            root_entity_id=root_entity_id,
            depth=depth,
            as_of=self.as_of,
            nodes=[self._node(entity_id) for entity_id in sorted(node_ids)],
            relationships=relationships,
        )

    def _best_edge_between(self, left: str, right: str) -> Relationship | None:
        candidates: list[Relationship] = []
        for source, target in ((left, right), (right, left)):
            if not self.graph.has_edge(source, target):
                continue
            edge_map = self.graph.get_edge_data(source, target) or {}
            for data in edge_map.values():
                candidates.append(data["relationship"])
        if not candidates:
            return None
        return max(
            candidates,
            key=lambda item: (item.confidence, item.relationship_id),
        )

    def get_path(
        self,
        source_entity_id: str,
        target_entity_id: str,
        *,
        max_depth: int,
    ) -> GraphPath | None:
        if (
            source_entity_id not in self.graph
            or target_entity_id not in self.graph
        ):
            return None
        try:
            entity_path = nx.shortest_path(
                self.undirected,
                source_entity_id,
                target_entity_id,
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        if len(entity_path) - 1 > max_depth:
            return None

        relationships: list[Relationship] = []
        for left, right in zip(entity_path, entity_path[1:]):
            relationship = self._best_edge_between(left, right)
            if relationship is None:
                return None
            relationships.append(relationship)

        confidence = 1.0
        for relationship in relationships:
            confidence *= relationship.confidence
        return GraphPath(
            source_entity_id=source_entity_id,
            target_entity_id=target_entity_id,
            max_depth=max_depth,
            as_of=self.as_of,
            path_entity_ids=list(entity_path),
            relationships=relationships,
            path_confidence=round(confidence, 4),
        )
