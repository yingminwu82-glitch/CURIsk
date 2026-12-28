from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import RedirectResponse, Response

from member_a.agents.entity_intelligence.factory import build_default_service
from member_a.agents.entity_intelligence.service import EntityIntelligenceService
from shared.common.http import (
    add_dashboard_cors,
    install_exception_handlers,
    success_envelope,
)
from shared.schemas.common import APIResponse
from shared.schemas.entity import (
    EntityCreate,
    EntityMatchBatch,
    EntityMatchList,
    EntityMatchRequest,
    EntityProfile,
    EntityResolveRequest,
    EntityResolveResponse,
    GraphPath,
    GraphQueryRequest,
    GraphSubgraph,
    Relationship,
    RelationshipCreate,
    RelationshipExtractionRequest,
    RelationshipExtractionResponse,
    RelationshipReviewRequest,
)


def get_service(request: Request) -> EntityIntelligenceService:
    return request.app.state.service


def create_app(service: EntityIntelligenceService | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        created = False
        if getattr(app.state, "service", None) is None:
            app.state.service = build_default_service()
            created = True
        yield
        if created:
            app.state.service.close()

    app = FastAPI(
        title="Fraud Radar 2.0 · Agent 2 · Entity Intelligence",
        version="1.0.0",
        description=(
            "Maintains canonical company/person profiles, aliases, identifiers, and "
            "produces explainable entity match results with ambiguity review flags."
        ),
        lifespan=lifespan,
    )
    install_exception_handlers(app)
    add_dashboard_cors(app)
    if service is not None:
        app.state.service = service

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        """Send browser visitors to the interactive Swagger UI."""
        return RedirectResponse(url="/docs", status_code=307)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        return Response(status_code=204)

    @app.get("/health", response_model=APIResponse[dict[str, str]])
    def health() -> APIResponse[Any]:
        return success_envelope(
            {"status": "ok", "service": "agent2", "schema_version": "1.0"}
        )

    @app.post(
        "/api/v1/entities",
        response_model=APIResponse[EntityProfile],
        summary="Create or update an entity profile and its aliases/identifiers",
    )
    def upsert_entity(
        body: EntityCreate,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.upsert_entity(body))

    @app.get(
        "/api/v1/entities",
        response_model=APIResponse[list[EntityProfile]],
    )
    def list_entities(
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.list_entities())

    @app.post(
        "/api/v1/entities/resolve",
        response_model=APIResponse[EntityResolveResponse],
        summary="Find candidate entities mentioned in a text",
    )
    def resolve_entities(
        body: EntityResolveRequest,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(
            svc.resolve(body.text, limit=body.limit)
        )

    @app.post(
        "/api/v1/entities/match",
        response_model=APIResponse[EntityMatchBatch],
        summary="Match a normalized document against target entities",
    )
    def match_entities(
        body: EntityMatchRequest,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(
            svc.match(body.document, body.target_entity_ids)
        )

    @app.get(
        "/api/v1/matches",
        response_model=APIResponse[EntityMatchList],
        summary="List recent persisted entity match results",
    )
    def list_matches(
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        document_id: str | None = None,
        target_entity_id: str | None = None,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(
            svc.list_matches(
                limit=limit,
                offset=offset,
                document_id=document_id,
                target_entity_id=target_entity_id,
            )
        )

    @app.post(
        "/api/v1/relationships",
        response_model=APIResponse[Relationship],
        summary="Create or update a relationship claim with provenance",
    )
    def upsert_relationship(
        body: RelationshipCreate,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.upsert_relationship(body))

    @app.get(
        "/api/v1/relationships",
        response_model=APIResponse[list[Relationship]],
        summary="List relationship claims",
    )
    def list_relationships(
        entity_id: str | None = None,
        relationship_types: list[str] | None = Query(default=None),
        as_of: datetime | None = None,
        accepted_only: bool = False,
        include_rejected: bool = False,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(
            svc.list_relationships(
                relationship_types=relationship_types,
                as_of=as_of,
                accepted_only=accepted_only,
                include_rejected=include_rejected,
                entity_id=entity_id,
            )
        )

    @app.post(
        "/api/v1/relationships/extract",
        response_model=APIResponse[RelationshipExtractionResponse],
        summary="Extract pending relationship claims from a normalized document",
    )
    def extract_relationships(
        body: RelationshipExtractionRequest,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(
            svc.extract_relationships(body.document, persist=body.persist)
        )

    @app.get(
        "/api/v1/relationships/{relationship_id}",
        response_model=APIResponse[Relationship],
    )
    def get_relationship(
        relationship_id: str,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.get_relationship(relationship_id))

    @app.post(
        "/api/v1/relationships/{relationship_id}/review",
        response_model=APIResponse[Relationship],
        summary="Accept or reject a relationship claim",
    )
    def review_relationship(
        relationship_id: str,
        body: RelationshipReviewRequest,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(
            svc.review_relationship(relationship_id, body.decision)
        )

    @app.get(
        "/api/v1/entities/{entity_id}/relationships",
        response_model=APIResponse[GraphSubgraph],
        summary="Return the relationship neighborhood around an entity",
    )
    def entity_relationships(
        entity_id: str,
        depth: int = Query(default=2, ge=1, le=3),
        relationship_types: list[str] | None = Query(default=None),
        as_of: datetime | None = None,
        accepted_only: bool = False,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(
            svc.get_subgraph(
                entity_id,
                depth=depth,
                relationship_types=relationship_types,
                as_of=as_of,
                accepted_only=accepted_only,
            )
        )

    @app.post(
        "/api/v1/graph/query",
        response_model=APIResponse[GraphSubgraph],
        summary="Query an entity subgraph with filters",
    )
    def query_graph(
        body: GraphQueryRequest,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.query_graph(body))

    @app.get(
        "/api/v1/graph/path",
        response_model=APIResponse[GraphPath],
        summary="Find the shortest relationship path between two entities",
    )
    def graph_path(
        source_entity_id: str,
        target_entity_id: str,
        max_depth: int = Query(default=3, ge=1, le=3),
        relationship_types: list[str] | None = Query(default=None),
        as_of: datetime | None = None,
        accepted_only: bool = False,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(
            svc.get_graph_path(
                source_entity_id,
                target_entity_id,
                max_depth=max_depth,
                relationship_types=relationship_types,
                as_of=as_of,
                accepted_only=accepted_only,
            )
        )

    @app.get(
        "/api/v1/entities/{entity_id}",
        response_model=APIResponse[EntityProfile],
    )
    def get_entity(
        entity_id: str,
        svc: EntityIntelligenceService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.get_entity(entity_id))

    return app


app = create_app()
