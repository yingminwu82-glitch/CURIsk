"""Agent 6 — Banking Impact Assessment (Module 2) and Action Intelligence (Module 5).

Deterministic rule set ``AGENT6_IMPACT_RULES_V1``. Agent 6 impact levels / confidence / time horizon
are its own assessments derived from the Agent 5 snapshot (read-only input) and recorded banking
relationship / exposure data. They never modify or replace Agent 5's authoritative risk score or
risk level. Every finding links to its evidence / risk events / recorded exposure or lists an
explicit assumption or data gap.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.agents.agent6.models import A6ImpactAssessment
from app.agents.agent6.services import core

LEVELS = ["UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
LEVEL_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
HORIZON_RANK = {"SHORT_TERM": 1, "MEDIUM_TERM": 2, "LONG_TERM": 3}
HORIZONS = ["SHORT_TERM", "MEDIUM_TERM", "LONG_TERM", "UNKNOWN"]
CATEGORY_LABELS = {
    "CREDIT_IMPACT": "Credit Impact",
    "REPAYMENT_RISK": "Repayment Risk",
    "BANKING_RELATIONSHIP_IMPACT": "Banking Relationship Impact",
    "TRANSACTION_IMPACT": "Transaction Impact",
    "COLLATERAL_AND_GUARANTEE_IMPACT": "Collateral and Guarantee Impact",
    "REGULATORY_COMPLIANCE_IMPACT": "Regulatory and Compliance Impact",
    "DIRECT_IMPACT": "Direct Impact",
    "INDIRECT_IMPACT": "Indirect Impact",
}
LEGAL_EVENT_TYPES = {"lawsuit", "regulatory_investigation", "regulatory_fine", "sanctions_listing", "compliance_violation"}

ACTION_AUTONOMY_NOTE = (
    "Advisory recommendation only. Agent 6 does not execute credit decisions, freeze funds or modify lending facilities; "
    "any action requires a separately authorised human workflow."
)


def level_from_score(score: float | None) -> str:
    if score is None:
        return "UNKNOWN"
    if score >= 70:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 30:
        return "MEDIUM"
    return "LOW"


def _bump(level: str, steps: int) -> str:
    if level not in LEVEL_RANK:
        return level
    idx = max(0, min(len(LEVEL_RANK), LEVEL_RANK[level] + steps))
    ordered = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    return ordered[idx - 1] if idx >= 1 else "LOW"


def _available(scores: dict, dims: list[str]) -> list[float]:
    out = []
    for d in dims:
        v = scores.get(d)
        if isinstance(v, (int, float)):
            out.append(float(v))
    return out


def _mean(vals: list[float]) -> float | None:
    return round(sum(vals) / len(vals), 2) if vals else None


def _max(vals: list[float]) -> float | None:
    return round(max(vals), 2) if vals else None


def confidence_label(ec_score: float | None, completeness: float | None) -> tuple[str, float | None, str]:
    """Impact confidence from Agent 5 evidence confidence (60%) + recorded banking data completeness (40%)."""
    if ec_score is None:
        return "UNKNOWN", None, "Agent 5 evidence confidence is not recorded for this snapshot."
    if completeness is None:
        value = round(float(ec_score), 4)
        basis = "Agent 5 evidence confidence only (banking data completeness unavailable)."
    else:
        value = round(0.6 * float(ec_score) + 0.4 * float(completeness), 4)
        basis = f"0.6 × Agent 5 evidence confidence ({round(float(ec_score), 4)}) + 0.4 × recorded banking data completeness ({completeness})."
    label = "HIGH" if value >= 0.65 else "MEDIUM" if value >= 0.4 else "LOW"
    return label, value, basis


def _event_refs(inp: dict, dims: list[str] | None = None, event_types: set[str] | None = None, limit_events: int = 6, limit_evidence: int = 8) -> tuple[list[str], list[str], list[dict]]:
    """Return (event_ids, evidence_ids, linked_refs) for events in the given dimensions / event types."""
    events = inp.get("events") or []
    ev_by_id = inp.get("evidence_ids_by_event") or {}
    picked = []
    for ev in events:
        if dims is not None and ev.get("dimension_id") not in dims:
            # also allow legal event types to be captured by dimension only when dims filter excludes
            if not (event_types and str(ev.get("event_type") or "") in event_types):
                continue
        if event_types is not None and ev.get("dimension_id") not in (dims or []) and str(ev.get("event_type") or "") not in event_types:
            continue
        picked.append(ev)
    event_ids = [e["event_id"] for e in picked][:limit_events]
    evidence_ids: list[str] = []
    for eid in event_ids:
        for x in ev_by_id.get(eid, []):
            if x not in evidence_ids:
                evidence_ids.append(x)
    evidence_ids = evidence_ids[:limit_evidence]
    refs = [{"ref_type": "ASSESSMENT_SNAPSHOT", "ref_id": inp["snapshot_id"], "tier": "OBSERVED", "note": "Agent 5 authoritative assessment snapshot (read-only input)."}]
    refs += [{"ref_type": "EVENT", "ref_id": e["event_id"], "tier": "OBSERVED", "note": f"{e.get('event_type')} · dimension {e.get('dimension_id') or 'unclassified'}"} for e in picked[:limit_events]]
    refs += [{"ref_type": "EVIDENCE", "ref_id": x, "tier": "OBSERVED", "note": "Agent 5 recorded evidence"} for x in evidence_ids]
    return event_ids, evidence_ids, refs


def _finding(category: str, level: str, confidence: str, horizon: str, rationale: str, refs: list[dict],
             *, assumptions: list[str] | None = None, gaps: list[str] | None = None, tier: str = "DERIVED") -> dict:
    return {
        "finding_id": "f-" + category.lower().replace("_", "-"),
        "category": category, "title": CATEGORY_LABELS[category],
        "impact_level": level, "confidence": confidence, "time_horizon": horizon, "finding_tier": tier,
        "rationale": rationale, "linked_evidence": refs, "assumptions": assumptions or [], "data_gaps": gaps or [],
    }


def _exposure_facility_refs(exp: dict) -> list[dict]:
    refs = []
    for f in exp["facilities"]:
        if (f.get("status") or "ACTIVE").upper() != "ACTIVE":
            continue
        refs.append({
            "ref_type": "FACILITY", "ref_id": f["facility_id"], "tier": "OBSERVED",
            "note": f"{f['facility_type']} · outstanding {f.get('outstanding_amount')} {f.get('currency')} · maturity {f.get('maturity_date') or 'not recorded'}",
        })
    return refs


def _credit_horizon(exp: dict) -> str:
    upcoming = exp["exposure"].get("upcoming_maturities") or []
    days = [m["days_until"] for m in upcoming if isinstance(m.get("days_until"), int)]
    if not days:
        return "UNKNOWN"
    d = min(days)
    if d <= 90:
        return "SHORT_TERM"
    if d <= 365:
        return "MEDIUM_TERM"
    return "LONG_TERM"


def generate_impact_assessment(db: Session, entity_id: str, assessment_snapshot_id: str | None = None, actor: str | None = None) -> dict:
    if assessment_snapshot_id:
        snapshot = core.latest_snapshot(db, entity_id, assessment_snapshot_id)
        if snapshot is None:
            raise LookupError(f"assessment snapshot not found for entity {entity_id}: {assessment_snapshot_id}")
    else:
        snapshot = core.latest_snapshot(db, entity_id)
        if snapshot is None:
            raise ValueError(
                f"No Agent 5 assessment snapshot exists for entity {entity_id}. Agent 6 impact assessment consumes Agent 5's authoritative "
                "assessment and does not fabricate corporate risk inputs; create an Agent 5 assessment first."
            )
    inp = core.snapshot_inputs(db, snapshot)
    exp = core.exposure_context(db, entity_id)
    exposure = exp["exposure"]
    completeness = exp["completeness"]
    dims: dict = inp["dimension_scores"] or {}
    ec_score = inp.get("evidence_confidence_score")
    conf_label, conf_value, conf_basis = confidence_label(ec_score, completeness.get("score"))
    active_facilities = [f for f in exp["facilities"] if (f.get("status") or "ACTIVE").upper() == "ACTIVE"]
    txs = exp["transaction_relationships"]
    profile = exp["relationship"]
    has_outstanding = exposure.get("actual_outstanding_exposure") is not None
    outstanding = exposure.get("actual_outstanding_exposure")
    currency = (exposure.get("currencies") or [None])[0]
    findings: list[dict] = []
    assumptions_all: list[str] = []
    gaps_all: list[str] = list(exp.get("data_gaps") or [])

    # ---------------- CREDIT_IMPACT ----------------
    credit_dims = ["financial_risk", "legal_regulatory_risk", "operational_risk"]
    credit_vals = _available(dims, credit_dims)
    credit_score = _max(credit_vals)
    credit_h = _credit_horizon(exp)
    ev_ids, evd_ids, refs = _event_refs(inp, credit_dims)
    refs = refs + _exposure_facility_refs(exp)
    if credit_score is None:
        findings.append(_finding("CREDIT_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No credit-relevant Agent 5 dimension score (financial / legal & regulatory / operational) is available in this snapshot; credit impact cannot be assessed.",
                                 refs, gaps=["No credit-relevant dimension score in the Agent 5 snapshot."]))
    elif not active_facilities:
        findings.append(_finding("CREDIT_IMPACT", "UNKNOWN", conf_label, "UNKNOWN",
                                 f"Agent 5 credit-relevant dimension score is {credit_score}/100, but no active credit facility is recorded for this entity, so bank credit impact cannot be sized.",
                                 refs, gaps=["No active credit facility recorded — credit impact on the bank is not quantified."]))
    else:
        lvl = level_from_score(credit_score)
        cov = exposure.get("collateral_guarantee_coverage_ratio")
        if cov is not None and cov >= 1.0:
            lvl = _bump(lvl, -1)
        findings.append(_finding(
            "CREDIT_IMPACT", lvl, conf_label, credit_h,
            f"Highest credit-relevant Agent 5 dimension score = {credit_score}/100 (financial {dims.get('financial_risk')}, legal & regulatory {dims.get('legal_regulatory_risk')}, operational {dims.get('operational_risk')}) with "
            f"{len(active_facilities)} active facility(ies), recorded outstanding exposure {outstanding} {currency or ''}. "
            + (f"Recorded collateral + guarantees cover {round(cov * 100, 1)}% of outstanding, reducing the credit impact level by one step." if cov is not None and cov >= 1.0 else ""),
            refs,
            assumptions=["Credit impact level = Agent 6 rule band of the highest credit-relevant Agent 5 dimension score (≥70 CRITICAL, ≥50 HIGH, ≥30 MEDIUM, else LOW)."],
        ))

    # ---------------- REPAYMENT_RISK ----------------
    fin_vals = _available(dims, ["financial_risk"])
    repay_score = fin_vals[0] if fin_vals else None
    r_events, r_evidence, r_refs = _event_refs(inp, ["financial_risk", "legal_regulatory_risk"])
    r_refs = r_refs + _exposure_facility_refs(exp)
    if repay_score is None:
        findings.append(_finding("REPAYMENT_RISK", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "Agent 5 financial risk dimension score is not available in this snapshot; repayment risk cannot be assessed.", r_refs,
                                 gaps=["Financial risk dimension score is not available in the Agent 5 snapshot."]))
    elif not any(f.get("outstanding_amount") not in (None, 0) for f in active_facilities):
        findings.append(_finding("REPAYMENT_RISK", "UNKNOWN", conf_label, "UNKNOWN",
                                 f"Agent 5 financial risk dimension score is {repay_score}/100, but no outstanding credit exposure is recorded for this entity; repayment risk to the bank cannot be assessed.",
                                 r_refs, gaps=["No outstanding credit exposure recorded — repayment risk cannot be assessed."]))
    else:
        upcoming = exposure.get("upcoming_maturities") or []
        near_days = [m["days_until"] for m in upcoming if isinstance(m.get("days_until"), int)]
        np = exposure.get("next_payment")
        horizon_days = [d for d in ([np["days_until"]] if np and isinstance(np.get("days_until"), int) else []) + near_days]
        if horizon_days:
            dmin = min(horizon_days)
            horizon = "SHORT_TERM" if dmin <= 90 else "MEDIUM_TERM" if dmin <= 365 else "LONG_TERM"
        else:
            horizon = "MEDIUM_TERM"
        lvl = level_from_score(repay_score)
        findings.append(_finding(
            "REPAYMENT_RISK", lvl, conf_label, horizon,
            f"Agent 5 financial risk dimension score = {repay_score}/100 with recorded outstanding exposure {outstanding} {currency or ''}; next payment / nearest maturity in "
            f"{min(horizon_days) if horizon_days else 'not recorded'} day(s).",
            r_refs,
            assumptions=["Repayment capacity is inferred from Agent 5 risk dimensions and recorded facility schedules; no internal cash-flow, account-balance or payment-history data is available."],
        ))

    # ---------------- BANKING_RELATIONSHIP_IMPACT ----------------
    rel_dims = ["financial_risk", "reputation_risk", "legal_regulatory_risk"]
    rel_vals = _available(dims, rel_dims)
    rel_score = _mean(rel_vals)
    rel_events, rel_evidence, rel_refs = _event_refs(inp, rel_dims)
    if profile is None:
        findings.append(_finding("BANKING_RELATIONSHIP_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No banking relationship profile is recorded for this entity; relationship impact cannot be assessed.",
                                 rel_refs, gaps=["No banking relationship profile recorded."]))
    elif rel_score is None:
        findings.append(_finding("BANKING_RELATIONSHIP_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No relationship-relevant Agent 5 dimension score (financial / reputation / legal & regulatory) is available.",
                                 rel_refs, gaps=["No relationship-relevant dimension score in the Agent 5 snapshot."]))
    else:
        rel_refs = rel_refs + [{"ref_type": "RELATIONSHIP", "ref_id": entity_id, "tier": "OBSERVED", "note": f"Recorded relationship profile · segment {profile.get('segment') or 'not recorded'} · industry {profile.get('industry') or 'not recorded'}"}]
        findings.append(_finding(
            "BANKING_RELATIONSHIP_IMPACT", level_from_score(rel_score), conf_label, "MEDIUM_TERM",
            f"Mean of available relationship-relevant Agent 5 dimension scores = {rel_score}/100 (financial {dims.get('financial_risk')}, reputation {dims.get('reputation_risk')}, legal & regulatory {dims.get('legal_regulatory_risk')}); relationship segment {profile.get('segment') or 'not recorded'} across {len(profile.get('related_parties') or [])} recorded related party(ies).",
            rel_refs,
            assumptions=["Relationship importance is taken from the recorded relationship profile (segment / monitoring objective); no revenue or wallet-share data is available."],
        ))

    # ---------------- TRANSACTION_IMPACT ----------------
    tx_dims = ["operational_risk", "cyber_network_risk", "transaction_risk", "reputation_risk"]
    tx_vals = _available(dims, tx_dims)
    tx_score = _mean(tx_vals)
    tx_events, tx_evidence, tx_refs = _event_refs(inp, tx_dims)
    if not txs:
        findings.append(_finding("TRANSACTION_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No transaction or settlement relationship is recorded for this entity; transaction impact cannot be assessed.",
                                 tx_refs, gaps=["No transaction / settlement relationship recorded."]))
    elif tx_score is None:
        findings.append(_finding("TRANSACTION_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No transaction-relevant Agent 5 dimension score (operational / cyber & network / transaction / reputation) is available.",
                                 tx_refs, gaps=["No transaction-relevant dimension score in the Agent 5 snapshot."]))
    else:
        lvl = level_from_score(tx_score)
        high_crit = any(str(x.get("criticality") or "").upper() == "HIGH" for x in txs)
        if high_crit:
            lvl = _bump(lvl, 1)
        tx_refs = tx_refs + [{"ref_type": "TRANSACTION_RELATIONSHIP", "ref_id": x["relationship_id"], "tier": "OBSERVED", "note": f"{x['relationship_type']} · criticality {x['criticality']}"} for x in txs]
        findings.append(_finding(
            "TRANSACTION_IMPACT", lvl, conf_label, "SHORT_TERM" if high_crit else "MEDIUM_TERM",
            f"Mean of available transaction-relevant Agent 5 dimension scores = {tx_score}/100; {len(txs)} recorded transaction / settlement relationship(s)"
            + (" with HIGH criticality (impact level elevated by one step)." if high_crit else ", none rated HIGH criticality."),
            tx_refs,
            assumptions=["Transaction impact level = Agent 6 rule band of the mean transaction-relevant dimension score; +1 step when any recorded transaction relationship is rated HIGH criticality."],
        ))

    # ---------------- COLLATERAL_AND_GUARANTEE_IMPACT ----------------
    col_dims = ["financial_risk", "legal_regulatory_risk"]
    col_vals = _available(dims, col_dims)
    col_score = _mean(col_vals)
    col_events, col_evidence, col_refs = _event_refs(inp, col_dims)
    col_refs = col_refs + _exposure_facility_refs(exp)
    cov = exposure.get("collateral_guarantee_coverage_ratio")
    if not active_facilities:
        findings.append(_finding("COLLATERAL_AND_GUARANTEE_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No active credit facility is recorded; collateral and guarantee impact cannot be assessed.", col_refs,
                                 gaps=["No active credit facility recorded — collateral / guarantee impact unavailable."]))
    elif col_score is None:
        findings.append(_finding("COLLATERAL_AND_GUARANTEE_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No credit-relevant Agent 5 dimension score is available.", col_refs, gaps=["No credit-relevant dimension score in the Agent 5 snapshot."]))
    elif (exposure.get("total_collateral_value") is None and exposure.get("total_guarantee_value") is None) or outstanding is None or cov is None:
        findings.append(_finding("COLLATERAL_AND_GUARANTEE_IMPACT", "UNKNOWN", conf_label, _credit_horizon(exp),
                                 "Agent 5 credit-relevant dimension score is available, but no collateral or guarantee values (or no outstanding exposure) are recorded for the facilities; collateral impact cannot be assessed.",
                                 col_refs, gaps=["No collateral or guarantee values recorded for the active facilities — collateral / guarantee impact cannot be assessed."]))
    else:
        lvl = level_from_score(col_score)
        if cov < 0.5:
            lvl = _bump(lvl, 1)
            note = f"recorded collateral + guarantees cover only {round(cov * 100, 1)}% of outstanding exposure, elevating the impact by one step"
        elif cov >= 1.0:
            lvl = _bump(lvl, -1)
            note = f"recorded collateral + guarantees cover {round(cov * 100, 1)}% of outstanding exposure, reducing the impact by one step"
        else:
            note = f"recorded collateral + guarantees cover {round(cov * 100, 1)}% of outstanding exposure"
        findings.append(_finding(
            "COLLATERAL_AND_GUARANTEE_IMPACT", lvl, conf_label, _credit_horizon(exp),
            f"Credit-relevant Agent 5 dimension mean = {col_score}/100; collateral {exposure.get('total_collateral_value')} + guarantees {exposure.get('total_guarantee_value')} vs outstanding {outstanding} {currency or ''} — {note}.",
            col_refs,
            assumptions=[
                "Collateral and guarantee values are recorded values and are not revalued; coverage ratio is a simple recorded-value ratio, not a regulatory LGD.",
                "Impact level = rule band of the credit-relevant dimension mean; elevated one step when coverage < 50%, reduced one step when coverage ≥ 100% (Agent 6 rule).",
            ],
        ))

    # ---------------- REGULATORY_COMPLIANCE_IMPACT ----------------
    legal_vals = _available(dims, ["legal_regulatory_risk"])
    legal_score = legal_vals[0] if legal_vals else None
    legal_events = [e for e in (inp.get("events") or []) if e.get("dimension_id") == "legal_regulatory_risk" or str(e.get("event_type") or "") in LEGAL_EVENT_TYPES]
    l_ev_ids, l_evd_ids, l_refs = _event_refs(inp, ["legal_regulatory_risk"], event_types=LEGAL_EVENT_TYPES)
    if legal_score is None:
        findings.append(_finding("REGULATORY_COMPLIANCE_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "Agent 5 legal & regulatory risk dimension score is not available in this snapshot.", l_refs,
                                 gaps=["Legal & regulatory risk dimension score is not available in the Agent 5 snapshot."]))
    elif profile is None and not active_facilities and not txs:
        findings.append(_finding("REGULATORY_COMPLIANCE_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 f"Agent 5 legal & regulatory risk dimension score is {legal_score}/100, but no banking relationship, credit facility or transaction relationship is recorded for this entity, so the bank regulatory / compliance impact cannot be scoped.",
                                 l_refs, gaps=["No recorded banking relationship or exposure — bank regulatory / compliance impact cannot be scoped."]))
    else:
        findings.append(_finding(
            "REGULATORY_COMPLIANCE_IMPACT", level_from_score(legal_score), conf_label, "SHORT_TERM" if legal_score >= 50 else "MEDIUM_TERM",
            f"Agent 5 legal & regulatory risk dimension score = {legal_score}/100 with {len(legal_events)} recorded legal / regulatory event(s) in the snapshot context"
            + (f" ({', '.join(sorted({str(e.get('event_type')) for e in legal_events}))})." if legal_events else "."),
            l_refs,
            assumptions=["Regulatory / compliance impact level = Agent 6 rule band of the Agent 5 legal & regulatory dimension score; no regulatory capital or licence data is available."],
        ))

    # ---------------- DIRECT_IMPACT ----------------
    by_cat = {f["category"]: f for f in findings}
    direct_levels = [by_cat[c]["impact_level"] for c in ("CREDIT_IMPACT", "REPAYMENT_RISK", "COLLATERAL_AND_GUARANTEE_IMPACT", "TRANSACTION_IMPACT") if by_cat[c]["impact_level"] in LEVEL_RANK]
    direct_refs = _exposure_facility_refs(exp) + [{"ref_type": "TRANSACTION_RELATIONSHIP", "ref_id": x["relationship_id"], "tier": "OBSERVED", "note": f"{x['relationship_type']} · criticality {x['criticality']}"} for x in txs]
    if not direct_levels:
        findings.append(_finding("DIRECT_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No recorded banking exposure (credit facilities or transaction relationships) supports a direct impact assessment for this entity.",
                                 direct_refs, gaps=["No recorded banking exposure — direct banking impact cannot be assessed."]))
    else:
        direct_lvl = max(direct_levels, key=lambda x: LEVEL_RANK[x])
        high_tx = any(str(x.get("criticality") or "").upper() == "HIGH" for x in txs)
        h_days = [m["days_until"] for m in (exposure.get("upcoming_maturities") or []) if isinstance(m.get("days_until"), int)]
        d_h = "SHORT_TERM" if (high_tx or (h_days and min(h_days) <= 90)) else "MEDIUM_TERM"
        findings.append(_finding(
            "DIRECT_IMPACT", direct_lvl, conf_label, d_h,
            f"Direct banking exposure: recorded outstanding credit exposure {outstanding if outstanding is not None else 'not recorded'} {currency or ''} across {len(active_facilities)} active facility(ies) and {len(txs)} transaction / settlement relationship(s). "
            f"Direct impact level is the highest of credit / repayment / collateral / transaction impact ({direct_lvl}).",
            direct_refs + [{"ref_type": "ASSESSMENT_SNAPSHOT", "ref_id": inp["snapshot_id"], "tier": "OBSERVED", "note": "Agent 5 snapshot input."}],
        ))

    # ---------------- INDIRECT_IMPACT ----------------
    ind_dims = ["reputation_risk", "operational_risk"]
    ind_vals = _available(dims, ind_dims)
    ind_score = _mean(ind_vals)
    ind_events, ind_evidence, ind_refs = _event_refs(inp, ind_dims)
    related = list((profile or {}).get("related_parties") or [])
    if ind_score is None:
        findings.append(_finding("INDIRECT_IMPACT", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                                 "No reputation / operational Agent 5 dimension score is available for an indirect impact inference.",
                                 ind_refs, gaps=["No reputation / operational dimension score in the Agent 5 snapshot."]))
    else:
        findings.append(_finding(
            "INDIRECT_IMPACT", level_from_score(ind_score), conf_label, "MEDIUM_TERM" if ind_score >= 50 else "LONG_TERM",
            f"Rule-based indirect impact inference from the mean reputation / operational Agent 5 dimension score = {ind_score}/100; "
            f"{len(related)} related part(ies) recorded in the relationship profile"
            + (f" ({', '.join(related[:6])})" if related else "")
            + ". No exposure data exists for related parties, so indirect exposure is not quantified.",
            ind_refs + ([{"ref_type": "RELATIONSHIP", "ref_id": entity_id, "tier": "OBSERVED", "note": "Recorded related parties: " + ", ".join(related[:6])}] if related else []),
            assumptions=[
                "INFERRED: indirect impact is a rule-based inference from Agent 5 reputation / operational dimension scores — it is not an observed or quantified exposure.",
                "No counterparty-level contagion, related-party exposure or revenue-dependency data is recorded; indirect exposure is not quantified.",
            ],
            tier="INFERRED",
        ))

    # ---------------- overall ----------------
    applicable = [f for f in findings if f["impact_level"] in LEVEL_RANK]
    overall_level = max((f["impact_level"] for f in applicable), key=lambda x: LEVEL_RANK[x]) if applicable else "UNKNOWN"
    if overall_level == "UNKNOWN":
        overall_conf = "UNKNOWN"
    else:
        overall_conf = conf_label
    top = [f for f in applicable if f["impact_level"] == overall_level]
    horizons = [f["time_horizon"] for f in top if f["time_horizon"] in HORIZON_RANK]
    overall_horizon = min(horizons, key=lambda x: HORIZON_RANK[x]) if horizons else "UNKNOWN"

    for f in findings:
        for a in f.get("assumptions") or []:
            if a not in assumptions_all:
                assumptions_all.append(a)
        for gp in f.get("data_gaps") or []:
            if gp not in gaps_all:
                gaps_all.append(gp)

    label = exp["entity_label"]
    findings_summary = ", ".join(f"{CATEGORY_LABELS[f['category']]} {f['impact_level']}" for f in findings)
    summary = (
        f"Agent 6 banking impact assessment for {label} (entity {entity_id}), based on Agent 5 snapshot {inp['snapshot_id']} "
        f"(risk score {inp.get('risk_score')}, risk level {inp.get('risk_level')}). Overall banking impact: {overall_level}; "
        f"confidence: {overall_conf}; time horizon: {overall_horizon}. Findings: {findings_summary}. "
        "Impact levels, confidence, priority and recommended actions are Agent 6 assessments independent of Agent 5's authoritative risk score and risk level."
    )

    actions = build_recommended_actions(findings, overall_level, overall_conf, gaps_all, inp, exp)

    rec = A6ImpactAssessment(
        impact_id="impact-" + uuid.uuid4().hex[:10], entity_id=entity_id, assessment_snapshot_id=inp["snapshot_id"],
        data_nature=exp["data_nature"], agent5_reference=core.agent5_reference(inp),
        inputs_basis={
            "methodology_version": core.METHODOLOGY_IMPACT,
            "evidence_state_basis": inp["evidence_state_basis"], "context_status": inp["context_status"],
            "agent5_counts": inp["counts"],
            "relationship_profile_recorded": profile is not None,
            "facilities_recorded": len(exp["facilities"]), "active_facilities": len(active_facilities),
            "transaction_relationships": len(txs),
            "exposure_completeness_score": completeness.get("score"),
            "confidence_basis": conf_basis, "confidence_value": conf_value,
            "thresholds_note": "Impact level bands (Agent 6 rule): ≥70 CRITICAL, ≥50 HIGH, ≥30 MEDIUM, <30 LOW; not Agent 5's risk-level thresholds.",
        },
        overall_impact_level=overall_level, overall_confidence=overall_conf, overall_time_horizon=overall_horizon,
        summary=summary, findings=findings, assumptions=assumptions_all, evidence_gaps=gaps_all,
        recommended_actions=actions,
        exposure_summary={
            "availability": exposure["basis"], "currencies": exposure["currencies"], "multi_currency": exposure["multi_currency"],
            "actual_outstanding_exposure": exposure["actual_outstanding_exposure"], "total_credit_limit": exposure["total_credit_limit"],
            "total_undrawn": exposure["total_undrawn"], "total_collateral_value": exposure["total_collateral_value"],
            "total_guarantee_value": exposure["total_guarantee_value"], "collateral_guarantee_coverage_ratio": exposure["collateral_guarantee_coverage_ratio"],
            "unsecured_outstanding_estimate": exposure["unsecured_outstanding_estimate"], "nearest_maturity_date": exposure["nearest_maturity_date"],
            "nearest_maturity_days": exposure["nearest_maturity_days"], "next_payment": exposure["next_payment"],
            "facilities_count": len(exp["facilities"]), "active_facilities": len(active_facilities),
            "transaction_relationships": len(txs), "completeness_score": completeness.get("score"),
        },
        methodology_version=core.METHODOLOGY_IMPACT, created_by=actor or "agent6",
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return impact_dict(rec)


def impact_dict(row: A6ImpactAssessment) -> dict:
    return {
        "impact_id": row.impact_id, "entity_id": row.entity_id, "assessment_snapshot_id": row.assessment_snapshot_id,
        "data_nature": row.data_nature, "agent5_reference": row.agent5_reference or {},
        "inputs_basis": row.inputs_basis or {}, "overall_impact_level": row.overall_impact_level,
        "overall_confidence": row.overall_confidence, "overall_time_horizon": row.overall_time_horizon,
        "summary": row.summary, "findings": row.findings or [], "assumptions": row.assumptions or [],
        "evidence_gaps": row.evidence_gaps or [], "recommended_actions": row.recommended_actions or [],
        "exposure_summary": row.exposure_summary or {}, "methodology_version": row.methodology_version,
        "created_by": row.created_by, "created_at": core.iso(row.created_at),
        "finding_categories": CATEGORY_LABELS,
        "independence_note": "Agent 6 impact level, confidence, time horizon and priority are Agent 6 assessments. Agent 5 remains the authoritative source of the corporate risk score, risk level, dimension scores and evidence confidence.",
    }


# ---------------------------------------------------------------------------------------------
# Module 5 — Action Intelligence & Recommendations
# ---------------------------------------------------------------------------------------------
def _action(category: str, title: str, description: str, rationale: str, priority: str, owner_role: str,
            deadline_days: int, linked_findings: list[str], linked_refs: list[dict], created_date: datetime) -> dict:
    deadline = (created_date + timedelta(days=deadline_days)).date().isoformat()
    return {
        "category": category, "title": title, "description": description, "rationale": rationale, "priority": priority,
        "owner_role": owner_role, "suggested_deadline_days": deadline_days, "suggested_deadline": deadline,
        "linked_finding_ids": linked_findings, "linked_evidence": linked_refs[:6],
        "advisory_only": True, "autonomy_note": ACTION_AUTONOMY_NOTE,
    }


def build_recommended_actions(findings: list[dict], overall_level: str, overall_conf: str, gaps: list[str], inp: dict, exp: dict) -> list[dict]:
    by_cat = {f["category"]: f for f in findings}
    created = datetime.now(timezone.utc)
    label = exp["entity_label"]
    exposure = exp["exposure"]
    outstanding = exposure.get("actual_outstanding_exposure")
    currency = (exposure.get("currencies") or [None])[0]
    actions: list[dict] = []
    seen: set[str] = set()

    def add(category: str, title: str, description: str, rationale: str, priority: str, owner: str, days: int, fids: list[str], refs: list[dict]):
        key = category + "|" + title
        if key in seen:
            return
        seen.add(key)
        actions.append(_action(category, title, description, rationale, priority, owner, days, fids, refs, created))

    f = by_cat.get("CREDIT_IMPACT")
    if f and f["impact_level"] in ("HIGH", "CRITICAL"):
        add("CREDIT_REVIEW", f"Credit review for {label}",
            f"Convene a credit review of the recorded facilities (outstanding exposure {outstanding if outstanding is not None else 'not recorded'} {currency or ''}) in light of the Agent 5 assessment and Agent 6 credit impact finding.",
            f"Triggered by {f['title']} = {f['impact_level']} (rationale: {f['rationale']})",
            "HIGH" if f["impact_level"] == "CRITICAL" else "MEDIUM", "Credit Risk", 3 if f["impact_level"] == "CRITICAL" else 7, [f["finding_id"]], f["linked_evidence"])
    f = by_cat.get("REPAYMENT_RISK")
    if f and (f["impact_level"] in ("HIGH", "CRITICAL") or (f["time_horizon"] == "SHORT_TERM" and f["impact_level"] == "MEDIUM")):
        add("REPAYMENT_EXPOSURE_REVIEW", "Review repayment schedule and exposure repayment capacity",
            "Review the recorded next payment / maturity schedule and confirm the repayment capacity of the borrower before the next due date.",
            f"Triggered by {f['title']} = {f['impact_level']} (time horizon {f['time_horizon']}); {f['rationale']}",
            "HIGH" if f["impact_level"] == "CRITICAL" else "MEDIUM", "Credit Risk / Relationship Manager",
            3 if f["impact_level"] in ("CRITICAL", "HIGH") else 7, [f["finding_id"]], f["linked_evidence"])
    f = by_cat.get("BANKING_RELATIONSHIP_IMPACT")
    if f and f["impact_level"] in ("HIGH", "CRITICAL"):
        add("RELATIONSHIP_MANAGER_GUIDANCE", "Relationship manager guidance and customer briefing",
            "Relationship manager to brief the relationship owner, document the customer contact plan and prepare for possible questions about the monitored corporate risk events.",
            f"Triggered by {f['title']} = {f['impact_level']} (segment {(exp.get('relationship') or {}).get('segment') or 'not recorded'}); {f['rationale']}",
            "MEDIUM", "Relationship Manager", 5, [f["finding_id"]], f["linked_evidence"])
    f = by_cat.get("TRANSACTION_IMPACT")
    if f and f["impact_level"] in ("MEDIUM", "HIGH", "CRITICAL"):
        add("ENHANCED_MONITORING", "Increase monitoring of transaction and settlement relationships",
            "Increase the review frequency of the recorded transaction / settlement relationships and confirm operational contingency arrangements.",
            f"Triggered by {f['title']} = {f['impact_level']} (time horizon {f['time_horizon']}); {f['rationale']}",
            "HIGH" if f["impact_level"] in ("HIGH", "CRITICAL") else "MEDIUM", "Transaction Banking Operations",
            5 if f["impact_level"] in ("HIGH", "CRITICAL") else 14, [f["finding_id"]], f["linked_evidence"])
    f = by_cat.get("COLLATERAL_AND_GUARANTEE_IMPACT")
    if f and f["impact_level"] in ("MEDIUM", "HIGH", "CRITICAL"):
        add("COLLATERAL_REVIEW", "Review collateral and guarantee coverage",
            "Review the recorded collateral and guarantee coverage against the outstanding exposure; confirm recorded values and documentation are current.",
            f"Triggered by {f['title']} = {f['impact_level']} (coverage ratio {exposure.get('collateral_guarantee_coverage_ratio')}); {f['rationale']}",
            "HIGH" if f["impact_level"] == "CRITICAL" else "MEDIUM", "Credit Risk / Collateral Management", 7, [f["finding_id"]], f["linked_evidence"])
    f = by_cat.get("REGULATORY_COMPLIANCE_IMPACT")
    if f and f["impact_level"] in ("HIGH", "CRITICAL"):
        add("ENHANCED_MONITORING", "Compliance review of legal and regulatory events",
            "Compliance to review the recorded legal / regulatory events and assess any regulatory reporting, sanctions or conduct obligations for the bank relationship.",
            f"Triggered by {f['title']} = {f['impact_level']}; {f['rationale']}",
            "HIGH" if f["impact_level"] == "CRITICAL" else "MEDIUM", "Compliance", 5, [f["finding_id"]], f["linked_evidence"])
    f = by_cat.get("INDIRECT_IMPACT")
    if f and f["impact_level"] in ("HIGH", "CRITICAL"):
        add("RELATIONSHIP_MANAGER_GUIDANCE", "Review indirect (related-party / reputational) exposure",
            "Relationship manager to review recorded related parties and reputational channels; note that related-party exposure is not recorded and must not be assumed.",
            f"Triggered by INFERRED {f['title']} = {f['impact_level']}; {f['rationale']}",
            "MEDIUM", "Relationship Manager / Communications", 7, [f["finding_id"]], f["linked_evidence"])
    if overall_level == "CRITICAL":
        add("ESCALATION", "Escalate to credit risk committee",
            "Escalate the entity's Agent 6 impact assessment and alert to the credit risk committee / CRO for a decision on exposure management.",
            f"Overall Agent 6 banking impact level = CRITICAL (Agent 5 snapshot {inp['snapshot_id']}, risk score {inp.get('risk_score')}).",
            "HIGH", "Chief Risk Officer / Credit Committee", 1,
            [x["finding_id"] for x in findings if x["impact_level"] == "CRITICAL"], [r for x in findings if x["impact_level"] == "CRITICAL" for r in (x.get("linked_evidence") or [])][:6])
    if overall_conf == "LOW" and overall_level in ("HIGH", "CRITICAL"):
        add("ENHANCED_MONITORING", "Verify evidence supporting the impact assessment",
            "The impact level is HIGH/CRITICAL while impact confidence is LOW; verify the underlying evidence with independent sources before acting on exposure decisions.",
            f"Overall impact {overall_level} with confidence LOW ({inp.get('counts', {}).get('verified_evidence', 0)} verified evidence item(s) recorded).",
            "HIGH", "Credit Risk / Evidence Review", 3,
            [x["finding_id"] for x in findings if x["impact_level"] in ("HIGH", "CRITICAL")], [])
    if gaps:
        add("GENERAL", "Obtain missing banking relationship and exposure data",
            "Request or record the missing banking relationship / exposure data listed in the assessment evidence gaps so the impact assessment can be completed.",
            "Evidence gaps: " + "; ".join(gaps[:4]),
            "MEDIUM", "Relationship Manager", 7, [], [])
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    actions.sort(key=lambda a: (order.get(a["priority"], 3), a["category"], a["title"]))
    for i, a in enumerate(actions):
        a["action_id"] = f"act-{i + 1}"
    # reorder keys for readability
    return [{"action_id": a["action_id"], **{k: v for k, v in a.items() if k != "action_id"}} for a in actions]


def list_impact_assessments(db: Session, entity_id: str | None = None, limit: int = 50) -> list[dict]:
    q = db.query(A6ImpactAssessment)
    if entity_id:
        q = q.filter(A6ImpactAssessment.entity_id == entity_id)
    rows = q.order_by(A6ImpactAssessment.id.desc()).limit(limit).all()
    return [impact_dict(r) for r in rows]


def get_impact_assessment(db: Session, impact_id: str) -> dict:
    r = db.query(A6ImpactAssessment).filter(A6ImpactAssessment.impact_id == impact_id).first()
    if r is None:
        raise LookupError(f"impact assessment not found: {impact_id}")
    return impact_dict(r)
