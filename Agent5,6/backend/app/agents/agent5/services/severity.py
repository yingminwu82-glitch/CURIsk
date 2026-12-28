"""Event type -> dimension classification and severity mapping.

Two distinct concerns are kept separate:

- ``EVENT_DIMENSION_CLASSIFICATION`` is structural: which of the six dimensions
  an event type belongs to. This is a taxonomy, not a severity judgment.
- The severity mapping (how severe each event type is on 0-100) is **not yet
  approved**. Until the team approves it, ``event_severity_score`` returns
  ``None`` and the registry reports ``PENDING_APPROVAL``. No severity values
  are invented.
"""
from __future__ import annotations

SEVERITY_STATUS_PENDING_APPROVAL = "PENDING_APPROVAL"

EVENT_DIMENSION_CLASSIFICATION: dict[str, str] = {
    # financial_risk
    "financial_distress": "financial_risk",
    "default_notice": "financial_risk",
    "credit_downgrade": "financial_risk",
    "liquidity_crisis": "financial_risk",
    # legal_regulatory_risk
    "lawsuit": "legal_regulatory_risk",
    "regulatory_fine": "legal_regulatory_risk",
    "regulatory_investigation": "legal_regulatory_risk",
    "sanctions_listing": "legal_regulatory_risk",
    # reputation_risk
    "negative_media": "reputation_risk",
    "executive_misconduct": "reputation_risk",
    "product_recall": "reputation_risk",
    # operational_risk
    "operational_disruption": "operational_risk",
    "supply_chain_failure": "operational_risk",
    "key_person_departure": "operational_risk",
    # transaction_risk
    "fraudulent_transaction": "transaction_risk",
    "money_laundering_flag": "transaction_risk",
    "counterparty_default": "transaction_risk",
    # cyber_network_risk
    "data_breach": "cyber_network_risk",
    "ransomware_attack": "cyber_network_risk",
    "network_intrusion": "cyber_network_risk",
}

# version -> {event_type: severity score (0-100)}. Empty until approved.
_SEVERITY_REGISTRY: dict[int, dict[str, int]] = {}


def event_dimension(event_type: str) -> str | None:
    return EVENT_DIMENSION_CLASSIFICATION.get(event_type)


def event_severity_score(event_type: str) -> int | None:
    """Approved severity for an event type, or ``None`` while pending approval."""
    if not _SEVERITY_REGISTRY:
        return None
    latest = _SEVERITY_REGISTRY[max(_SEVERITY_REGISTRY)]
    return latest.get(event_type)


def severity_status() -> str:
    return "APPROVED" if _SEVERITY_REGISTRY else SEVERITY_STATUS_PENDING_APPROVAL


def register_event_severity(event_type: str, score: int, version: int | None = None) -> int:
    """Record a team-approved severity score for an event type. Returns the version."""
    if not (0 <= score <= 100):
        raise ValueError("severity score must be within [0, 100]")
    target = version if version is not None else (max(_SEVERITY_REGISTRY) + 1 if _SEVERITY_REGISTRY else 1)
    _SEVERITY_REGISTRY.setdefault(target, {})[event_type] = score
    return target
