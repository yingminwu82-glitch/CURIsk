"""Small, explainable rules for the offline/mock event extractor.

The mock extractor is only a development fallback.  When DEEPSEEK_API_KEY is
set, the LLM client is used instead.  Keeping these rules deterministic makes
the demo reproducible without network access.
"""

from __future__ import annotations

import re

from shared.schemas.models import EventSeverity, EventSubtype, EventType
from shared.schemas.taxonomy import default_subtype_for_event_type

RISK_PATTERNS = [
    r"\bdefault(?:ed|s)?\b",
    r"\bdebt\b",
    r"\bliquidity\b",
    r"\bmissed payment\b",
    r"\binsolven(?:cy|t)\b",
    r"\bwinding-up\b",
    r"\blawsuit\b",
    r"\bsue[sd]?\b",
    r"\blitigation\b",
    r"\bfines?\b",
    r"\bfined\b",
    r"\bpenalt(?:y|ies)\b",
    r"\binvestigat(?:e|ion|ing)\b",
    r"\binquir(?:y|ies)\b",
    r"\bprobe\b",
    r"\bsanction(?:s|ed)?\b",
    r"\bbreach\b",
    r"\bcyber\b",
    r"\bransomware\b",
    r"\bhack(?:ed|s)?\b",
    r"\bresign(?:ed|s|ation)?\b",
    r"\bstepped down\b",
    r"\bchange of director\b",
    r"\bdirector change\b",
    r"\bfraud\b",
    r"\bbankrupt(?:cy)?\b",
    r"\brestructur(?:e|ing)\b",
]

RISK_ZH = [
    "违约",
    "違約",
    "债务",
    "債務",
    "流动性",
    "流動性",
    "诉讼",
    "訴訟",
    "罚款",
    "罰款",
    "处罚",
    "處罰",
    "违规",
    "違規",
    "警示函",
    "监管措施",
    "監管措施",
    "调查",
    "調查",
    "数据泄露",
    "資料外洩",
    "辞任",
    "辭任",
    "破产",
    "破產",
    "负面",
    "負面",
]

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "has", "have", "had", "in", "into", "is", "it", "its", "of", "on",
    "or", "said", "say", "says", "that", "the", "their", "this", "to",
    "was", "were", "will", "with", "after", "before", "over", "about",
    "company", "limited", "ltd", "abc", "trading", "logistics",
}


def has_any_pattern(text: str, patterns: list[str]) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in patterns)


def looks_like_risk(title: str) -> bool:
    """Return whether a headline looks like a risk event.

    The offline mock uses the title only.  The real LLM path is asked to make
    the same decision from the full document.
    """

    lowered = title.lower()
    return has_any_pattern(lowered, RISK_PATTERNS) or any(word in title for word in RISK_ZH)


def detect_event_type(title: str) -> EventType:
    """Map a headline to one of the six event types.

    Order matters.  For example, "data breach" is Cyber before the generic
    "breach" rule below can call it Legal & Regulatory.
    """

    text = title.lower()

    if re.search(r"\bdata breach\b|\bcyber\b|\bransomware\b|\bhack(?:ed|s)?\b", text) or "数据泄露" in title or "資料外洩" in title:
        return EventType.CYBER

    if (
        re.search(
            r"\blawsuit\b|\bsue[sd]?\b|\blitigation\b|\bfines?\b|\bfined\b|"
            r"\bpenalt(?:y|ies)\b|\binvestigat(?:e|ion|ing)\b|"
            r"\binquir(?:y|ies)\b|\bprobe\b|\bsanction(?:s|ed)?\b|\bbreach\b",
            text,
        )
        or "诉讼" in title
        or "訴訟" in title
        or "罚款" in title
        or "罰款" in title
        or "处罚" in title
        or "處罰" in title
        or "违规" in title
        or "違規" in title
        or "警示函" in title
        or "监管措施" in title
        or "監管措施" in title
        or "调查" in title
        or "調查" in title
    ):
        return EventType.LEGAL_REGULATORY

    if (
        re.search(
            r"\bdefault(?:ed|s)?\b|\bdebt\b|\bliquidity\b|\bmissed payment\b|"
            r"\binsolven(?:cy|t)\b|\bwinding-up\b|\bbankrupt(?:cy)?\b|"
            r"\brestructur(?:e|ing)\b",
            text,
        )
        or "违约" in title
        or "違約" in title
        or "债务" in title
        or "債務" in title
        or "流动性" in title
        or "流動性" in title
        or "破产" in title
        or "破產" in title
    ):
        return EventType.FINANCIAL

    if (
        re.search(r"\bdirector\b|\bresign(?:ed|s|ation)?\b|\bstepped down\b|\bfactory\b|\bshutdown\b|\baccident\b", text)
        or "董事" in title
        or "辞任" in title
        or "辭任" in title
        or "停产" in title
        or "停產" in title
    ):
        return EventType.OPERATIONAL

    if re.search(r"\breputation\b|\breputational\b|\bboycott\b|\bcomplaint\b", text) or "负面" in title or "負面" in title:
        return EventType.REPUTATIONAL

    if re.search(r"\bsuspicious\b|\btransaction\b|\bpayment\b|\binvoice\b|\brelated party\b", text) or "可疑" in title or "交易" in title:
        return EventType.TRANSACTION

    return EventType.OPERATIONAL


