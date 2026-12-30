"""A deliberately small SQLite repository for events and verifications.

SQLite is enough for the first demo; C can move to PostgreSQL or call B's API
without changing the agent logic.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from shared.schemas.models import Event, VerificationResult


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EventRepository:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    entity_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_time TEXT NOT NULL,
                    event_status TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS verifications (
                    event_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS verification_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    saved_at TEXT NOT NULL
                )
                """
            )
            history_count = connection.execute(
                "SELECT COUNT(*) FROM verification_history"
            ).fetchone()[0]
            if history_count == 0:
                # Upgrade existing seed databases: the latest snapshot becomes
                # the first audit-trail entry for every already-verified event.
                rows = connection.execute(
                    "SELECT event_id, payload, created_at FROM verifications"
                ).fetchall()
                for row in rows:
                    connection.execute(
                        "INSERT INTO verification_history (event_id, payload, saved_at) "
                        "VALUES (?, ?, ?)",
                        (row["event_id"], row["payload"], row["created_at"]),
                    )

    def upsert_event(self, event: Event) -> None:
        now = _now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO events
                    (event_id, entity_id, event_type, event_time, event_status,
                     payload, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(event_id) DO UPDATE SET
                    entity_id = excluded.entity_id,
                    event_type = excluded.event_type,
                    event_time = excluded.event_time,
                    event_status = excluded.event_status,
                    payload = excluded.payload,
                    updated_at = excluded.updated_at
                """,
                (
                    event.event_id,
                    event.entity_id,
                    event.event_type.value,
                    event.event_time.isoformat(),
                    event.event_status.value,
                    event.model_dump_json(),
                    event.created_at.isoformat(),
                    now,
                ),
            )

    def get_event(self, event_id: str) -> Event | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM events WHERE event_id = ?", (event_id,)
            ).fetchone()
        if row is None:
            return None
        return Event.model_validate_json(row["payload"])

    def list_events(self, entity_id: str | None = None, limit: int = 100) -> list[Event]:
        query = "SELECT payload FROM events"
        params: list[object] = []
        if entity_id:
            query += " WHERE entity_id = ?"
            params.append(entity_id)
        query += " ORDER BY event_time DESC, created_at DESC LIMIT ?"
        params.append(limit)

        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [Event.model_validate_json(row["payload"]) for row in rows]

    def save_verification(self, result: VerificationResult) -> None:
        now = _now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO verifications (event_id, payload, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(event_id) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = excluded.updated_at
                """,
                (
                    result.event_id,
                    result.model_dump_json(),
                    result.created_at.isoformat(),
                    now,
                ),
            )
            connection.execute(
                "INSERT INTO verification_history (event_id, payload, saved_at) "
                "VALUES (?, ?, ?)",
                (result.event_id, result.model_dump_json(), now),
            )

    def get_verification(self, event_id: str) -> VerificationResult | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM verifications WHERE event_id = ?", (event_id,)
            ).fetchone()
        if row is None:
            return None
        return VerificationResult.model_validate_json(row["payload"])

    def get_verification_history(
        self, event_id: str, limit: int = 20
    ) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload, saved_at FROM verification_history "
                "WHERE event_id = ? ORDER BY id DESC LIMIT ?",
                (event_id, limit),
            ).fetchall()
        return [
            {
                "saved_at": row["saved_at"],
                "verification": VerificationResult.model_validate_json(row["payload"]),
            }
            for row in rows
        ]

    def stats(self) -> dict[str, int]:
        with self._connect() as connection:
            events = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            verifications = connection.execute(
                "SELECT COUNT(*) FROM verifications"
            ).fetchone()[0]
        return {"events": int(events), "verifications": int(verifications)}
