"""Expose the existing integration gateway under the shared system origin."""

import os
from pathlib import Path

from fastapi import FastAPI

# The deployed integration demo is the six-agent ABC case.  The local
# ``start_local_demo`` / ``start_local_abc`` scripts set this explicitly; this
# default keeps the Vercel gateway aligned with the ABC A/B/C seed snapshots.
os.environ.setdefault(
    "INTEGRATION_ENTITY_MAP",
    str(Path(__file__).resolve().parent / "local_data" / "abc" / "entity_map.json"),
)

from integration.api import app as integration_app  # noqa: E402


app = FastAPI(title="CURisk · Integration Gateway")
app.mount("/gateway", integration_app, name="gateway")
