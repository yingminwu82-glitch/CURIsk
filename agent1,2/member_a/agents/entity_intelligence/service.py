from __future__ import annotations

from datetime import datetime
from typing import Callable

from shared.common.errors import BadRequestError, NotFoundError
from shared.common.ids import new_id
from shared.common.time import ensure_utc, utcnow
from shared.schemas.entity import (
    EntityCreate,
    EntityDecision,
    EntityMatchBatch,
    EntityMatchList,
    EntityMatchResult,
    EntityProfile,
    EntityResolveResponse,
    GraphPath,
    GraphQueryRequest,
    GraphSubgraph,
    Relationship,
    RelationshipCreate,
    RelationshipExtractionResponse,
    RelationshipPathStep,
)
from shared.schemas.monitoring import MonitoringDocument

from .alias_index import AliasIndex
from .graph_service import GraphService
from .matcher import EntityAssessment, EntityMatcher
from .relationship_extraction import RelationshipExtractor
from .repository import EntityRepository

INDIRECT_REVIEW_THRESHOLD = 0.60
INDIRECT_CONFIDENCE_CAP = 0.80
ALLOWED_REVIEW_STATUSES = {"pending", "accepted", "rejected"}


class EntityIntelligenceService:
    def __init__(
        self,
        repository: EntityRepository,
        *,
        seed_entities: list[EntityCreate] | None = None,
        seed_relationships: list[Relationship] | None = None,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.repository = repository
        self.clock = clock
        if seed_entities:
            existing_entity_ids = {
                profile.entity_id for profile in self.repository.list_entities()
            }
            for create in seed_entities:
                if create.entity_id and create.entity_id in existing_entity_ids:
                    continue
                saved = self.repository.upsert_entity(create)
                existing_entity_ids.add(saved.entity_id)
        if seed_relationships:
            existing_entity_ids = {
                profile.entity_id for profile in self.repository.list_entities()
            }
            existing_relationship_ids = {
                relationship.relationship_id
                for relationship in self.repository.list_relationships(
                    include_rejected=True
                )
            }
            for relationship in seed_relationships:
                if relationship.relationship_id in existing_relationship_ids:
                    continue
                if (
                    relationship.source_entity_id in existing_entity_ids
                    and relationship.target_entity_id in existing_entity_ids
                ):
                    self.repository.upsert_relationship(relationship)
                    existing_relationship_ids.add(relationship.relationship_id)

    def close(self) -> None:
        self.repository.close()

    def _now(self) -> datetime:
        return ensure_utc(self.clock())

    # ------------------------------------------------------------------
    # Entity profiles and matching
    # ------------------------------------------------------------------
    def upsert_entity(self, create: EntityCreate) -> EntityProfile:
        return self.repository.upsert_entity(create)

    def get_entity(self, entity_id: str) -> EntityProfile:
        return self.repository.get_entity(entity_id)

    def list_entities(self) -> list[EntityProfile]:
        return self.repository.list_entities()

    def _build_matcher(self, profiles: list[EntityProfile]) -> EntityMatcher:
        return EntityMatcher(AliasIndex(profiles))

    def resolve(self, text: str, *, limit: int = 10) -> EntityResolveResponse:
        profiles = self.repository.list_entities()
        return self._build_matcher(profiles).resolve(text, limit=limit)

    @staticmethod
    def _path_step(relationship: Relationship) -> RelationshipPathStep:
        return RelationshipPathStep(
            relationship_id=relationship.relationship_id,
            source_entity_id=relationship.source_entity_id,
            target_entity_id=relationship.target_entity_id,
            relationship_type=relationship.relationship_type,
            ownership_pct=relationship.ownership_pct,
            confidence=relationship.confidence,
            review_status=relationship.review_status,
            evidence=relationship.evidence,
        )

    def _apply_indirect_matches(
        self,
        document: MonitoringDocument,
        results: list[EntityMatchResult],
        profiles: list[EntityProfile],
        matcher: EntityMatcher,
    ) -> list[EntityMatchResult]:
        if not any(item.decision == EntityDecision.UNMATCHED for item in results):
            return results
        as_of = document.published_at or self._now()
        relationships = self.repository.list_relationships(
            as_of=as_of,
            accepted_only=True,
        )
        if not relationships:
            return results

        graph = GraphService(relationships, profiles, as_of=as_of)
        assessments = matcher.assess_document(document)
        direct_related = [
            assessment
            for assessment in assessments
            if assessment.direct_capable
        ]
        candidates = matcher.rank_candidates(assessments)

        adjusted: list[EntityMatchResult] = []
        for result in results:
            if result.decision != EntityDecision.UNMATCHED:
                adjusted.append(result)
                continue

            best: tuple[float, int, EntityAssessment, GraphPath] | None = None
            for assessment in direct_related:
                if assessment.entity_id == result.target_entity_id:
                    continue
                path = graph.get_path(
                    result.target_entity_id,
                    assessment.entity_id,
                    max_depth=2,
                )
                if path is None:
                    continue
                confidence = round(
                    min(
                        INDIRECT_CONFIDENCE_CAP,
                        assessment.corroborated_score * path.path_confidence,
                    ),
                    4,
                )
                hops = len(path.path_entity_ids) - 1
                if best is None or confidence > best[0] or (
                    confidence == best[0] and hops < best[1]
                ):
                    best = (confidence, hops, assessment, path)

            if best is None:
                adjusted.append(result)
                continue

            confidence, _hops, assessment, path = best
            needs_review = confidence < INDIRECT_REVIEW_THRESHOLD
            adjusted.append(
                result.model_copy(
                    update={
                        "decision": EntityDecision.INDIRECT,
                        "matched_entity_ids": [result.target_entity_id],
                        "match_confidence": confidence,
                        "evidence": assessment.evidence,
                        "relation_path": list(path.path_entity_ids),
                        "via_entity_ids": [assessment.entity_id],
                        "relationship_path": [
                            self._path_step(relationship)
                            for relationship in path.relationships
                        ],
                        "candidates": candidates,
                        "needs_human_review": needs_review,
                        "review_reason": (
                            "间接关联置信度不足，需要人工复核。"
                            if needs_review
                            else None
                        ),
                    }
                )
            )
        return adjusted

    def match(
        self,
        document: MonitoringDocument,
        target_entity_ids: list[str],
    ) -> EntityMatchBatch:
        profiles = self.repository.list_entities()
        profile_map = {profile.entity_id: profile for profile in profiles}
        unique_targets = list(dict.fromkeys(target_entity_ids))
        missing = [item for item in unique_targets if item not in profile_map]
        if missing:
            raise NotFoundError(
                "Unknown target entity ids: " + ", ".join(missing),
                code="unknown_target_entity",
            )
        matcher = self._build_matcher(profiles)
        results = matcher.match_document(document, unique_targets)
        results = self._apply_indirect_matches(
            document,
            results,
            profiles,
            matcher,
        )
        self.repository.save_match_results(results)
        return EntityMatchBatch(
            document_id=document.document_id,
            revision_id=document.revision_id,
            results=results,
        )

    def list_matches(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        document_id: str | None = None,
        target_entity_id: str | None = None,
    ) -> EntityMatchList:
        items, total = self.repository.list_match_results(
            limit=limit,
            offset=offset,
            document_id=document_id,
            target_entity_id=target_entity_id,
        )
        return EntityMatchList(
            total=total,
            limit=limit,
            offset=offset,
            items=items,
        )

    # ------------------------------------------------------------------
    # Relationship storage and review
    # ------------------------------------------------------------------
    def _entity_ids(self) -> set[str]:
        return {profile.entity_id for profile in self.repository.list_entities()}

    def upsert_relationship(self, create: RelationshipCreate) -> Relationship:
        entity_ids = self._entity_ids()
        for role, entity_id in (
            ("source", create.source_entity_id),
            ("target", create.target_entity_id),
        ):
            if entity_id not in entity_ids:
                raise NotFoundError(
                    f"Unknown {role} entity id: {entity_id}",
                    code="unknown_entity",
                )
        if create.source_entity_id == create.target_entity_id:
            raise BadRequestError(
                "Relationship source and target must be different entities.",
                code="invalid_relationship",
            )
        if create.review_status not in ALLOWED_REVIEW_STATUSES:
            raise BadRequestError(
                f"Unsupported relationship review status: {create.review_status}",
                code="invalid_review_status",
            )

        payload = create.model_dump(exclude={"relationship_id"})
        if create.relationship_id:
            relationship = Relationship(
                relationship_id=create.relationship_id,
                **payload,
            )
            return self.repository.upsert_relationship(relationship)

        relationship = Relationship(
            relationship_id=new_id("rel"),
            **payload,
        )
        saved, _created = self.repository.save_claim(relationship)
        return saved

    def get_relationship(self, relationship_id: str) -> Relationship:
        return self.repository.get_relationship(relationship_id)

    def list_relationships(
        self,
        *,
        relationship_types: list[str] | None = None,
        as_of: datetime | None = None,
        accepted_only: bool = False,
        include_rejected: bool = False,
        entity_id: str | None = None,
    ) -> list[Relationship]:
        return self.repository.list_relationships(
            relationship_types=relationship_types,
            as_of=as_of,
            accepted_only=accepted_only,
            include_rejected=include_rejected,
            entity_id=entity_id,
        )

    def review_relationship(
        self,
        relationship_id: str,
        decision: str,
    ) -> Relationship:
        if decision not in {"accepted", "rejected"}:
            raise BadRequestError(
                f"Unsupported review decision: {decision}",
                code="invalid_review_decision",
            )
        return self.repository.update_relationship_review(
            relationship_id,
            decision,
        )

    # ------------------------------------------------------------------
    # Rule extraction and graph queries
    # ------------------------------------------------------------------
    def extract_relationships(
        self,
        document: MonitoringDocument,
        *,
        persist: bool = True,
    ) -> RelationshipExtractionResponse:
        profiles = self.repository.list_entities()
        index = AliasIndex(profiles)
        claims = RelationshipExtractor(index).extract(document)
        if not persist:
            return RelationshipExtractionResponse(
                document_id=document.document_id,
                revision_id=document.revision_id,
                relationships=claims,
                created_count=0,
                existing_count=0,
            )

        saved_relationships: list[Relationship] = []
        created_count = 0
        existing_count = 0
        for claim in claims:
            saved, created = self.repository.save_claim(claim)
            saved_relationships.append(saved)
            if created:
                created_count += 1
            else:
                existing_count += 1
        return RelationshipExtractionResponse(
            document_id=document.document_id,
            revision_id=document.revision_id,
            relationships=saved_relationships,
            created_count=created_count,
            existing_count=existing_count,
        )

    def _graph(
        self,
        *,
        as_of: datetime,
        relationship_types: list[str] | None,
        accepted_only: bool,
    ) -> GraphService:
        profiles = self.repository.list_entities()
        relationships = self.repository.list_relationships(
            relationship_types=relationship_types,
            as_of=as_of,
            accepted_only=accepted_only,
        )
        return GraphService(relationships, profiles, as_of=as_of)

    def get_subgraph(
        self,
        entity_id: str,
        *,
        depth: int = 2,
        relationship_types: list[str] | None = None,
        as_of: datetime | None = None,
        accepted_only: bool = False,
    ) -> GraphSubgraph:
        self.repository.get_entity(entity_id)
        graph = self._graph(
            as_of=ensure_utc(as_of) if as_of else self._now(),
            relationship_types=relationship_types,
            accepted_only=accepted_only,
        )
        return graph.get_subgraph(entity_id, depth=depth)

    def query_graph(self, request: GraphQueryRequest) -> GraphSubgraph:
        return self.get_subgraph(
            request.entity_id,
            depth=request.depth,
            relationship_types=request.relationship_types or None,
            as_of=request.as_of,
            accepted_only=request.accepted_only,
        )

    def get_graph_path(
        self,
        source_entity_id: str,
        target_entity_id: str,
        *,
        max_depth: int = 3,
        relationship_types: list[str] | None = None,
        as_of: datetime | None = None,
        accepted_only: bool = False,
    ) -> GraphPath:
        self.repository.get_entity(source_entity_id)
        self.repository.get_entity(target_entity_id)
        graph = self._graph(
            as_of=ensure_utc(as_of) if as_of else self._now(),
            relationship_types=relationship_types,
            accepted_only=accepted_only,
        )
        path = graph.get_path(
            source_entity_id,
            target_entity_id,
            max_depth=max_depth,
        )
        if path is None:
            raise NotFoundError(
                f"No relationship path found from {source_entity_id} to {target_entity_id}.",
                code="graph_path_not_found",
            )
        return path
