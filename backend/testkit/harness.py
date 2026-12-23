"""Run the whole application in memory against the fake TMS. Used by the tests and the evaluation."""

import asyncio
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime

import httpx

from app.clock import IST, FixedClock
from app.config import Settings
from app.main import create_app

from .fake_tms import FakeTms

WEDNESDAY = datetime(2026, 12, 23, 10, 0, tzinfo=IST)
KEY = "tms_test_key"


class World:
    def __init__(self, app, tms: FakeTms, clock: FixedClock, http: httpx.AsyncClient):
        self.app, self.tms, self.clock, self.http = app, tms, clock, http
        self.agent = app.state.agent

    async def open(self, awb: str) -> tuple[str, str]:
        r = await self.http.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": KEY})
        r.raise_for_status()
        body = r.json()
        return body["conversation_id"], "\n".join(m["text"] for m in body["messages"])

    async def say(self, conversation_id: str, text: str) -> str:
        r = await self.http.post(f"/api/eval/conversations/{conversation_id}/messages", json={"text": text})
        r.raise_for_status()
        return "\n".join(m["text"] for m in r.json()["messages"])


async def _fresh_postgres(server: str) -> str:
    """TEST_POSTGRES_URL=postgresql://user@host/postgres runs every test on its own Postgres database."""
    import asyncpg

    name = f"test_{uuid.uuid4().hex[:12]}"
    conn = await asyncpg.connect(server)
    await conn.execute(f"create database {name}")
    await conn.close()
    return server.rsplit("/", 1)[0] + f"/{name}"


async def _no_sleep(_seconds: float) -> None:
    await asyncio.sleep(0)


@asynccontextmanager
async def world(db_path, at: datetime = WEDNESDAY, faults=None, llm=None, **overrides):
    clock = FixedClock(at)
    tms = FakeTms(clock, faults)
    if "database_url" not in overrides and (server := os.environ.get("TEST_POSTGRES_URL")):
        overrides["database_url"] = await _fresh_postgres(server)
    defaults = {
        "database_url": f"sqlite+aiosqlite:///{db_path}", "eval_hooks_enabled": True, "tms_api_key": KEY, "tms_rate_per_minute": 100_000,
        "tms_background_per_minute": 100_000, "openai_api_key": "", "poll_enabled": False, "webhook_secret": "hook-secret"}
    settings = Settings(_env_file=None, **{**defaults, **overrides})
    app = create_app(settings, transport=tms, clock=clock, llm=llm, run_jobs=False)
    async with app.router.lifespan_context(app):
        app.state.clients._sleep = _no_sleep
        # Fake Retry-After pauses would otherwise wait in real time
        original = app.state.clients.get

        def get(key):
            client = original(key)
            client._sleep = _no_sleep
            client._limiter.pause = lambda _s: None
            return client

        app.state.clients.get = get
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
            yield World(app, tms, clock, http)