def subtype_for_title(title: str) -> EventSubtype:
    """Map a headline to C's fine-grained event subtype.

    The coarse ``event_type`` remains useful for B's dashboard; C's Agent 5
    expects one of these fine-grained names in ``RiskEventInput.event_type``.
    """

    text = title.lower()

    # Cyber & network
    if re.search(r"\bransomware\b", text):
        return EventSubtype.RANSOMWARE_ATTACK
    if re.search(r"\bhack(?:ed|s)?\b|\bcyber ?attack\b|\bnetwork intrusion\b", text):
        return EventSubtype.NETWORK_INTRUSION
    if (
        re.search(r"\bdata breach\b|\bdata leak\b|\bexposed records\b", text)
        or "数据泄露" in title
        or "資料外洩" in title
    ):
        return EventSubtype.DATA_BREACH

    # Legal & regulatory
    if re.search(r"\bsanction(?:s|ed)?\b", text):
        return EventSubtype.SANCTIONS_LISTING
    if re.search(r"\blawsuit\b|\bsue[sd]?\b|\blitigation\b", text) or "诉讼" in title or "訴訟" in title:
        return EventSubtype.LAWSUIT
    if (
        re.search(r"\bfines?\b|\bfined\b|\bpenalt(?:y|ies)\b", text)
        or "罚款" in title
        or "罰款" in title
        or "处罚" in title
        or "處罰" in title
    ):
        return EventSubtype.REGULATORY_FINE
    if (
        re.search(r"\binvestigat(?:e|ion|ing)\b|\binquir(?:y|ies)\b|\bprobe\b", text)
        or "调查" in title
        or "調查" in title
        or "违规" in title
        or "違規" in title
        or "警示函" in title
        or "监管措施" in title
        or "監管措施" in title
    ):
        return EventSubtype.REGULATORY_INVESTIGATION

    # Financial
    if re.search(r"\bliquidity\b", text) or "流动性" in title or "流動性" in title:
        return EventSubtype.LIQUIDITY_CRISIS
    if re.search(r"\bcredit downgrade\b|\bdowngrad(?:e|ed|ing)\b", text):
        return EventSubtype.CREDIT_DOWNGRADE
    if re.search(r"\bdefault notice\b|\bnotice of default\b", text):
        return EventSubtype.DEFAULT_NOTICE
    if (
        re.search(r"\bdefault(?:ed|s)?\b|\bmissed payment\b", text)
        or "违约" in title
        or "違約" in title
    ):
        return EventSubtype.FINANCIAL_DISTRESS

    # Operational
    if (
        re.search(r"\bdirector\b|\bresign(?:ed|s|ation)?\b|\bstepped down\b", text)
        or "董事" in title
        or "辞任" in title
        or "辭任" in title
    ):
        return EventSubtype.KEY_PERSON_DEPARTURE
    if re.search(r"\bsupply chain\b|\bsupply disruption\b", text):
        return EventSubtype.SUPPLY_CHAIN_FAILURE
    if re.search(r"\bshutdown\b|\boutage\b|\bdisruption\b|\baccident\b", text):
        return EventSubtype.OPERATIONAL_DISRUPTION

    # Reputation
    if re.search(r"\brecall\b", text):
        return EventSubtype.PRODUCT_RECALL
    if re.search(r"\bmisconduct\b", text):
        return EventSubtype.EXECUTIVE_MISCONDUCT
    if (
        re.search(r"\bnegative\b|\bboycott\b|\bcontroversy\b|\bscandal\b|\bcomplaint\b", text)
        or "负面" in title
        or "負面" in title
    ):
        return EventSubtype.NEGATIVE_MEDIA

    # Transaction
    if re.search(r"\bmoney laundering\b", text):
        return EventSubtype.MONEY_LAUNDERING_FLAG
    if re.search(r"\bcounterparty default\b", text):
        return EventSubtype.COUNTERPARTY_DEFAULT
    if re.search(r"\bfraud\b", text):
        return EventSubtype.FRAUDULENT_TRANSACTION

    return default_subtype_for_event_type(detect_event_type(title))


