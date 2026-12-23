"""The write-back ledger: every confirmed decision reaches the TMS exactly once, and only if it still fits.

A decision is saved with its own idempotency key before the first request. Retries of that decision, now or after a
restart, reuse the key. A new decision always gets a new key, because the TMS answers a reused key with the first
response even when the shipment has moved on.

The TMS is shared with desks, brands and couriers, and it has no "only if unchanged" write. So we look at the shipment
first. If it is no longer what the customer was told, the write is held and the customer (or the desk) decides again.
"""

import logging
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .clock import Clock, date_problem, slot_end
from .db import Conversation, Event, Shipment, WriteIntent, new_id
from .tms.client import TmsClient, TmsRejected, TmsUnavailable

log = logging.getLogger("writeback")


@dataclass
class WriteResult:
    action: str
    status: str  # confirmed | rejected (the TMS said no) | held (we did not send it) | pending (outcome unknown)
    code: str | None = None
    state: dict = field(default_factory=dict)  # the shipment as the TMS now reports it
    duplicate: bool = False  # we had already done exactly this


def applied(action: str, payload: dict, awb: str, state: dict) -> bool:
    """Does the TMS state really show this write? A 200 alone proves nothing."""
    if state.get("awb") != awb:
        return False
    if action == "reattempt":
        return booking(state) == slot_of(payload)
    if action == "address":
        addr = state.get("address") or {}
        return all((addr.get(k) or None) == (payload.get(k) or None) for k in ("line1", "landmark", "pincode"))
    if action == "prepaid":
        return str(state.get("payment_mode", "")).upper().startswith("PREPAID")
    if action == "rto":
        return state.get("status") == "RTO_CONFIRMED"
    return state.get("opted_out") is True


def booking(state: dict, now: datetime | None = None) -> dict | None:
    """The delivery the TMS has booked, if any. With `now`, only one that is still ahead."""
    booked = slot_of(state.get("next_attempt")) if state.get("status") == "REATTEMPT_SCHEDULED" else None
    return None if booked and now and slot_end(booked) <= now else booked


def slot_of(d: dict | None) -> dict | None:
    return {"date": d.get("date"), "slot": d.get("slot")} if d else None


def changed_elsewhere(action: str, live: dict, believed: dict, now: datetime) -> str | None:
    """Has somebody else changed the shipment since the customer was last told how it stands?"""
    status = live.get("status")
    if status == "RTO_CONFIRMED":
        return None if action == "rto" or believed.get("returned") else "RETURNED_ELSEWHERE"
    if status == "REATTEMPT_SCHEDULED":
        booked = booking(live, now)
        return "BOOKED_ELSEWHERE" if action in ("reattempt", "rto") and booked and booked != believed.get("booked") else None
    return None if status == "NDR" else "STATUS_CHANGED"  # delivered, lost, or something we have never seen


