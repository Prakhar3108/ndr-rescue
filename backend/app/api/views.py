"""What the console and the public demo both show about one shipment."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import Event, Message, Shipment, WriteIntent


async def record(session: AsyncSession, ship: Shipment, messages: list[Message]) -> dict:
    events = (await session.scalars(select(Event).where(Event.shipment_id == ship.id).order_by(Event.created_at, Event.id))).all()
    writes = (await session.scalars(select(WriteIntent).where(WriteIntent.shipment_id == ship.id).order_by(WriteIntent.created_at))).all()
    return {
        "timeline": [{"id": e.id, "kind": e.kind, "detail": e.detail, "actor": e.actor, "at": e.created_at.isoformat()} for e in events],
        "writes": [{"action": w.action, "payload": w.payload, "status": w.status, "attempts": w.attempts, "error": w.error, "actor": w.actor,
                    "key": w.idempotency_key, "at": w.created_at.isoformat(), "why": why(w, messages)} for w in writes],
    }


def why(write: WriteIntent, messages: list[Message]) -> dict | None:
    """The three messages behind a write: what the customer asked for, what we read back, and what they answered."""
    if write.actor != "agent":
        return None
    said = [m for m in messages if m.conversation_id == write.conversation_id and m.created_at <= write.created_at]
    answer = next((i for i in reversed(range(len(said))) if said[i].sender == "customer"), None)
    if answer is None:
        return None
    read_back = next((i for i in reversed(range(answer)) if said[i].sender != "customer"), None)
    asked = next((i for i in reversed(range(read_back or 0)) if said[i].sender == "customer"), None)
    return {"asked": said[asked].text if asked is not None else None, "read_back": said[read_back].text if read_back is not None else None,
            "english": said[read_back].english if read_back is not None else None, "answer": said[answer].text}
