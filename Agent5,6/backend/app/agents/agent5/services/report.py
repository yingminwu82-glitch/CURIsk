"""Rule-based corporate risk report builder (no LLM required).

Produces a deterministic, evidence-grounded explanation from the scoring and
confidence engines. This is also the fallback explanation used when the LLM
explanation service is unavailable, so it never depends on an external model.
"""
from __future__ import annotations

from app.agents.agent5.schemas.corporate import CorporateScoreResult, EvidenceConfidenceResult
from app.agents.agent5.services.dimensions import dimension_name
from app.agents.agent5.services.thresholds import threshold_status


def build_rule_based_report(
    score: CorporateScoreResult,
    confidence: EvidenceConfidenceResult | None = None,
) -> dict:
    missing_information: list[str] = []
    if threshold_status() == "PENDING_APPROVAL":
        missing_information.append(
            "Risk level thresholds are PENDING_APPROVAL; no official risk level has been assigned."
        )
    for dim_id in score.missing_dimensions:
        missing_information.append(f"Missing dimension score: {dimension_name(dim_id)}.")

    if confidence is not None:
        for flag in confidence.human_review_flags:
            missing_information.append(flag)

    if score.risk_score is None:
        executive_summary = (
            "Corporate risk score cannot be computed because no dimension scores are available."
        )
    else:
        executive_summary = (
            f"Corporate risk score is {score.risk_score:.1f}/100 ({score.risk_level})."
        )

    available = [d for d in score.dimension_scores if d.status == "available"]
    ordered = sorted(available, key=lambda d: d.weighted_contribution or 0, reverse=True)
    key_risk_drivers = [
        {
            "dimension_id": d.dimension_id,
            "dimension_name": d.dimension_name,
            "weighted_contribution": round(d.weighted_contribution or 0, 2),
        }
        for d in ordered[:3]
    ]

    dimension_explanations = [
        {
            "dimension_id": d.dimension_id,
            "dimension_name": d.dimension_name,
            "score": d.score,
            "weight": round(d.weight, 4),
            "weighted_contribution": round(d.weighted_contribution, 2) if d.weighted_contribution is not None else None,
            "status": d.status,
        }
        for d in score.dimension_scores
    ]

    recommended_attention: list[str] = []
    if ordered:
        top = ordered[0]
        recommended_attention.append(
            f"{top.dimension_name} is the largest contributor (score {top.score:.0f}/100)."
        )
    if score.missing_dimensions:
        recommended_attention.append("Collect evidence for dimensions with unavailable scores.")
    if threshold_status() == "PENDING_APPROVAL":
        recommended_attention.append("Await approved risk-level thresholds before finalizing the risk level.")

    return {
        "executive_summary": executive_summary,
        "key_risk_drivers": key_risk_drivers,
        "dimension_explanations": dimension_explanations,
        "missing_information": missing_information,
        "recommended_attention": recommended_attention,
        "status": score.completeness_status,
    }
