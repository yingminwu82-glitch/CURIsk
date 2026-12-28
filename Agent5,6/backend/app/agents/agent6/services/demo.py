"""Agent 6 — HYPOTHETICAL demonstration scenario seeding.

Creates clearly labelled HYPOTHETICAL demo entities (Agent 5 inputs via the existing Agent 5 service,
plus Agent 6 recorded banking relationship / exposure data). No real company receives fabricated
banking relationship, exposure, alert or investigation records.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.agents.agent6.models import (
    A6Alert, A6AlertEvent, A6BankingRelationship, A6CreditFacility, A6ExposureScenario,
    A6ImpactAssessment, A6InvestigationCase, A6TransactionRelationship,
)
from app.agents.agent5.models.claim_intelligence_entities import ClaimCanonicalLink, ClaimMatchReviewRecord, ClaimSyncTask
from app.agents.agent5.models.corporate_entities import Company
from app.agents.agent5.services.claim_demo import _clear, _dims, _ev_row
from app.agents.agent5.services.service import CorporateRiskService
from app.agents.agent5.services.weights import DEFAULT_WEIGHTS

HYPO_IMPACT_HIGH = "HYPOTHETICAL-IMPACT-DEMO"
HYPO_IMPACT_LOW = "HYPOTHETICAL-IMPACT-DEMO-2"


def _clear_agent6(db: Session, entity_id: str) -> None:
    db.query(A6InvestigationCase).filter(A6InvestigationCase.entity_id == entity_id).delete(synchronize_session=False)
    db.query(A6AlertEvent).filter(A6AlertEvent.entity_id == entity_id).delete(synchronize_session=False)
    db.query(A6Alert).filter(A6Alert.entity_id == entity_id).delete(synchronize_session=False)
    db.query(A6ExposureScenario).filter(A6ExposureScenario.entity_id == entity_id).delete(synchronize_session=False)
    db.query(A6ImpactAssessment).filter(A6ImpactAssessment.entity_id == entity_id).delete(synchronize_session=False)
    db.query(A6TransactionRelationship).filter(A6TransactionRelationship.entity_id == entity_id).delete(synchronize_session=False)
    db.query(A6CreditFacility).filter(A6CreditFacility.entity_id == entity_id).delete(synchronize_session=False)
    db.query(A6BankingRelationship).filter(A6BankingRelationship.entity_id == entity_id).delete(synchronize_session=False)
    db.query(ClaimCanonicalLink).filter(ClaimCanonicalLink.entity_id == entity_id).delete(synchronize_session=False)
    db.query(ClaimMatchReviewRecord).filter(ClaimMatchReviewRecord.entity_id == entity_id).delete(synchronize_session=False)
    db.query(ClaimSyncTask).filter(ClaimSyncTask.entity_id == entity_id).delete(synchronize_session=False)
    _clear(db, entity_id)
    db.commit()


def _company(db: Session, entity_id: str, name: str, industry: str) -> None:
    row = db.query(Company).filter(Company.entity_id == entity_id).first()
    if row is None:
        db.add(Company(entity_id=entity_id, name=name, industry=industry, country="US"))
    else:
        row.name = name
        row.industry = industry
    db.commit()


def _seed_high(db: Session, svc: CorporateRiskService) -> None:
    E = HYPO_IMPACT_HIGH
    _company(db, E, "Hypothetical Impact Demo Co", "Aerospace & Defense")
    svc.ingest_evidence([
        _ev_row("hi-evid-1", "hi-evt-1", "verified", "HYPOTHETICAL scenario; source=HypoWire A; independent_sources=HypoWire A,HypoWire B; reprint=False",
                "https://hypothetical.example/hi-evid-1", "2026-12-10T10:00:00Z", verified_at="2026-12-10T12:00:00Z"),
        _ev_row("hi-evid-2", "hi-evt-2", "verified", "HYPOTHETICAL scenario; source=HypoWire C; independent_sources=HypoWire C,HypoWire D; reprint=False",
                "https://hypothetical.example/hi-evid-2", "2026-12-12T10:00:00Z", verified_at="2026-12-12T12:00:00Z"),
        _ev_row("hi-evid-3", "hi-evt-3", "partially_supported", "HYPOTHETICAL scenario; source=HypoWire E; independent_sources=HypoWire E; reprint=False",
                "https://hypothetical.example/hi-evid-3", "2026-12-15T10:00:00Z"),
    ])
    svc.ingest_events([
        {"event_id": "hi-evt-1", "entity_id": E, "event_type": "lawsuit", "dimension_id": "legal_regulatory_risk", "event_time": "2026-12-10T09:00:00Z",
         "description": "[HYPOTHETICAL] Securities class action filed against Hyp Impact Demo Co.", "evidence_ids": ["hi-evid-1"]},
        {"event_id": "hi-evt-2", "entity_id": E, "event_type": "regulatory_investigation", "dimension_id": "legal_regulatory_risk", "event_time": "2026-12-12T09:00:00Z",
         "description": "[HYPOTHETICAL] Regulatory investigation opened into Hyp Impact Demo Co.", "evidence_ids": ["hi-evid-2"]},
        {"event_id": "hi-evt-3", "entity_id": E, "event_type": "financial_distress", "dimension_id": "financial_risk", "event_time": "2026-12-15T09:00:00Z",
         "description": "[HYPOTHETICAL] Liquidity pressure reported for Hyp Impact Demo Co. (partially supported).", "evidence_ids": ["hi-evid-3"]},
    ])
    svc.assess(E, dict(DEFAULT_WEIGHTS), _dims(financial_risk=66.0, legal_regulatory_risk=78.0, reputation_risk=55.0, operational_risk=40.0, transaction_risk=30.0, cyber_network_risk=35.0))

    today = datetime.now(timezone.utc).date()
    db.add(A6BankingRelationship(
        entity_id=E, relationship_manager="Hypothetical RM (demo)", segment="Corporate Banking", industry="Aerospace & Defense",
        monitoring_objective="[HYPOTHETICAL] Monitor litigation, regulatory and liquidity risk of the demo credit relationship.",
        business_context="[HYPOTHETICAL] Demo scenario credit relationship — not a real customer.", relationship_since="2021-03-01",
        related_parties=["Hypothetical Subsidiary A", "Hypothetical Parent Holdings"], notes="[HYPOTHETICAL] Demo banking relationship record.",
        data_source="HYPOTHETICAL",
    ))
    db.add(A6CreditFacility(
        facility_id="a6fac-hypo-term1", entity_id=E, facility_type="TERM_LOAN", limit_amount=10_000_000.0, outstanding_amount=8_000_000.0,
        currency="USD", maturity_date=today + timedelta(days=60), next_payment_date=today + timedelta(days=15), next_payment_amount=250_000.0,
        repayment_frequency="QUARTERLY", collateral_value=2_000_000.0, collateral_description="[HYPOTHETICAL] Commercial property pledge",
        guarantee_value=500_000.0, guarantor="Hypothetical Parent Holdings", status="ACTIVE",
        notes="[HYPOTHETICAL] Demo term loan facility — not a real credit exposure.", data_source="HYPOTHETICAL",
    ))
    db.add(A6CreditFacility(
        facility_id="a6fac-hypo-rev1", entity_id=E, facility_type="REVOLVING_CREDIT", limit_amount=3_000_000.0, outstanding_amount=1_500_000.0,
        currency="USD", maturity_date=today + timedelta(days=300), next_payment_date=today + timedelta(days=45), next_payment_amount=60_000.0,
        repayment_frequency="MONTHLY", status="ACTIVE",
        notes="[HYPOTHETICAL] Demo revolving credit facility — not a real credit exposure.", data_source="HYPOTHETICAL",
    ))
    db.add(A6TransactionRelationship(
        relationship_id="a6tx-hypo-pay1", entity_id=E, relationship_type="PAYMENTS_AND_SETTLEMENTS", description="[HYPOTHETICAL] Payments and settlement relationship",
        criticality="HIGH", monthly_volume=2_000_000.0, currency="USD", notes="[HYPOTHETICAL] Demo transaction relationship.", data_source="HYPOTHETICAL",
    ))
    db.add(A6TransactionRelationship(
        relationship_id="a6tx-hypo-trade1", entity_id=E, relationship_type="TRADE_FINANCE", description="[HYPOTHETICAL] Trade finance relationship",
        criticality="MEDIUM", monthly_volume=500_000.0, currency="USD", notes="[HYPOTHETICAL] Demo transaction relationship.", data_source="HYPOTHETICAL",
    ))
    db.commit()


def _seed_low(db: Session, svc: CorporateRiskService) -> None:
    E = HYPO_IMPACT_LOW
    _company(db, E, "Hypothetical Impact Demo Co 2", "Retail & Consumer")
    svc.ingest_evidence([
        _ev_row("hi2-evid-1", "hi2-evt-1", "partially_supported", "HYPOTHETICAL scenario; source=HypoWire F; independent_sources=HypoWire F; reprint=False",
                "https://hypothetical.example/hi2-evid-1", "2026-12-16T10:00:00Z"),
    ])
    svc.ingest_events([
        {"event_id": "hi2-evt-1", "entity_id": E, "event_type": "operational_disruption", "dimension_id": "operational_risk", "event_time": "2026-12-16T09:00:00Z",
         "description": "[HYPOTHETICAL] Minor operational disruption reported for Hyp Impact Demo Co 2.", "evidence_ids": ["hi2-evid-1"]},
    ])
    svc.assess(E, dict(DEFAULT_WEIGHTS), _dims(financial_risk=12.0, legal_regulatory_risk=10.0, reputation_risk=15.0, operational_risk=28.0, transaction_risk=10.0, cyber_network_risk=20.0))

    today = datetime.now(timezone.utc).date()
    db.add(A6BankingRelationship(
        entity_id=E, relationship_manager="Hypothetical RM (demo)", segment="Business Banking", industry="Retail & Consumer",
        monitoring_objective="[HYPOTHETICAL] Monitor operational risk of the demo working capital facility.",
        business_context="[HYPOTHETICAL] Demo scenario credit relationship — not a real customer.", relationship_since="2023-06-15",
        related_parties=[], notes="[HYPOTHETICAL] Demo banking relationship record.", data_source="HYPOTHETICAL",
    ))
    db.add(A6CreditFacility(
        facility_id="a6fac-hypo-wc1", entity_id=E, facility_type="WORKING_CAPITAL_FACILITY", limit_amount=1_000_000.0, outstanding_amount=500_000.0,
        currency="USD", maturity_date=today + timedelta(days=240), next_payment_date=today + timedelta(days=30), next_payment_amount=20_000.0,
        repayment_frequency="MONTHLY", collateral_value=600_000.0, collateral_description="[HYPOTHETICAL] Cash deposit pledge",
        status="ACTIVE", notes="[HYPOTHETICAL] Demo working capital facility — not a real credit exposure.", data_source="HYPOTHETICAL",
    ))
    db.add(A6TransactionRelationship(
        relationship_id="a6tx-hypo-cash1", entity_id=E, relationship_type="CASH_MANAGEMENT", description="[HYPOTHETICAL] Cash management relationship",
        criticality="LOW", monthly_volume=200_000.0, currency="USD", notes="[HYPOTHETICAL] Demo transaction relationship.", data_source="HYPOTHETICAL",
    ))
    db.commit()


def seed_hypothetical_impact_demo(db: Session) -> dict:
    """Idempotently seed the HYPOTHETICAL Agent 6 demo entities (Agent 5 inputs + recorded banking data)."""
    svc = CorporateRiskService(db)
    out_entities = []
    for entity_id, seed_fn in ((HYPO_IMPACT_HIGH, _seed_high), (HYPO_IMPACT_LOW, _seed_low)):
        snap_exists = False
        try:
            from app.agents.agent5.models.corporate_entities import AssessmentSnapshot
            snap_exists = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == entity_id).count() > 0
        except Exception:
            snap_exists = False
        rel_exists = db.query(A6BankingRelationship).filter(A6BankingRelationship.entity_id == entity_id).first() is not None
        fac_count = db.query(A6CreditFacility).filter(A6CreditFacility.entity_id == entity_id).count()
        if not (snap_exists and rel_exists and fac_count > 0):
            _clear_agent6(db, entity_id)
            seed_fn(db, svc)
        from app.agents.agent5.models.corporate_entities import AssessmentSnapshot
        snap = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == entity_id).order_by(AssessmentSnapshot.id.desc()).first()
        out_entities.append({
            "entity_id": entity_id, "entity_label": ("Hypothetical Impact Demo Co" if entity_id == HYPO_IMPACT_HIGH else "Hypothetical Impact Demo Co 2"),
            "data_nature": "HYPOTHETICAL",
            "assessment_snapshot_id": snap.snapshot_id if snap else None,
            "risk_score": snap.risk_score if snap else None,
            "facilities": [f.facility_id for f in db.query(A6CreditFacility).filter(A6CreditFacility.entity_id == entity_id).order_by(A6CreditFacility.id).all()],
            "note": "HYPOTHETICAL demo entity — synthetic Agent 5 inputs and synthetic recorded banking relationship / exposure data. Not a real company, customer or credit exposure.",
        })
    return {
        "entities": out_entities,
        "note": "HYPOTHETICAL Agent 6 demonstration scenario. Banking relationship and exposure records are synthetic and labelled HYPOTHETICAL; no real company has fabricated exposure, alert, investigation or resolution records.",
        "next_steps": [
            "POST /api/agent6/entities/{entity_id}/impact-assessments to generate a banking impact assessment",
            "POST /api/agent6/entities/{entity_id}/scenarios to run an exposure scenario",
            "POST /api/agent6/entities/{entity_id}/alerts/evaluate to create prioritised alerts",
        ],
    }
