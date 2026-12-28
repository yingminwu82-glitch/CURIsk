"""Phase 13A — Risk Change Intelligence service (Agent 5).

Loads real Assessment Snapshot rows + the event/evidence state available for each
snapshot, runs the deterministic comparison (``change_intelligence``) and the
grounded explanation (``change_explainer``). Read-only with respect to other
agents' tables (only the monitoring target name is read for display labels).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import (
    AssessmentContextSnapshot,
    AssessmentSnapshot,
    CorporateRiskEvent,
    Evidence,
)
from app.models.monitoring_entities import MonitorTarget
from app.agents.agent5.services import change_explainer, change_intelligence as ci
from app.agents.agent5.services.change_demo import HYPO_ENTITY_ID, HYPO_SNAPSHOT_LABELS


def _event_item(row: CorporateRiskEvent) -> dict:
    return {
        "event_id": row.event_id,
        "event_type": row.event_type,
        "dimension_id": row.dimension_id,
        "event_time": ci.iso(row.event_time),
        "description": row.description,
        "event_cluster_id": row.event_cluster_id,
        "evidence_ids": list(row.evidence_ids or []),
    }


def _snapshot_dict(row: AssessmentSnapshot) -> dict:
    return {
        "snapshot_id": row.snapshot_id,
        "entity_id": row.entity_id,
        "risk_score": row.risk_score,
        "risk_level": row.risk_level,
        "created_at": ci.iso(row.created_at),
        "weights_snapshot": row.weights_snapshot or {},
        "dimension_scores_snapshot": row.dimension_scores_snapshot or {},
        "evidence_confidence_snapshot": row.evidence_confidence_snapshot,
        "model_version": row.model_version,
        "schema_version": row.schema_version,
        "snapshot_reason": row.snapshot_reason,
        "task_id": row.task_id,
    }


class RiskChangeService:
    def __init__(self, db: Session):
        self.db = db

    # --- labels -------------------------------------------------------------------
    def label(self, entity_id: str) -> str:
        target = self.db.query(MonitorTarget).filter(MonitorTarget.entity_id == entity_id).first()
        return target.company_name if target else entity_id

    # --- entities -------------------------------------------------------------------
    def list_entities(self) -> list[dict]:
        rows = self.db.query(AssessmentSnapshot).order_by(AssessmentSnapshot.id).all()
        by_entity: dict[str, list[AssessmentSnapshot]] = {}
        for row in rows:
            by_entity.setdefault(row.entity_id, []).append(row)
        out: list[dict] = []
        for entity_id, snaps in by_entity.items():
            latest = snaps[-1]
            out.append({
                "entity_id": entity_id,
                "label": self.label(entity_id),
                "data_nature": ci.classify_data_nature(entity_id),
                "snapshot_count": len(snaps),
                "has_comparison": len(snaps) >= 2,
                "latest_snapshot_id": latest.snapshot_id,
                "latest_risk_score": latest.risk_score,
                "latest_risk_level": latest.risk_level,
                "latest_created_at": ci.iso(latest.created_at),
            })
        out.sort(key=lambda e: (-e["snapshot_count"], e["entity_id"]))
        return out

    # --- snapshot list + comparable pairs --------------------------------------------
    def list_pairs(self, entity_id: str) -> dict:
        rows = (
            self.db.query(AssessmentSnapshot)
            .filter(AssessmentSnapshot.entity_id == entity_id)
            .order_by(AssessmentSnapshot.id)
            .all()
        )
        snapshots = []
        for i, row in enumerate(rows, start=1):
            meta = ci.snapshot_meta(_snapshot_dict(row))
            label = HYPO_SNAPSHOT_LABELS.get(i) if entity_id == HYPO_ENTITY_ID else None
            snapshots.append({"index": i, "label": label, **meta})
        pairs = []
        for i in range(1, len(rows)):
            prev, curr = rows[i - 1], rows[i]
            p_score, c_score = ci.num(prev.risk_score), ci.num(curr.risk_score)
            delta = (c_score - p_score) if (p_score is not None and c_score is not None) else None
            p_scores, c_scores = ci.snapshot_scores(_snapshot_dict(prev)), ci.snapshot_scores(_snapshot_dict(curr))
            p_avail = [k for k in ci.DIMENSION_KEYS if p_scores[k] is not None]
            c_avail = [k for k in ci.DIMENSION_KEYS if c_scores[k] is not None]
            p_w, c_w = ci.snapshot_weights(_snapshot_dict(prev)), ci.snapshot_weights(_snapshot_dict(curr))
            pairs.append({
                "previous_snapshot_id": prev.snapshot_id,
                "current_snapshot_id": curr.snapshot_id,
                "previous_index": i,
                "current_index": i + 1,
                "previous_score": ci.rnd(p_score, 2),
                "current_score": ci.rnd(c_score, 2),
                "absolute_change": ci.rnd(delta, 2),
                "change_direction": ci.direction_of(delta),
                "weights_changed": any(abs(c_w[k] - p_w[k]) > 1e-9 for k in ci.DIMENSION_KEYS),
                "available_dimensions_changed": set(p_avail) != set(c_avail),
                "previous_created_at": ci.iso(prev.created_at),
                "current_created_at": ci.iso(curr.created_at),
            })
        return {
            "entity_id": entity_id,
            "label": self.label(entity_id),
            "data_nature": ci.classify_data_nature(entity_id),
            "snapshots": snapshots,
            "pairs": pairs,
            "has_comparison": len(pairs) > 0,
        }

    # --- snapshot bundle (event/evidence state for a snapshot) --------------------------
    def _bundle(self, snapshot: AssessmentSnapshot) -> dict:
        entity_id = snapshot.entity_id
        snap_time = ci.as_utc(snapshot.created_at)
        ctx = (
            self.db.query(AssessmentContextSnapshot)
            .filter(AssessmentContextSnapshot.snapshot_id == snapshot.snapshot_id)
            .first()
        )

        # evidence presence from recorded creation timestamps (Evidence.created_at)
        event_ids = [r.event_id for r in self.db.query(CorporateRiskEvent.event_id).filter(CorporateRiskEvent.entity_id == entity_id).all()]
        ev_rows = self.db.query(Evidence).filter(Evidence.event_id.in_(event_ids)).all() if event_ids else []
        presence: list[dict] = []
        for r in ev_rows:
            if snap_time is not None and ci.as_utc(r.created_at) <= snap_time:
                presence.append({
                    "evidence_id": r.evidence_id,
                    "event_id": r.event_id,
                    "verification_status": r.verification_status,
                    "source_url": r.source_url,
                    "source_reliability": r.source_reliability,
                    "published_at": ci.iso(r.published_at),
                    "created_at": ci.iso(r.created_at),
                    "source": ci.source_label(r.verification_notes, r.source_url),
                })
        presence_by_id = {p["evidence_id"]: p for p in presence}

        if ctx is not None:
            events_basis = "RECORDED_CONTEXT"
            event_items = list(ctx.events_snapshot or [])
            status_basis = "RECORDED_CONTEXT"
            status_items: list[dict] = []
            for raw in ctx.evidence_snapshot or []:
                p = presence_by_id.get(raw.get("evidence_id"), {})
                item = dict(raw)
                item["source"] = ci.source_label(raw.get("verification_notes"), raw.get("source_url")) or p.get("source")
                item["created_at"] = raw.get("created_at") or p.get("created_at")
                status_items.append(item)
            presence = [
                {
                    "evidence_id": it["evidence_id"], "event_id": it.get("event_id"),
                    "verification_status": it.get("verification_status"), "source_url": it.get("source_url"),
                    "source_reliability": it.get("source_reliability"), "published_at": it.get("published_at"),
                    "created_at": it.get("created_at"), "source": it.get("source"),
                }
                for it in status_items
            ]
        else:
            events_basis = "TIME_WINDOW_RECONSTRUCTED"
            event_rows = self.db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).order_by(CorporateRiskEvent.id).all()
            event_items = [
                _event_item(r) for r in event_rows
                if snap_time is not None and ci.as_utc(r.created_at) <= snap_time
            ]
            status_basis = "NOT_AVAILABLE"
            status_items = []

        return {
            "snapshot": _snapshot_dict(snapshot),
            "events": {"basis": events_basis, "items": event_items},
            "evidence": {"status_basis": status_basis, "items": status_items, "presence": presence},
        }

    # --- resolution helpers ------------------------------------------------------------
    def _insufficient(self, entity_id: str, rows: list[AssessmentSnapshot], reason: str | None = None) -> dict:
        n = len(rows)
        message = reason or (
            f"Only {n} assessment snapshot(s) recorded for this entity; at least 2 are required to analyse a risk change. "
            "No change analysis is generated."
        )
        return {
            "entity_id": entity_id,
            "label": self.label(entity_id),
            "data_nature": ci.classify_data_nature(entity_id),
            "status": "INSUFFICIENT_HISTORY",
            "insufficient_history": True,
            "message": message,
            "snapshot_count": n,
            "snapshots": [{"index": i, **ci.snapshot_meta(_snapshot_dict(r))} for i, r in enumerate(rows, start=1)],
            "requirements": "At least two real Assessment Snapshots of the same entity (previous and current).",
            "limitations": [
                "Historical comparison requires two real snapshots; nothing is inferred or fabricated for missing history."
            ],
        }

    def _resolve(self, entity_id: str, previous_snapshot_id: str | None, current_snapshot_id: str | None):
        rows = (
            self.db.query(AssessmentSnapshot)
            .filter(AssessmentSnapshot.entity_id == entity_id)
            .order_by(AssessmentSnapshot.id)
            .all()
        )
        by_id = {r.snapshot_id: r for r in rows}
        if previous_snapshot_id or current_snapshot_id:
            if not previous_snapshot_id or not current_snapshot_id:
                raise ValueError("both previous_snapshot_id and current_snapshot_id are required")
            if previous_snapshot_id not in by_id or current_snapshot_id not in by_id:
                raise ValueError("snapshot not found for this entity")
            prev, curr = by_id[previous_snapshot_id], by_id[current_snapshot_id]
            if prev.id >= curr.id:
                raise ValueError("previous_snapshot_id must refer to an earlier assessment than current_snapshot_id")
            return rows, prev, curr
        if len(rows) < 2:
            return rows, None, None
        return rows, rows[-2], rows[-1]

    # --- compare ---------------------------------------------------------------------------
    def compare(self, entity_id: str, previous_snapshot_id: str | None = None, current_snapshot_id: str | None = None) -> dict:
        rows, prev, curr = self._resolve(entity_id, previous_snapshot_id, current_snapshot_id)
        if prev is None or curr is None:
            return self._insufficient(entity_id, rows)
        analysis = ci.analyze_snapshot_change(self._bundle(prev), self._bundle(curr))
        return {
            "status": "COMPARED",
            "insufficient_history": False,
            "label": self.label(entity_id),
            **analysis,
        }

    # --- explain ------------------------------------------------------------------------------
    async def explain(self, entity_id: str, previous_snapshot_id: str | None = None,
                      current_snapshot_id: str | None = None, llm: Any = None) -> dict:
        rows, prev, curr = self._resolve(entity_id, previous_snapshot_id, current_snapshot_id)
        if prev is None or curr is None:
            insufficient = self._insufficient(entity_id, rows)
            result = change_explainer.build_insufficient_history_explanation(insufficient)
            return {
                "entity_id": entity_id,
                "data_nature": insufficient["data_nature"],
                "status": "INSUFFICIENT_HISTORY",
                "previous_snapshot_id": None,
                "current_snapshot_id": None,
                "analysis": None,
                **result,
            }
        analysis = ci.analyze_snapshot_change(self._bundle(prev), self._bundle(curr))
        explanation = await change_explainer.explain_risk_change(analysis, llm=llm)
        return {
            "entity_id": entity_id,
            "data_nature": ci.classify_data_nature(entity_id),
            "status": "COMPARED",
            "previous_snapshot_id": prev.snapshot_id,
            "current_snapshot_id": curr.snapshot_id,
            "analysis": analysis,
            **explanation,
        }
