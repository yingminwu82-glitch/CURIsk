"""Persistent gateway document cache.

Stores two kinds of JSON documents:
- B ``Document`` JSON, isolated per target entity: key ``(c_entity_id, document_id)``;
- A ``MonitoringDocument`` JSON, keyed by ``document_id`` (global, used to re-match
  historical unmatched documents through Agent 2).

The cache is a JSON file guarded by an in-process lock.  It is designed for the
single-process demo gateway (one uvicorn worker); it is not safe for multiple
gateway processes writing the same file concurrently.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

CACHE_VERSION = 2


def _empty() -> dict:
    return {"version": CACHE_VERSION, "entities": {}, "a_documents": {}}


class DocumentCache:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.RLock()

    def _load(self) -> dict:
        if not self.path.exists():
            return _empty()
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return _empty()
        if not isinstance(payload, dict) or payload.get("version") != CACHE_VERSION:
            return _empty()
        payload.setdefault("entities", {})
        payload.setdefault("a_documents", {})
        return payload

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    # --- B documents (per entity) -------------------------------------------
    def put_b_documents(self, entity_id: str, documents: list[dict]) -> None:
        with self._lock:
            data = self._load()
            bucket = data["entities"].setdefault(str(entity_id), {})
            for document in documents:
                document_id = document.get("document_id")
                if document_id:
                    bucket[str(document_id)] = document
            self._save(data)

    def get_b_documents(self, entity_id: str, ids: list[str]) -> tuple[list[dict], list[str]]:
        with self._lock:
            bucket = self._load()["entities"].get(str(entity_id), {})
            found: list[dict] = []
            missing: list[str] = []
            for document_id in ids:
                if document_id in bucket:
                    found.append(bucket[document_id])
                else:
                    missing.append(document_id)
            return found, missing

    def all_b_documents(self, entity_id: str) -> list[dict]:
        with self._lock:
            return list(self._load()["entities"].get(str(entity_id), {}).values())

    # --- A documents (global) -----------------------------------------------
    def put_a_documents(self, documents: list[dict]) -> None:
        with self._lock:
            data = self._load()
            bucket = data["a_documents"]
            for document in documents:
                document_id = document.get("document_id")
                if document_id:
                    bucket[str(document_id)] = document
            self._save(data)

    def get_a_documents(self, ids: list[str]) -> tuple[list[dict], list[str]]:
        with self._lock:
            bucket = self._load()["a_documents"]
            found: list[dict] = []
            missing: list[str] = []
            for document_id in ids:
                if document_id in bucket:
                    found.append(bucket[document_id])
                else:
                    missing.append(document_id)
            return found, missing
