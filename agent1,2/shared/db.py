from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.pool import StaticPool


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine with safe local SQLite defaults.

    SQLite is the standalone-development default. PostgreSQL is used by setting
    DATABASE_URL to a `postgresql+psycopg://...` URL in integration.
    """
    url = make_url(database_url)
    connect_args: dict[str, object] = {}
    if url.get_backend_name() == "sqlite":
        connect_args = {"check_same_thread": False, "timeout": 30}
        # `sqlite://` (no database path) and `sqlite:///:memory:` are both
        # in-memory databases. Every new connection would otherwise get an
        # empty database, so share a single connection via StaticPool.
        if not url.database or url.database == ":memory:":
            return create_engine(
                database_url,
                future=True,
                connect_args=connect_args,
                poolclass=StaticPool,
            )
        database_path = Path(url.database)
        database_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(
        database_url,
        future=True,
        connect_args=connect_args,
        pool_pre_ping=True,
    )
