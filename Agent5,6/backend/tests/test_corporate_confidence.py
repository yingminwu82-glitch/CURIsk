import pytest
from datetime import datetime, timedelta, timezone

from app.agents.agent5.schemas.corporate import EvidenceRecord
from app.agents.agent5.services import confidence
from app.agents.agent5.services.dimensions import DIMENSION_KEYS


def ev(evidence_id, dim=None, status="verified", reliability=0.9, age_days=0, contradiction_group=None):
    now = datetime.now(timezone.utc)
    return EvidenceRecord(
        evidence_id=evidence_id,
        event_id=f"e-{evidence_id}",
        source_url="https://example.com/report",
        verification_status=status,
        source_reliability=reliability,
        published_at=now - timedelta(days=age_days),
        verified_at=now if status == "verified" else None,
        contradiction_group_id=contradiction_group,
        dimension_id=dim,
    )


def test_no_evidence_gives_none_and_zero():
    r = confidence.compute_evidence_confidence([], DIMENSION_KEYS)
    assert r.confidence_score == 0.0
    assert r.confidence_level == "NONE"
    assert (r.verified_count, r.unverified_count, r.contradictory_count) == (0, 0, 0)


def test_all_verified_fresh_full_coverage_gives_high_confidence():
    evidence = [ev(f"v{i}", dim=dim, reliability=0.95, age_days=0) for i, dim in enumerate(DIMENSION_KEYS)]
    r = confidence.compute_evidence_confidence(evidence, DIMENSION_KEYS)
    assert r.verified_count == 6
    assert r.coverage_ratio == 1.0
    assert r.confidence_score > 0.8


def test_contradiction_reduces_confidence_and_flags():
    evidence = [ev(f"v{i}", dim=dim, reliability=0.95) for i, dim in enumerate(DIMENSION_KEYS)]
    evidence.append(ev("extra", dim="financial_risk", reliability=0.9, contradiction_group="g1"))
    r = confidence.compute_evidence_confidence(evidence, DIMENSION_KEYS)
    assert r.contradictory_count >= 1
    assert any("contradict" in f.lower() for f in r.human_review_flags)
    assert r.confidence_score < 0.9


def test_missing_dimensions_lower_coverage_and_flag():
    r = confidence.compute_evidence_confidence([ev("a", dim="financial_risk")], DIMENSION_KEYS)
    assert r.coverage_ratio == pytest.approx(1 / 6)
    assert len(r.missing_dimensions) == 5
    assert any("missing" in f.lower() for f in r.human_review_flags)


def test_unverified_evidence_counted_and_flagged():
    r = confidence.compute_evidence_confidence(
        [ev("a", dim="financial_risk", status="pending", reliability=0.3)], DIMENSION_KEYS
    )
    assert r.unverified_count == 1
    assert r.verified_count == 0
    assert any("unverified" in f.lower() for f in r.human_review_flags)


def test_confidence_is_independent_of_risk_score():
    r = confidence.compute_evidence_confidence([ev("a", dim="financial_risk")], DIMENSION_KEYS)
    assert not hasattr(r, "risk_score")
    assert not hasattr(r, "risk_score")
    assert not hasattr(r, "corporate_risk_score")


# --- Freshness regression tests (reference-based, deterministic) ------------
REF = datetime(2026, 6, 1, tzinfo=timezone.utc)


def rec(evidence_id, *, status="verified", reliability=0.9, age_days=0, dim="financial_risk", contradiction_group=None):
    return EvidenceRecord(
        evidence_id=evidence_id,
        event_id="e",
        source_url="https://example.com/r",
        verification_status=status,
        source_reliability=reliability,
        published_at=REF - timedelta(days=age_days),
        verified_at=None,
        contradiction_group_id=contradiction_group,
        dimension_id=dim,
    )


def fresh(age: float) -> float:
    return max(0.0, min(1.0, 1.0 - age / 365.0))


def test_freshness_factor_boundaries():
    assert confidence._freshness_factor(0) == 1.0
    assert confidence._freshness_factor(182) == pytest.approx(1 - 182 / 365, abs=1e-9)
    assert confidence._freshness_factor(365) == 0.0
    assert confidence._freshness_factor(500) == 0.0
    assert confidence._freshness_factor(-30) == 1.0  # future-dated evidence must not exceed 1


def test_same_day_evidence_freshness_is_one():
    r = confidence.compute_evidence_confidence([rec("a", age_days=0)], DIMENSION_KEYS, now=REF)
    expected = 0.45 * 0.9 + 0.30 * 1.0 + 0.25 * (1 / 6)
    assert r.confidence_score == pytest.approx(round(expected, 4), abs=1e-4)
    assert r.freshness_days_mean == 0.0


