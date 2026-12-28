"""Agent 4 — Evidence Verification: cross-source corroboration, reprint detection, provenance."""
from __future__ import annotations

from difflib import SequenceMatcher

SOURCE_RELIABILITY: dict[str, float] = {
    "CNBC Business": 0.8,
    "MarketWatch Top Stories": 0.8,
    "PR Newswire": 0.7,
}
DEFAULT_RELIABILITY = 0.5
DENIAL_WORDS = ["denies", "denied", "refutes", "refuted", "no evidence", "dismissed", "rejects", "not true"]


def source_reliability(name: str) -> float:
    return SOURCE_RELIABILITY.get(name, DEFAULT_RELIABILITY)


def is_denial(text: str) -> bool:
    t = (text or "").lower()
    return any(w in t for w in DENIAL_WORDS)


def text_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, (a or "").lower()[:2000], (b or "").lower()[:2000]).ratio()


def _sort_key(d: dict) -> tuple[str, str]:
    v = d.get("published_at") or d.get("fetched_at")
    return (v.isoformat() if hasattr(v, "isoformat") else (str(v) if v else ""), str(d.get("doc_id", "")))


def classify_verification(cluster_docs: list[dict]) -> dict:
    """One event cluster's documents -> verification verdict.

    Reprints (near-identical text) are not counted as independent sources.
    verified: >=2 independent original sources; partially_supported: 1 reliable source;
    pending: 1 lower-reliability source; contradicted: a denial/conflict signal is present.
    """
    docs = sorted(cluster_docs, key=_sort_key)
    originals: list[dict] = []
    reprint_ids: list[str] = []
    for d in docs:
        dup_of = None
        for o in originals:
            if o["source_name"] == d["source_name"]:
                continue
            if text_similarity(f"{o['title']} {o['content']}", f"{d['title']} {d['content']}") >= 0.8:
                dup_of = o["doc_id"]
                break
        if dup_of:
            reprint_ids.append(d["doc_id"])
        else:
            originals.append(d)

    independent_sources = sorted({o["source_name"] for o in originals})
    reliability = max((source_reliability(s) for s in independent_sources), default=0.0)
    denial = any(is_denial(f"{d.get('title', '')} {d.get('content', '')}") for d in docs)

    if denial:
        status = "contradicted"
    elif len(independent_sources) >= 2:
        status = "verified"
    elif len(independent_sources) == 1 and reliability >= 0.65:
        status = "partially_supported"
    else:
        status = "pending"

    return {
        "status": status,
        "independent_sources": independent_sources,
        "reliability": reliability,
        "reprint_doc_ids": reprint_ids,
        "contradiction": denial,
    }