class Ledger:
    def __init__(self, clock: Clock):
        self.clock = clock

    async def write(
        self,
        session: AsyncSession,
        client: TmsClient,
        shipment: Shipment,
        conversation: Conversation,
        action: str,
        payload: dict,
        actor: str = "agent",
        live: dict | None = None,
        together_with: list[tuple[str, dict]] | None = None,
    ) -> WriteResult:
        """Carry out one confirmed decision. The caller holds the conversation lock.

        `live` is the shipment, if the caller has seen it a moment ago; the answer to one write serves the next.
        `together_with` lists all writes the customer confirmed in the same breath."""
        if action == "opt_out":  # a STOP never waits behind anything, not even a look
            return await self._send(session, client, shipment, await self._save(session, shipment, conversation, action, payload, actor, {}))

        believed = {"returned": conversation.outcome == "rto", "booked": slot_of((conversation.draft or {}).get("booked"))}
        for earlier in await self._intents(session, shipment.id, status="pending"):
            before = await self.settle(session, client, shipment, earlier, replaced=_replaced(earlier, together_with or [(action, payload)]))
            if before.status == "pending":  # never stack a new write on one we cannot see
                return WriteResult(action, "pending", "EARLIER_WRITE_PENDING")
            if before.status == "confirmed" and before.action == "reattempt":  # our own booking is no surprise. Our own
                believed["booked"] = booking(before.state)  # return is: the parcel may be moving, so a person decides
            live = before.state

        time_left = client.time_left()
        if not live:
            await session.commit()  # hold no database connection while we wait
            live = await self._look(client, shipment.awb, time_left())
        if live:
            before = [i for i in await self._intents(session, shipment.id, status="confirmed") if i.action == action]
            repeat = bool(before) and _public(before[-1].payload) == _public(payload)
            if applied(action, payload, shipment.awb, live) and (repeat or action in ("reattempt", "rto") or (action == "prepaid" and live.get("payment_link"))):
                if not repeat:
                    self._event(session, shipment, conversation.id, actor, "WRITE_NOT_NEEDED", {"action": action, **_public(payload)})
                    self.mirror(shipment, live)
                await session.commit()
                return WriteResult(action, "confirmed", state=live, duplicate=repeat)
            if code := changed_elsewhere(action, live, believed, self.clock.now()):
                self._held(session, shipment, conversation.id, actor, action, code, live)
                await session.commit()
                return WriteResult(action, "held", code, live)
        intent = await self._save(session, shipment, conversation, action, payload, actor, believed)
        if not live:  # the TMS cannot be reached at all: never write blind, the background worker looks again
            return await self._still_pending(session, shipment, intent, [], "TMS not reachable")
        return await self._send(session, client, shipment, intent, time_left())

    async def settle(self, session: AsyncSession, client: TmsClient, shipment: Shipment, intent: WriteIntent, replaced: bool = False) -> WriteResult:
        """Finish a saved decision whose outcome we never learned. Time has passed, so look before sending it again."""
        await session.commit()  # hold no database lock while we wait
        live = await self._look(client, intent.awb)
        if not live:
            return await self._still_pending(session, shipment, intent, [], "TMS not reachable")
        if applied(intent.action, intent.payload, intent.awb, live):  # it had arrived after all
            return await self._close(session, shipment, intent, "confirmed", [], None, live)
        code = None
        if intent.action != "opt_out":
            code = "REPLACED" if replaced else changed_elsewhere(intent.action, live, intent.believed or {}, self.clock.now())
            if not code and intent.action == "reattempt" and date_problem(date.fromisoformat(intent.payload["date"]), intent.payload["slot"], self.clock.ist()):
                code = "SLOT_PASSED"
        if code:
            return await self._close(session, shipment, intent, "held", [], code, live)
        return await self._send(session, client, shipment, intent)

    async def _save(self, session, shipment, conversation, action, payload, actor, believed) -> WriteIntent:
        intent_id = new_id()
        intent = WriteIntent(
            id=intent_id,
            conversation_id=conversation.id,
            shipment_id=shipment.id,
            awb=shipment.awb,
            action=action,
            payload=payload,
            believed=believed,
            idempotency_key=f"ndr-rescue:{shipment.awb}:{action}:{intent_id}",
            actor=actor,
            created_at=self.clock.now(),
        )
        session.add(intent)
        self._event(session, shipment, intent.conversation_id, actor, "WRITE_REQUESTED", {"action": action, **_public(payload)})
        await session.commit()  # saved before the first request, so a crash cannot lose the key
        return intent

    async def _send(self, session: AsyncSession, client: TmsClient, shipment: Shipment, intent: WriteIntent, deadline_s: float | None = None) -> WriteResult:
        """Send a saved decision until we know what happened to it."""
        problems: list[str] = []
        try:
            state = await client.write(
                intent.awb, intent.action, intent.payload, intent.idempotency_key,
                on_retry=lambda _n, problem: problems.append(problem), deadline_s=deadline_s,
            )
            if not applied(intent.action, intent.payload, intent.awb, state):
                state = await client.read_back(intent.awb)
                if not applied(intent.action, intent.payload, intent.awb, state):
                    return await self._close(session, shipment, intent, "rejected", problems, "STATE_MISMATCH", state)
        except TmsRejected as exc:
            return await self._close(session, shipment, intent, "rejected", problems, exc.code or str(exc.status), {})
        except TmsUnavailable as exc:
            state = await self._look(client, intent.awb)
            if not applied(intent.action, intent.payload, intent.awb, state):
                return await self._still_pending(session, shipment, intent, problems, str(exc))
        return await self._close(session, shipment, intent, "confirmed", problems, None, state)

    async def _look(self, client: TmsClient, awb: str, deadline_s: float | None = None) -> dict:
        """The shipment as the TMS has it now, or nothing if it cannot be read."""
        try:
            return await (client.shipment(awb, deadline_s=deadline_s) if deadline_s else client.read_back(awb))
        except (TmsRejected, TmsUnavailable):
            return {}

    async def _still_pending(self, session, shipment, intent, problems, error) -> WriteResult:
        first_time = intent.error is None
        intent.attempts += len(problems)
        intent.error = error[:200]
        if first_time:
            self._event(session, shipment, intent.conversation_id, intent.actor, "WRITE_PENDING", {"action": intent.action, "problem": error[:120]})
        await session.commit()
        return WriteResult(intent.action, "pending", "UNKNOWN_OUTCOME")

    async def _close(self, session, shipment, intent, status, problems, code, state) -> WriteResult:
        intent.status, intent.error = status, code
        intent.attempts += len(problems) + (status != "held")
        intent.settled_at = self.clock.now()
        if problems:
            self._event(session, shipment, intent.conversation_id, intent.actor, "WRITE_RETRIED",
                        {"action": intent.action, "failures": problems[:10], "attempts": intent.attempts})
        if status == "confirmed":
            self.mirror(shipment, state)
            self._event(session, shipment, intent.conversation_id, intent.actor, "WRITE_CONFIRMED", {"action": intent.action, **_public(intent.payload)})
        elif status == "held":
            self._held(session, shipment, intent.conversation_id, intent.actor, intent.action, code, state)
        else:
            self._event(session, shipment, intent.conversation_id, intent.actor, "WRITE_REJECTED", {"action": intent.action, "code": code})
        await session.commit()
        log.info("write action=%s status=%s code=%s attempts=%d", intent.action, status, code, intent.attempts)
        return WriteResult(intent.action, status, code, state)

    def _held(self, session, shipment, conversation_id, actor, action, code, live) -> None:
        self.mirror(shipment, live)
        self._event(session, shipment, conversation_id, actor, "WRITE_HELD", {"action": action, "code": code, "status": live.get("status"), **(booking(live) or {})})

    @staticmethod
    def mirror(shipment: Shipment, state: dict) -> None:
        """Keep our copy of the shipment equal to what the TMS reports."""
        shipment.address = state.get("address") or shipment.address
        shipment.payment_mode = state.get("payment_mode") or shipment.payment_mode
        if state.get("status"):
            shipment.tms_status, shipment.ndr_open = state["status"], state["status"] == "NDR"

    async def _intents(self, session: AsyncSession, shipment_id: str, status: str) -> list[WriteIntent]:
        query = (
            select(WriteIntent)
            .where(WriteIntent.shipment_id == shipment_id, WriteIntent.status == status)
            .order_by(WriteIntent.created_at)
        )
        return list((await session.scalars(query)).all())

    def _event(self, session, shipment, conversation_id, actor, kind, detail) -> None:
        session.add(Event(shipment_id=shipment.id, conversation_id=conversation_id, kind=kind, detail=detail, actor=actor, created_at=self.clock.now()))


def _replaced(earlier: WriteIntent, wanted: list[tuple[str, dict]]) -> bool:
    """Has the customer confirmed something else about the same thing since? A slot and a return both say what
    happens to the parcel, so either one replaces the other."""
    about = {"reattempt": "parcel", "rto": "parcel"}
    return any(about.get(a, a) == about.get(earlier.action, earlier.action) and (a, _public(p)) != (earlier.action, _public(earlier.payload)) for a, p in wanted)


def _public(payload: dict) -> dict:
    return {k: v for k, v in payload.items() if k != "note"}
