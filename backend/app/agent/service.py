"""Runs conversations: opens them, handles each message, reminds, hands over, and lets people take over."""

import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from weakref import WeakValueDictionary

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..brands import BrandSettings, brand_settings
from ..clock import Clock, date_problem, slot_end
from ..db import Conversation, Event, Message, OptOut, Shipment, WriteIntent, new_id
from ..nlu.address import city_for
from ..nlu.language import opening_language
from ..nlu.text import storable
from ..pii import hash_phone, mask_phone
from ..security import Vault
from ..tms.client import TmsClient, TmsClients, TmsError, tenant_of
from ..writeback import Ledger, WriteResult, booking, slot_of
from .policy import NO_REPLY, OPENING_STAGE, Decision, Facts, Say, _next, _when, after_writes, opening_draft
from .speak import promise_in, speak

log = logging.getLogger("agent")
OPEN_STATUSES = ("waiting", "desk", "human")
FINISHED_STAGES = ("booked", "closed")
QUICK_REPLIES = (  # what the desk agent sees -> the template that is sent
    ("Ask for day and time", "ask_when"), ("Ask for the address", "ask_address"), ("Ask for a landmark", "ask_landmark"),
    ("Deliver or return?", "ask_choice"), ("Say sorry", "apology"), ("Say what the order is", "info_order"), ("Say who we are", "info_who"),
)


class NotFound(Exception):
    pass


class NotAllowed(Exception):
    """A person tried something our rules forbid. The message is shown to them."""


@dataclass
class TurnContext:
    session: AsyncSession
    conversation: Conversation
    shipment: Shipment
    client: TmsClient
    clients: TmsClients
    ledger: Ledger
    clock: Clock
    brand: BrandSettings
    llm: object | None = None
    heard: int | None = None  # the customer's message that this turn answers
    said: list[str] = field(default_factory=list)

    def facts(self) -> Facts:
        s = self.shipment
        return Facts(s.reason_code, s.courier_remark, s.address, self.clock.ist(), tuple(self.brand.allowed_actions))

    def event(self, kind: str, detail: dict | None = None, actor: str = "agent") -> None:
        self.session.add(Event(shipment_id=self.shipment.id, conversation_id=self.conversation.id, kind=kind,
                               detail=detail or {}, actor=actor, created_at=self.clock.now()))

    def send(self, text: str, sender: str = "agent", author: str | None = None, english: str | None = None) -> None:
        now = self.clock.now()
        self.session.add(Message(conversation_id=self.conversation.id, sender=sender, author=author, text=text, english=english, created_at=now))
        self.conversation.last_agent_at = now
        self.said.append(text)

    def say(self, items: list[Say]) -> None:
        if items:
            lang, order = self.conversation.language, _order_facts(self.shipment)
            self.send(speak(items, lang, order), english=speak(items, "en", order) if lang != "en" else None)

    def apply(self, d: Decision) -> None:
        """Store a decision and speak it."""
        conv, now = self.conversation, self.clock.now()
        if d.status == "desk" and conv.status != "desk":
            self.event("HANDED_TO_DESK", {"reason": d.desk_reason})
        if d.status == "opted_out" and conv.status != "opted_out":
            self.event("OPTED_OUT", {}, actor="customer")
        if d.outcome and d.outcome != conv.outcome:
            self.event("OUTCOME", {"outcome": d.outcome})
        conv.stage, conv.draft, conv.status = d.stage, d.draft, d.status
        conv.outcome, conv.desk_reason = d.outcome, d.desk_reason
        conv.updated_at, conv.slot_over_at = now, _slot_over(conv)
        if d.status in ("done", "opted_out") or d.stage in FINISHED_STAGES:
            conv.resolved_at = conv.resolved_at or now
        else:
            conv.resolved_at = None
        self.say(d.say)


def _load_graph():
    from .graph import build_graph

    return build_graph()


