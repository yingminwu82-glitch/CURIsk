"""FastAPI entry point for Member B.

Run:
    uvicorn member_b.api:app --reload
Then open http://127.0.0.1:8000/dashboard
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from member_b.agents.event_detection.service import EventDetectionService
from member_b.agents.evidence_verification.service import (
    EvidenceVerificationService,
)
from member_b.llm import build_llm_client
from member_b.storage import EventRepository
from shared.schemas.models import (
    EventDetectionRequest,
    EventDetectionResponse,
    EvidenceVerificationRequest,
    EvidenceVerificationResponse,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MOCK_DATA_DIR = PROJECT_ROOT / "shared" / "mock_data"
DASHBOARD_DIR = Path(__file__).resolve().parent / "dashboard"
DB_PATH = Path(
    os.getenv(
        "AGENT34_DATABASE_PATH",
        "/tmp/curisk-agent34.db"
        if os.getenv("VERCEL") or os.getenv("VERCEL_ENV")
        else str(Path(__file__).resolve().parent / "data" / "fraud_radar.db"),
    )
)

app = FastAPI(
    title="Fraud Radar 2.0 · Member B",
    description="Agent 3 Event Detection + Agent 4 Evidence Verification",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

llm_client = build_llm_client()
event_detection_service = EventDetectionService(llm=llm_client)
evidence_verification_service = EvidenceVerificationService()
repository = EventRepository(DB_PATH)

app.mount(
    "/dashboard",
    StaticFiles(directory=str(DASHBOARD_DIR), html=True),
    name="dashboard",
)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/dashboard")


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "member_b",
        "llm_client": llm_client.__class__.__name__,
    }


@app.get("/mock/documents")
def mock_documents() -> dict[str, object]:
    return {
        "documents": json.loads(
            (MOCK_DATA_DIR / "documents.json").read_text(encoding="utf-8")
        )
    }


@app.get("/mock/entities")
def mock_entities() -> dict[str, object]:
    return {
        "entities": json.loads(
            (MOCK_DATA_DIR / "entities.json").read_text(encoding="utf-8")
        )
    }


@app.post("/events/detect", response_model=EventDetectionResponse)
def detect_events(request: EventDetectionRequest) -> EventDetectionResponse:
    try:
        response = event_detection_service.detect(
            request.documents,
            task_id=request.task_id,
            min_match_confidence=request.min_match_confidence,
        )
        for event in response.events:
            repository.upsert_event(event)
        return response
    except Exception as exc:  # noqa: BLE001 - API boundary should return JSON
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/evidence/verify", response_model=EvidenceVerificationResponse)
def verify_evidence(
    request: EvidenceVerificationRequest,
) -> EvidenceVerificationResponse:
    try:
        result = evidence_verification_service.verify(
            request.event, request.documents
        )
        repository.save_verification(result)
        return EvidenceVerificationResponse(
            task_id=request.task_id or str(uuid.uuid4()),
            result=result,
        )
    except Exception as exc:  # noqa: BLE001 - API boundary should return JSON
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/events")
def list_events(
    entity_id: str | None = None, limit: int = 100
) -> dict[str, object]:
    events = repository.list_events(entity_id=entity_id, limit=limit)
    return {"events": [event.model_dump(mode="json") for event in events]}


@app.get("/events/{event_id}")
def get_event(event_id: str) -> dict[str, object]:
    event = repository.get_event(event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="event not found")
    return {"event": event.model_dump(mode="json")}


@app.get("/evidence/{event_id}")
def get_verification(event_id: str) -> dict[str, object]:
    result = repository.get_verification(event_id)
    if result is None:
        raise HTTPException(status_code=404, detail="verification not found")
    return {"result": result.model_dump(mode="json")}


@app.get("/evidence/{event_id}/history")
def get_verification_history(event_id: str, limit: int = 20) -> dict[str, object]:
    """Append-only verification audit trail for one event."""
    history = repository.get_verification_history(event_id, limit=max(1, min(limit, 100)))
    if not history:
        raise HTTPException(status_code=404, detail="verification history not found")
    return {
        "event_id": event_id,
        "history": [
            {
                "saved_at": item["saved_at"],
                "verification": item["verification"].model_dump(mode="json"),
            }
            for item in history
        ],
    }


@app.get("/evidence/{event_id}/claims")
def get_claim_conflicts(event_id: str) -> dict[str, object]:
    """Structured claim table for the front-end claim-conflict view."""
    result = repository.get_verification(event_id)
    if result is None:
        raise HTTPException(status_code=404, detail="verification not found")

    claim_values: dict[str, dict[str, list[str]]] = {}
    for item in result.evidence:
        for claim, value in item.claims.items():
            claim_values.setdefault(claim, {}).setdefault(value, []).append(
                item.evidence_id
            )
    return {
        "event_id": event_id,
        "verification_status": result.verification_status.value,
        "claim_values": claim_values,
        "contradictions": [
            conflict.model_dump(mode="json") for conflict in result.contradictions
        ],
        "unverified_claims": result.unverified_claims,
        "needs_human_review": result.needs_human_review,
        "review_reasons": result.review_reasons,
    }


@app.get("/evidence/{event_id}/graph")
def get_evidence_graph(event_id: str) -> dict[str, object]:
    """Nodes/edges for the front-end evidence relationship graph."""
    event = repository.get_event(event_id)
    result = repository.get_verification(event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="event not found")
    if result is None:
        raise HTTPException(status_code=404, detail="verification not found")

    nodes: list[dict[str, object]] = [
        {
            "id": f"event:{event_id}",
            "type": "event",
            "label": event.event_title,
            "event_type": event.event_type.value,
            "event_subtype": (
                event.event_subtype.value if event.event_subtype else None
            ),
            "dimension_id": (
                event.dimension_id.value if event.dimension_id else None
            ),
            "verification_status": result.verification_status.value,
            "event_time": event.event_time.isoformat(),
        }
    ]
    edges: list[dict[str, object]] = []
    groups: dict[str, dict[str, object]] = {}
    group_summary: dict[str, dict[str, object]] = {}

    for item in result.evidence:
        evidence_node = f"evidence:{item.evidence_id}"
        nodes.append(
            {
                "id": evidence_node,
                "type": "evidence",
                "label": item.source,
                "document_id": item.document_id,
                "revision_id": item.revision_id,
                "source": item.source,
                "source_type": item.source_type.value,
                "url": item.url,
                "published_at": item.published_at.isoformat(),
                "independence_group": item.independence_group,
                "reliability_score": item.reliability_score,
                "verification_status": item.verification_status.value,
                "supports_event": item.supports_event,
                "claims": item.claims,
            }
        )
        relation = (
            "supports"
            if item.supports_event
            else "contradicts"
            if item.supports_event is False
            else "unknown"
        )
        edges.append(
            {
                "id": f"edge:{event_id}:{item.evidence_id}:{relation}",
                "source": f"event:{event_id}",
                "target": evidence_node,
                "relation": relation,
            }
        )
        group_id = f"group:{item.independence_group}"
        groups[group_id] = {
            "id": group_id,
            "type": "source_group",
            "label": item.independence_group,
        }
        summary = group_summary.setdefault(
            group_id,
            {
                "group_id": group_id,
                "label": item.independence_group,
                "evidence_ids": [],
                "source_types": [],
                "reliability_scores": [],
                "supporting_count": 0,
                "contradicting_count": 0,
            },
        )
        summary["evidence_ids"].append(item.evidence_id)
        summary["source_types"].append(item.source_type.value)
        summary["reliability_scores"].append(item.reliability_score)
        if item.supports_event:
            summary["supporting_count"] += 1
        elif item.supports_event is False:
            summary["contradicting_count"] += 1
        edges.append(
            {
                "id": f"edge:{item.evidence_id}:{item.independence_group}",
                "source": evidence_node,
                "target": group_id,
                "relation": "belongs_to",
            }
        )

    nodes.extend(groups.values())
    for summary in group_summary.values():
        summary["source_types"] = sorted(set(summary["source_types"]))
        summary["evidence_count"] = len(summary["evidence_ids"])
        summary["max_reliability"] = max(summary["reliability_scores"], default=0.0)
    return {
        "event_id": event_id,
        "verification_status": result.verification_status.value,
        "independent_sources": result.independent_sources,
        "independent_sources_total": result.independent_sources_total,
        "nodes": nodes,
        "edges": edges,
        "source_groups": list(group_summary.values()),
        "contradictions": [
            conflict.model_dump(mode="json") for conflict in result.contradictions
        ],
        "review_reasons": result.review_reasons,
    }


@app.get("/stats")
def stats() -> dict[str, int]:
    return repository.stats()


@app.get("/playbook")
def interface_playbook() -> FileResponse:
    """Serve the interface checklist for A/C during integration."""

    return FileResponse(PROJECT_ROOT / "docs" / "B_INTERFACE.md")
