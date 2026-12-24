"""The public demo: anyone can play the customer and see what happens behind the chat. Only mounted when DEMO_MODE=true.

It works on sandbox shipments only. The chat token is the key to one demo conversation, and to nothing else."""

import itertools
import time
from collections import deque
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from ..agent.service import NotAllowed
from ..db import Conversation, Message, Shipment
from . import views
from .ops import ask_tms
from .schemas import DemoNdr

router = APIRouter(prefix="/api/demo", tags=["public demo"])
STARTS_PER_MINUTE = 12  # all visitors together
# The TMS allows 30 calls a minute per key. Visitors take turns on a few keys of their own, so they never wait for the
# polling of the pilot's feed, and seldom for each other.
VISITOR_KEYS = 4
_starts: deque[float] = deque(maxlen=STARTS_PER_MINUTE)
_turn = itertools.count()


@router.post("/start")
async def start(body: DemoNdr, request: Request) -> dict:
    """Make a failed delivery in the sandbox and open its chat."""
    state = request.app.state
    if len(_starts) == STARTS_PER_MINUTE and time.monotonic() - _starts[0] < 60:
        raise HTTPException(429, "Many people are trying this right now. Please try again in a minute.")
    _starts.append(time.monotonic())
    key = await ask_tms(state.jobs.sandbox_key(f"visitors-{next(_turn) % VISITOR_KEYS}"))
    ndr = await ask_tms(state.clients.get(key).create_test_ndr(body.reason_code, body.language, "Asha Demo"))
    conv, _ = await ask_tms(state.agent.start(ndr["awb"], key, source="demo"))
    return {"chat_token": conv.chat_token, "shipment_id": conv.shipment_id, "awb": ndr["awb"]}


async def _demo(session, token: str) -> tuple[Conversation, Shipment]:
    conv = await session.scalar(select(Conversation).where(Conversation.chat_token == token, Conversation.source == "demo"))
    if conv is None:
        raise HTTPException(404, "This demo chat does not exist.")
    return conv, await session.get(Shipment, conv.shipment_id)


@router.get("/{token}")
async def behind(token: str, request: Request) -> dict:
    """What happened behind the chat: our own record."""
    async with request.app.state.sessions() as session:
        conv, ship = await _demo(session, token)
        messages = (await session.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id))).all()
        return {"awb": ship.awb, "shipment_id": ship.id, "status": conv.status, "stage": conv.stage, "language": conv.language, "outcome": conv.outcome, "reminded": conv.reminded_at is not None,
                "booked": bool(conv.slot_over_at), "armed": ship.awb in request.app.state.drill.armed,
                "english": {m.id: m.english for m in messages if m.english}, **await views.record(session, ship, messages)}


@router.get("/{token}/tms")
async def tms(token: str, request: Request) -> dict:
    """What the TMS itself says about this shipment."""
    state = request.app.state
    async with state.sessions() as session:
        conv, ship = await _demo(session, token)
    return await ask_tms(state.clients.get(state.agent.vault.open(conv.tms_key_enc)).shipment(ship.awb))


@router.post("/{token}/{what}")
async def make_it_happen(token: str, what: Literal["lose-answer", "silence", "after-slot"], request: Request) -> dict:
    state = request.app.state
    async with state.sessions() as session:
        conv, ship = await _demo(session, token)
    try:
        if what == "lose-answer":
            state.drill.armed ^= {ship.awb}  # a switch: on, or off again
        elif what == "silence":
            await state.agent.demo_silence(conv.id)
        else:
            await ask_tms(state.agent.demo_after_slot(conv.id))
    except NotAllowed as exc:
        raise HTTPException(422, str(exc)) from None
    return {"ok": True}
