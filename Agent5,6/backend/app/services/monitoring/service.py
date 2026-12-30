"""Monitoring service — CRUD + read models for Agents 1, 2, 3, 4, 6."""
from __future__ import annotations

import re
import uuid

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
from app.models.monitoring_entities import (
    Alert,
    AlertRule,
    MonitorDocument,
    MonitorRun,
    MonitorTarget,
    SourceFeed,
)
from app.services.monitoring import feeds as feeds_mod
from app.services.monitoring.alerts import ensure_default_rules


def ensure_default_feeds(db: Session) -> None:
    if db.query(SourceFeed).count() == 0:
        for f in feeds_mod.DEFAULT_FEEDS:
            db.add(SourceFeed(name=f["name"], url=f["url"], enabled=True))
        db.commit()


def target_dict(t: MonitorTarget) -> dict:
    return {
        "entity_id": t.entity_id, "company_name": t.company_name, "aliases": t.aliases or [],
        "keywords": t.keywords or [], "industry": t.industry, "created_at": t.created_at,
    }


def feed_dict(f: SourceFeed) -> dict:
    return {
        "name": f.name, "url": f.url, "enabled": f.enabled, "last_status": f.last_status,
        "last_fetched_at": f.last_fetched_at, "last_error": f.last_error, "last_item_count": f.last_item_count,
    }


def document_dict(d: MonitorDocument) -> dict:
    return {
        "document_id": d.document_id, "source_name": d.source_name, "title": d.title, "url": d.url,
        "published_at": d.published_at, "fetched_at": d.fetched_at, "content_hash": d.content_hash,
        "entity_id": d.entity_id, "match_status": d.match_status, "match_confidence": d.match_confidence,
        "matched_on": d.matched_on, "excerpt": (d.content or "")[:280],
    }


def alert_dict(a: Alert) -> dict:
    return {
        "alert_id": a.alert_id, "entity_id": a.entity_id, "rule_id": a.rule_id, "priority": a.priority,
        "title": a.title, "message": a.message, "impact_analysis": a.impact_analysis,
        "recommended_actions": a.recommended_actions or [], "status": a.status,
        "related_event_ids": a.related_event_ids or [], "related_evidence_ids": a.related_evidence_ids or [],
        "created_at": a.created_at,
    }


def rule_dict(r: AlertRule) -> dict:
    return {"rule_id": r.rule_id, "name": r.name, "rule_type": r.rule_type, "threshold": r.threshold, "enabled": r.enabled}


def run_dict(r: MonitorRun) -> dict:
    return {"run_id": r.run_id, "entity_id": r.entity_id, "started_at": r.started_at, "finished_at": r.finished_at, "status": r.status, "summary": r.summary}


