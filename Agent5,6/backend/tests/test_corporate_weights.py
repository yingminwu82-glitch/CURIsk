import pytest

from app.agents.agent5.services import weights


def test_default_weights_equal_and_sum_to_one():
    d = weights.DEFAULT_WEIGHTS
    assert set(d.keys()) == set(weights.DIMENSION_KEYS)
    assert abs(sum(d.values()) - 1.0) < 1e-9
    assert len(set(d.values())) == 1


def test_validate_accepts_valid_config():
    w = {
        "financial_risk": 0.3,
        "legal_regulatory_risk": 0.2,
        "reputation_risk": 0.1,
        "operational_risk": 0.1,
        "transaction_risk": 0.2,
        "cyber_network_risk": 0.1,
    }
    out = weights.validate_weights(w)
    assert abs(sum(out.values()) - 1.0) < 1e-9
    assert out["financial_risk"] == 0.3


def test_validate_rejects_sum_not_one():
    w = {k: 1 / 6 for k in weights.DIMENSION_KEYS}
    w["financial_risk"] = 0.5
    with pytest.raises(ValueError, match="sum"):
        weights.validate_weights(w)


def test_validate_rejects_missing_dimension():
    w = {k: 1 / 6 for k in weights.DIMENSION_KEYS}
    del w["operational_risk"]
    with pytest.raises(ValueError, match="missing"):
        weights.validate_weights(w)


def test_validate_rejects_out_of_range():
    w = {k: 1 / 6 for k in weights.DIMENSION_KEYS}
    w["reputation_risk"] = -0.1
    with pytest.raises(ValueError, match="range"):
        weights.validate_weights(w)


def test_validate_rejects_extra_key():
    w = {k: 1 / 6 for k in weights.DIMENSION_KEYS}
    w["bonus_risk"] = 0.0
    with pytest.raises(ValueError, match="unknown"):
        weights.validate_weights(w)


def test_normalize_zero_falls_back_to_equal():
    assert weights.normalize_weights({k: 0 for k in weights.DIMENSION_KEYS}) == weights.DEFAULT_WEIGHTS