def severity_for(title: str) -> EventSeverity:
    text = title.lower()
    if re.search(r"\bdefault(?:ed|s)?\b|\binsolven(?:cy|t)\b|\bwinding-up\b|\bbankrupt(?:cy)?\b", text) or "违约" in title or "違約" in title or "破产" in title or "破產" in title:
        return EventSeverity.CRITICAL
    if re.search(r"\blawsuit\b|\bsue[sd]?\b|\blitigation\b|\bfines?\b|\bfined\b|\bpenalt(?:y|ies)\b|\bdata breach\b|\bcyber\b|\bhack(?:ed|s)?\b|\binvestigat(?:e|ion|ing)\b|\binquir(?:y|ies)\b|\bbreach\b", text):
        return EventSeverity.HIGH
    if re.search(r"\bdirector\b|\bresign(?:ed|s|ation)?\b|\bshutdown\b|\bsupply chain\b", text) or "董事" in title or "辞任" in title or "辭任" in title:
        return EventSeverity.MEDIUM
    return EventSeverity.LOW


def topic_key(title: str) -> str | None:
    """Coarse topic bucket used to cluster reports of the same event.

    This is intentionally simple and deterministic.  Replace it with embedding
    similarity when the team has more time.
    """

    text = title.lower()
    if (
        re.search(r"\bdefault(?:ed|s)?\b|\bliquidity\b|\bmissed payment\b|\bdebt\b", text)
        or "违约" in title
        or "違約" in title
        or "流动性" in title
        or "流動性" in title
        or "债务" in title
        or "債務" in title
    ):
        return "debt_default"
    if re.search(r"\blawsuit\b|\bsue[sd]?\b|\blitigation\b", text) or "诉讼" in title or "訴訟" in title:
        return "lawsuit"
    if re.search(r"\bfines?\b|\bfined\b|\bpenalt(?:y|ies)\b", text) or "罚款" in title or "罰款" in title or "处罚" in title:
        return "regulatory_penalty"
    if (
        re.search(r"\binquir(?:y|ies)\b|\binvestigat(?:e|ion|ing)\b|\bprobe\b", text)
        or "调查" in title
        or "調查" in title
        or "警示函" in title
        or "监管措施" in title
        or "監管措施" in title
    ):
        return "regulatory_inquiry"
    if re.search(r"\bdirector\b|\bresign(?:ed|s|ation)?\b|\bstepped down\b", text) or "董事" in title or "辞任" in title or "辭任" in title:
        return "director_change"
    if re.search(r"\bdata breach\b|\bcyber\b|\bransomware\b|\bhack(?:ed|s)?\b", text) or "数据泄露" in title or "資料外洩" in title:
        return "data_breach"
    return None


def has_update_marker(title: str) -> bool:
    text = title.lower()
    return bool(
        re.search(r"\bstandstill\b|\bupdate\b|\bfollow-up\b|\bagrees?\b|\bagreed\b|\breach(?:es)?\b|\breached\b|\bconfirms?\b|\bconfirmation\b", text)
        or any(word in title for word in ["新进展", "更新", "进展", "同意", "确认", "確認"])
    )


def tokenize(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.lower())
        if token not in STOPWORDS
    }


def text_similarity(left: str, right: str) -> float:
    left_tokens = tokenize(left)
    right_tokens = tokenize(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
