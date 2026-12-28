"""Agent 6 — shared inputs, helpers and banking relationship / exposure context (Module 1).

Agent 5 remains the authoritative source of corporate risk assessment. This module only *reads*
Agent 5 snapshot / context / event / evidence records and Agent 6's own recorded banking data.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agents.agent6.models import (
    A6BankingRelationship,
    A6CreditFacility,
    A6TransactionRelationship,
)
from app.agents.agent5.models.corporate_entities import (
    AssessmentContextSnapshot,
    AssessmentSnapshot,
    Company,
    CorporateRiskEvent,
    Evidence,
)
from app.models.monitoring_entities import MonitorTarget
from app.agents.agent5.services import change_intelligence as chg

METHODOLOGY_IMPACT = "AGENT6_IMPACT_RULES_V1"
METHODOLOGY_SCENARIO = "AGENT6_EXPOSURE_SCENARIO_RULES_V1"
METHODOLOGY_ALERTS = "AGENT6_ALERT_RULES_V1"

FACILITY_TYPES = ["TERM_LOAN", "REVOLVING_CREDIT", "WORKING_CAPITAL_FACILITY", "TRADE_FINANCE", "LETTER_OF_CREDIT", "GUARANTEE", "OTHER"]
FACILITY_STATUSES = ["ACTIVE", "CLOSED", "MATURED"]
TRANSACTION_TYPES = ["PAYMENTS_AND_SETTLEMENTS", "CASH_MANAGEMENT", "TRADE_FINANCE", "TREASURY", "CORRESPONDENT_BANKING", "OTHER"]
CRITICALITIES = ["HIGH", "MEDIUM", "LOW"]

# Deterministic Agent 6 exposure mapping: facility type -> Agent 5 risk dimensions whose deterioration can affect it.
# Labelled DERIVED (AGENT6_EXPOSURE_SCENARIO_RULES_V1); unknown facility types use DEFAULT_MAPPED_DIMENSIONS.
FACILITY_DIMENSION_MAP: dict[str, list[str]] = {
    "TERM_LOAN": ["financial_risk", "legal_regulatory_risk", "operational_risk"],
    "REVOLVING_CREDIT": ["financial_risk", "legal_regulatory_risk", "operational_risk"],
    "WORKING_CAPITAL_FACILITY": ["financial_risk", "legal_regulatory_risk", "operational_risk"],
    "TRADE_FINANCE": ["financial_risk", "legal_regulatory_risk", "operational_risk", "transaction_risk"],
    "LETTER_OF_CREDIT": ["financial_risk", "legal_regulatory_risk", "operational_risk", "transaction_risk"],
    "GUARANTEE": ["financial_risk", "legal_regulatory_risk", "reputation_risk"],
}
DEFAULT_MAPPED_DIMENSIONS = ["financial_risk", "legal_regulatory_risk", "operational_risk", "reputation_risk"]


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(v: datetime | date | None) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return str(v)


def parse_date(v: Any) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError as exc:
        raise ValueError(f"invalid date: {v!r} (expected YYYY-MM-DD)") from exc


def days_until(d: date | None) -> int | None:
    if d is None:
        return None
    return (d - datetime.now(timezone.utc).date()).days


def data_nature(entity_id: str) -> str:
    return chg.classify_data_nature(entity_id)


def entity_label(db: Session, entity_id: str) -> str:
    t = db.query(MonitorTarget).filter(MonitorTarget.entity_id == entity_id).first()
    if t is not None and t.company_name:
        return t.company_name
    c = db.query(Company).filter(Company.entity_id == entity_id).first()
    if c is not None and c.name:
        return c.name
    return entity_id


def entity_ids(db: Session) -> list[str]:
    ids: set[str] = set()
    for (eid,) in db.query(AssessmentSnapshot.entity_id).distinct().all():
        ids.add(eid)
    for (eid,) in db.query(A6BankingRelationship.entity_id).distinct().all():
        ids.add(eid)
    for (eid,) in db.query(A6CreditFacility.entity_id).distinct().all():
        ids.add(eid)
    return sorted(ids)


# ---------------------------------------------------------------------------------------------
# Agent 5 read-only inputs
# ---------------------------------------------------------------------------------------------
def latest_snapshot(db: Session, entity_id: str, snapshot_id: str | None = None) -> AssessmentSnapshot | None:
    q = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == entity_id)
    if snapshot_id:
        return q.filter(AssessmentSnapshot.snapshot_id == snapshot_id).first()
    return q.order_by(AssessmentSnapshot.id.desc()).first()


def previous_snapshot(db: Session, snapshot: AssessmentSnapshot) -> AssessmentSnapshot | None:
    return (
        db.query(AssessmentSnapshot)
        .filter(AssessmentSnapshot.entity_id == snapshot.entity_id, AssessmentSnapshot.id < snapshot.id)
        .order_by(AssessmentSnapshot.id.desc())
        .first()
    )


def snapshot_inputs(db: Session, snapshot: AssessmentSnapshot) -> dict:
    """Events and evidence as recorded at the snapshot (Agent 5 context) or current rows for legacy snapshots."""
    dims = snapshot.dimension_scores_snapshot or {}
    ec = snapshot.evidence_confidence_snapshot if isinstance(snapshot.evidence_confidence_snapshot, dict) else None
    ctx = db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == snapshot.snapshot_id).first()
    if ctx is not None:
        events = [dict(e) for e in (ctx.events_snapshot or [])]
        evidence = [dict(e) for e in (ctx.evidence_snapshot or [])]
        evidence_basis = "RECORDED_CONTEXT"
        context_status = "RECORDED_CONTEXT"
    else:
        rows = (
            db.query(CorporateRiskEvent)
            .filter(CorporateRiskEvent.entity_id == snapshot.entity_id)
            .order_by(CorporateRiskEvent.event_time)
            .all()
        )
        events = [
            {
                "event_id": e.event_id, "event_type": e.event_type, "dimension_id": e.dimension_id,
                "event_time": iso(e.event_time), "description": e.description,
                "event_cluster_id": e.event_cluster_id, "evidence_ids": list(e.evidence_ids or []),
            }
            for e in rows
        ]
        ev_ids = [e["event_id"] for e in events]
        erows = db.query(Evidence).filter(Evidence.event_id.in_(ev_ids)).all() if ev_ids else []
        evidence = [
            {
                "evidence_id": r.evidence_id, "event_id": r.event_id, "verification_status": r.verification_status,
                "source_url": r.source_url, "source_reliability": r.source_reliability,
                "published_at": iso(r.published_at), "verified_at": iso(r.verified_at),
                "contradiction_group_id": r.contradiction_group_id, "verification_notes": r.verification_notes,
            }
            for r in erows
        ]
        evidence_basis = "CURRENT_RECORDED_STATE"
        context_status = "LEGACY_CONTEXT_UNAVAILABLE"

    ec_score = None
    if ec and isinstance(ec.get("confidence_score"), (int, float)):
        ec_score = float(ec["confidence_score"])
    verified = [e for e in evidence if str(e.get("verification_status") or "").lower() == "verified"]
    contradicted = [e for e in evidence if str(e.get("verification_status") or "").lower() == "contradicted"]
    return {
        "snapshot_id": snapshot.snapshot_id,
        "entity_id": snapshot.entity_id,
        "risk_score": snapshot.risk_score,
        "risk_level": snapshot.risk_level,
        "dimension_scores": dims,
        "evidence_confidence": ec,
        "evidence_confidence_score": ec_score,
        "created_at": iso(snapshot.created_at),
        "evidence_state_basis": evidence_basis,
        "context_status": context_status,
        "events": events,
        "evidence": evidence,
        "counts": {
            "events": len(events), "evidence": len(evidence), "verified_evidence": len(verified), "contradicted_evidence": len(contradicted),
        },
        "evidence_ids_by_event": _evidence_ids_by_event(events, evidence),
        "verified_evidence_ids": [e["evidence_id"] for e in verified],
    }


def _evidence_ids_by_event(events: list[dict], evidence: list[dict]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for ev in events:
        eid = ev.get("event_id")
        if not eid:
            continue
        ids = [x for x in (ev.get("evidence_ids") or []) if x]
        for r in evidence:
            if r.get("event_id") == eid and r.get("evidence_id") and r["evidence_id"] not in ids:
                ids.append(r["evidence_id"])
        out[eid] = ids
    return out


def agent5_reference(inp: dict) -> dict:
    """Read-only copy of the Agent 5 authoritative result used as input (never recalculated by Agent 6)."""
    ec = inp.get("evidence_confidence") or {}
    return {
        "snapshot_id": inp["snapshot_id"], "entity_id": inp["entity_id"],
        "risk_score": inp.get("risk_score"), "risk_level": inp.get("risk_level"),
        "dimension_scores": inp.get("dimension_scores") or {},
        "evidence_confidence": {
            "confidence_score": inp.get("evidence_confidence_score"),
            "confidence_level": ec.get("confidence_level") if isinstance(ec, dict) else None,
            "verified_count": ec.get("verified_count") if isinstance(ec, dict) else None,
            "unverified_count": ec.get("unverified_count") if isinstance(ec, dict) else None,
            "contradictory_count": ec.get("contradictory_count") if isinstance(ec, dict) else None,
        } if ec else None,
        "created_at": inp.get("created_at"),
        "evidence_state_basis": inp.get("evidence_state_basis"),
        "context_status": inp.get("context_status"),
        "counts": inp.get("counts"),
        "authority_note": "Agent 5 assessment snapshot — read-only authoritative corporate risk result. Agent 6 never overwrites or recalculates it.",
    }


# ---------------------------------------------------------------------------------------------
# Banking relationship & exposure context (Module 1)
# ---------------------------------------------------------------------------------------------
def relationship_dict(r: A6BankingRelationship | None, entity_id: str) -> dict | None:
    if r is None:
        return None
    return {
        "entity_id": entity_id, "relationship_manager": r.relationship_manager, "segment": r.segment,
        "industry": r.industry, "monitoring_objective": r.monitoring_objective, "business_context": r.business_context,
        "relationship_since": r.relationship_since, "related_parties": list(r.related_parties or []),
        "notes": r.notes, "data_source": r.data_source,
        "created_at": iso(r.created_at), "updated_at": iso(r.updated_at),
    }


def facility_dict(f: A6CreditFacility) -> dict:
    undrawn = None
    if f.limit_amount is not None and f.outstanding_amount is not None:
        undrawn = round(max(0.0, float(f.limit_amount) - float(f.outstanding_amount)), 2)
    return {
        "facility_id": f.facility_id, "entity_id": f.entity_id, "facility_type": f.facility_type,
        "limit_amount": f.limit_amount, "outstanding_amount": f.outstanding_amount,
        "undrawn_amount": undrawn, "currency": f.currency, "maturity_date": iso(f.maturity_date),
        "maturity_days": days_until(f.maturity_date),
        "next_payment_date": iso(f.next_payment_date), "next_payment_amount": f.next_payment_amount,
        "repayment_frequency": f.repayment_frequency,
        "collateral_value": f.collateral_value, "collateral_description": f.collateral_description,
        "guarantee_value": f.guarantee_value, "guarantor": f.guarantor,
        "status": f.status, "notes": f.notes, "data_source": f.data_source,
        "created_at": iso(f.created_at), "updated_at": iso(f.updated_at),
    }


def transaction_dict(x: A6TransactionRelationship) -> dict:
    return {
        "relationship_id": x.relationship_id, "entity_id": x.entity_id, "relationship_type": x.relationship_type,
        "description": x.description, "criticality": x.criticality, "monthly_volume": x.monthly_volume,
        "currency": x.currency, "notes": x.notes, "data_source": x.data_source,
        "created_at": iso(x.created_at), "updated_at": iso(x.updated_at),
    }


def _check(key: str, label: str, status: str, detail: str) -> dict:
    return {"key": key, "label": label, "status": status, "detail": detail}


def exposure_completeness(profile: A6BankingRelationship | None, active: list[A6CreditFacility], txs: list[A6TransactionRelationship]) -> dict:
    checks: list[dict] = []
    checks.append(_check("relationship_profile", "Banking relationship profile", "RECORDED" if profile else "NOT_RECORDED",
                         "Relationship profile is recorded." if profile else "No banking relationship profile is recorded for this entity."))
    checks.append(_check("credit_facilities", "Credit facilities / limits", "RECORDED" if active else "NOT_RECORDED",
                         f"{len(active)} active credit facility(ies) recorded." if active else "No active credit facilities are recorded for this entity."))
    def _field_check(key: str, label: str, missing_detail: str, predicate) -> dict:
        if not active:
            return _check(key, label, "NOT_RECORDED", f"No active credit facilities recorded — {missing_detail} unavailable.")
        missing = [f.facility_id for f in active if not predicate(f)]
        if not missing:
            return _check(key, label, "RECORDED", f"Recorded for all {len(active)} active facility(ies).")
        return _check(key, label, "PARTIAL", f"Missing for {len(missing)} of {len(active)} active facility(ies): {', '.join(missing)}.")
    checks.append(_field_check("outstanding_amounts", "Outstanding exposure", "outstanding exposure is", lambda f: f.outstanding_amount is not None))
    checks.append(_field_check("credit_limits", "Credit limits", "credit limits are", lambda f: f.limit_amount is not None))
    checks.append(_field_check("maturity_dates", "Loan maturity dates", "maturity dates are", lambda f: f.maturity_date is not None))
    checks.append(_field_check("repayment_schedule", "Repayment schedule / next payment", "repayment schedules are", lambda f: f.next_payment_date is not None or bool(f.repayment_frequency)))
    if not active:
        checks.append(_check("collateral_or_guarantee", "Collateral or guarantees", "NOT_RECORDED", "No active credit facilities recorded — collateral / guarantees unavailable."))
    elif any(f.collateral_value is not None or f.guarantee_value is not None for f in active):
        checks.append(_check("collateral_or_guarantee", "Collateral or guarantees", "RECORDED", "Collateral and/or guarantee values are recorded for at least one facility."))
    else:
        checks.append(_check("collateral_or_guarantee", "Collateral or guarantees", "NOT_RECORDED", "No collateral or guarantee values are recorded for the active facilities."))
    checks.append(_check("transaction_relationships", "Transaction / settlement relationships", "RECORDED" if txs else "NOT_RECORDED",
                         f"{len(txs)} transaction / settlement relationship(s) recorded." if txs else "No transaction or settlement relationships are recorded for this entity."))
    recorded = sum(1 for c in checks if c["status"] == "RECORDED")
    partial = sum(1 for c in checks if c["status"] == "PARTIAL")
    not_rec = sum(1 for c in checks if c["status"] == "NOT_RECORDED")
    score = round((recorded + 0.5 * partial) / len(checks), 2) if checks else 0.0
    return {"checks": checks, "recorded": recorded, "partial": partial, "not_recorded": not_rec, "score": score}


def exposure_context(db: Session, entity_id: str) -> dict:
    """Banking Relationship Profile and Exposure Context (Module 1). Missing data is reported as unavailable."""
    profile = db.query(A6BankingRelationship).filter(A6BankingRelationship.entity_id == entity_id).first()
    facilities = db.query(A6CreditFacility).filter(A6CreditFacility.entity_id == entity_id).order_by(A6CreditFacility.id).all()
    txs = db.query(A6TransactionRelationship).filter(A6TransactionRelationship.entity_id == entity_id).order_by(A6TransactionRelationship.id).all()
    active = [f for f in facilities if (f.status or "ACTIVE").upper() == "ACTIVE"]
    currencies = sorted({(f.currency or "USD").upper() for f in active})
    multi_currency = len(currencies) > 1
    today = datetime.now(timezone.utc).date()

    by_currency: dict[str, dict] = {}
    for cur in currencies:
        fs = [f for f in active if (f.currency or "USD").upper() == cur]
        outs = [float(f.outstanding_amount) for f in fs if f.outstanding_amount is not None]
        lims = [float(f.limit_amount) for f in fs if f.limit_amount is not None]
        undrawns = [float(f.limit_amount) - float(f.outstanding_amount) for f in fs if f.limit_amount is not None and f.outstanding_amount is not None]
        cols = [float(f.collateral_value) for f in fs if f.collateral_value is not None]
        guars = [float(f.guarantee_value) for f in fs if f.guarantee_value is not None]
        by_currency[cur] = {
            "currency": cur, "facilities": len(fs),
            "outstanding": round(sum(outs), 2) if outs else None,
            "credit_limit": round(sum(lims), 2) if lims else None,
            "undrawn": round(sum(undrawns), 2) if undrawns else None,
            "collateral": round(sum(cols), 2) if cols else None,
            "guarantees": round(sum(guars), 2) if guars else None,
            "collateral_guarantee_coverage_ratio": (round((sum(cols) + sum(guars)) / sum(outs), 4) if outs and sum(outs) > 0 and (cols or guars) else None),
        }
    single = by_currency[currencies[0]] if len(currencies) == 1 else None

    def total(field: str):
        if multi_currency:
            return None
        if single is None:
            return None
        return single[field]

    collateral_total = total("collateral")
    guarantee_total = total("guarantees")
    outstanding_total = total("outstanding")
    coverage_ratio = total("collateral_guarantee_coverage_ratio")
    unsecured_estimate = None
    if outstanding_total is not None and (collateral_total is not None or guarantee_total is not None):
        unsecured_estimate = round(max(0.0, outstanding_total - ((collateral_total or 0.0) + (guarantee_total or 0.0))), 2)

    upcoming = sorted(
        [f for f in active if f.maturity_date is not None and f.maturity_date >= today],
        key=lambda f: f.maturity_date,
    )
    all_maturities = sorted([f for f in active if f.maturity_date is not None], key=lambda f: f.maturity_date)
    nearest = upcoming[0].maturity_date if upcoming else (all_maturities[-1].maturity_date if all_maturities else None)
    next_payment_facility = None
    payment_fs = sorted([f for f in active if f.next_payment_date is not None], key=lambda f: f.next_payment_date)
    if payment_fs:
        pf = payment_fs[0]
        next_payment_facility = {"facility_id": pf.facility_id, "date": iso(pf.next_payment_date), "days_until": days_until(pf.next_payment_date), "amount": pf.next_payment_amount, "currency": pf.currency}

    by_type: dict[str, dict] = {}
    for f in active:
        key = f.facility_type or "OTHER"
        slot = by_type.setdefault(key, {"facility_type": key, "facilities": 0, "outstanding": 0.0, "credit_limit": 0.0, "has_outstanding": False, "has_limit": False, "currency": f.currency})
        slot["facilities"] += 1
        if f.outstanding_amount is not None:
            slot["outstanding"] += float(f.outstanding_amount); slot["has_outstanding"] = True
        if f.limit_amount is not None:
            slot["credit_limit"] += float(f.limit_amount); slot["has_limit"] = True
    by_facility_type = []
    for slot in by_type.values():
        by_facility_type.append({
            "facility_type": slot["facility_type"], "facilities": slot["facilities"],
            "outstanding": round(slot["outstanding"], 2) if slot["has_outstanding"] and not multi_currency else None,
            "credit_limit": round(slot["credit_limit"], 2) if slot["has_limit"] and not multi_currency else None,
            "currency": slot["currency"] if not multi_currency else None,
        })

    completeness = exposure_completeness(profile, active, txs)
    data_gaps = [c["detail"] for c in completeness["checks"] if c["status"] in ("NOT_RECORDED", "PARTIAL")]
    if multi_currency:
        data_gaps.append(f"Facilities are recorded in multiple currencies ({', '.join(currencies)}); amounts are reported per currency and not summed (no FX rates are recorded).")
    if any(f.outstanding_amount is None for f in active):
        data_gaps.append("Some active facilities have no recorded outstanding amount — exposure totals are partial or unavailable.")

    return {
        "entity_id": entity_id, "entity_label": entity_label(db, entity_id), "data_nature": data_nature(entity_id),
        "relationship": relationship_dict(profile, entity_id),
        "facilities": [facility_dict(f) for f in facilities],
        "transaction_relationships": [transaction_dict(x) for x in txs],
        "exposure": {
            "basis": "RECORDED_FACILITY_DATA" if active else "NOT_RECORDED",
            "currencies": currencies, "multi_currency": multi_currency,
            "actual_outstanding_exposure": outstanding_total,
            "total_credit_limit": total("credit_limit"),
            "total_undrawn": total("undrawn"),
            "total_collateral_value": collateral_total,
            "total_guarantee_value": guarantee_total,
            "collateral_guarantee_coverage_ratio": coverage_ratio,
            "unsecured_outstanding_estimate": unsecured_estimate,
            "coverage_basis": "DERIVED: (recorded collateral_value + recorded guarantee_value) / recorded outstanding_amount; recorded values are not revalued.",
            "unsecured_basis": "DERIVED estimate: max(0, outstanding − (collateral + guarantee)) from recorded values.",
            "by_currency": by_currency if multi_currency else ({currencies[0]: single} if single else {}),
            "by_facility_type": by_facility_type,
            "nearest_maturity_date": iso(nearest),
            "nearest_maturity_days": days_until(nearest),
            "next_payment": next_payment_facility,
            "upcoming_maturities": [
                {"facility_id": f.facility_id, "maturity_date": iso(f.maturity_date), "days_until": days_until(f.maturity_date),
                 "outstanding_amount": f.outstanding_amount, "currency": f.currency, "facility_type": f.facility_type}
                for f in sorted([f for f in active if f.maturity_date is not None], key=lambda f: f.maturity_date)[:20]
            ],
        },
        "completeness": completeness,
        "data_gaps": data_gaps,
        "notes": [
            "Banking relationship and exposure data are Agent 6 recorded inputs. When they are not recorded the affected analysis is reported as unavailable — Agent 6 never invents credit limits, outstanding balances, collateral, guarantees or customer relationships.",
        ],
    }


# ---------------------------------------------------------------------------------------------
# Module 1 write operations (recorded banking data)
# ---------------------------------------------------------------------------------------------
def upsert_relationship(db: Session, entity_id: str, payload: dict) -> A6BankingRelationship:
    r = db.query(A6BankingRelationship).filter(A6BankingRelationship.entity_id == entity_id).first()
    if r is None:
        r = A6BankingRelationship(entity_id=entity_id, data_source="HYPOTHETICAL" if data_nature(entity_id) == "HYPOTHETICAL" else "RECORDED")
        db.add(r)
    for field in ("relationship_manager", "segment", "industry", "monitoring_objective", "business_context", "relationship_since", "notes"):
        if field in payload:
            setattr(r, field, payload.get(field))
    if "related_parties" in payload and payload.get("related_parties") is not None:
        r.related_parties = [str(x).strip() for x in payload["related_parties"] if str(x).strip()]
    r.updated_at = now_utc()
    db.commit()
    db.refresh(r)
    return r


def _facility_fields(payload: dict, partial: bool = False) -> dict:
    numeric = ("limit_amount", "outstanding_amount", "next_payment_amount", "collateral_value", "guarantee_value")
    out: dict[str, Any] = {}
    for k in ("facility_type", "currency", "repayment_frequency", "collateral_description", "guarantor", "status", "notes"):
        if k in payload and payload.get(k) is not None:
            v = str(payload[k]).strip()
            if k == "currency":
                v = v.upper()[:8] or "USD"
            if k == "status":
                v = v.upper()
                if v not in FACILITY_STATUSES:
                    raise ValueError(f"facility status must be one of {FACILITY_STATUSES}")
            if k == "facility_type":
                v = v.upper().replace(" ", "_")
            out[k] = v
    for k in numeric:
        if k in payload:
            v = payload.get(k)
            if v is not None and v != "":
                try:
                    fv = float(v)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{k} must be a number") from exc
                if fv < 0:
                    raise ValueError(f"{k} cannot be negative")
                out[k] = fv
            else:
                out[k] = None
    for k in ("maturity_date", "next_payment_date"):
        if k in payload:
            out[k] = parse_date(payload.get(k))
    return out


def create_facility(db: Session, entity_id: str, payload: dict) -> A6CreditFacility:
    if not (payload.get("facility_type") or "").strip():
        raise ValueError("facility_type is required")
    fields = _facility_fields(payload)
    f = A6CreditFacility(
        facility_id="a6fac-" + uuid.uuid4().hex[:10], entity_id=entity_id,
        facility_type=fields.pop("facility_type"), currency=fields.pop("currency", "USD"),
        status=fields.pop("status", "ACTIVE"), data_source="HYPOTHETICAL" if data_nature(entity_id) == "HYPOTHETICAL" else "RECORDED",
        **fields,
    )
    if data_nature(entity_id) == "HYPOTHETICAL" and not f.notes:
        f.notes = "[HYPOTHETICAL scenario banking exposure — not a real customer relationship]"
    db.add(f)
    db.commit()
    db.refresh(f)
    return f


def update_facility(db: Session, facility_id: str, payload: dict) -> A6CreditFacility | None:
    f = db.query(A6CreditFacility).filter(A6CreditFacility.facility_id == facility_id).first()
    if f is None:
        return None
    fields = _facility_fields(payload, partial=True)
    if "facility_type" in fields and not fields["facility_type"]:
        raise ValueError("facility_type cannot be empty")
    for k, v in fields.items():
        setattr(f, k, v)
    f.updated_at = now_utc()
    db.commit()
    db.refresh(f)
    return f


def delete_facility(db: Session, facility_id: str) -> bool:
    f = db.query(A6CreditFacility).filter(A6CreditFacility.facility_id == facility_id).first()
    if f is None:
        return False
    db.delete(f)
    db.commit()
    return True


def create_transaction_relationship(db: Session, entity_id: str, payload: dict) -> A6TransactionRelationship:
    if not (payload.get("relationship_type") or "").strip():
        raise ValueError("relationship_type is required")
    crit = str(payload.get("criticality") or "MEDIUM").upper()
    if crit not in CRITICALITIES:
        raise ValueError(f"criticality must be one of {CRITICALITIES}")
    vol = payload.get("monthly_volume")
    if vol is not None and vol != "":
        vol = float(vol)
        if vol < 0:
            raise ValueError("monthly_volume cannot be negative")
    else:
        vol = None
    x = A6TransactionRelationship(
        relationship_id="a6tx-" + uuid.uuid4().hex[:10], entity_id=entity_id,
        relationship_type=str(payload["relationship_type"]).strip().upper().replace(" ", "_"),
        description=payload.get("description"), criticality=crit, monthly_volume=vol,
        currency=(str(payload["currency"]).strip().upper() if payload.get("currency") else None),
        notes=payload.get("notes"), data_source="HYPOTHETICAL" if data_nature(entity_id) == "HYPOTHETICAL" else "RECORDED",
    )
    db.add(x)
    db.commit()
    db.refresh(x)
    return x


def delete_transaction_relationship(db: Session, relationship_id: str) -> bool:
    x = db.query(A6TransactionRelationship).filter(A6TransactionRelationship.relationship_id == relationship_id).first()
    if x is None:
        return False
    db.delete(x)
    db.commit()
    return True
