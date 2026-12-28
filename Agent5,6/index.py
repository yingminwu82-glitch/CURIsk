"""Vercel entry point for the existing FastAPI application."""

from pathlib import Path
import gzip
import os
import shutil
import sys

service_root = Path(__file__).resolve().parent
backend_path = service_root / "backend"
sys.path.insert(0, str(backend_path))


def _prepare_database() -> None:
    """Point the app at a writable SQLite database on Vercel.

    Vercel serverless functions have a read-only bundle, so the demo database
    is restored from the bundled ``seed/fraud_radar_seed.db.gz`` snapshot into
    ``/tmp`` on cold start. That keeps the deployed dashboard, orchestrator and
    alert views populated with the same demo state as a local run. An explicit
    ``DATABASE_URL`` environment variable always wins.
    """
    if os.environ.get("DATABASE_URL"):
        return
    seed = backend_path / "seed" / "fraud_radar_seed.db.gz"
    if seed.is_file():
        target = Path("/tmp/curisk-system.db")
        if not target.exists():
            tmp = target.with_suffix(".db.tmp")
            with gzip.open(seed, "rb") as src, open(tmp, "wb") as dst:
                shutil.copyfileobj(src, dst)
            tmp.replace(target)
        os.environ["DATABASE_URL"] = f"sqlite:///{target.as_posix()}"
        return
    # Fall back to the in-memory demo database when no seed snapshot is bundled.
    os.environ["DATABASE_URL"] = "sqlite://"


if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV") or Path("/var/task").is_dir():
    _prepare_database()
else:
    os.environ.setdefault("DATABASE_URL", "sqlite://")

from app.main import app  # noqa: E402
