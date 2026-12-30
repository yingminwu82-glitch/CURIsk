"""C-aligned event subtype and risk dimension taxonomy.

Keep this mapping in one place: Agent 3 writes it, the B->C adapter reads it,
and C's Agent 5 ``event_dimension`` function uses the same fine-grained names.
"""

from __future__ import annotations

from .models import EventSubtype, EventType, RiskDimension

SUBTYPE_TO_DIMENSION: dict[EventSubtype, RiskDimension] = {
    EventSubtype.FINANCIAL_DISTRESS: RiskDimension.FINANCIAL,
    EventSubtype.DEFAULT_NOTICE: RiskDimension.FINANCIAL,
    EventSubtype.CREDIT_DOWNGRADE: RiskDimension.FINANCIAL,
    EventSubtype.LIQUIDITY_CRISIS: RiskDimension.FINANCIAL,
    EventSubtype.LAWSUIT: RiskDimension.LEGAL_REGULATORY,
    EventSubtype.REGULATORY_FINE: RiskDimension.LEGAL_REGULATORY,
    EventSubtype.REGULATORY_INVESTIGATION: RiskDimension.LEGAL_REGULATORY,
    EventSubtype.SANCTIONS_LISTING: RiskDimension.LEGAL_REGULATORY,
    EventSubtype.NEGATIVE_MEDIA: RiskDimension.REPUTATION,
    EventSubtype.EXECUTIVE_MISCONDUCT: RiskDimension.REPUTATION,
    EventSubtype.PRODUCT_RECALL: RiskDimension.REPUTATION,
    EventSubtype.OPERATIONAL_DISRUPTION: RiskDimension.OPERATIONAL,
    EventSubtype.SUPPLY_CHAIN_FAILURE: RiskDimension.OPERATIONAL,
    EventSubtype.KEY_PERSON_DEPARTURE: RiskDimension.OPERATIONAL,
    EventSubtype.FRAUDULENT_TRANSACTION: RiskDimension.TRANSACTION,
    EventSubtype.MONEY_LAUNDERING_FLAG: RiskDimension.TRANSACTION,
    EventSubtype.COUNTERPARTY_DEFAULT: RiskDimension.TRANSACTION,
    EventSubtype.DATA_BREACH: RiskDimension.CYBER_NETWORK,
    EventSubtype.RANSOMWARE_ATTACK: RiskDimension.CYBER_NETWORK,
    EventSubtype.NETWORK_INTRUSION: RiskDimension.CYBER_NETWORK,
}

DIMENSION_FOR_EVENT_TYPE: dict[EventType, RiskDimension] = {
    EventType.FINANCIAL: RiskDimension.FINANCIAL,
    EventType.LEGAL_REGULATORY: RiskDimension.LEGAL_REGULATORY,
    EventType.REPUTATIONAL: RiskDimension.REPUTATION,
    EventType.OPERATIONAL: RiskDimension.OPERATIONAL,
    EventType.TRANSACTION: RiskDimension.TRANSACTION,
    EventType.CYBER: RiskDimension.CYBER_NETWORK,
}

DEFAULT_SUBTYPE_FOR_EVENT_TYPE: dict[EventType, EventSubtype] = {
    EventType.FINANCIAL: EventSubtype.FINANCIAL_DISTRESS,
    EventType.LEGAL_REGULATORY: EventSubtype.REGULATORY_INVESTIGATION,
    EventType.REPUTATIONAL: EventSubtype.NEGATIVE_MEDIA,
    EventType.OPERATIONAL: EventSubtype.OPERATIONAL_DISRUPTION,
    EventType.TRANSACTION: EventSubtype.FRAUDULENT_TRANSACTION,
    EventType.CYBER: EventSubtype.DATA_BREACH,
}

DIMENSION_LABELS: dict[RiskDimension, str] = {
    RiskDimension.FINANCIAL: "Financial Risk",
    RiskDimension.LEGAL_REGULATORY: "Legal & Regulatory Risk",
    RiskDimension.REPUTATION: "Reputation Risk",
    RiskDimension.OPERATIONAL: "Operational Risk",
    RiskDimension.TRANSACTION: "Transaction Risk",
    RiskDimension.CYBER_NETWORK: "Cyber & Network Risk",
}

DIMENSION_LABELS_ZH: dict[RiskDimension, str] = {
    RiskDimension.FINANCIAL: "财务风险",
    RiskDimension.LEGAL_REGULATORY: "法律与监管风险",
    RiskDimension.REPUTATION: "声誉风险",
    RiskDimension.OPERATIONAL: "运营风险",
    RiskDimension.TRANSACTION: "交易风险",
    RiskDimension.CYBER_NETWORK: "网络安全风险",
}


def dimension_for_subtype(subtype: EventSubtype) -> RiskDimension:
    return SUBTYPE_TO_DIMENSION[subtype]


def dimension_for_event_type(event_type: EventType) -> RiskDimension:
    return DIMENSION_FOR_EVENT_TYPE[event_type]


def default_subtype_for_event_type(event_type: EventType) -> EventSubtype:
    return DEFAULT_SUBTYPE_FOR_EVENT_TYPE[event_type]