class AgentService:
    def __init__(self, settings, sessions: async_sessionmaker, clients: TmsClients, clock: Clock, llm=None):
        self.settings, self.sessions, self.clients, self.clock, self.llm = settings, sessions, clients, clock, llm
        self.ledger, self.vault, self.graph = Ledger(clock), Vault(settings.app_secret), None
        self._locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def load_graph(self):
        if self.graph is None:
            self.graph = await asyncio.to_thread(_load_graph)
        return self.graph

    async def warm_up(self) -> None:
        """LangGraph and the OpenAI client are more than half of our loading time. They load in the background, so a host
        that was asleep answers its first visitor sooner. A message that comes even earlier waits for them."""
        await self.load_graph()
        if self.llm:
            await self.llm.load()

    def lock(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = self._locks[key] = asyncio.Lock()
        return lock

    # Opening

    async def start(self, awb: str, api_key: str, source: str = "pilot", background: bool = False) -> tuple[Conversation, list[str]]:
        """Open (or return the already open) conversation for a shipment's NDR."""
        lock = self.lock(f"start:{tenant_of(api_key)}:{awb}")
        async with lock:
            client = self.clients.get(api_key)
            ndr, state = await asyncio.gather(client.ndr(awb, background), client.shipment(awb, background))  # always the live state
            if ndr is None:
                raise NotFound(f"No NDR for {awb}")
            async with self.sessions() as session:
                ship = await self.upsert_shipment(session, client.tenant, ndr, state)
                existing = await self._latest_conversation(session, ship.id)
                if existing and existing.status in OPEN_STATUSES:
                    if source != "eval" or existing.last_customer_at is None:
                        return existing, await self._agent_texts(session, existing.id)
                    existing.status, existing.outcome = "done", existing.outcome or "replaced"
                return await self._open(session, client, ship, state, api_key, source)

    async def _open(self, session, client, ship, state, api_key, source) -> tuple[Conversation, list[str]]:
        now = self.clock.now()
        conv = Conversation(
            shipment_id=ship.id, source=source, tms_key_enc=self.vault.seal(api_key), created_at=now, updated_at=now,
            language=opening_language(ship.preferred_language, ship.address.get("city")),
            stage=OPENING_STAGE.get(ship.reason_code, "when"), draft=opening_draft(ship.reason_code))
        session.add(conv)
        await session.flush()
        ship.conversation_id = conv.id
        ctx = await self._context(session, conv, ship, client)
        conv.language = ctx.brand.speaks(conv.language)

        if state.get("opted_out") or await session.get(OptOut, self._opt_out_scope(conv, ship)):
            conv.status, conv.stage, conv.outcome, conv.resolved_at = "opted_out", "closed", "opted_out", now
            ctx.event("NOT_CONTACTED", {"why": "Customer said STOP earlier"})
        elif state.get("status") == "RTO_CONFIRMED":
            conv.status, conv.stage, conv.outcome, conv.resolved_at = "done", "closed", "rto", now
            ctx.event("NOT_CONTACTED", {"why": "Return already confirmed in the TMS"})
        else:
            booked = booking(state, now)
            if booked:
                conv.stage, conv.status = "booked", "done"
                conv.draft = {**conv.draft, "booked": booked, "day": booked["date"], "slot": booked["slot"], "addr": False}
                conv.outcome, conv.resolved_at, conv.slot_over_at = "already_booked", now, _slot_over(conv)
            ctx.send(self._opening_text(ctx, booked, conv.language), english=self._opening_text(ctx, booked, "en") if conv.language != "en" else None)
            conv.message_cost_inr += self.settings.whatsapp_template_inr
            ctx.event("CONVERSATION_STARTED", {"language": conv.language, "reason": ship.reason_code})
        await session.commit()
        return conv, ctx.said

    def _opening_text(self, ctx: TurnContext, booked: dict | None, lang: str) -> str:
        order = _order_facts(ctx.shipment)
        reason = ctx.shipment.reason_code if ctx.shipment.reason_code in OPENING_STAGE else "CUSTOMER_NOT_REACHABLE"
        body = Say("open_ALREADY_BOOKED", _when(booked)) if booked else Say(f"open_{reason}")
        first = speak([Say(f"greet_{ctx.brand.tone}")], lang, order) + " " + speak([body], lang, order)
        hints = [Say("stop_hint")] if ctx.shipment.preferred_language else [Say("language_hint"), Say("stop_hint")]
        return first + "\n\n" + " ".join(speak([h], lang, order) for h in hints)

    # Messages

    async def handle(self, conversation_id: str, text: str, client_id: str | None = None) -> list[str]:
        """One customer message in, the agent's replies out, once all TMS work is finished."""
        lock = self.lock(conversation_id)
        async with lock, self.sessions() as session:
            conv = await session.get(Conversation, conversation_id)
            if conv is None:
                raise NotFound("No such conversation")
            text = storable(text)[:2000]
            now = self.clock.now()
            heard = Message(conversation_id=conv.id, sender="customer", text=text, client_id=client_id, created_at=now)
            session.add(heard)
            conv.last_customer_at = conv.updated_at = now
            try:
                await session.commit()
            except IntegrityError:  # the channel delivered the same message twice
                return []
            ship = await session.get(Shipment, conv.shipment_id)
            ctx = await self._context(session, conv, ship)
            ctx.heard = heard.id
            ctx.event("CUSTOMER_REPLIED", {}, actor="customer")
            try:
                await (await self.load_graph()).ainvoke({"ctx": ctx, "text": text})
            except Exception:  # whatever went wrong, the customer must not be left hanging
                log.exception("turn failed")
                await session.rollback()
                await session.refresh(conv)
                await session.refresh(ship)
                ctx.said.clear()
                if conv.status in ("waiting", "done"):
                    ctx.apply(Decision([Say("desk")], [], conv.stage, dict(conv.draft), "desk", conv.outcome, "Something went wrong on our side"))
            if conv.status == "opted_out":
                await self._remember_opt_out(session, conv, ship)
            await session.commit()
            return ctx.said

    # Clockwork, called by the scheduler

    async def remind_and_hand_over(self) -> tuple[int, int]:
        """One reminder after silence, then the desk. Never a second reminder."""
        now = self.clock.now()
        s = self.settings
        reminder_due = now - timedelta(minutes=s.reminder_after_min)
        handoff_due = now - timedelta(minutes=s.handoff_after_min)
        async with self.sessions() as session:
            rows = (await session.execute(
                select(Conversation.id, Conversation.reminded_at).where(
                    Conversation.status == "waiting", Conversation.last_agent_at <= max(reminder_due, handoff_due)))).all()
        reminded = handed = 0
        for conv_id, was_reminded in rows:
            try:
                if was_reminded:
                    handed += await self._quiet_step(conv_id, handoff_due, self._hand_over)
                else:
                    reminded += await self._quiet_step(conv_id, reminder_due, self._remind)
            except Exception:  # one bad conversation must not hold up the rest
                log.exception("reminder failed conversation=%s", conv_id)
        return reminded, handed

    async def _quiet_step(self, conv_id: str, due: datetime, step) -> int:
        lock = self.lock(conv_id)
        async with lock, self.sessions() as session:
            conv = await session.get(Conversation, conv_id)
            if conv.status != "waiting" or conv.last_agent_at > due:  # something happened meanwhile
                return 0
            ctx = await self._context(session, conv, await session.get(Shipment, conv.shipment_id))
            done = step(ctx)
            await session.commit()
            return int(done)

    def _remind(self, ctx: TurnContext, any_hour: bool = False) -> bool:
        if not (any_hour or ctx.brand.in_contact_hours(self.clock.ist())):
            return False
        conv = ctx.conversation
        question = _next(dict(conv.draft), ctx.facts(), [], ask=conv.stage if conv.stage in ("choice", "payment") else None)
        if question.status != "waiting":  # the desk must decide this one
            return self._hand_over(ctx, question.desk_reason or NO_REPLY)
        conv.stage, conv.draft = question.stage, question.draft  # wait for the answer to what we now ask
        ctx.say([Say("reminder"), *question.say])
        conv.reminded_at, conv.updated_at = self.clock.now(), self.clock.now()
        conv.message_cost_inr += self.settings.whatsapp_template_inr
        ctx.event("REMINDER_SENT")
        return True

    def _hand_over(self, ctx: TurnContext, reason: str = NO_REPLY) -> bool:
        conv = ctx.conversation
        conv.status, conv.desk_reason, conv.updated_at = "desk", reason, self.clock.now()
        ctx.event("HANDED_TO_DESK", {"reason": reason})
        return True

    async def ask_if_arrived(self) -> int:
        """Once a booked slot is over, ask the customer whether the parcel came. The TMS has no delivery event, so
        nobody else can tell us. One question, never a reminder about it."""
        due = self.clock.now() - timedelta(hours=self.settings.arrival_check_after_h)
        async with self.sessions() as session:
            ids = (await session.scalars(select(Conversation.id).where(Conversation.slot_over_at <= due, Conversation.status == "done").limit(20))).all()
        asked = 0
        for conv_id in ids:
            try:
                asked += await self._ask_arrival(conv_id)
            except Exception:  # one bad conversation must not hold up the rest
                log.exception("arrival question failed conversation=%s", conv_id)
        return asked

    async def _ask_arrival(self, conv_id: str, any_hour: bool = False) -> bool:
        lock = self.lock(conv_id)
        async with lock, self.sessions() as session:
            conv = await session.get(Conversation, conv_id)
            if not (conv.slot_over_at and conv.status == "done" and conv.stage == "booked"):  # something happened meanwhile
                return False
            ctx = await self._context(session, conv, await session.get(Shipment, conv.shipment_id))
            if not (any_hour or ctx.brand.in_contact_hours(self.clock.ist())):
                return False  # tomorrow morning is early enough
            await session.commit()  # hold no database connection while we ask the TMS
            live = await ctx.client.shipment(ctx.shipment.awb, background=not any_hour)
            conv.slot_over_at = None
            Ledger.mirror(ctx.shipment, live)
            ask = ctx.brand.ask_if_arrived and booking(live) == conv.draft["booked"]  # otherwise it was moved, returned or failed again
            if ask:
                conv.stage, conv.draft = "arrival", {**conv.draft, "asked_arrival": conv.draft["booked"]}
                ctx.say([Say("ask_arrived")])
                conv.message_cost_inr += self.settings.whatsapp_template_inr
                conv.updated_at = self.clock.now()
                ctx.event("ARRIVAL_ASKED", conv.draft["booked"])
            await session.commit()
            return ask

    # The public demo only: nobody should have to wait an hour to see what silence does

    async def demo_silence(self, conv_id: str) -> None:
        """Let an hour pass without an answer in this one conversation."""
        lock = self.lock(conv_id)
        async with lock, self.sessions() as session:
            conv = await session.get(Conversation, conv_id)
            if conv.source != "demo" or conv.status != "waiting":
                raise NotAllowed("The assistant is not waiting for an answer right now.")
            ctx = await self._context(session, conv, await session.get(Shipment, conv.shipment_id))
            if conv.reminded_at:
                self._hand_over(ctx)
            else:
                self._remind(ctx, any_hour=True)
            await session.commit()

    async def demo_after_slot(self, conv_id: str) -> None:
        """Jump to the time after the booked slot."""
        async with self.sessions() as session:
            conv = await session.get(Conversation, conv_id)
        if conv.source != "demo" or not await self._ask_arrival(conv_id, any_hour=True):
            raise NotAllowed("Book a delivery first. Then this shows what happens after the slot.")

    async def settle_pending(self) -> int:
        """Retry writes whose outcome we never learned, with the same key, and tell the customer."""
        async with self.sessions() as session:
            rows = (await session.execute(
                select(WriteIntent.id, WriteIntent.conversation_id).where(WriteIntent.status == "pending")
                .order_by(WriteIntent.created_at).limit(20))).all()
        settled = 0
        for intent_id, conv_id in rows:
            try:
                settled += await self._settle_one(intent_id, conv_id)
            except Exception:  # one bad write must not hold up the rest
                log.exception("settling failed intent=%s", intent_id)
        return settled

    async def _settle_one(self, intent_id: str, conv_id: str) -> int:
        lock = self.lock(conv_id)
        async with lock, self.sessions() as session:
            intent = await session.get(WriteIntent, intent_id)
            conv = await session.get(Conversation, conv_id)
            ship = await session.get(Shipment, intent.shipment_id)
            if intent.status != "pending":
                return 0
            ctx = await self._context(session, conv, ship)
            result = await self.ledger.settle(session, ctx.client, ship, intent)
            if result.status == "pending":
                return 0
            if conv.status != "opted_out" and intent.action != "opt_out":
                draft = dict(conv.draft)
                if intent.action == "reattempt":
                    draft.update(day=intent.payload["date"], slot=intent.payload["slot"])
                draft.setdefault("done", [])
                after = after_writes(Decision([], [], conv.stage, draft, "waiting", conv.outcome), [result], ctx.facts())
                if conv.status == "human":
                    after.status = "human"
                ctx.apply(after)
            await session.commit()
            return 1

    # Desk actions

    async def take_over(self, conversation_id: str, who: str) -> None:
        async with self._desk_turn(conversation_id) as ctx:
            conv = ctx.conversation
            if conv.status == "opted_out":
                raise NotAllowed("This customer said STOP. Nobody may message them again.")
            conv.status, conv.assigned_to, conv.updated_at = "human", who, self.clock.now()
            ctx.event("TAKEN_OVER", {}, actor=who)

    async def release(self, conversation_id: str, who: str) -> None:
        async with self._desk_turn(conversation_id) as ctx:
            conv = ctx.conversation
            if conv.status != "human":
                raise NotAllowed("This conversation is not taken over.")
            now = self.clock.now()
            conv.status = "done" if conv.stage in FINISHED_STAGES else "waiting"
            if conv.status == "done":
                conv.resolved_at = conv.resolved_at or now
            conv.assigned_to, conv.desk_reason, conv.last_agent_at, conv.updated_at = None, None, now, now
            ctx.event("RELEASED", {}, actor=who)

    async def human_message(self, conversation_id: str, who: str, text: str) -> None:
        async with self._desk_turn(conversation_id) as ctx:
            if ctx.conversation.status != "human":
                raise NotAllowed("Take over the conversation before writing.")
            text = storable(text)[:2000]
            if word := promise_in(text):
                raise NotAllowed(f"This reads like a promise (“{word}”). Brands bill us for refunds, discounts and free delivery, so it was not sent.")
            ctx.send(text, sender="human", author=who)
            ctx.conversation.updated_at = self.clock.now()

    async def quick_replies(self, conversation_id: str) -> list[dict]:
        """Approved sentences in the customer's language, for a desk agent who may not write it."""
        async with self._desk_turn(conversation_id) as ctx:
            lang, order = ctx.conversation.language, _order_facts(ctx.shipment)
            days = [d for i in range(4) if date_problem(d := self.clock.ist().date() + timedelta(days=i), None, self.clock.ist()) is None]
            return [{"label": label, "text": speak([Say(key, {"days": days} if key == "ask_when" else {})], lang, order)} for label, key in QUICK_REPLIES]

    async def desk_write(self, conversation_id: str, who: str, action: str, payload: dict) -> WriteResult:
        """A person books, corrects or returns. Same ledger, same checks, and the customer is told."""
        async with self._desk_turn(conversation_id) as ctx:
            conv, d = ctx.conversation, dict(ctx.conversation.draft)
            person_in_charge = conv.status == "human"
            if conv.status == "opted_out":
                raise NotAllowed("This customer said STOP. The TMS does not accept changes for them.")
            if action == "reattempt":
                day = date.fromisoformat(payload["date"])
                if problem := date_problem(day, payload["slot"], self.clock.ist()):
                    raise NotAllowed({"sunday": "No deliveries on Sunday.", "too_far": "Only today to 3 days ahead.",
                                      "past": "That date has passed.", "slot_over": "That slot is already over today."}[problem])
                payload = {**payload, "note": f"Booked by the NDR desk ({who})"}
                d.update(day=payload["date"], slot=payload["slot"])
            elif action == "address":
                pin = await self.clients.pincode(ctx.client.api_key, payload["pincode"])
                if not pin.get("serviceable"):
                    raise NotAllowed(f"We do not deliver to {payload['pincode']}.")
                payload = {**payload, "city": city_for(payload["pincode"], None, ctx.shipment.address.get("city"))}
                d.update({k: payload.get(k) for k in ("line1", "landmark", "pincode", "city")})
            elif action == "rto":
                d["rto"] = True
            d.setdefault("done", [])
            result = await self.ledger.write(ctx.session, ctx.client, ctx.shipment, conv, action, payload, actor=who)
            if result.status == "held":
                raise NotAllowed(await self._learn(ctx, result.state))
            # The same booking again is no news, unless this conversation had given it up ("it did not come")
            known = result.duplicate and (action != "reattempt" or slot_of(conv.draft.get("booked")) == slot_of(payload))
            if result.status == "confirmed" and not known:
                after = after_writes(Decision([], [], conv.stage, d, "waiting", conv.outcome), [result], ctx.facts())
                after.say = after.say[:1]  # tell the customer what was done; the person asks the rest
                result.duplicate = False
                if after.status == "waiting" or person_in_charge:
                    after.status = conv.status
                ctx.apply(after)
            return result

    async def _learn(self, ctx: TurnContext, live: dict) -> str:
        """Somebody changed this shipment outside our console. Take it over, and say so: the next try is a decision, not an accident."""
        conv, booked = ctx.conversation, booking(live)
        if live.get("status") == "RTO_CONFIRMED":
            conv.outcome, what = "rto", "a confirmed return"
        elif booked:
            conv.draft = {**conv.draft, "booked": booked}
            what = f"a delivery booked for {booked['date']}, {booked['slot']}"
        else:
            what = f"the status {live.get('status')}"
        await ctx.session.commit()
        return f"Nothing was written. The TMS now shows {what}, which was not done from this console. If you still want your change, do it again."

    def _desk_turn(self, conversation_id: str):
        service = self

        class _Turn:
            async def __aenter__(self) -> TurnContext:
                self.lock = service.lock(conversation_id)
                await self.lock.acquire()
                try:
                    self.session = service.sessions()
                    conv = await self.session.get(Conversation, conversation_id)
                    if conv is None:
                        raise NotFound("No such conversation")
                    return await service._context(self.session, conv, await self.session.get(Shipment, conv.shipment_id))
                except BaseException:
                    await self.session.close()
                    self.lock.release()
                    raise

            async def __aexit__(self, kind, *_):
                try:
                    if kind is None:
                        await self.session.commit()
                finally:
                    await self.session.close()
                    self.lock.release()

        return _Turn()

    # Shared helpers

    def draw_group(self, awb: str) -> str:
        """Assistant or hold-out: a fixed lot from the AWB, so nobody can choose and it can be checked later."""
        return "holdout" if int(hashlib.sha256(awb.encode()).hexdigest(), 16) % 100 < self.settings.holdout_pct else "assistant"

    async def upsert_shipment(self, session: AsyncSession, tenant: str, ndr: dict, state: dict | None = None, pilot: bool = False, page: list[Event] | None = None, new: bool = False) -> Shipment:
        """`pilot` marks failures from the live feed: fresh ones take part in the comparison with the hold-out group.
        When a whole page of the feed is saved at once, `new` says that we have never seen this shipment, and `page`
        collects the events: they point at the shipments, so the caller saves them after those."""
        ship: Shipment | None = None if new else await session.scalar(select(Shipment).where(Shipment.tenant == tenant, Shipment.awb == ndr["awb"]))
        now = self.clock.now()
        attempted = _parse_time(ndr.get("attempted_at"), now)
        if ship is None:
            ship = Shipment(tenant=tenant, awb=ndr["awb"], ndr_id="", created_at=now)
            session.add(ship)
        if ship.ndr_id != ndr["ndr_id"]:  # a first or a further failed attempt
            if ship.conversation_id:  # the delivery we booked failed too: start afresh
                old = await session.get(Conversation, ship.conversation_id)
                if old and old.status in OPEN_STATUSES:
                    old.status, old.outcome, old.resolved_at = "done", old.outcome or "replaced", now
                ship.conversation_id = None
            customer = ndr.get("customer") or {}
            ship.ndr_id, ship.brand, ship.reason_code = ndr["ndr_id"], ndr["brand"], ndr["reason_code"]
            ship.courier_remark, ship.attempt_no, ship.attempted_at = ndr.get("courier_remark") or "", ndr.get("attempt_no") or 1, attempted
            ship.payment_mode, ship.cod_amount = ndr.get("payment_mode") or "COD", ndr.get("cod_amount") or 0
            ship.customer_name, ship.preferred_language = customer.get("name") or "", customer.get("preferred_language")
            ship.phone_masked = mask_phone(customer.get("phone") or "")
            ship.phone_hash = hash_phone(customer.get("phone") or "", self.settings.app_secret)
            ship.address, ship.items, ship.ndr_open, ship.tms_status = ndr.get("address") or {}, ndr.get("items") or [], True, "NDR"
            if pilot and not ship.pilot_group and attempted >= now - timedelta(hours=self.settings.outreach_max_age_h):
                ship.pilot_group = self.draw_group(ship.awb)
            if page is None:
                await session.flush()
            elif new:
                ship.id = new_id()
            note = session.add if page is None else page.append
            note(Event(shipment_id=ship.id, kind="DELIVERY_FAILED", actor="courier", created_at=attempted,
                              detail={"reason": ship.reason_code, "remark": ship.courier_remark, "attempt": ship.attempt_no}))
            note(Event(shipment_id=ship.id, kind="NDR_RECEIVED", detail={}, actor="tms", created_at=now))
        if state:
            Ledger.mirror(ship, state)
        return ship

    async def _context(self, session, conv, ship, client: TmsClient | None = None) -> TurnContext:
        client = client or self.clients.get(self.vault.open(conv.tms_key_enc))
        return TurnContext(session, conv, ship, client, self.clients, self.ledger, self.clock,
                           await brand_settings(session, ship.brand), self.llm)

    async def _latest_conversation(self, session, shipment_id: str) -> Conversation | None:
        ship = await session.get(Shipment, shipment_id)
        return await session.get(Conversation, ship.conversation_id) if ship.conversation_id else None

    async def _agent_texts(self, session, conversation_id: str) -> list[str]:
        return list((await session.scalars(select(Message.text).where(
            Message.conversation_id == conversation_id, Message.sender != "customer").order_by(Message.id))).all())

    def _opt_out_scope(self, conv: Conversation, ship: Shipment) -> str:
        """STOP covers the person, so normally the phone. Sandbox test shipments all share one phone
        number, so there it covers the shipment; otherwise one test's STOP would mute every later test."""
        return f"phone:{ship.phone_hash}" if conv.source == "pilot" and ship.phone_hash else f"shipment:{ship.id}"

    async def _remember_opt_out(self, session, conv, ship) -> None:
        scope = self._opt_out_scope(conv, ship)
        if await session.get(OptOut, scope) is None:
            session.add(OptOut(scope=scope, created_at=self.clock.now()))


def _slot_over(conv: Conversation) -> datetime | None:
    """When to ask whether the parcel came. Automated tests are never asked, and nobody is asked twice about one slot."""
    booked = conv.draft.get("booked")
    if conv.stage != "booked" or conv.status != "done" or not booked or conv.source == "eval" or booked == conv.draft.get("asked_arrival"):
        return None
    return slot_end(booked)


def _order_facts(ship: Shipment) -> dict:
    names = [i.get("name", "") for i in ship.items or []]
    item = names[0] if names else "parcel"
    if len(names) > 1:
        item += f" +{len(names) - 1}"
    return {"name": (ship.customer_name or "").split(" ")[0] or "Customer", "brand": ship.brand, "item": item, "amount": f"{ship.cod_amount:,}"}


def _parse_time(value: str | None, default: datetime) -> datetime:
    try:
        return datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return default


__all__ = ["AgentService", "NotAllowed", "NotFound", "TmsError"]
