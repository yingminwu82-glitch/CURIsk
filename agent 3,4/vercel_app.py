"""Expose the original Agent 3/4 API and dashboard under one system path."""

from fastapi import FastAPI

from member_b.api import app as member_b_app


app = FastAPI(title="CURisk · Agent 3 and Agent 4")
app.mount("/member-b", member_b_app, name="member-b")
