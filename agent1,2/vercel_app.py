"""Combine Agent 1 and Agent 2 behind the shared CURisk deployment origin."""

from contextlib import AsyncExitStack, asynccontextmanager
import gzip
import os
from pathlib import Path
import shutil

from fastapi import FastAPI

_SERVICE_ROOT = Path(__file__).resolve().parent


def _prepare_seeded_database(env_name: str, seed_name: str) -> None:
    """Restore Agent 1/Agent 2 demo data into a writable /tmp SQLite file.

    On Vercel the service bundle is read-only. The bundled gzipped snapshot is
    unpacked to /tmp on cold start so the dashboards show the same demo data as
    a local run. An explicit database URL environment variable always wins.
    """
    if os.environ.get(env_name):
        return
    seed = _SERVICE_ROOT / "seed" / seed_name
    if not seed.is_file():
        return
    target = Path("/tmp") / seed_name[: -len(".gz")]
    if not target.exists():
        tmp = target.with_suffix(".db.tmp")
        with gzip.open(seed, "rb") as src, open(tmp, "wb") as dst:
            shutil.copyfileobj(src, dst)
        tmp.replace(target)
    os.environ[env_name] = f"sqlite:///{target.as_posix()}"


if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
    _prepare_seeded_database("AGENT1_DATABASE_URL", "agent1_seed.db.gz")
    _prepare_seeded_database("AGENT2_DATABASE_URL", "agent2_seed.db.gz")
    # The deployed demo data is the six-agent ABC case.  Keep the fixture
    # paths explicit so the Vercel service does not fall back to the older
    # 星河 sources/entities when it runs Agent 1 and Agent 2.
    os.environ.setdefault(
        "AGENT1_SOURCES_FILE", str(_SERVICE_ROOT / "local_data" / "abc" / "sources.json")
    )
    os.environ.setdefault(
        "AGENT1_WATCH_PROFILES_FILE",
        str(_SERVICE_ROOT / "local_data" / "abc" / "watch_profiles.json"),
    )
    os.environ.setdefault(
        "AGENT2_ENTITIES_FILE", str(_SERVICE_ROOT / "local_data" / "abc" / "entities.json")
    )
    os.environ.setdefault(
        "AGENT2_RELATIONSHIPS_FILE",
        str(_SERVICE_ROOT / "local_data" / "abc" / "relationships.json"),
    )

from member_a.api.agent1 import app as agent1_app  # noqa: E402
from member_a.api.agent2 import app as agent2_app  # noqa: E402


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(agent1_app.router.lifespan_context(agent1_app))
        await stack.enter_async_context(agent2_app.router.lifespan_context(agent2_app))
        yield


app = FastAPI(title="CURisk · Agent 1 and Agent 2", lifespan=lifespan)
app.mount("/agent1", agent1_app, name="agent1")
app.mount("/agent2", agent2_app, name="agent2")
