"""The write-back ledger: every confirmed decision reaches the TMS exactly once.

A decision is saved with its own idempotency key before the first request. Retries of that
decision, now or after a restart, reuse the key. A new decision always gets a new key, because
the TMS answers a reused key with the first response even when the shipment has moved on.
"""

import logging
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .clock import Clock
from .db import Conversation, Event, Shipment, WriteIntent, new_id
from .tms.client import TmsClient, TmsRejected, TmsUnavailable

log = logging.getLogger("writeback")


@dataclass
class WriteResult:
    action: str
    status: str  # confirmed | rejected | pending
    code: str | None = None
    state: dict = field(default_factory=dict)  # the shipment as the TMS now reports it
    duplicate: bool = False


def applied(action: str, payload: dict, awb: str, state: dict) -> bool:
    """Does the TMS state really show this write? A 200 alone proves nothing."""
    if state.get("awb") != awb:
        return False
    if action == "reattempt":
        nxt = state.get("next_attempt") or {}
        return (
            state.get("status") == "REATTEMPT_SCHEDULED"
            and nxt.get("date") == payload["date"]
            and nxt.get("slot") == payload["slot"]
        )
    if action == "address":
        addr = state.get("address") or {}
        return all((addr.get(k) or None) == (payload.get(k) or None) for k in ("line1", "landmark", "pincode"))
    if action == "prepaid":
        return str(state.get("payment_mode", "")).upper().startswith("PREPAID")
    if action == "rto":
        return state.get("status") == "RTO_CONFIRMED"
    return state.get("opted_out") is True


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
    ) -> WriteResult:
        """Carry out one confirmed decision. The caller holds the conversation lock."""
        pending = [] if action == "opt_out" else await self._intents(session, shipment.id, status="pending")
        for open_intent in pending:  # an opt-out never waits behind anything
            earlier = await self.settle(session, client, shipment, open_intent)
            if earlier.status == "pending":  # never stack a new write on one we cannot see
                return WriteResult(action, "pending", "EARLIER_WRITE_PENDING")

        done = [i for i in await self._intents(session, shipment.id, status="confirmed") if i.action == action]
        if done and done[-1].payload == payload:
            # Probably a repeat, but something may have changed the shipment since (a return, say): look first
            await session.commit()
            if state := await self._read_back(client, shipment.awb, action, payload):
                return WriteResult(action, "confirmed", state=state, duplicate=True)

        intent_id = new_id()
        intent = WriteIntent(
            id=intent_id,
            conversation_id=conversation.id,
            shipment_id=shipment.id,
            awb=shipment.awb,
            action=action,
            payload=payload,
            idempotency_key=f"ndr-rescue:{shipment.awb}:{action}:{intent_id}",
            actor=actor,
            created_at=self.clock.now(),
        )
        session.add(intent)
        self._event(session, shipment, intent, "WRITE_REQUESTED", {"action": action, **_public(payload)})
        await session.commit()  # saved before the first request, so a crash cannot lose the key
        return await self.settle(session, client, shipment, intent)

    async def settle(
        self, session: AsyncSession, client: TmsClient, shipment: Shipment, intent: WriteIntent
    ) -> WriteResult:
        """Send (or re-send) a saved decision until we know what happened to it."""
        problems: list[str] = []
        state: dict = {}
        try:
            state = await client.write(
                intent.awb, intent.action, intent.payload, intent.idempotency_key,
                on_retry=lambda _n, problem: problems.append(problem),
            )
            if not applied(intent.action, intent.payload, intent.awb, state):
                state = await client.read_back(intent.awb)
                if not applied(intent.action, intent.payload, intent.awb, state):
                    return await self._close(session, shipment, intent, "rejected", problems, "STATE_MISMATCH", state)
        except TmsRejected as exc:
            return await self._close(session, shipment, intent, "rejected", problems, exc.code or str(exc.status), {})
        except TmsUnavailable as exc:
            state = await self._read_back(client, intent.awb, intent.action, intent.payload)
            if not state:
                return await self._still_pending(session, shipment, intent, problems, str(exc))
        return await self._close(session, shipment, intent, "confirmed", problems, None, state)

    async def _read_back(self, client: TmsClient, awb: str, action: str, payload: dict) -> dict:
        """The shipment as the TMS has it, if it shows this write; otherwise nothing."""
        try:
            state = await client.read_back(awb)
        except (TmsRejected, TmsUnavailable):
            return {}
        return state if applied(action, payload, awb, state) else {}

    async def _still_pending(self, session, shipment, intent, problems, error) -> WriteResult:
        first_time = intent.attempts == 0
        intent.attempts += len(problems)
        intent.error = error[:200]
        if first_time:
            self._event(session, shipment, intent, "WRITE_PENDING", {"action": intent.action, "problem": error[:120]})
        await session.commit()
        return WriteResult(intent.action, "pending", "UNKNOWN_OUTCOME")

    async def _close(self, session, shipment, intent, status, problems, code, state) -> WriteResult:
        intent.status, intent.error = status, code
        intent.attempts += len(problems) + 1
        intent.settled_at = self.clock.now()
        if problems:
            self._event(session, shipment, intent, "WRITE_RETRIED",
                        {"action": intent.action, "failures": problems[:10], "attempts": intent.attempts})
        if status == "confirmed":
            self._mirror(shipment, intent, state)
            self._event(session, shipment, intent, "WRITE_CONFIRMED", {"action": intent.action, **_public(intent.payload)})
        else:
            self._event(session, shipment, intent, "WRITE_REJECTED", {"action": intent.action, "code": code})
        await session.commit()
        log.info("write action=%s status=%s code=%s attempts=%d", intent.action, status, code, intent.attempts)
        return WriteResult(intent.action, status, code, state)

    def _mirror(self, shipment: Shipment, intent: WriteIntent, state: dict) -> None:
        if intent.action == "address":
            shipment.address = state.get("address") or {**shipment.address, **intent.payload}
        elif intent.action == "prepaid":
            shipment.payment_mode = state.get("payment_mode") or "PREPAID_PENDING"
        elif intent.action in ("reattempt", "rto"):
            shipment.ndr_open = False

    async def _intents(self, session: AsyncSession, shipment_id: str, status: str) -> list[WriteIntent]:
        query = (
            select(WriteIntent)
            .where(WriteIntent.shipment_id == shipment_id, WriteIntent.status == status)
            .order_by(WriteIntent.created_at)
        )
        return list((await session.scalars(query)).all())

    def _event(self, session, shipment, intent, kind, detail) -> None:
        session.add(Event(shipment_id=shipment.id, conversation_id=intent.conversation_id, kind=kind,
                          detail=detail, actor=intent.actor, created_at=self.clock.now()))


def _public(payload: dict) -> dict:
    return {k: v for k, v in payload.items() if k != "note"}
