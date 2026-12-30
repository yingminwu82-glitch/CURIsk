"""Deterministic rules for Agent 4 · Evidence Verification.

This module deliberately does not call an LLM.  The verification verdict must
be explainable and repeatable: source independence, source reliability and
claim conflicts are all computed from the evidence set.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from shared.schemas.models import Document, SourceType

RELIABILITY_BY_SOURCE_TYPE: dict[SourceType, float] = {
    SourceType.REGULATOR: 1.00,
    SourceType.EXCHANGE: 0.95,
    SourceType.COMPANY_OFFICIAL: 0.90,
    SourceType.MAINSTREAM_NEWS: 0.75,
    SourceType.FINANCIAL_MEDIA: 0.70,
    SourceType.SELF_MEDIA: 0.35,
    SourceType.UNKNOWN: 0.40,
}

_REGULATOR_DOMAINS = ("sfc.hk", "hkma.gov.hk", "sec.gov", "csrc.gov.cn", "fca.org.uk")
_EXCHANGE_DOMAINS = ("hkexnews.hk", "hkex.com.hk", "nyse.com", "nasdaq.com")
_MAINSTREAM_DOMAINS = (
    "reuters.com",
    "scmp.com",
    "bloomberg.com",
    "ft.com",
    "wsj.com",
    "bbc.com",
    "thestandard.com.hk",
)
_FINANCIAL_DOMAINS = (
    "financeasia.example",
    "caixin.com",
    "yicai.com",
    "eastmoney.com",
    "aastocks.com",
)
_SELF_MEDIA_DOMAINS = (
    "blog.example",
    "technews.example",
    "medium.com",
    "weibo.com",
    "x.com",
)

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "has", "have", "had", "in", "into", "is", "it", "its", "of", "on",
    "or", "said", "say", "says", "that", "the", "their", "this", "to",
    "was", "were", "will", "with", "after", "before", "over", "about",
    "company", "limited", "ltd", "abc", "trading",
}


def canonical_domain(url: str) -> str:
    hostname = (urlparse(url).hostname or "").lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]
    return hostname or "unknown"


def infer_source_type(document: Document) -> SourceType:
    if document.source_type is not None:
        return document.source_type

    host = canonical_domain(document.url)
    if any(host.endswith(domain) for domain in _REGULATOR_DOMAINS):
        return SourceType.REGULATOR
    if any(host.endswith(domain) for domain in _EXCHANGE_DOMAINS):
        return SourceType.EXCHANGE
    if any(host.endswith(domain) for domain in _MAINSTREAM_DOMAINS):
        return SourceType.MAINSTREAM_NEWS
    if any(host.endswith(domain) for domain in _FINANCIAL_DOMAINS):
        return SourceType.FINANCIAL_MEDIA
    if any(host.endswith(domain) for domain in _SELF_MEDIA_DOMAINS):
        return SourceType.SELF_MEDIA
    if "official" in document.source.lower() or "announcement" in document.source.lower():
        return SourceType.COMPANY_OFFICIAL
    return SourceType.UNKNOWN


def reliability_for(source_type: SourceType) -> float:
    return RELIABILITY_BY_SOURCE_TYPE.get(source_type, 0.40)


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.lower())
        if token not in _STOPWORDS
    }


def content_similarity(left: str, right: str) -> float:
    left_tokens = _tokens(left)
    right_tokens = _tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def extract_claims(text: str) -> dict[str, str]:
    """Extract a tiny set of comparable factual claims.

    This is intentionally limited to the demo's five claim families.  It is
    easy to extend later; keep each claim a simple key -> value pair so two
    documents can be compared without an LLM.
    """

    claims: dict[str, str] = {}
    lowered = text.lower()

    no_default = any(
        re.search(pattern, lowered)
        for pattern in (
            r"\b(?:has|have|had|is|are|was|were)\s+not\s+default(?:ed|s)?\b",
            r"\bno\s+default\b",
            r"\b(?:denies|denied|deny)\s+default\b",
            r"\bnot\s+default(?:ed|s)?\b",
        )
    ) or any(word in text for word in ("没有违约", "未违约", "否認違約", "否認違約", "沒有違約"))

    if no_default:
        claims["default_status"] = "no"
    elif re.search(r"\bdefault(?:ed|s)?\b", lowered) or "违约" in text or "違約" in text:
        claims["default_status"] = "yes"

    if "liquidity pressure" in lowered or "流动性压力" in text or "流動性壓力" in text:
        claims["liquidity_status"] = "pressure"
    elif "liquidity crisis" in lowered or "流动性危机" in text or "流動性危機" in text:
        claims["liquidity_status"] = "crisis"

    if re.search(r"\blawsuit\b|\bsue[sd]?\b|\blitigation\b", lowered) or "诉讼" in text or "訴訟" in text:
        claims["lawsuit_status"] = "yes"

    if (
        re.search(r"\bfines?\b|\bfined\b|\bpenalt(?:y|ies)\b|\bsanction(?:s|ed)?\b", lowered)
        or "罚款" in text
        or "罰款" in text
        or "处罚" in text
    ):
        claims["penalty_status"] = "yes"

    if (
        ("director" in lowered or "董事" in text)
        and any(word in lowered for word in ("resign", "stepped down", "辞任", "辭任", "辞职", "辭職"))
    ):
        claims["director_change"] = "yes"

    if (
        "data breach" in lowered
        or "ransomware" in lowered
        or "hacked" in lowered
        or "数据泄露" in text
        or "資料外洩" in text
    ):
        claims["data_breach"] = "yes"

    return claims