class MonitoringService:
    def __init__(self, db: Session):
        self.db = db

    # --- targets ---
    def list_targets(self) -> list[MonitorTarget]:
        return self.db.query(MonitorTarget).order_by(MonitorTarget.id).all()

    def get_target(self, entity_id: str) -> MonitorTarget | None:
        return self.db.query(MonitorTarget).filter(MonitorTarget.entity_id == entity_id).first()

    def create_target(self, company_name: str, aliases=None, keywords=None, industry=None, entity_id=None) -> MonitorTarget:
        company_name = (company_name or "").strip()
        if not company_name:
            raise ValueError("company_name is required")
        eid = (entity_id or ("mon-" + re.sub(r"[^a-z0-9]+", "-", company_name.lower()).strip("-")[:40])).strip()
        if not eid or eid == "mon-":
            eid = "mon-" + uuid.uuid4().hex[:8]
        if self.get_target(eid):
            raise ValueError(f"target already exists: {eid}")
        t = MonitorTarget(entity_id=eid, company_name=company_name, aliases=list(aliases or []), keywords=list(keywords or []), industry=industry)
        self.db.add(t)
        self.db.commit()
        self.db.refresh(t)
        return t

    def delete_target(self, entity_id: str) -> bool:
        t = self.get_target(entity_id)
        if not t:
            return False
        self.db.delete(t)
        self.db.commit()
        return True

    # --- feeds ---
    def list_feeds(self) -> list[SourceFeed]:
        ensure_default_feeds(self.db)
        return self.db.query(SourceFeed).order_by(SourceFeed.id).all()

    # --- documents ---
    def list_documents(self, entity_id: str | None = None) -> list[MonitorDocument]:
        q = self.db.query(MonitorDocument)
        if entity_id:
            q = q.filter(MonitorDocument.entity_id == entity_id)
        return q.order_by(MonitorDocument.id.desc()).limit(200).all()

    def update_document_match(self, document_id: str, match_status: str) -> MonitorDocument | None:
        doc = self.db.query(MonitorDocument).filter(MonitorDocument.document_id == document_id).first()
        if not doc:
            return None
        doc.match_status = match_status
        self.db.commit()
        self.db.refresh(doc)
        return doc

    # --- events / evidence ---
    def list_events(self, entity_id: str | None = None) -> list[dict]:
        q = self.db.query(CorporateRiskEvent)
        if entity_id:
            q = q.filter(CorporateRiskEvent.entity_id == entity_id)
        events = q.order_by(CorporateRiskEvent.id.desc()).limit(200).all()
        ev_ids = [e.event_id for e in events]
        erows = self.db.query(Evidence).filter(Evidence.event_id.in_(ev_ids)).all() if ev_ids else []
        by_event: dict[str, list] = {}
        for r in erows:
            by_event.setdefault(r.event_id, []).append(r)
        out = []
        for e in events:
            evs = by_event.get(e.event_id, [])
            out.append({
                "event_id": e.event_id, "entity_id": e.entity_id, "event_type": e.event_type,
                "dimension_id": e.dimension_id, "event_time": e.event_time, "description": e.description,
                "event_cluster_id": e.event_cluster_id, "evidence_ids": e.evidence_ids or [],
                "structured_attributes": e.structured_attributes or {},
                "verification_status": evs[0].verification_status if evs else "pending",
                "source_url": evs[0].source_url if evs else None,
            })
        return out

    def list_evidence(self, entity_id: str | None = None) -> list[dict]:
        ev_ids = None
        if entity_id:
            ev_ids = [e.event_id for e in self.db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).all()]
        q = self.db.query(Evidence)
        if ev_ids is not None:
            q = q.filter(Evidence.event_id.in_(ev_ids))
        rows = q.order_by(Evidence.id.desc()).limit(200).all()
        event_ids = {r.event_id for r in rows}
        events = {e.event_id: e for e in self.db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id.in_(list(event_ids))).all()} if event_ids else {}
        doc_ids = {(events[r.event_id].structured_attributes or {}).get("monitoring", {}).get("document_id") for r in rows if r.event_id in events}
        doc_ids = {d for d in doc_ids if d}
        docs = {d.document_id: d for d in self.db.query(MonitorDocument).filter(MonitorDocument.document_id.in_(list(doc_ids))).all()} if doc_ids else {}
        out = []
        for r in rows:
            ev = events.get(r.event_id)
            md = ((ev.structured_attributes or {}).get("monitoring") or {}) if ev else {}
            doc = docs.get(md.get("document_id"))
            out.append({
                "evidence_id": r.evidence_id, "event_id": r.event_id,
                "event_type": ev.event_type if ev else None, "dimension_id": ev.dimension_id if ev else None,
                "source_url": r.source_url, "verification_status": r.verification_status,
                "source_reliability": r.source_reliability, "published_at": r.published_at,
                "verified_at": r.verified_at, "contradiction_group_id": r.contradiction_group_id,
                "verification_notes": r.verification_notes,
                "provenance": {
                    "source_name": md.get("source_name") or (doc.source_name if doc else None),
                    "document_title": doc.title if doc else None,
                    "document_url": doc.url if doc else r.source_url,
                    "reported_at": md.get("reported_at"), "collected_at": md.get("collected_at"),
                    "original_url": doc.url if doc else None,
                },
            })
        return out

    def entity_graph(self, entity_id: str) -> dict:
        target = self.get_target(entity_id)
        if not target:
            return {"nodes": [], "edges": []}
        entity_node = f"entity:{entity_id}"
        nodes = [{"id": entity_node, "label": target.company_name, "kind": "entity"}]
        edges: list[dict] = []
        for i, a in enumerate(target.aliases or []):
            nid = f"alias:{i}"
            nodes.append({"id": nid, "label": a, "kind": "alias"})
            edges.append({"source": entity_node, "target": nid, "label": "alias of"})
        docs = self.db.query(MonitorDocument).filter(MonitorDocument.entity_id == entity_id).order_by(MonitorDocument.id.desc()).limit(30).all()
        for d in docs:
            nid = f"doc:{d.document_id}"
            nodes.append({"id": nid, "label": d.title[:80], "kind": "document", "sub": d.source_name})
            edges.append({"source": entity_node, "target": nid, "label": f"mentioned ({d.match_status})"})
        events = self.db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).order_by(CorporateRiskEvent.id.desc()).limit(30).all()
        for e in events:
            nid = f"event:{e.event_id}"
            nodes.append({"id": nid, "label": e.event_type.replace("_", " "), "kind": "event", "sub": e.dimension_id})
            edges.append({"source": entity_node, "target": nid, "label": "about"})
            md = ((e.structured_attributes or {}).get("monitoring") or {}).get("document_id")
            if md:
                edges.append({"source": f"doc:{md}", "target": nid, "label": "source document"})
        return {"nodes": nodes, "edges": edges}

    # --- alerts / rules ---
    def list_alerts(self, status: str | None = None) -> list[Alert]:
        q = self.db.query(Alert)
        if status:
            q = q.filter(Alert.status == status)
        return q.order_by(Alert.id.desc()).limit(200).all()

    def update_alert_status(self, alert_id: str, status: str) -> Alert | None:
        a = self.db.query(Alert).filter(Alert.alert_id == alert_id).first()
        if not a:
            return None
        a.status = status
        self.db.commit()
        self.db.refresh(a)
        return a

    def list_rules(self) -> list[AlertRule]:
        ensure_default_rules(self.db)
        return self.db.query(AlertRule).order_by(AlertRule.id).all()

    def create_rule(self, name: str, rule_type: str, threshold: float | None = None) -> AlertRule:
        r = AlertRule(rule_id="rule-" + uuid.uuid4().hex[:8], name=name, rule_type=rule_type, threshold=threshold, enabled=True)
        self.db.add(r)
        self.db.commit()
        self.db.refresh(r)
        return r

    def toggle_rule(self, rule_id: str, enabled: bool) -> AlertRule | None:
        r = self.db.query(AlertRule).filter(AlertRule.rule_id == rule_id).first()
        if not r:
            return None
        r.enabled = enabled
        self.db.commit()
        self.db.refresh(r)
        return r

    # --- runs / status ---
    def list_runs(self, entity_id: str | None = None) -> list[MonitorRun]:
        q = self.db.query(MonitorRun)
        if entity_id:
            q = q.filter(MonitorRun.entity_id == entity_id)
        return q.order_by(MonitorRun.id.desc()).limit(50).all()

    def status_overview(self) -> dict:
        feeds = self.list_feeds()
        last = self.db.query(MonitorRun).order_by(MonitorRun.id.desc()).first()
        unread = self.db.query(Alert).filter(Alert.status == "unread").count()
        return {
            "targets": self.db.query(MonitorTarget).count(),
            "documents": self.db.query(MonitorDocument).count(),
            "documents_matched": self.db.query(MonitorDocument).filter(MonitorDocument.match_status.in_(["matched", "needs_review"])).count(),
            # All corporate events/evidence live in the same C tables.  The
            # external A->B->C gateway writes B event IDs (not mon-evt-*), so
            # restricting these counters to monitoring-generated IDs made the
            # main dashboard show zero while Agents 5/6 used the real data.
            "events": self.db.query(CorporateRiskEvent).count(),
            "evidence": self.db.query(Evidence).count(),
            "alerts_unread": unread,
            "feeds": [feed_dict(f) for f in feeds],
            "last_run": ({"run_id": last.run_id, "entity_id": last.entity_id, "status": last.status, "finished_at": last.finished_at} if last else None),
        }
