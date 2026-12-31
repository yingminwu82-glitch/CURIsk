"""Corporate risk assessment service (corporate_risk_v1).

Routes stay thin (see ``app.agents.agent5.routes``); this service owns all
business logic: event/evidence ingestion, the deterministic scoring pipeline,
independent evidence confidence, rule-based reporting and the append-only
assessment snapshot.

Aligned to the frozen unified contract: entities are keyed by ``entity_id`` and
every output carries the envelope fields ``schema_version``, ``task_id``,
``status``, ``created_at`` and ``errors``.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import (
    AssessmentContextSnapshot,
    AssessmentSnapshot,
    CorporateAssessment,
    CorporateRiskEvent,
    Evidence,
)
from app.agents.agent5.schemas.corporate import (
    SCHEMA_VERSION,
    AssessmentSnapshotRead,
    CorporateAssessmentResponse,
    CorporateEvent,
    CorporateExplanationResponse,
    EvidenceInput,
    EvidenceRecord,
)
from app.agents.agent5.services import confidence, llm_explainer, report, scoring
from app.agents.agent5.services.dimensions import CORPORATE_RISK_MODEL_VERSION, DIMENSION_KEYS
from app.agents.agent5.services.events import deduplicate_events, normalize_events


class CorporateRiskService:
    def __init__(self, db: Session):
        self.db = db

    # --- Agent 3 input ------------------------------------------------------
    def ingest_events(self, events: list[dict]) -> dict:
        normalized = normalize_events(events)
        dedup = deduplicate_events(normalized)
        candidate_ids = [e.event_id for e in dedup.kept]
        existing_ids = (
            {row[0] for row in self.db.query(CorporateRiskEvent.event_id).filter(
                CorporateRiskEvent.event_id.in_(candidate_ids)).all()}
            if candidate_ids else set()
        )
        ingested: list[str] = []
        skipped_existing: list[str] = []
        for event in dedup.kept:
            if event.event_id in existing_ids:
                skipped_existing.append(event.event_id)
                continue
            self.db.add(
                CorporateRiskEvent(
                    event_id=event.event_id,
                    entity_id=event.entity_id,
                    event_type=event.event_type,
                    dimension_id=event.dimension_id,
                    event_time=event.event_time,
                    description=event.description,
                    event_cluster_id=event.event_cluster_id,
                    evidence_ids=event.evidence_ids,
                    structured_attributes=event.structured_attributes,
                )
            )
            ingested.append(event.event_id)
        self.db.commit()
        return {
            "ingested": ingested,
            "skipped_existing": skipped_existing,
            "dropped_duplicates": dedup.dropped_duplicates,
            "dropped_cluster_members": dedup.dropped_cluster_members,
        }

    # --- Agent 4 input ------------------------------------------------------
    def ingest_evidence(self, evidence: list[dict]) -> dict:
        parsed_items = [EvidenceInput.model_validate(raw) for raw in evidence]
        candidate_ids = [item.evidence_id for item in parsed_items]
        existing_ids = (
            {row[0] for row in self.db.query(Evidence.evidence_id).filter(
                Evidence.evidence_id.in_(candidate_ids)).all()}
            if candidate_ids else set()
        )
        count = 0
        skipped_existing: list[str] = []
        seen_batch: set[str] = set()
        for parsed in parsed_items:
            if parsed.evidence_id in existing_ids or parsed.evidence_id in seen_batch:
                skipped_existing.append(parsed.evidence_id)
                continue
            seen_batch.add(parsed.evidence_id)
            self.db.add(
                Evidence(
                    evidence_id=parsed.evidence_id,
                    event_id=parsed.event_id,
                    source_url=parsed.source_url,
                    verification_status=parsed.verification_status,
                    source_reliability=parsed.source_reliability,
                    published_at=parsed.published_at,
                    verified_at=parsed.verified_at,
                    contradiction_group_id=parsed.contradiction_group_id,
                    verification_notes=parsed.verification_notes,
                )
            )
            count += 1
        self.db.commit()
        return {"ingested": count, "skipped_existing": skipped_existing}

    # --- Assessment + snapshot ---------------------------------------------
    def _compute(self, entity_id: str, weights: dict, dimension_scores: dict):
        score_result = scoring.compute_corporate_risk_score(dimension_scores, weights)
        evidence_records = self._evidence_records(entity_id)
        confidence_result = confidence.compute_evidence_confidence(evidence_records, DIMENSION_KEYS)
        rule_report = report.build_rule_based_report(score_result, confidence_result)
        return score_result, confidence_result, rule_report

    def assess(
        self,
        entity_id: str,
        weights: dict,
        dimension_scores: dict,
        task_id: str | None = None,
    ) -> CorporateAssessmentResponse:
        score_result, confidence_result, rule_report = self._compute(entity_id, weights, dimension_scores)

        assessment_id = "assess-" + uuid.uuid4().hex[:12]
        assessment = CorporateAssessment(
            assessment_id=assessment_id,
            entity_id=entity_id,
            model_version=CORPORATE_RISK_MODEL_VERSION,
            schema_version=SCHEMA_VERSION,
            task_id=task_id,
            risk_score=score_result.risk_score,
            risk_level=score_result.risk_level,
            completeness_status=score_result.completeness_status,
            weights=weights,
            dimension_scores=dimension_scores,
            evidence_confidence=confidence_result.model_dump(),
            report=rule_report,
            status="COMPLETED",
        )
        self.db.add(assessment)
        self.db.flush()

        snapshot_id = "snap-" + uuid.uuid4().hex[:12]
        events_snapshot, evidence_snapshot = self._context_payload(entity_id)
        self.db.add(
            AssessmentSnapshot(
                assessment_id=assessment.id,
                snapshot_id=snapshot_id,
                entity_id=entity_id,
                risk_score=score_result.risk_score,
                risk_level=score_result.risk_level,
                weights_snapshot=weights,
                dimension_scores_snapshot=dimension_scores,
                evidence_confidence_snapshot=confidence_result.model_dump(),
                model_version=CORPORATE_RISK_MODEL_VERSION,
                schema_version=SCHEMA_VERSION,
                task_id=task_id,
                snapshot_reason="ASSESSMENT",
            )
        )
        # Phase 13A — record the events/evidence state at assessment time (additive internal table).
        self.db.add(
            AssessmentContextSnapshot(
                snapshot_id=snapshot_id,
                assessment_id=assessment_id,
                entity_id=entity_id,
                events_snapshot=events_snapshot,
                evidence_snapshot=evidence_snapshot,
            )
        )
        self.db.commit()

        # Phase 13D — automatic claim-observation sync right after the snapshot is committed.
        # It is best-effort and isolated: a sync failure is recorded on the sync task and never
        # affects the assessment result, risk score or evidence confidence.
        try:
            from app.agents.agent5.services.claim_operations import on_assessment_created
            on_assessment_created(self.db, entity_id, snapshot_id)
        except Exception:
            try:
                self.db.rollback()
            except Exception:
                pass

        return CorporateAssessmentResponse(
            schema_version=SCHEMA_VERSION,
            task_id=task_id,
            status="COMPLETED",
            created_at=datetime.now(timezone.utc),
            entity_id=entity_id,
            model_version=CORPORATE_RISK_MODEL_VERSION,
            assessment_id=assessment_id,
            risk_score=score_result.risk_score,
            risk_level=score_result.risk_level,
            dimension_scores=score_result.dimension_scores,
            evidence_confidence=confidence_result,
            completeness_status=score_result.completeness_status,
            missing_dimensions=score_result.missing_dimensions,
            weight_coverage=score_result.weight_coverage,
            events=self._events(entity_id),
            report=rule_report,
        )

    def latest(self, entity_id: str) -> CorporateAssessmentResponse:
        """Return the latest persisted assessment for an entity.

        Used by the standalone Agent 5 workspace so it can display the current
        integrated ABC assessment instead of seeding the legacy MOCK-CO demo.
        """
        row = (
            self.db.query(CorporateAssessment)
            .filter(CorporateAssessment.entity_id == entity_id)
            .order_by(CorporateAssessment.id.desc())
            .first()
        )
        if row is None:
            raise ValueError(f"no assessment recorded for entity {entity_id}")
        score_result = scoring.compute_corporate_risk_score(
            row.dimension_scores or {}, row.weights or {}
        )
        return CorporateAssessmentResponse(
            schema_version=row.schema_version,
            task_id=row.task_id,
            status=row.status,
            created_at=row.created_at,
            errors=row.errors or [],
            entity_id=row.entity_id,
            model_version=row.model_version,
            assessment_id=row.assessment_id,
            risk_score=row.risk_score,
            risk_level=row.risk_level,
            dimension_scores=score_result.dimension_scores,
            evidence_confidence=row.evidence_confidence or {},
            completeness_status=row.completeness_status,
            missing_dimensions=score_result.missing_dimensions,
            weight_coverage=score_result.weight_coverage,
            events=self._events(entity_id),
            report=row.report or {},
        )

    def history(self, entity_id: str) -> list[AssessmentSnapshotRead]:
        rows = (
            self.db.query(AssessmentSnapshot)
            .filter(AssessmentSnapshot.entity_id == entity_id)
            .order_by(AssessmentSnapshot.id)
            .all()
        )
        return [AssessmentSnapshotRead.model_validate(row) for row in rows]

    def run_demo(self) -> CorporateAssessmentResponse:
        """Seed labelled mock data (idempotent) and run a full mock assessment.

        Re-running the demo must not re-insert the same mock events/evidence;
        only a fresh assessment and snapshot are created each call.
        """
        from app.agents.agent5.services import mock_data

        existing_events = {e.event_id for e in self.db.query(CorporateRiskEvent.event_id).all()}
        existing_evidence = {e.evidence_id for e in self.db.query(Evidence.evidence_id).all()}
        events_to_ingest = [e for e in mock_data.SAMPLE_EVENTS if e["event_id"] not in existing_events]
        evidence_to_ingest = [e for e in mock_data.SAMPLE_EVIDENCE if e["evidence_id"] not in existing_evidence]
        if events_to_ingest:
            self.ingest_events(events_to_ingest)
        if evidence_to_ingest:
            self.ingest_evidence(evidence_to_ingest)
        return self.assess("MOCK-CO", mock_data.MOCK_WEIGHTS, mock_data.MOCK_DIMENSION_SCORES)

    async def explain(
        self,
        entity_id: str,
        weights: dict,
        dimension_scores: dict,
        llm: llm_explainer.CorporateLLM | None = None,
        task_id: str | None = None,
    ) -> CorporateExplanationResponse:
        """Generate a structured explanation. The score/level always come from the engine."""
        score_result, confidence_result, _ = self._compute(entity_id, weights, dimension_scores)
        result = await llm_explainer.explain_assessment(score_result, confidence_result, llm=llm)
        return CorporateExplanationResponse(
            schema_version=SCHEMA_VERSION,
            task_id=task_id,
            status="COMPLETED",
            created_at=datetime.now(timezone.utc),
            entity_id=entity_id,
            model_version=CORPORATE_RISK_MODEL_VERSION,
            risk_score=result["risk_score"],
            risk_level=result["risk_level"],
            generation_mode=result["generation_mode"],
            explanation=result["explanation"],
        )

    # --- helpers ------------------------------------------------------------
    def _context_payload(self, entity_id: str) -> tuple[list[dict], list[dict]]:
        """Events and evidence (with their statuses) as they are at assessment time."""
        events = [
            {
                "event_id": e.event_id,
                "event_type": e.event_type,
                "dimension_id": e.dimension_id,
                "event_time": e.event_time.isoformat() if e.event_time else None,
                "description": e.description,
                "event_cluster_id": e.event_cluster_id,
                "evidence_ids": list(e.evidence_ids or []),
            }
            for e in self._events(entity_id)
        ]
        evidence = [
            {
                "evidence_id": r.evidence_id,
                "event_id": r.event_id,
                "verification_status": r.verification_status,
                "source_url": r.source_url,
                "source_reliability": r.source_reliability,
                "published_at": r.published_at.isoformat() if r.published_at else None,
                "verified_at": r.verified_at.isoformat() if r.verified_at else None,
                "contradiction_group_id": r.contradiction_group_id,
                "verification_notes": r.verification_notes,
            }
            for r in self._evidence_records(entity_id)
        ]
        return events, evidence

    def _events(self, entity_id: str) -> list[CorporateEvent]:
        rows = (
            self.db.query(CorporateRiskEvent)
            .filter(CorporateRiskEvent.entity_id == entity_id)
            .order_by(CorporateRiskEvent.event_time)
            .all()
        )
        return [
            CorporateEvent(
                event_id=row.event_id,
                entity_id=row.entity_id,
                event_type=row.event_type,
                event_time=row.event_time,
                description=row.description,
                event_cluster_id=row.event_cluster_id,
                evidence_ids=row.evidence_ids,
                structured_attributes=row.structured_attributes or {},
                dimension_id=row.dimension_id,
            )
            for row in rows
        ]

    def _evidence_records(self, entity_id: str) -> list[EvidenceRecord]:
        events = (
            self.db.query(CorporateRiskEvent)
            .filter(CorporateRiskEvent.entity_id == entity_id)
            .all()
        )
        dimension_by_event = {e.event_id: e.dimension_id for e in events}
        event_ids = list(dimension_by_event.keys())
        rows = self.db.query(Evidence).filter(Evidence.event_id.in_(event_ids)).all() if event_ids else []
        return [
            EvidenceRecord(
                evidence_id=row.evidence_id,
                event_id=row.event_id,
                source_url=row.source_url,
                verification_status=row.verification_status,
                source_reliability=row.source_reliability,
                published_at=row.published_at,
                verified_at=row.verified_at,
                contradiction_group_id=row.contradiction_group_id,
                verification_notes=row.verification_notes,
                dimension_id=dimension_by_event.get(row.event_id),
            )
            for row in rows
        ]
