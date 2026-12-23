"""The ops console API. Everything here needs a signed-in desk agent."""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import case, func, or_, select

from .. import metrics
from ..agent.service import NotAllowed, NotFound
from ..brands import BrandSettings, brand_settings, save_brand_settings
from ..db import BrandConfig, Conversation, Event, LlmCall, Message, Shipment, WriteIntent
from ..security import check_password, desk_user, make_token
from ..tms.client import TmsError
from .schemas import DemoNdr, DeskWrite, Login, Note, Outreach, TextIn

public = APIRouter(prefix="/api", tags=["login"])
router = APIRouter(prefix="/api", tags=["ops console"], dependencies=[Depends(desk_user)])
EVAL_REPORT = Path(__file__).resolve().parents[2] / "evals" / "report.json"


@public.get("/login-info")
async def login_info(request: Request) -> dict:
    s = request.app.state.settings
    return {"demo_password": s.ops_password if s.demo_mode else None}


@public.post("/login")
async def login(body: Login, request: Request) -> dict:
    s = request.app.state.settings
    if not check_password(body.password, s.ops_password):
        raise HTTPException(401, "Wrong password")
    return {"token": make_token(body.name.strip(), s.app_secret), "name": body.name.strip()}


# Live list

@router.get("/shipments")
async def shipments(request: Request, state: str = "", reason: str = "", language: str = "", brand: str = "",
                    source: str = "", q: str = "", page: int = 1, per_page: int = 40) -> dict:
    query = select(Shipment, Conversation).outerjoin(Conversation, Conversation.id == Shipment.conversation_id)
    if state == "new":
        query = query.where(Conversation.id.is_(None), Shipment.ndr_open)
    elif state in ("rescheduled", "rto"):
        query = query.where(Conversation.outcome == state)
    elif state:
        query = query.where(Conversation.status == state)
    if reason:
        query = query.where(Shipment.reason_code == reason)
    if language:
        query = query.where(Conversation.language == language)
    if brand:
        query = query.where(Shipment.brand == brand)
    if source:
        query = query.where(Conversation.source == source)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Shipment.awb.ilike(like), Shipment.customer_name.ilike(like)))
    per_page = min(max(per_page, 1), 100)
    order = [Conversation.updated_at.desc().nulls_last(), Shipment.attempted_at.desc()]
    if state == "desk":  # couriers return a parcel after two or three tries, and a call is worth most on a valuable order
        order = [case((Shipment.attempt_no >= 2, 0), else_=1), Shipment.cod_amount.desc(), Shipment.attempted_at]
    async with request.app.state.sessions() as session:
        total = await session.scalar(query.with_only_columns(func.count(Shipment.id)))
        rows = (await session.execute(
            query.order_by(*order).offset((max(page, 1) - 1) * per_page).limit(per_page))).all()
        return {"total": total, "page": page, "per_page": per_page, "rows": [_row(s, c) for s, c in rows]}


@router.get("/shipments/{shipment_id}")
async def shipment(shipment_id: str, request: Request) -> dict:
    async with request.app.state.sessions() as session:
        ship = await session.get(Shipment, shipment_id)
        if ship is None:
            raise HTTPException(404, "No such shipment")
        conv = await session.get(Conversation, ship.conversation_id) if ship.conversation_id else None
        events = (await session.scalars(select(Event).where(Event.shipment_id == ship.id).order_by(Event.created_at, Event.id))).all()
        writes = (await session.scalars(select(WriteIntent).where(WriteIntent.shipment_id == ship.id).order_by(WriteIntent.created_at))).all()
        messages, llm = [], []
        if conv:
            messages = (await session.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id))).all()
            llm = (await session.scalars(select(LlmCall).where(LlmCall.conversation_id == conv.id).order_by(LlmCall.id))).all()
        return {
            **_row(ship, conv),
            "remark": ship.courier_remark, "payment_mode": ship.payment_mode, "address": ship.address,
            "items": ship.items, "phone": ship.phone_masked, "chat_token": conv.chat_token if conv else None,
            "booked": (conv.draft or {}).get("booked") if conv else None,
            "cost_inr": round(conv.llm_cost_inr + conv.message_cost_inr, 4) if conv else 0,
            "messages": [{"id": m.id, "sender": m.sender, "author": m.author, "text": m.text, "at": m.created_at.isoformat()} for m in messages],
            "timeline": [{"id": e.id, "kind": e.kind, "detail": e.detail, "actor": e.actor, "at": e.created_at.isoformat()} for e in events],
            "writes": [{"action": w.action, "payload": w.payload, "status": w.status, "attempts": w.attempts, "error": w.error,
                        "actor": w.actor, "key": w.idempotency_key, "at": w.created_at.isoformat()} for w in writes],
            "llm_calls": [{"model": c.model, "sent": c.masked_input, "got": c.output, "ok": c.ok, "cost_inr": c.cost_inr,
                           "ms": c.latency_ms, "at": c.created_at.isoformat()} for c in llm],
        }


@router.get("/shipments/{shipment_id}/tms")
async def tms_view(shipment_id: str, request: Request) -> dict:
    """What the TMS says right now, for a side-by-side check."""
    state = request.app.state
    async with state.sessions() as session:
        ship = await session.get(Shipment, shipment_id)
        conv = await session.get(Conversation, ship.conversation_id) if ship and ship.conversation_id else None
    if ship is None:
        raise HTTPException(404, "No such shipment")
    key = state.agent.vault.open(conv.tms_key_enc) if conv else state.settings.tms_api_key
    return await _tms(state.clients.get(key).shipment(ship.awb))


