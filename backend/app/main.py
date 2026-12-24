"""Application entry point: wiring only."""

import asyncio
import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text

from .agent.service import AgentService, NotFound
from .api import chat, demo, evaluation, ops
from .clock import Clock
from .config import Settings, get_settings
from .db import create_tables, make_engine, make_sessions
from .jobs import Jobs
from .pii import PiiLogFilter, SafeFormatter
from .tms.client import TmsClients, TmsError
from .tms.drill import Drill

STATIC = Path(__file__).resolve().parents[1] / "static"
log = logging.getLogger("app")


def setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.addFilter(PiiLogFilter())
    handler.setFormatter(SafeFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for name in ("uvicorn", "uvicorn.error"):  # through our filter too
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    logging.getLogger("uvicorn.access").disabled = True  # its lines contain chat links


def create_app(settings: Settings | None = None, *, transport=None, clock: Clock | None = None, llm=None, run_jobs: bool = True) -> FastAPI:
    settings = settings or get_settings()
    clock = clock or Clock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.sqlalchemy_url)
        await create_tables(engine)
        reader = llm
        if reader is None and settings.openai_api_key:
            from .nlu.llm import LlmReader

            reader = LlmReader(settings)
        state = app.state
        state.settings, state.clock = settings, clock
        state.sessions = make_sessions(engine)
        state.drill = Drill(transport) if settings.demo_mode else None
        state.clients = TmsClients(settings, transport=state.drill or transport)
        state.agent = AgentService(settings, state.sessions, state.clients, clock, reader)
        state.jobs = Jobs(settings, state.agent)
        try:
            await state.jobs.demo_key()
        except TmsError as exc:  # the demo tries again when somebody starts a chat
            log.warning("no sandbox key yet error=%s", exc)
        if run_jobs:
            state.jobs.start()
        if settings.app_secret == Settings.model_fields["app_secret"].default:
            log.warning("APP_SECRET is not set: anyone could forge a desk sign-in. Set it before going live.")
        if settings.ops_password == Settings.model_fields["ops_password"].default and not settings.demo_mode:
            log.warning("OPS_PASSWORD is the published default. Set your own before going live.")
        log.info("started eval_hooks=%s llm=%s polling=%s", settings.eval_hooks_enabled, reader is not None,
                 run_jobs and settings.poll_enabled and bool(settings.tms_api_key))
        yield
        await state.jobs.stop()
        await state.clients.close()
        await engine.dispose()

    app = FastAPI(title="NDR Rescue", version="1.0.0", lifespan=lifespan)
    app.include_router(ops.public)
    app.include_router(ops.router)
    app.include_router(ops.acting)
    app.include_router(chat.router)
    if settings.demo_mode:
        app.include_router(demo.router)
    if settings.eval_hooks_enabled:
        app.include_router(evaluation.router)

    @app.exception_handler(NotFound)
    async def _not_found(_: Request, exc: NotFound):
        return JSONResponse({"detail": str(exc)}, 404)

    @app.exception_handler(RequestValidationError)
    async def _bad_request(_: Request, exc: RequestValidationError):
        """Say which field is wrong, without echoing what was sent."""
        return JSONResponse({"detail": [{"field": ".".join(map(str, e["loc"][1:])), "problem": e["msg"]} for e in exc.errors()]}, 422)

    @app.get("/healthz", tags=["health"])
    async def healthz(request: Request) -> dict:
        async with request.app.state.sessions() as session:
            await session.execute(text("select 1"))
        return {"ok": True, "eval_hooks": settings.eval_hooks_enabled, "llm": bool((ai := request.app.state.agent.llm) and ai.available(clock.ist().date()))}

    @app.post("/api/webhooks/tms/{secret}", tags=["webhook"], status_code=202)
    async def tms_webhook(secret: str, request: Request) -> dict:
        """ndr.created. The body is only a hint: we read the NDR back from the TMS ourselves."""
        if not settings.webhook_secret or not hmac.compare_digest(secret.encode(), settings.webhook_secret.encode()):
            raise HTTPException(404, "Not Found")
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(422, "The event is not JSON") from None
        ndr = (body.get("data") or body.get("ndr") or body) if isinstance(body, dict) else None
        awb = ndr.get("awb") if isinstance(ndr, dict) else None
        if not isinstance(awb, str):
            raise HTTPException(422, "No awb in the event")

        async def ingest() -> None:
            agent, client = request.app.state.agent, request.app.state.clients.get(settings.tms_api_key)
            try:
                if live := await client.ndr(awb, background=True):
                    async with agent.sessions() as session:
                        await agent.upsert_shipment(session, client.tenant, live, pilot=True)
                        await session.commit()
                    await request.app.state.jobs.contact_next(settings.outreach_batch)
            except TmsError as exc:  # polling will find it
                log.warning("webhook ingest failed error=%s", type(exc).__name__)

        task = asyncio.create_task(ingest())
        _running.add(task)
        task.add_done_callback(_running.discard)
        return {"accepted": True}

    @app.get("/{path:path}", include_in_schema=False)
    async def console(path: str):
        """The built React app, with client-side routes falling back to index.html."""
        if path.startswith("api/") or "\x00" in path:
            raise HTTPException(404, "Not Found")
        file = (STATIC / path).resolve()
        if path and file.is_file() and file.is_relative_to(STATIC):
            return FileResponse(file)
        if (STATIC / "index.html").is_file():
            return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
        raise HTTPException(404, "The console is not built. Run `npm run build` in web/.")

    return app


_running: set[asyncio.Task] = set()
