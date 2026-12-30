"""Expose the original Agent 3/4 API and dashboard under one system path."""

import gzip
import os
from pathlib import Path
import shutil

_SERVICE_ROOT = Path(__file__).resolve().parent

if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
    # On Vercel the service bundle is read-only; restore the bundled demo
    # database into a writable /tmp SQLite file on cold start. An explicit
    # AGENT34_DATABASE_PATH environment variable always wins.
    _seed = _SERVICE_ROOT / "member_b" / "seed" / "fraud_radar_seed.db.gz"
    if _seed.is_file() and not os.environ.get("AGENT34_DATABASE_PATH"):
        _target = Path("/tmp/curisk-agent34.db")
        if not _target.exists():
            _tmp = _target.with_suffix(".db.tmp")
            with gzip.open(_seed, "rb") as _src, open(_tmp, "wb") as _dst:
                shutil.copyfileobj(_src, _dst)
            _tmp.replace(_target)
        os.environ["AGENT34_DATABASE_PATH"] = str(_target)

from member_b.api import app as member_b_app  # noqa: E402
from fastapi import FastAPI  # noqa: E402


app = FastAPI(title="CURisk · Agent 3 and Agent 4")
app.mount("/member-b", member_b_app, name="member-b")
