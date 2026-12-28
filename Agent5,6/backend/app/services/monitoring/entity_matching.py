"""Agent 2 — Entity Intelligence: match monitored documents to a target company."""
from __future__ import annotations

import re
import unicodedata


def norm(value: str | None) -> str:
    s = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def match_document(company_name: str, aliases: list[str], keywords: list[str], title: str, content: str) -> tuple[str, float, str | None, str]:
    """Return (match_status, confidence, matched_on, reason).

    match_status: matched | needs_review | unmatched.
    Short/ambiguous names and keyword-only hits are never auto-matched -> human confirmation.
    """
    title_n = norm(title)
    hay_n = norm(f"{title} {content}")

    for name, kind in [(company_name, "name")] + [(a, "alias") for a in (aliases or [])]:
        n = norm(name)
        if not n:
            continue
        if len(n) < 4:
            if re.search(r"\b" + re.escape(n) + r"\b", hay_n):
                return ("needs_review", 0.5, name, "short name/alias is ambiguous; needs human confirmation")
            continue
        if n in title_n:
            return ("matched", 0.92 if kind == "name" else 0.85, name, f"{kind} in title")
        if n in hay_n:
            return ("matched", 0.78 if kind == "name" else 0.72, name, f"{kind} in content")

    for kw in keywords or []:
        k = norm(kw)
        if k and k in hay_n:
            return ("needs_review", 0.45, kw, "keyword-only match (entity not confirmed)")
    return ("unmatched", 0.0, None, "no name/alias/keyword match")
