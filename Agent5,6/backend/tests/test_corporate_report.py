from app.agents.agent5.services import report, scoring
from app.agents.agent5.services import weights as w


def make_score(scores=None, weights=None):
    return scoring.compute_corporate_risk_score(
        scores or {k: 50 for k in w.DIMENSION_KEYS},
        weights or w.DEFAULT_WEIGHTS,
    )


def test_report_mentions_score():
    r = report.build_rule_based_report(make_score())
    assert "50" in r["executive_summary"]


def test_report_lists_top_driver_first():
    scores = {
        "financial_risk": 90,
        "legal_regulatory_risk": 20,
        "reputation_risk": 30,
        "operational_risk": 10,
        "transaction_risk": 40,
        "cyber_network_risk": 50,
    }
    r = report.build_rule_based_report(make_score(scores=scores))
    assert r["key_risk_drivers"][0]["dimension_id"] == "financial_risk"


def test_report_notes_pending_thresholds():
    r = report.build_rule_based_report(make_score())
    assert any("PENDING_APPROVAL" in m for m in r["missing_information"])


def test_report_handles_no_available_dimensions():
    empty = scoring.compute_corporate_risk_score({k: None for k in w.DIMENSION_KEYS}, w.DEFAULT_WEIGHTS)
    r = report.build_rule_based_report(empty)
    assert "cannot be computed" in r["executive_summary"].lower()
