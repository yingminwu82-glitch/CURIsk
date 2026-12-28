from __future__ import annotations

from typing import Any

import pytest


@pytest.fixture
def closeables() -> list[Any]:
    """Objects with a close() method that must be released before tmp cleanup.

    This matters on Windows, where a live SQLite connection keeps the database
    file locked and prevents pytest's tmp_path cleanup.
    """
    items: list[Any] = []
    yield items
    for item in reversed(items):
        close = getattr(item, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass
