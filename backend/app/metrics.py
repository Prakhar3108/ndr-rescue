"""Pilot numbers for the ops head. Definitions are in docs/discovery.md."""

from collections import Counter
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import Conversation, Event, LlmCall, Shipment, WriteIntent

FIXED_NOT_BOOKED = ("address_fixed", "prepaid")


async def compute(session: AsyncSession, source: str | None = None) -> dict:
    query = select(Conversation, Shipment.reason_code, Shipment.brand, Shipment.attempted_at, Shipment.address).join(Shipment, Shipment.id == Conversation.shipment_id)
    if source:
        query = query.where(Conversation.source == source)
    rows = [r for r in (await session.execute(query)).all() if r[0].last_agent_at and r[0].outcome not in ("already_booked", "replaced")]
    convs = [r[0] for r in rows]
    rescued = [c for c in convs if c.outcome == "rescheduled"]
    resolved = [c for c in convs if c.resolved_at]
    cost = sum(c.llm_cost_inr + c.message_cost_inr for c in convs)
    ids = {c.id for c in convs}

    writes = [w for w in (await session.scalars(select(WriteIntent))).all() if w.conversation_id in ids]
    llm_calls = (await session.scalars(select(LlmCall.conversation_id))).all()
    reminders = (await session.scalars(select(Event.conversation_id).where(Event.kind == "REMINDER_SENT"))).all()
    minutes = [(c.resolved_at - c.created_at).total_seconds() / 60 for c in resolved]

    claims = (await session.execute(select(Event.conversation_id, Event.shipment_id).where(Event.kind == "CLAIMED_NO_VISIT"))).all()
    claimed = {shipment_id for conv_id, shipment_id in claims if conv_id in ids}
    cities = {r[0].shipment_id: (r[4] or {}).get("city") or "Unknown" for r in rows}
    by_reason = {}
    for conv, reason, *_ in rows:
        row = by_reason.setdefault(reason, {"contacted": 0, "rescued": 0, "returned": 0, "desk": 0})
        row["contacted"] += 1
        row["rescued"] += conv.outcome == "rescheduled"
        row["returned"] += conv.outcome == "rto"
        row["desk"] += conv.status in ("desk", "human")

    return {
        "ndrs_known": await session.scalar(select(func.count(Shipment.id))),
        "contacted": len(convs),
        "replied": sum(1 for c in convs if c.last_customer_at),
        "resolved": len(resolved),
        "rescued": len(rescued),
        "rescued_pct": _pct(len(rescued), len(convs)),
        "fixed_waiting_for_slot": sum(1 for c in convs if c.outcome in FIXED_NOT_BOOKED),
        "median_minutes_to_resolve": round(median(minutes), 1) if minutes else None,
        "needs_desk": sum(1 for c in convs if c.status == "desk"),
        "with_person": sum(1 for c in convs if c.status == "human"),
        "waiting": sum(1 for c in convs if c.status == "waiting"),
        "outcomes": dict(Counter(c.outcome or "open" for c in convs)),
        "languages": dict(Counter(c.language for c in convs)),
        "by_reason": by_reason,
        "return_reasons": dict(Counter(w.payload.get("reason") or "Not given" for w in writes if w.action == "rto" and w.status == "confirmed")),
        "claimed_no_visit": len(claimed),
        "claimed_no_visit_by_city": dict(Counter(cities[x] for x in claimed).most_common(5)),
        "cost_inr": round(cost, 2),
        "cost_per_rescue_inr": round(cost / len(rescued), 2) if rescued else None,
        "reminders": sum(1 for c in reminders if c in ids),
        "llm_messages": sum(1 for c in llm_calls if c in ids),
        "writes_confirmed": sum(1 for w in writes if w.status == "confirmed"),
        "writes_retried": sum(1 for w in writes if w.status == "confirmed" and w.attempts > 1),
        "writes_pending": sum(1 for w in writes if w.status == "pending"),
    }


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None
