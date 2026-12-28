from __future__ import annotations

from datetime import timezone

from shared.common.text import (
    canonicalize_url,
    clean_document_text,
    normalize_key,
)
from shared.common.time import parse_datetime


def test_text_url_and_time_normalization() -> None:
    assert (
        canonicalize_url("HTTPS://Example.COM:443/a/?utm_source=x&b=2&a=1#frag")
        == "https://example.com/a?a=1&b=2"
    )
    assert clean_document_text("<p>Hello&nbsp;world</p>") == "Hello world"
    assert normalize_key("  ＡＢＣ　Company ") == "abc company"

    parsed = parse_datetime("2025-01-15T09:00:00+08:00")
    assert parsed is not None
    assert parsed.tzinfo == timezone.utc
    assert parsed.hour == 1
    assert parse_datetime("2025-01-15T01:00:00Z") == parsed
