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


@app.get("/stats")
def stats() -> dict[str, int]:
    return repository.stats()


@app.get("/playbook")
def interface_playbook() -> FileResponse:
    """Serve the interface checklist for A/C during integration."""

    return FileResponse(PROJECT_ROOT / "docs" / "B_INTERFACE.md")
