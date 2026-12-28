"""Combine Agent 1 and Agent 2 behind the shared CURisk deployment origin."""

from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI

from member_a.api.agent1 import app as agent1_app
from member_a.api.agent2 import app as agent2_app


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(agent1_app.router.lifespan_context(agent1_app))
        await stack.enter_async_context(agent2_app.router.lifespan_context(agent2_app))
        yield


app = FastAPI(title="CURisk · Agent 1 and Agent 2", lifespan=lifespan)
app.mount("/agent1", agent1_app, name="agent1")
app.mount("/agent2", agent2_app, name="agent2")
