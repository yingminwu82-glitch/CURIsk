"""External-mode agent steps for the Orchestrator.

When ``settings.orchestrator_agent_mode == "external"`` the executor replaces the
legacy in-process Agent 1-4 pipeline with HTTP calls to the integration gateway
(``integration/api.py``), which in turn calls member A (Agent 1/2) and member B
(Agent 3/4).  Agent 5 (assess) and Agent 6 (alert) remain in-process.
"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
from app.models.monitoring_entities import MonitorDocument
from app.shared.core.config import settings

EXTERNAL_LOCAL_STATUSES = {"matched", "needs_review"}


class GatewayError(RuntimeError):
    """The integration gateway failed or was unreachable."""


class GatewayClient:
    def __init__(self, base_url: str, timeout: float, transport: httpx.BaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport

    def _request(self, method: str, path: str, json_body=None):
        try:
            with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
                response = client.request(method, f"{self.base_url}{path}", json=json_body)
        except httpx.HTTPError as exc:
            raise GatewayError(f"integration gateway {self.base_url}: {exc}") from exc
        if response.status_code >= 400:
            detail = response.text[:500]
            try:
                payload = response.json()
                if isinstance(payload, dict) and "detail" in payload:
                    detail = str(payload["detail"])[:500]
                elif isinstance(payload, dict) and payload.get("errors"):
                    detail = str(payload["errors"])[:500]
            except ValueError:
                pass
            raise GatewayError(f"integration gateway {self.base_url} {response.status_code}: {detail}")
        return response.json()

    def get_entities(self) -> list[dict]:
        return self._request("GET", "/api/integration/entities")

    def collect(self, c_entity_id: str, company_name: str | None, run_collection: bool = True) -> dict:
        return self._request("POST", "/api/integration/collect", {
            "c_entity_id": c_entity_id, "company_name": company_name, "run_collection": run_collection,
        })

    def match(self, c_entity_id: str, company_name: str | None, documents: list[dict] | None = None,
              document_ids: list[str] | None = None) -> dict:
        return self._request("POST", "/api/integration/match", {
            "c_entity_id": c_entity_id, "company_name": company_name,
            "documents": list(documents or []), "document_ids": list(document_ids or []),
        })

    def detect(self, c_entity_id: str, document_ids: list[str], task_id: str | None = None) -> dict:
        return self._request("POST", "/api/integration/detect", {
            "c_entity_id": c_entity_id, "document_ids": list(document_ids), "task_id": task_id,
        })

    def verify(self, c_entity_id: str, events: list[dict], company_name: str | None = None,
               task_id: str | None = None) -> dict:
        return self._request("POST", "/api/integration/verify", {
            "c_entity_id": c_entity_id, "company_name": company_name,
            "events": list(events), "task_id": task_id,
        })


def build_gateway_client() -> GatewayClient:
    return GatewayClient(settings.integration_gateway_url, settings.integration_timeout_seconds)


def is_external_mode() -> bool:
    return settings.orchestrator_agent_mode == "external"


def find_entity_entry(company_name: str) -> dict | None:
    needle = (company_name or "").strip().lower()
    if not needle:
        return None
    for entry in build_gateway_client().get_entities():
        names = [entry.get("company_name") or "", *(entry.get("aliases") or [])]
        if any(name.strip().lower() == needle for name in names if name):
            return entry
    return None


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --- collect ----------------------------------------------------------------
def collect(db: Session, target, state: dict, run_collection: bool = True) -> tuple[list[dict], list[MonitorDocument], str]:
    response = build_gateway_client().collect(target.entity_id, target.company_name, run_collection)
    documents = resp_documents = list(response.get("documents") or [])
    state["a_documents"] = resp_documents
    new_docs: list[MonitorDocument] = []
    for doc in documents:
        document_id = doc.get("document_id")
        content_hash = doc.get("content_hash") or ""
        existing = db.query(MonitorDocument).filter(
            (MonitorDocument.document_id == document_id) | (MonitorDocument.content_hash == content_hash)
        ).first() if content_hash else db.query(MonitorDocument).filter(MonitorDocument.document_id == document_id).first()
        if existing is not None:
            continue
        source = doc.get("source") or {}
        row = MonitorDocument(
            document_id=document_id,
            source_name=source.get("source_name") or source.get("source_id") or "unknown",
            title=doc.get("title") or "",
            content=doc.get("content") or "",
            url=doc.get("canonical_url") or doc.get("url") or "",
            published_at=_parse_dt(doc.get("published_at")),
            fetched_at=_parse_dt(doc.get("fetched_at")) or _now(),
            content_hash=content_hash or document_id,
        )
        db.add(row)
        new_docs.append(row)
    db.commit()
    sources = list(response.get("sources") or [])
    if sources and all(s.get("status") == "error" for s in sources):
        run_status = "failed"
    elif any(s.get("status") == "error" for s in sources):
        run_status = "partial"
    else:
        run_status = "completed"
    return sources, new_docs, run_status


# --- match ------------------------------------------------------------------
def _map_match_status(match: dict | None) -> str:
    if not match:
        return "unmatched"
    decision = match.get("decision")
    confidence = float(match.get("match_confidence") or 0.0)
    if match.get("needs_human_review") or decision == "ambiguous" or confidence < 0.6:
        return "needs_review"
    if decision in ("direct", "indirect"):
        return "matched"
    return "unmatched"


def _match_for_document(matches: list[dict], document_id: str, target_entity_id: str) -> dict | None:
    candidates = [m for m in matches if m.get("document_id") == document_id]
    if not candidates:
        return None
    for match in candidates:
        if match.get("target_entity_id") == target_entity_id:
            return match
    return candidates[0]


def match(db: Session, target, state: dict, docs: list[MonitorDocument]) -> list[MonitorDocument]:
    """Match new documents and re-scan historical unmatched documents (like the
    internal pipeline's ``include_unmatched=True``).

    Historical documents are resolved by the gateway from its A-document cache
    via ``document_ids``; documents the gateway never saw cannot be re-matched
    and stay ``unmatched`` (the gateway reports them in ``warnings``).
    """
    new_docs = list(docs)
    seen = {d.document_id for d in new_docs}
    backlog = db.query(MonitorDocument).filter(
        MonitorDocument.match_status == "unmatched", MonitorDocument.entity_id.is_(None)
    ).all()
    candidates = new_docs + [d for d in backlog if d.document_id not in seen]
    a_documents = list(state.get("a_documents") or [])
    cached_a_ids = {d.get("document_id") for d in a_documents}
    backlog_ids = [d.document_id for d in candidates if d.document_id not in cached_a_ids]
    response = build_gateway_client().match(
        target.entity_id, target.company_name, documents=a_documents, document_ids=backlog_ids,
    )
    matches = list(response.get("matches") or [])
    warnings = list(response.get("warnings") or [])
    if warnings:
        state.setdefault("external_warnings", {})["match"] = warnings
    matched_docs: list[MonitorDocument] = []
    for doc in candidates:
        match_result = _match_for_document(matches, doc.document_id, target.entity_id)
        status = _map_match_status(match_result)
        doc.match_status = status
        if status in EXTERNAL_LOCAL_STATUSES:
            doc.entity_id = target.entity_id
            doc.match_confidence = float(match_result.get("match_confidence") or 0.0)
            doc.matched_on = match_result.get("decision") or match_result.get("review_reason")
            matched_docs.append(doc)
        elif doc in new_docs:
            doc.entity_id = None
            doc.match_confidence = 0.0
            doc.matched_on = None
    db.commit()
    return matched_docs


# --- detect -----------------------------------------------------------------
def _parse_event_time(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def detect(db: Session, target, state: dict, docs: list[MonitorDocument],
           task_id: str | None = None) -> tuple[list[CorporateRiskEvent], list[dict]]:
    document_ids = [d.document_id for d in docs]
    if not document_ids:
        return [], []
    response = build_gateway_client().detect(target.entity_id, document_ids, task_id)
    events = list(response.get("events") or [])
    event_ids = [e["event_id"] for e in events]
    existing_ids = (
        {row[0] for row in db.query(CorporateRiskEvent.event_id).filter(
            CorporateRiskEvent.event_id.in_(event_ids)).all()}
        if event_ids else set()
    )
    rows: list[CorporateRiskEvent] = []
    dicts: list[dict] = []
    for event in events:
        event_id = event["event_id"]
        if event_id in existing_ids:
            continue
        event_type = event.get("event_subtype") or event.get("event_type")
        dimension_id = event.get("dimension_id")
        event_time = _parse_event_time(event.get("event_time"))
        first_doc_id = (event.get("document_ids") or [None])[0]
        doc_row = (
            db.query(MonitorDocument).filter(MonitorDocument.document_id == first_doc_id).first()
            if first_doc_id else None
        )
        source_name = doc_row.source_name if doc_row is not None else "member_b"
        url = doc_row.url if doc_row is not None else None
        monitoring = {
            "document_id": first_doc_id,
            "source_name": source_name,
            "url": url,
            "reported_at": event_time.isoformat() if event_time else None,
            "collected_at": _now().isoformat(),
            "event_time_source": "published_at",
            "is_duplicate_report": False,
            "duplicate_of": None,
            "matched_keywords": [],
            "match_status": "matched",
        }
        row = CorporateRiskEvent(
            event_id=event_id,
            entity_id=target.entity_id,
            event_type=event_type,
            dimension_id=dimension_id,
            event_time=event_time,
            description=event.get("event_title") or event.get("description") or "",
            event_cluster_id=event.get("event_cluster_id") or event_id,
            evidence_ids=[],
            structured_attributes={"monitoring": monitoring, "b_event": event},
        )
        db.add(row)
        rows.append(row)
        existing_ids.add(event_id)
        dicts.append({
            "event_id": event_id,
            "event_type": event_type,
            "dimension_id": dimension_id,
            "event_time": event_time.isoformat() if event_time else None,
            "title": row.description,
            "source_name": source_name,
            "document_id": first_doc_id,
            "match_status": "matched",
            "b_event": event,
        })
    db.commit()
    return rows, dicts


# --- verify -----------------------------------------------------------------
def verify(db: Session, target, rows: list[CorporateRiskEvent], dicts: list[dict],
           stats: dict | None = None) -> list[dict]:
    events = [d["b_event"] for d in dicts if d.get("b_event")]
    if stats is not None:
        stats["evidence_skipped_existing"] = []
    if not events:
        return []
    response = build_gateway_client().verify(
        target.entity_id, events, company_name=getattr(target, "company_name", None)
    )
    results = list(response.get("results") or [])
    by_event: dict[str, dict] = {}
    new_evidence: list[dict] = []
    skipped_existing: list[str] = []
    for item in results:
        event_id = item["event_id"]
        verification = item.get("verification") or {}
        by_event[event_id] = verification
        c_evidence = list(item.get("c_evidence") or [])
        candidate_ids = [ev["evidence_id"] for ev in c_evidence]
        existing_ids = (
            {row[0] for row in db.query(Evidence.evidence_id).filter(
                Evidence.evidence_id.in_(candidate_ids)).all()}
            if candidate_ids else set()
        )
        evidence_meta = {ev.get("evidence_id"): ev for ev in (verification.get("evidence") or [])}
        group_counts: dict[str, int] = {}
        for ev in verification.get("evidence") or []:
            group = ev.get("independence_group")
            group_counts[group] = group_counts.get(group, 0) + 1
        independent_sources: list[str] = []
        for ev in verification.get("evidence") or []:
            if ev.get("supports_event") and ev.get("source") and ev["source"] not in independent_sources:
                independent_sources.append(ev["source"])
        for c_ev in c_evidence:
            evidence_id = c_ev["evidence_id"]
            meta = evidence_meta.get(evidence_id) or {}
            if evidence_id in existing_ids:
                skipped_existing.append(evidence_id)
                continue
            db.add(Evidence(
                evidence_id=evidence_id,
                event_id=c_ev["event_id"],
                source_url=c_ev["source_url"],
                verification_status=c_ev["verification_status"],
                source_reliability=c_ev["source_reliability"],
                published_at=_parse_dt(c_ev.get("published_at")),
                verified_at=_parse_dt(c_ev.get("verified_at")),
                contradiction_group_id=c_ev.get("contradiction_group_id"),
                verification_notes=c_ev.get("verification_notes"),
            ))
            existing_ids.add(evidence_id)
            new_evidence.append({
                "evidence_id": evidence_id,
                "event_id": c_ev["event_id"],
                "verification_status": c_ev["verification_status"],
                "source_name": meta.get("source"),
                "source_reliability": c_ev["source_reliability"],
                "independent_sources": independent_sources,
                "is_reprint": group_counts.get(meta.get("independence_group"), 0) > 1,
            })
        row = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == event_id).first()
        if row is not None:
            attrs = dict(row.structured_attributes or {})
            attrs["verification"] = {
                key: verification.get(key)
                for key in ("verification_status", "needs_human_review", "review_reasons",
                            "independent_sources", "contradictions")
            }
            row.structured_attributes = attrs
            evidence_ids = list(row.evidence_ids or [])
            for c_ev in c_evidence:
                if c_ev["evidence_id"] not in evidence_ids:
                    evidence_ids.append(c_ev["evidence_id"])
            row.evidence_ids = evidence_ids
    db.commit()
    if stats is not None:
        stats["evidence_skipped_existing"] = skipped_existing

    for d in dicts:
        verification = by_event.get(d["event_id"])
        if verification is None:
            d.setdefault("verification_status", "pending")
            continue
        d["verification_status"] = verification.get("verification_status", "pending")
        d["needs_human_review"] = verification.get("needs_human_review")
        d["review_reasons"] = verification.get("review_reasons") or []
        d["independent_sources"] = verification.get("independent_sources")
        if not d.get("source_name"):
            d["source_name"] = "member_b"
    return new_evidence  # only truly newly created evidence


# --- verify existing (resume / evidence_verification plan) ------------------
EXTERNAL_LEGACY_SKIP_REASON = "no b_event provenance (legacy internal-pipeline row)"


def verify_existing(db: Session, target) -> tuple[list[dict], list[dict], list[dict]]:
    rows = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == target.entity_id).all()
    row_ids = {r.event_id for r in rows}
    existing_events = (
        {e.event_id for e in db.query(Evidence).filter(Evidence.event_id.in_(list(row_ids))).all()}
        if row_ids else set()
    )
    without_evidence = [r for r in rows if r.event_id not in existing_events]
    pending = [r for r in without_evidence if (r.structured_attributes or {}).get("b_event")]
    skipped_legacy = [
        {"event_id": r.event_id, "reason": EXTERNAL_LEGACY_SKIP_REASON}
        for r in without_evidence if not (r.structured_attributes or {}).get("b_event")
    ]
    dicts = [
        {
            "event_id": r.event_id,
            "event_type": r.event_type,
            "dimension_id": r.dimension_id,
            "event_time": r.event_time.isoformat() if r.event_time else None,
            "title": r.description,
            "source_name": ((r.structured_attributes or {}).get("monitoring") or {}).get("source_name"),
            "b_event": (r.structured_attributes or {})["b_event"],
        }
        for r in pending
    ]
    ev = verify(db, target, pending, dicts)
    return dicts, ev, skipped_legacy
