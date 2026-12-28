"""Monitoring pipeline — granular Agent 1..6 functions + the composed ``run_monitoring``.

Each agent is callable on its own so the Orchestrator (Phase 12) can schedule dynamically.
``run_monitoring`` keeps the original fixed pipeline behaviour (Phase 11).
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import AssessmentSnapshot, CorporateRiskEvent, Evidence
from app.models.monitoring_entities import MonitorDocument, MonitorRun, SourceFeed
from app.agents.agent5.services.dimensions import DIMENSION_KEYS
from app.agents.agent5.services.service import CorporateRiskService
from app.agents.agent5.services.weights import DEFAULT_WEIGHTS
from app.services.monitoring import alerts as alerts_mod
from app.services.monitoring import feeds as feeds_mod
from app.services.monitoring.entity_matching import match_document
from app.services.monitoring.event_detection import detect_events, title_similarity
from app.services.monitoring.evidence_verification import classify_verification, source_reliability

# PROVISIONAL event-driven points (NOT the team-approved severity mapping, which remains PENDING_APPROVAL).
VERIFICATION_POINTS = {"verified": 30, "partially_supported": 15, "pending": 5, "contradicted": 0}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _h(value: str, n: int = 16) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:n]


def provisional_dimension_scores(events: list[dict]) -> dict[str, float | None]:
    """PROVISIONAL monitoring-derived dimension scores (severity mapping is PENDING_APPROVAL).

    A dimension with no supportive event yields ``None`` (unavailable, excluded) — never 0.
    """
    totals = {k: 0 for k in DIMENSION_KEYS}
    for ev in events:
        dim = ev.get("dimension_id")
        if dim in totals:
            totals[dim] += VERIFICATION_POINTS.get(ev.get("verification_status") or "pending", 0)
    return {k: (min(100.0, float(totals[k])) if totals[k] > 0 else None) for k in DIMENSION_KEYS}


# --- Agent 1 — Information Monitoring ---------------------------------------
def agent1_collect(db: Session, target, fetch_fn=None) -> tuple[list[dict], list[MonitorDocument], str]:
    from app.services.monitoring.service import ensure_default_feeds

    fetch_fn = fetch_fn or feeds_mod.fetch_feed
    ensure_default_feeds(db)
    feeds = db.query(SourceFeed).filter(SourceFeed.enabled == True).all()  # noqa: E712
    source_results: list[dict] = []
    new_docs: list[MonitorDocument] = []
    for feed in feeds:
        try:
            items = fetch_fn(feed.url)
            feed.last_fetched_at = _now(); feed.last_status = "ok"; feed.last_error = None; feed.last_item_count = len(items)
            source_results.append({"source": feed.name, "status": "ok", "items": len(items)})
            for it in items:
                chash = _h(it["title"].strip().lower() + "|" + it["url"].strip(), 64)
                if db.query(MonitorDocument).filter(MonitorDocument.content_hash == chash).first():
                    continue
                doc_id = "doc-" + _h((it["url"] or it["title"]).strip(), 16)
                if db.query(MonitorDocument).filter(MonitorDocument.document_id == doc_id).first():
                    continue
                doc = MonitorDocument(
                    document_id=doc_id, source_name=feed.name, title=it["title"], content=it.get("content") or "",
                    url=it["url"], published_at=it.get("published_at"), fetched_at=_now(), content_hash=chash,
                )
                db.add(doc)
                new_docs.append(doc)
        except Exception as exc:  # a failed source must not stop the others
            feed.last_fetched_at = _now(); feed.last_status = "error"; feed.last_error = str(exc)[:500]
            source_results.append({"source": feed.name, "status": "error", "error": str(exc)[:200]})
    db.commit()
    ok = sum(1 for s in source_results if s["status"] == "ok")
    if source_results and ok == 0:
        status = "failed"
    elif ok < len(source_results):
        status = "partial"
    else:
        status = "completed"
    return source_results, new_docs, status


# --- Agent 2 — Entity Intelligence ------------------------------------------
def agent2_match(db: Session, target, new_docs: list[MonitorDocument], include_unmatched: bool = True) -> list[MonitorDocument]:
    """Match new documents to the target. Also re-scans previously unmatched documents so a
    target added later can pick up documents already collected by Agent 1."""
    docs = list(new_docs)
    if include_unmatched:
        seen = {d.document_id for d in docs}
        backlog = db.query(MonitorDocument).filter(
            MonitorDocument.match_status == "unmatched", MonitorDocument.entity_id.is_(None)
        ).all()
        docs.extend([d for d in backlog if d.document_id not in seen])
    matched_docs: list[MonitorDocument] = []
    for doc in docs:
        status, conf, matched_on, _reason = match_document(
            target.company_name, target.aliases or [], target.keywords or [], doc.title, doc.content
        )
        if status in ("matched", "needs_review"):
            doc.entity_id = target.entity_id
            doc.match_status = status
            doc.match_confidence = conf
            doc.matched_on = matched_on
            matched_docs.append(doc)
        else:
            doc.match_status = "unmatched"
            doc.match_confidence = 0.0
    db.commit()
    return matched_docs


# --- Agent 3 — Event Detection ----------------------------------------------
def agent3_detect(db: Session, target, matched_docs: list[MonitorDocument]) -> tuple[list[CorporateRiskEvent], list[dict]]:
    entity_id = target.entity_id
    existing_events = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).all()
    existing_ids = {e.event_id for e in existing_events}
    new_event_rows: list[CorporateRiskEvent] = []
    new_event_dicts: list[dict] = []
    for doc in matched_docs:
        for det in detect_events(doc.title, doc.content):
            ev_id = "mon-evt-" + _h(f"{entity_id}|{det['event_type']}|{doc.document_id}")
            if ev_id in existing_ids:
                continue
            same_type = [e for e in existing_events if e.event_type == det["event_type"]]
            dup_cluster = None
            duplicate_of = None
            for e in same_type:
                if title_similarity(e.description or "", doc.title) >= 0.75:
                    dup_cluster = e.event_cluster_id
                    duplicate_of = e.event_id
                    break
            cluster_id = dup_cluster or ("mon-cluster-" + _h(f"{entity_id}|{det['event_type']}", 12))
            ev_time = doc.published_at or doc.fetched_at
            structured = {"monitoring": {
                "document_id": doc.document_id, "source_name": doc.source_name, "url": doc.url,
                "reported_at": doc.published_at.isoformat() if doc.published_at else None,
                "collected_at": doc.fetched_at.isoformat(), "event_time_source": "published_at",
                "is_duplicate_report": duplicate_of is not None, "duplicate_of": duplicate_of,
                "matched_keywords": det["matched_keywords"], "match_status": doc.match_status,
            }}
            row = CorporateRiskEvent(
                event_id=ev_id, entity_id=entity_id, event_type=det["event_type"], dimension_id=det["dimension_id"],
                event_time=ev_time, description=doc.title, event_cluster_id=cluster_id, evidence_ids=[],
                structured_attributes=structured,
            )
            db.add(row)
            new_event_rows.append(row)
            existing_ids.add(ev_id)
            new_event_dicts.append({
                "event_id": ev_id, "event_type": det["event_type"], "dimension_id": det["dimension_id"],
                "event_time": ev_time.isoformat(), "title": doc.title, "source_name": doc.source_name,
                "document_id": doc.document_id, "match_status": doc.match_status, "match_confidence": doc.match_confidence,
                "matched_on": doc.matched_on, "is_duplicate_report": duplicate_of is not None, "cluster_id": cluster_id,
                "matched_keywords": det["matched_keywords"],
            })
    db.commit()
    return new_event_rows, new_event_dicts


# --- Agent 4 — Evidence Verification ----------------------------------------
def agent4_verify(db: Session, target, new_event_rows: list[CorporateRiskEvent], new_event_dicts: list[dict]) -> list[dict]:
    entity_id = target.entity_id
    all_events = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).all()
    doc_ids = set()
    for e in all_events:
        md = ((e.structured_attributes or {}).get("monitoring") or {}).get("document_id")
        if md:
            doc_ids.add(md)
    docs_by_id = {d.document_id: d for d in db.query(MonitorDocument).filter(MonitorDocument.document_id.in_(list(doc_ids))).all()} if doc_ids else {}

    new_evidence_dicts: list[dict] = []
    for ev in new_event_rows:
        ev_doc_id = (ev.structured_attributes.get("monitoring") or {}).get("document_id")
        ev_doc = docs_by_id.get(ev_doc_id) if ev_doc_id else None
        if ev_doc is None:
            continue
        cluster_events = [e for e in all_events if e.event_cluster_id == ev.event_cluster_id]
        cluster_docs = []
        for ce in cluster_events:
            cid = (ce.structured_attributes or {}).get("monitoring", {}).get("document_id")
            cd = docs_by_id.get(cid) if cid else None
            if cd:
                cluster_docs.append({"doc_id": cd.document_id, "source_name": cd.source_name, "title": cd.title, "content": cd.content, "url": cd.url, "published_at": cd.published_at, "fetched_at": cd.fetched_at})
        verdict = classify_verification(cluster_docs)
        evid_id = "mon-evid-" + _h(f"{ev.event_id}|{ev_doc.document_id}", 16)
        if db.query(Evidence).filter(Evidence.evidence_id == evid_id).first():
            continue
        notes = f"source={ev_doc.source_name}; independent_sources={','.join(verdict['independent_sources'])}; reprint={ev_doc.document_id in verdict['reprint_doc_ids']}; cluster={ev.event_cluster_id}"
        row = Evidence(
            evidence_id=evid_id, event_id=ev.event_id, source_url=ev_doc.url,
            verification_status=verdict["status"], source_reliability=source_reliability(ev_doc.source_name),
            published_at=ev_doc.published_at or ev_doc.fetched_at,
            verified_at=_now() if verdict["status"] == "verified" else None,
            contradiction_group_id=(ev.event_cluster_id if verdict["contradiction"] else None),
            verification_notes=notes,
        )
        db.add(row)
        ev.evidence_ids = list(ev.evidence_ids or []) + [evid_id]
        new_evidence_dicts.append({
            "evidence_id": evid_id, "event_id": ev.event_id, "verification_status": verdict["status"],
            "source_name": ev_doc.source_name, "source_reliability": row.source_reliability,
            "independent_sources": verdict["independent_sources"], "is_reprint": ev_doc.document_id in verdict["reprint_doc_ids"],
        })
    db.commit()

    ev_status_by_event = {d["event_id"]: d["verification_status"] for d in new_evidence_dicts}
    for d in new_event_dicts:
        d["verification_status"] = ev_status_by_event.get(d["event_id"], "pending")
    return new_evidence_dicts


# --- Agent 5 — Corporate Risk Assessment integration ------------------------
def agent5_assess(db: Session, target) -> tuple[object, float | None]:
    entity_id = target.entity_id
    ev_rows = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).all()
    ev_ids = [e.event_id for e in ev_rows]
    evidence_rows = db.query(Evidence).filter(Evidence.event_id.in_(ev_ids)).all() if ev_ids else []
    status_by_event: dict[str, str] = {}
    for er in evidence_rows:
        status_by_event.setdefault(er.event_id, er.verification_status)
    score_inputs = [{"dimension_id": e.dimension_id, "verification_status": status_by_event.get(e.event_id, "pending")} for e in ev_rows]
    dim_scores = provisional_dimension_scores(score_inputs)

    prev_snap = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == entity_id).order_by(AssessmentSnapshot.id.desc()).first()
    previous_score = prev_snap.risk_score if prev_snap else None
    assessment = CorporateRiskService(db).assess(entity_id, DEFAULT_WEIGHTS, dim_scores)
    return assessment, previous_score


# --- Agent 6 — Impact & Alert ------------------------------------------------
def agent6_alert(db: Session, target, assessment, new_event_dicts: list[dict], new_evidence_dicts: list[dict], previous_score) -> list[dict]:
    return alerts_mod.evaluate_alerts(db, target.entity_id, assessment, new_event_dicts, new_evidence_dicts, previous_score)


# --- Composed fixed pipeline (Phase 11 behaviour, unchanged) ----------------
def run_monitoring(db: Session, target, fetch_fn=None) -> dict:
    started = _now()
    run_id = "run-" + uuid.uuid4().hex[:12]
    entity_id = target.entity_id

    source_results, new_docs, run_status = agent1_collect(db, target, fetch_fn)
    matched_docs = agent2_match(db, target, new_docs)
    new_event_rows, new_event_dicts = agent3_detect(db, target, matched_docs)
    new_evidence_dicts = agent4_verify(db, target, new_event_rows, new_event_dicts)
    assessment, previous_score = agent5_assess(db, target)
    alerts_created = agent6_alert(db, target, assessment, new_event_dicts, new_evidence_dicts, previous_score)

    finished = _now()
    summary = {
        "run_id": run_id, "entity_id": entity_id, "status": run_status,
        "started_at": started.isoformat(), "finished_at": finished.isoformat(),
        "sources": source_results,
        "documents_fetched": len(new_docs), "documents_matched": len(matched_docs),
        "events_created": len(new_event_dicts), "evidence_created": len(new_evidence_dicts),
        "events": new_event_dicts, "evidence": new_evidence_dicts,
        "provisional_dimension_scoring": True,
        "previous_score": previous_score,
        "risk_score": assessment.risk_score, "risk_level": assessment.risk_level,
        "completeness": assessment.completeness_status,
        "dimension_scores": [
            {"dimension_id": d.dimension_id, "dimension_name": d.dimension_name, "score": d.score, "weighted_contribution": d.weighted_contribution}
            for d in assessment.dimension_scores
        ],
        "evidence_confidence": assessment.evidence_confidence.model_dump(),
        "alerts_created": alerts_created,
    }
    db.add(MonitorRun(run_id=run_id, entity_id=entity_id, started_at=started, finished_at=finished, status=run_status, summary=summary))
    db.commit()
    return summary
