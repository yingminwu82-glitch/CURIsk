import pytest

from app.agents.agent5.services import thresholds


def test_thresholds_start_pending_approval():
    thresholds.reset_approved_thresholds()
    assert thresholds.threshold_status() == "PENDING_APPROVAL"
    assert thresholds.approved_thresholds() is None


def test_classify_returns_pending_before_approval():
    thresholds.reset_approved_thresholds()
    assert thresholds.classify_risk(50) == "PENDING_APPROVAL"


def test_classify_maps_levels_after_approval():
    thresholds.register_approved_thresholds(
        thresholds.RiskLevelThresholds(low=30, medium=60, high=80), version=1
    )
    assert thresholds.threshold_status() == "APPROVED"
    assert thresholds.classify_risk(10) == "Low Risk"
    assert thresholds.classify_risk(30) == "Medium Risk"
    assert thresholds.classify_risk(50) == "Medium Risk"
    assert thresholds.classify_risk(60) == "High Risk"
    assert thresholds.classify_risk(80) == "Critical Risk"
    assert thresholds.classify_risk(95) == "Critical Risk"
    thresholds.reset_approved_thresholds()


def test_register_rejects_disordered_thresholds():
    with pytest.raises(ValueError):
        thresholds.RiskLevelThresholds(low=80, medium=60, high=30)
