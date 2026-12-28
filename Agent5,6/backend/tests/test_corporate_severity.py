from app.agents.agent5.services import severity


def test_event_dimension_classification_is_structural():
    assert severity.event_dimension("data_breach") == "cyber_network_risk"
    assert severity.event_dimension("lawsuit") == "legal_regulatory_risk"
    assert severity.event_dimension("negative_media") == "reputation_risk"
    assert severity.event_dimension("regulatory_fine") == "legal_regulatory_risk"
    assert severity.event_dimension("fraudulent_transaction") == "transaction_risk"
    assert severity.event_dimension("financial_distress") == "financial_risk"
    assert severity.event_dimension("operational_disruption") == "operational_risk"


def test_unknown_event_type_has_no_dimension():
    assert severity.event_dimension("totally_unknown_event") is None


def test_severity_scores_pending_approval():
    assert severity.event_severity_score("data_breach") is None
    assert severity.severity_status() == "PENDING_APPROVAL"