@router.post("/shipments/{shipment_id}/contact")
async def contact(shipment_id: str, request: Request) -> dict:
    state = request.app.state
    async with state.sessions() as session:
        ship = await session.get(Shipment, shipment_id)
    if ship is None:
        raise HTTPException(404, "No such shipment")
    conv, _ = await _tms(state.agent.start(ship.awb, state.settings.tms_api_key))
    return {"conversation_id": conv.id}


@router.post("/outreach")
async def outreach(body: Outreach, request: Request) -> dict:
    return {"contacted": await _tms(request.app.state.jobs.contact_next(body.limit, manual=True))}


@router.post("/shipments/{shipment_id}/notes")
async def add_note(shipment_id: str, body: Note, request: Request, who: str = Depends(desk_user)) -> dict:
    """For colleagues only: the customer never sees it."""
    async with request.app.state.sessions() as session:
        ship = await session.get(Shipment, shipment_id)
        if ship is None:
            raise HTTPException(404, "No such shipment")
        session.add(Event(shipment_id=ship.id, conversation_id=ship.conversation_id, kind="NOTE", actor=who,
                          detail={"text": body.text}, created_at=request.app.state.clock.now()))
        await session.commit()
    return {"ok": True}


@router.get("/conversations/{conversation_id}/quick-replies")
async def quick_replies(conversation_id: str, request: Request) -> list[dict]:
    return await request.app.state.agent.quick_replies(conversation_id)


# Takeover

@router.post("/conversations/{conversation_id}/takeover")
async def takeover(conversation_id: str, request: Request, who: str = Depends(desk_user)) -> dict:
    return await _desk(request.app.state.agent.take_over(conversation_id, who))


@router.post("/conversations/{conversation_id}/release")
async def release(conversation_id: str, request: Request, who: str = Depends(desk_user)) -> dict:
    return await _desk(request.app.state.agent.release(conversation_id, who))


@router.post("/conversations/{conversation_id}/messages")
async def human_message(conversation_id: str, body: TextIn, request: Request, who: str = Depends(desk_user)) -> dict:
    if not body.text.strip():
        raise HTTPException(422, "Empty message")
    return await _desk(request.app.state.agent.human_message(conversation_id, who, body.text))


@router.post("/conversations/{conversation_id}/write")
async def desk_write(conversation_id: str, body: DeskWrite, request: Request, who: str = Depends(desk_user)) -> dict:
    try:
        payload = body.payload()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    try:
        r = await _tms(request.app.state.agent.desk_write(conversation_id, who, body.action, payload))
    except NotAllowed as exc:
        raise HTTPException(422, str(exc)) from None
    return {"status": r.status, "code": r.code, "duplicate": r.duplicate}


# Numbers, brands, demo

@router.get("/metrics")
async def get_metrics(request: Request, source: str = "") -> dict:
    async with request.app.state.sessions() as session:
        return await metrics.compute(session, source or None)


@router.get("/evaluation")
async def evaluation_report() -> dict:
    return json.loads(EVAL_REPORT.read_text(encoding="utf-8")) if EVAL_REPORT.exists() else {}


@router.get("/brands")
async def brands(request: Request) -> list[dict]:
    async with request.app.state.sessions() as session:
        names = set((await session.scalars(select(Shipment.brand).distinct())).all()) | set((await session.scalars(select(BrandConfig.brand))).all())
        return [{"brand": b, **(await brand_settings(session, b)).model_dump()} for b in sorted(names)]


@router.put("/brands/{brand}")
async def update_brand(brand: str, body: BrandSettings, request: Request, who: str = Depends(desk_user)) -> dict:
    async with request.app.state.sessions() as session:
        await save_brand_settings(session, brand, body, who, request.app.state.clock.now())
    return {"brand": brand, **body.model_dump()}


@router.post("/demo/ndr")
async def demo_ndr(body: DemoNdr, request: Request) -> dict:
    """Create a fresh NDR in the sandbox and open its chat, to try the agent as a customer."""
    state = request.app.state
    if not state.settings.tms_api_key:
        raise HTTPException(503, "TMS_API_KEY is not set")
    ndr = await _tms(state.clients.get(state.settings.tms_api_key).create_test_ndr(body.reason_code, body.language, body.customer_name))
    conv, _ = await _tms(state.agent.start(ndr["awb"], state.settings.tms_api_key, source="demo"))
    return {"chat_token": conv.chat_token, "shipment_id": conv.shipment_id, "awb": ndr["awb"]}


def _row(s: Shipment, c: Conversation | None) -> dict:
    return {
        "id": s.id, "awb": s.awb, "brand": s.brand, "reason": s.reason_code, "customer": s.customer_name, "city": (s.address or {}).get("city"),
        "cod_amount": s.cod_amount, "attempt_no": s.attempt_no, "attempted_at": s.attempted_at.isoformat(), "conversation_id": c.id if c else None,
        "status": c.status if c else ("new" if s.ndr_open else "closed"), "outcome": c.outcome if c else None, "stage": c.stage if c else None,
        "language": c.language if c else s.preferred_language, "desk_reason": c.desk_reason if c else None, "assigned_to": c.assigned_to if c else None,
        "source": c.source if c else "pilot", "updated_at": (c.updated_at if c else s.created_at).isoformat(),
        "waiting_since": c.last_customer_at.isoformat() if c and c.last_customer_at else None,
    }


async def _desk(call) -> dict:
    try:
        await call
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except NotAllowed as exc:
        raise HTTPException(422, str(exc)) from None
    return {"ok": True}


async def _tms(call):
    try:
        return await call
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except TmsError as exc:
        raise HTTPException(503, f"The TMS did not answer properly: {exc}") from None
