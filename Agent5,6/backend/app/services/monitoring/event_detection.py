"""Agent 3 — Event Detection: rule-based risk-event extraction, clustering and dedup."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from app.agents.agent5.services.severity import event_dimension

EVENT_KEYWORDS: dict[str, list[str]] = {
    "financial_distress": ["bankruptcy", "insolvency", "liquidity crisis", "payment default", "missed payment", "credit downgrade", "downgrade"],
    "default_notice": ["default notice", "notice of default"],
    "credit_downgrade": ["credit downgrade", "ratings downgrade", "downgraded"],
    "liquidity_crisis": ["liquidity crisis", "cash crunch"],
    "lawsuit": ["lawsuit", "sued", "class action", "litigation", "legal action"],
    "regulatory_fine": ["regulatory fine", "fined", "penalty", "penalties"],
    "regulatory_investigation": ["investigation", "probe", "inquiry", "regulator"],
    "sanctions_listing": ["sanctions", "sanctioned"],
    "negative_media": ["scandal", "boycott", "outrage", "controversy"],
    "executive_misconduct": ["executive misconduct", "misconduct"],
    "product_recall": ["product recall", "recall"],
    "operational_disruption": ["outage", "disruption", "shutdown", "service interruption"],
    "supply_chain_failure": ["supply chain", "supply disruption"],
    "key_person_departure": ["resign", "steps down", "stepping down", "departure"],
    "fraudulent_transaction": ["fraud", "fraudulent"],
    "money_laundering_flag": ["money laundering"],
    "counterparty_default": ["counterparty default"],
    "data_breach": ["data breach", "data leak", "exposed records", "breach"],
    "ransomware_attack": ["ransomware"],
    "network_intrusion": ["cyberattack", "cyber attack", "network intrusion", "hacked"],
}


def _hit(keyword: str, text: str) -> bool:
    if " " in keyword:
        return keyword in text
    return re.search(r"\b" + re.escape(keyword), text) is not None


def detect_events(title: str, content: str) -> list[dict]:
    text = f"{title} {content or ''}".lower()
    found: list[dict] = []
    for event_type, keywords in EVENT_KEYWORDS.items():
        hits = [k for k in keywords if _hit(k, text)]
        if hits:
            found.append({"event_type": event_type, "dimension_id": event_dimension(event_type), "matched_keywords": hits})
    return found


def title_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, (a or "").lower(), (b or "").lower()).ratio()
