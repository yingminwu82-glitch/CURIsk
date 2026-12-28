import pytest

from app.agents.agent5.services import dimensions


def test_six_dimensions_registered_in_order():
    assert dimensions.dimension_ids() == [
        "financial_risk",
        "legal_regulatory_risk",
        "reputation_risk",
        "operational_risk",
        "transaction_risk",
        "cyber_network_risk",
    ]


def test_dimension_names_distinct_and_non_empty():
    names = [dimensions.dimension_name(k) for k in dimensions.dimension_ids()]
    assert len(set(names)) == 6
    assert all(names)


def test_registry_is_versioned():
    assert dimensions.CURRENT_REGISTRY_VERSION == 1
    reg = dimensions.get_registry()
    assert reg["version"] == 1
    assert reg["status"] == "current"
    assert set(reg["dimensions"].keys()) == set(dimensions.dimension_ids())


def test_unknown_dimension_raises_key_error():
    with pytest.raises(KeyError):
        dimensions.dimension_name("not_a_dimension")


def test_model_version_is_corporate_v1():
    assert dimensions.CORPORATE_RISK_MODEL_VERSION == "corporate_risk_v1"
