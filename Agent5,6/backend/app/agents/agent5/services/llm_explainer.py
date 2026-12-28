"""LLM risk explanation engine (corporate_risk_v1).

Produces a structured ``CorporateExplanation`` for a corporate risk assessment.
The formal risk score, risk level, dimension scores and evidence confidence
always come from the deterministic engine; the LLM only supplies narrative text
and can never override them. When no LLM is configured or the LLM fails, a
rule-based explanation is returned instead.
"""
from __future__ import annotations

from typing import Protocol

from app.agents.agent5.schemas.corporate import (
    CorporateExplanation,
    CorporateScoreResult,
    EvidenceConfidenceResult,
)
from app.agents.agent5.services import report as rule_report


class CorporateLLM(Protocol):
    async def generate_explanation(self, context: dict) -> CorporateExplanation:
        """Return a validated explanation for an assessment context."""


class MockCorporateLLM:
    """Deterministic mock for tests and offline demos. Never returns a score."""

    def __init__(self, prefix: str = ""):
        self.prefix = prefix

    async def generate_explanation(self, context: dict) -> CorporateExplanation:
        score = context["risk_score"]
        level = context["risk_level"]
        dimensions = context.get("dimension_scores", [])
        name_by_id = {d["dimension_id"]: d.get("dimension_name", d["dimension_id"]) for d in dimensions}

        explanations: dict[str, str] = {}
        for d in dimensions:
            key = d["dimension_id"]
            if d.get("score") is None:
                explanations[key] = f"{d.get('dimension_name', key)}: no score available."
            else:
                explanations[key] = f"{d.get('dimension_name', key)}: score {d['score']:.0f}/100."

        ordered = sorted(
            (d for d in dimensions if d.get("weighted_contribution") is not None),
            key=lambda d: d["weighted_contribution"],
            reverse=True,
        )
        drivers = [f"{d.get('dimension_name', d['dimension_id'])} ({d['weighted_contribution']:.1f})" for d in ordered[:3]]

        prefix = f"{self.prefix} " if self.prefix else ""
        return CorporateExplanation(
            executive_summary=f"{prefix}The deterministic engine computed {score}/100 ({level}).",
            dimension_explanations=explanations,
            key_risk_drivers=drivers,
            evidence_limitations=[],
            recommended_attention=[],
        )


def build_rule_based_explanation(
    score: CorporateScoreResult,
    confidence: EvidenceConfidenceResult | None = None,
) -> CorporateExplanation:
    rep = rule_report.build_rule_based_report(score, confidence)
    dimension_explanations = {
        d.dimension_id: (
            f"{d.dimension_name}: score {d.score:.0f}/100, weight {d.weight * 100:.0f}%."
            if d.score is not None
            else f"{d.dimension_name}: no score available."
        )
        for d in score.dimension_scores
    }
    return CorporateExplanation(
        executive_summary=rep["executive_summary"],
        dimension_explanations=dimension_explanations,
        key_risk_drivers=[f"{d['dimension_name']} ({d['weighted_contribution']:.1f})" for d in rep["key_risk_drivers"]],
        evidence_limitations=list(rep["missing_information"]),
        recommended_attention=list(rep["recommended_attention"]),
    )


def build_llm_context(
    score: CorporateScoreResult,
    confidence: EvidenceConfidenceResult | None = None,
) -> dict:
    return {
        "model_version": score.model_version,
        "risk_score": score.risk_score,
        "risk_level": score.risk_level,
        "completeness_status": score.completeness_status,
        "dimension_scores": [d.model_dump() for d in score.dimension_scores],
        "missing_dimensions": score.missing_dimensions,
        "evidence_confidence": confidence.model_dump() if confidence else None,
    }


async def explain_assessment(
    score: CorporateScoreResult,
    confidence: EvidenceConfidenceResult | None = None,
    llm: CorporateLLM | None = None,
) -> dict:
    risk_score = score.risk_score
    risk_level = score.risk_level
    rule_explanation = build_rule_based_explanation(score, confidence)

    if llm is None:
        return {
            "generation_mode": "RULE_BASED",
            "risk_score": risk_score,
            "risk_level": risk_level,
            "explanation": rule_explanation,
        }

    try:
        context = build_llm_context(score, confidence)
        explanation = await llm.generate_explanation(context)
        if not isinstance(explanation, CorporateExplanation):
            explanation = CorporateExplanation.model_validate(explanation)
        return {
            "generation_mode": "AI_GENERATED",
            "risk_score": risk_score,
            "risk_level": risk_level,
            "explanation": explanation,
        }
    except Exception:
        return {
            "generation_mode": "RULE_BASED_FALLBACK",
            "risk_score": risk_score,
            "risk_level": risk_level,
            "explanation": rule_explanation,
        }
