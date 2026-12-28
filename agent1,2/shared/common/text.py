from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data:
            self.parts.append(data)


def strip_html(value: str) -> str:
    """Extract readable text from a small amount of HTML.

    This intentionally never evaluates markup. If parsing fails we fall back to a
    conservative tag-stripping regex so one malformed source item cannot break a
    complete monitoring run.
    """
    if not value:
        return ""
    if "<" not in value and ">" not in value:
        return value
    parser = _TextExtractor()
    try:
        parser.feed(value)
        parser.close()
    except Exception:
        return re.sub(r"<[^>]+>", " ", value)
    return " ".join(parser.parts)


def normalize_whitespace(value: str) -> str:
    text = unicodedata.normalize("NFC", value or "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ").replace("\u3000", " ")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_document_text(value: str) -> str:
    """Normalize source HTML/plain text into the stored document text."""
    return normalize_whitespace(strip_html(value))


def normalize_key(value: str) -> str:
    """Normalize a name/identifier for dictionary keys and comparisons."""
    text = unicodedata.normalize("NFKC", value or "")
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = text.casefold()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def canonicalize_url(url: str) -> str:
    """Canonicalize a URL for stable per-source document identity.

    Fragments and common tracking query parameters are removed. The scheme and
    hostname are lowercased, the default port is dropped, and a non-root path's
    trailing slash is removed.
    """
    raw = (url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    if not parts.scheme or not parts.hostname:
        return raw

    scheme = parts.scheme.lower()
    hostname = parts.hostname.lower()
    try:
        port = parts.port
    except ValueError:
        port = None
    default_port = {"http": 80, "https": 443}.get(scheme)
    netloc = hostname
    if port and port != default_port:
        netloc = f"{hostname}:{port}"

    path = parts.path or "/"
    if path != "/":
        path = path.rstrip("/") or "/"

    query_pairs = [
        (key, val)
        for key, val in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ]
    query = urlencode(sorted(query_pairs), doseq=True)
    return urlunsplit((scheme, netloc, path, query, ""))