def test_182_day_evidence_lowers_freshness():
    r = confidence.compute_evidence_confidence([rec("a", age_days=182)], DIMENSION_KEYS, now=REF)
    expected = 0.45 * 0.9 + 0.30 * fresh(182) + 0.25 * (1 / 6)
    assert r.confidence_score == pytest.approx(round(expected, 4), abs=1e-4)
    assert r.freshness_days_mean == pytest.approx(182, abs=0.5)
    # older evidence must score lower than same-day evidence
    same_day = confidence.compute_evidence_confidence([rec("b", age_days=0)], DIMENSION_KEYS, now=REF)
    assert r.confidence_score < same_day.confidence_score


def test_365_day_evidence_freshness_is_zero():
    r = confidence.compute_evidence_confidence([rec("a", age_days=365)], DIMENSION_KEYS, now=REF)
    expected = 0.45 * 0.9 + 0.30 * 0.0 + 0.25 * (1 / 6)
    assert r.confidence_score == pytest.approx(round(expected, 4), abs=1e-4)


def test_over_365_day_evidence_freshness_not_below_zero():
    r = confidence.compute_evidence_confidence([rec("a", age_days=500)], DIMENSION_KEYS, now=REF)
    expected = 0.45 * 0.9 + 0.30 * 0.0 + 0.25 * (1 / 6)
    assert r.confidence_score == pytest.approx(round(expected, 4), abs=1e-4)
    assert r.confidence_score >= 0.0


def test_future_dated_evidence_freshness_not_above_one():
    r = confidence.compute_evidence_confidence([rec("a", age_days=-30)], DIMENSION_KEYS, now=REF)
    expected = 0.45 * 0.9 + 0.30 * 1.0 + 0.25 * (1 / 6)
    assert r.confidence_score == pytest.approx(round(expected, 4), abs=1e-4)
    assert r.confidence_score <= 1.0


def test_missing_published_at_is_rejected_not_defaulted_as_newest():
    with pytest.raises(Exception):
        EvidenceRecord(
            evidence_id="a",
            event_id="e",
            source_url="https://example.com/r",
            verification_status="verified",
            source_reliability=0.9,
            dimension_id="financial_risk",
        )


def test_multiple_evidence_aggregates_freshness():
    recs = [
        rec("a", age_days=0, dim="financial_risk"),
        rec("b", age_days=365, dim="legal_regulatory_risk"),
    ]
    r = confidence.compute_evidence_confidence(recs, DIMENSION_KEYS, now=REF)
    expected = 0.45 * 0.9 + 0.30 * ((fresh(0) + fresh(365)) / 2) + 0.25 * (2 / 6)
    assert r.confidence_score == pytest.approx(round(expected, 4), abs=1e-4)
    assert r.freshness_days_mean == pytest.approx(182.5, abs=0.5)


def test_contradicted_evidence_applies_penalty_with_freshness():
    recs = [
        rec("a", age_days=0, dim="financial_risk"),
        rec("b", age_days=10, dim="cyber_network_risk", status="contradicted", reliability=0.5),
    ]
    r = confidence.compute_evidence_confidence(recs, DIMENSION_KEYS, now=REF)
    base = 0.45 * 0.9 + 0.30 * 1.0 + 0.25 * (1 / 6)
    assert r.confidence_score == pytest.approx(round(base * 0.7, 4), abs=1e-4)
    assert r.contradictory_count == 1


def test_confidence_matches_component_formula():
    recs = [
        rec("a", age_days=10, dim="financial_risk", reliability=0.8),
        rec("b", age_days=200, dim="legal_regulatory_risk", reliability=0.6),
        rec("c", age_days=0, dim="reputation_risk", reliability=0.9),
    ]
    r = confidence.compute_evidence_confidence(recs, DIMENSION_KEYS, now=REF)
    reliability = (0.8 + 0.6 + 0.9) / 3
    freshness = (fresh(10) + fresh(200) + fresh(0)) / 3
    coverage = 3 / 6
    expected = 0.45 * reliability + 0.30 * freshness + 0.25 * coverage
    assert r.confidence_score == pytest.approx(round(expected, 4), abs=1e-4)
    assert r.source_reliability_mean == pytest.approx(round(reliability, 4), abs=1e-4)
    assert r.coverage_ratio == pytest.approx(coverage)
    assert r.freshness_days_mean == pytest.approx(70.0, abs=0.01)
