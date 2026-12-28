import pytest

from app.agents.agent5.services import scoring
from app.agents.agent5.services import thresholds
from app.agents.agent5.services import weights as w


def test_equal_weights_equal_scores_gives_same_score():
    result = scoring.compute_corporate_risk_score({k: 40 for k in w.DIMENSION_KEYS}, w.DEFAULT_WEIGHTS)
    assert result.risk_score == pytest.approx(40.0)
    assert result.completeness_status == "COMPLETE"


def test_weighted_sum_matches_formula():
    scores = {
        "financial_risk": 80,
        "legal_regulatory_risk": 20,
        "reputation_risk": 50,
        "operational_risk": 10,
        "transaction_risk": 30,
        "cyber_network_risk": 60,
    }
    weights = {
        "financial_risk": 0.4,
        "legal_regulatory_risk": 0.1,
        "reputation_risk": 0.1,
        "operational_risk": 0.1,
        "transaction_risk": 0.2,
        "cyber_network_risk": 0.1,
    }
    expected = sum(weights[k] * scores[k] for k in w.DIMENSION_KEYS)
    result = scoring.compute_corporate_risk_score(scores, weights)
    assert result.risk_score == pytest.approx(expected)


def test_missing_dimension_is_not_zero_risk():
    scores = {k: 80 for k in w.DIMENSION_KEYS}
    scores["operational_risk"] = None
    result = scoring.compute_corporate_risk_score(scores, w.DEFAULT_WEIGHTS)
    # Remaining available dimensions are all 80, so the renormalized score stays 80.
    assert result.risk_score == pytest.approx(80.0)
    assert "operational_risk" in result.missing_dimensions
    assert result.completeness_status == "PARTIAL"
    assert result.weight_coverage == pytest.approx(5 / 6)


def test_no_available_dimensions_gives_empty_not_zero():
    result = scoring.compute_corporate_risk_score({k: None for k in w.DIMENSION_KEYS}, w.DEFAULT_WEIGHTS)
    assert result.risk_score is None
    assert result.completeness_status == "EMPTY"
    assert result.weight_coverage == 0.0
    assert len(result.missing_dimensions) == 6


def test_risk_level_is_pending_without_approved_thresholds():
    thresholds.reset_approved_thresholds()
    result = scoring.compute_corporate_risk_score({k: 70 for k in w.DIMENSION_KEYS}, w.DEFAULT_WEIGHTS)
    assert result.risk_level == "PENDING_APPROVAL"


def test_invalid_weights_raise():
    with pytest.raises(ValueError):
        scoring.compute_corporate_risk_score({k: 50 for k in w.DIMENSION_KEYS}, {"financial_risk": 0.5})


def test_score_out_of_range_raises():
    scores = {k: 50 for k in w.DIMENSION_KEYS}
    scores["financial_risk"] = 150
    with pytest.raises(ValueError):
        scoring.compute_corporate_risk_score(scores, w.DEFAULT_WEIGHTS)


def test_unknown_dimension_key_raises():
    scores = {k: 50 for k in w.DIMENSION_KEYS}
    scores["bonus_risk"] = 50
    with pytest.raises(ValueError):
        scoring.compute_corporate_risk_score(scores, w.DEFAULT_WEIGHTS)
