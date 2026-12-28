"""Expose the existing integration gateway under the shared system origin."""

from fastapi import FastAPI

from integration.api import app as integration_app


app = FastAPI(title="CURisk · Integration Gateway")
app.mount("/gateway", integration_app, name="gateway")
