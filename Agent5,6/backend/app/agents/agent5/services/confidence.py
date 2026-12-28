"""Evidence confidence engine (corporate_risk_v1).

Computes how well the risk conclusions are supported by evidence, fully
independent of the corporate risk score. It honours the four-state verification
status from the frozen contract: only ``verified`` evidence counts as supportive;
``partially_supported`` and ``pending`` are never treated as verified support;
``contradicted`` (or any evidence in a contradiction group) reduces confidence and
raises a human-review flag.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.agents.agent5.schemas.corporate import EvidenceConfidenceResult, EvidenceRecord
from app.agents.agent5.services.dimensions import DIMENSION_KEYS


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _freshness_factor(age_days: float) -> float:
    if age_days < 0:
        age_days = 0.0
    return max(0.0, min(1.0, 1.0 - age_days / 365.0))


def compute_evidence_confidence(
    evidence: list[EvidenceRecord],
    expected_dimensions: list[str] | None = None,
    now: datetime | None = None,
) -> EvidenceConfidenceResult:
    dims = list(expected_dimensions) if expected_dimensions is not None else list(DIMENSION_KEYS)
    reference = _as_utc(now) if now is not None else datetime.now(timezone.utc)

    verified = [e for e in evidence if e.verification_status == "verified"]
    contradicted = [
        e for e in evidence
        if e.verification_status == "contradicted" or e.contradiction_group_id is not None
    ]
    unverified = [e for e in evidence if e.verification_status in ("partially_supported", "pending")]

    covered = sorted({e.dimension_id for e in verified if e.dimension_id in dims})
    missing = [d for d in dims if d not in covered]

    if not evidence:
        return EvidenceConfidenceResult(
            confidence_score=0.0,
            confidence_level="NONE",
            verified_count=0,
            unverified_count=0,
            contradictory_count=0,
            missing_dimensions=missing,
            covered_dimensions=[],
            coverage_ratio=0.0,
            source_reliability_mean=0.0,
            freshness_days_mean=None,
            human_review_flags=["No evidence supplied."],
        )

    # Only verified evidence is supportive; everything else lowers or blocks confidence.
    supportive = verified if verified else []
    reliability = sum(e.source_reliability for e in supportive) / len(supportive) if supportive else 0.0
    # age_days = reference (now) minus published_at; older evidence -> smaller freshness factor.
    ages = [max(0, (reference - _as_utc(e.published_at)).days) for e in supportive]
    freshness = sum(_freshness_factor(age) for age in ages) / len(ages) if ages else 0.0
    coverage = len(covered) / len(dims) if dims else 0.0

    contradiction_penalty = 0.7 if contradicted else 1.0
    confidence = (0.45 * reliability + 0.30 * freshness + 0.25 * coverage) * contradiction_penalty
    confidence = max(0.0, min(1.0, confidence))

    flags: list[str] = []
    if contradicted:
        flags.append("Contradictory evidence present - requires human review.")
    if unverified:
        flags.append("Unverified evidence present (partially supported or pending) - requires human review.")
    if missing:
        flags.append("Missing verified evidence for dimension(s): " + ", ".join(missing) + ".")
    if reliability < 0.5 and supportive:
        flags.append("Low average source reliability.")

    if confidence < 0.4:
        level = "INSUFFICIENT"
    elif confidence < 0.7:
        level = "LIMITED"
    else:
        level = "SUFFICIENT"

    all_ages = [max(0, (reference - _as_utc(e.published_at)).days) for e in evidence]
    return EvidenceConfidenceResult(
        confidence_score=round(confidence, 4),
        confidence_level=level,
        verified_count=len(verified),
        unverified_count=len(unverified),
        contradictory_count=len(contradicted),
        missing_dimensions=missing,
        covered_dimensions=covered,
        coverage_ratio=coverage,
        source_reliability_mean=round(reliability, 4),
        freshness_days_mean=round(sum(all_ages) / len(all_ages), 2),
        human_review_flags=flags,
    )
