"""The customer's side of the WhatsApp-style chat. The unguessable token is the only credential."""

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from ..db import Conversation, Message, Shipment
from .schemas import TextIn

router = APIRouter(prefix="/api/chat", tags=["customer chat"])


async def _conversation(session, token: str) -> Conversation:
    conv = await session.scalar(select(Conversation).where(Conversation.chat_token == token))
    if conv is None:
        raise HTTPException(404, "This chat link is not valid.")
    return conv


@router.get("/{token}")
async def read(token: str, request: Request) -> dict:
    async with request.app.state.sessions() as session:
        conv = await _conversation(session, token)
        ship = await session.get(Shipment, conv.shipment_id)
        rows = (await session.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id))).all()
        return {
            "brand": ship.brand,
            "opted_out": conv.status == "opted_out",
            "messages": [{"id": m.id, "from": "me" if m.sender == "customer" else "them", "human": m.sender == "human",
                          "text": m.text, "at": m.created_at.isoformat()} for m in rows],
        }


@router.post("/{token}/messages")
async def write(token: str, body: TextIn, request: Request) -> dict:
    if not body.text.strip():
        raise HTTPException(422, "Empty message")
    async with request.app.state.sessions() as session:
        conv = await _conversation(session, token)
    said = await request.app.state.agent.handle(conv.id, body.text, body.client_id)
    return {"messages": [{"text": t} for t in said]}
