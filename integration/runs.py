"""Async integration run records and history (in-memory + JSON file).

Single-process only: the store is guarded by a thread lock and persisted to
``<state_dir>/runs.json`` so recent runs survive a gateway restart.
"""

from __future__ import annotations

import copy
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

MAX_RUNS = 30


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def pending_step(name: str) -> dict:
    return {
        "name": name, "status": "pending", "duration_ms": 0.0,
        "input_count": 0, "output_count": 0,
        "summary": {}, "reason": None, "error": None,
    }


class RunStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._runs: dict[str, dict] = self._load()

    def _load(self) -> dict[str, dict]:
        if not self.path.exists():
            return {}
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._runs, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def add(self, record: dict) -> None:
        with self._lock:
            self._runs[record["run_id"]] = record
            while len(self._runs) > MAX_RUNS:
                oldest = next(iter(self._runs))
                self._runs.pop(oldest, None)
            self._save()

    def update(self, run_id: str, **fields) -> None:
        with self._lock:
            record = self._runs.get(run_id)
            if record is None:
                return
            record.update(fields)
            self._save()

    def get(self, run_id: str) -> dict | None:
        with self._lock:
            record = self._runs.get(run_id)
            return copy.deepcopy(record) if record is not None else None

    def list(self, limit: int = 20) -> list[dict]:
        with self._lock:
            records = list(self._runs.values())[-limit:][::-1]
            summaries = []
            for record in records:
                result = record.get("result") or {}
                assessment = result.get("assessment") or {}
                steps = record.get("steps") or []
                summaries.append({
                    "run_id": record["run_id"],
                    "status": record["status"],
                    "entity_id": record.get("entity_id"),
                    "company_name": record.get("company_name"),
                    "started_at": record.get("started_at"),
                    "finished_at": record.get("finished_at"),
                    "risk_score": assessment.get("risk_score"),
                    "risk_level": assessment.get("risk_level"),
                    "step_statuses": {s["name"]: s["status"] for s in steps},
                })
            return summaries


def new_run_record(*, entity_id: str, company_name: str | None, run_collection: bool, step_names: list[str]) -> dict:
    return {
        "run_id": "run-" + uuid.uuid4().hex[:10],
        "status": "running",
        "entity_id": entity_id,
        "company_name": company_name,
        "run_collection": run_collection,
        "started_at": now_iso(),
        "finished_at": None,
        "steps": [pending_step(name) for name in step_names],
        "result": None,
        "errors": [],
        "warnings": [],
    }
