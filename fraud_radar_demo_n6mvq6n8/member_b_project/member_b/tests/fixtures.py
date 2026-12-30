from __future__ import annotations

import json
from pathlib import Path

from shared.schemas.models import Document

ROOT = Path(__file__).resolve().parents[2]
MOCK_DIR = ROOT / "shared" / "mock_data"


def load_documents() -> list[Document]:
    payload = json.loads((MOCK_DIR / "documents.json").read_text(encoding="utf-8"))
    return [Document.model_validate(item) for item in payload]
