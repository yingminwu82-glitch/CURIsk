"""Six-dimension corporate risk registry (corporate_risk_v1).

Versioned and immutable once published, following the config-as-data principle
observed in the riskwren GRC project: a published registry version is never
edited in place; consumers reference the version they assessed under.
"""
from __future__ import annotations

CORPORATE_RISK_MODEL_VERSION = "corporate_risk_v1"

DIMENSION_KEYS: list[str] = [
    "financial_risk",
    "legal_regulatory_risk",
    "reputation_risk",
    "operational_risk",
    "transaction_risk",
    "cyber_network_risk",
]

DIMENSION_NAMES: dict[str, str] = {
    "financial_risk": "Financial Risk",
    "legal_regulatory_risk": "Legal & Regulatory Risk",
    "reputation_risk": "Reputation Risk",
    "operational_risk": "Operational Risk",
    "transaction_risk": "Transaction Risk",
    "cyber_network_risk": "Cyber & Network Risk",
}

DIMENSION_DESCRIPTIONS: dict[str, str] = {
    "financial_risk": "Insolvency, leverage, liquidity and creditworthiness of the company.",
    "legal_regulatory_risk": "Litigation, regulatory action, sanctions and compliance exposure.",
    "reputation_risk": "Negative media, brand damage and loss of stakeholder trust.",
    "operational_risk": "Process, people and systems failures disrupting the business.",
    "transaction_risk": "Exposure from the company's own payments and counterparty transactions.",
    "cyber_network_risk": "Data breaches, network intrusion and information-security incidents.",
}

CURRENT_REGISTRY_VERSION = 1

# version -> {version, status, dimensions}
_DIMENSION_REGISTRY: dict[int, dict] = {
    1: {
        "version": 1,
        "status": "current",
        "dimensions": {
            key: {
                "id": key,
                "name": DIMENSION_NAMES[key],
                "description": DIMENSION_DESCRIPTIONS[key],
            }
            for key in DIMENSION_KEYS
        },
    }
}


def dimension_ids() -> list[str]:
    """All six dimension ids in canonical order."""
    return list(DIMENSION_KEYS)


def dimension_name(key: str) -> str:
    if key not in DIMENSION_NAMES:
        raise KeyError(f"Unknown corporate risk dimension: {key!r}")
    return DIMENSION_NAMES[key]


def dimension_description(key: str) -> str:
    if key not in DIMENSION_DESCRIPTIONS:
        raise KeyError(f"Unknown corporate risk dimension: {key!r}")
    return DIMENSION_DESCRIPTIONS[key]


def dimension_exists(key: str) -> bool:
    return key in DIMENSION_NAMES


def get_registry(version: int | None = None) -> dict:
    target = version if version is not None else CURRENT_REGISTRY_VERSION
    if target not in _DIMENSION_REGISTRY:
        raise KeyError(f"No dimension registry for version {target!r}")
    return _DIMENSION_REGISTRY[target]
