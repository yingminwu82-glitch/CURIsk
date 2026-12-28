"""Deterministic six-dimension corporate risk scoring engine (corporate_risk_v1).

``Corporate Risk Score = Σ(w_i × s_i)`` where ``w_i`` are user-set weights
summing to 1 and ``s_i`` are dimension scores in 0-100.

Missing dimension scores are never treated as zero: unavailable dimensions are
excluded and the weights are renormalized over the available dimensions, with
the shortfall reported as ``weight_coverage`` and a ``PARTIAL``/``EMPTY``
completeness status. This is independent of the transaction engine's
evidence-strength-weighted scoring in ``app.services.risk_engine.scoring``.
"""
from __future__ import annotations

from app.agents.agent5.schemas.corporate import CorporateScoreResult, DimensionScoreResult
from app.agents.agent5.services import weights as weights_mod
from app.agents.agent5.services.dimensions import (
    CORPORATE_RISK_MODEL_VERSION,
    DIMENSION_KEYS,
    dimension_name,
)
from app.agents.agent5.services.thresholds import classify_risk


def compute_corporate_risk_score(
    dimension_scores: dict[str, float | None],
    weights: dict[str, float],
) -> CorporateScoreResult:
    validated = weights_mod.validate_weights(weights)

    unknown = set(dimension_scores.keys()) - set(DIMENSION_KEYS)
    if unknown:
        raise ValueError(f"unknown dimension id(s): {sorted(unknown)}")

    scores: dict[str, float | None] = {}
    for key in DIMENSION_KEYS:
        value = dimension_scores.get(key)
        if value is None:
            scores[key] = None
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"score for {dimension_name(key)} must be a number or None")
        numeric = float(value)
        if not (0 <= numeric <= 100):
            raise ValueError(f"score for {dimension_name(key)} is out of range [0, 100]")
        scores[key] = numeric

    available = [k for k in DIMENSION_KEYS if scores[k] is not None]
    missing = [k for k in DIMENSION_KEYS if scores[k] is None]
    weight_coverage = sum(validated[k] for k in available)

    dimension_results: list[DimensionScoreResult] = []

    if not available:
        score: float | None = None
        completeness = "EMPTY"
        for key in DIMENSION_KEYS:
            dimension_results.append(
                DimensionScoreResult(
                    dimension_id=key,
                    dimension_name=dimension_name(key),
                    score=None,
                    weight=validated[key],
                    effective_weight=None,
                    weighted_contribution=None,
                    status="unavailable",
                )
            )
    else:
        total_available_weight = sum(validated[k] for k in available)
        renormalized = {k: validated[k] / total_available_weight for k in available}
        score = sum(renormalized[k] * scores[k] for k in available)
        completeness = "COMPLETE" if len(available) == len(DIMENSION_KEYS) else "PARTIAL"
        for key in DIMENSION_KEYS:
            if key in available:
                effective = renormalized[key]
                dimension_results.append(
                    DimensionScoreResult(
                        dimension_id=key,
                        dimension_name=dimension_name(key),
                        score=scores[key],
                        weight=validated[key],
                        effective_weight=effective,
                        weighted_contribution=effective * scores[key],
                        status="available",
                    )
                )
            else:
                dimension_results.append(
                    DimensionScoreResult(
                        dimension_id=key,
                        dimension_name=dimension_name(key),
                        score=None,
                        weight=validated[key],
                        effective_weight=None,
                        weighted_contribution=None,
                        status="unavailable",
                    )
                )

    risk_level = "N/A" if score is None else classify_risk(score)

    return CorporateScoreResult(
        model_version=CORPORATE_RISK_MODEL_VERSION,
        risk_score=round(score, 2) if score is not None else None,
        risk_level=risk_level,
        dimension_scores=dimension_results,
        missing_dimensions=missing,
        weight_coverage=round(weight_coverage, 6),
        completeness_status=completeness,
    )
