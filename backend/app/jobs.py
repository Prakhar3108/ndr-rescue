"""Background work: poll the NDR feed, open conversations, remind, and finish pending writes."""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import or_, select

from .agent.service import AgentService, NotFound
from .brands import brand_settings
from .db import Conversation, Event, Kept, Shipment
from .examples import EXAMPLES
from .tms.client import TmsError
from .writeback import Ledger

log = logging.getLogger("jobs")


class Jobs:
    def __init__(self, settings, agent: AgentService):
        self.settings, self.agent = settings, agent
        self._tasks: list[asyncio.Task] = []
        self._making_a_key = asyncio.Lock()

    def start(self) -> None:
        self._every(24 * 3600, self.agent.warm_up)  # it has nothing left to do after the first time
        self._every(30, self.agent.settle_pending)
        self._every(30, self.agent.remind_and_hand_over)
        self._every(300, self.agent.ask_if_arrived)
        if self.settings.demo_mode:
            self._every(24 * 3600, self.play_examples)
        if self.settings.poll_enabled:
            self._every(self.settings.poll_interval_s, self.poll_and_contact)
            self._every(24 * 3600, self.register_webhook)

    async def play_examples(self, pause: float = 2.0) -> None:
        async with self.agent.sessions() as session:
            if await session.scalar(select(Conversation.id).where(Conversation.source == "example").limit(1)):
                return
        for i, (reason, language, name, said) in enumerate(EXAMPLES):
            key = await self.sandbox_key(f"examples-{i % 4}")
            ndr = await self.agent.clients.get(key).create_test_ndr(reason, language, name)
            conv, _ = await self.agent.start(ndr["awb"], key, source="example")
            for text in said:
                await self.agent.handle(conv.id, text)
            await asyncio.sleep(pause)  # visitors come first: a free host has very little processor time
        log.info("examples played count=%d", len(EXAMPLES))

    async def demo_key(self) -> None:
        """The demo works out of the box: without a TMS key it makes its own sandbox tenant, and keeps it over restarts."""
        s = self.settings
        if s.demo_mode and not s.tms_api_key:
            s.tms_api_key = await self.sandbox_key("pilot")
            log.info("the demo uses its own sandbox tenant")

    async def sandbox_key(self, name: str) -> str:
        """The key of one of our own sandbox tenants. Made when first needed, then kept."""
        async with self._making_a_key, self.agent.sessions() as session:
            kept = await session.get(Kept, name)
            if kept is None:
                kept = Kept(name=name, sealed=self.agent.vault.seal(await self.agent.clients.sandbox_key(f"ndr-rescue-{name}")))
                session.add(kept)
                await session.commit()
            return self.agent.vault.open(kept.sealed)

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def _every(self, seconds: int, job) -> None:
        async def loop():
            while True:
                try:
                    await job()
                except Exception:  # one bad round must not stop the loop
                    log.exception("job failed name=%s", job.__name__)
                await asyncio.sleep(seconds)

        self._tasks.append(asyncio.create_task(loop(), name=job.__name__))

    async def register_webhook(self) -> None:
        """Ask the TMS to tell us about new NDRs. It only saves waiting time: polling finds everything anyway."""
        s = self.settings
        if s.public_url and s.webhook_secret:
            await self.agent.clients.get(s.tms_api_key).register_webhook(f"{s.public_url.rstrip('/')}/api/webhooks/tms/{s.webhook_secret}")
            log.info("webhook registered")

    async def poll_and_contact(self) -> None:
        await self.demo_key()  # if the sandbox was down when we started
        if not self.settings.tms_api_key:
            return
        await self.poll()
        await self.contact_next(self.settings.outreach_batch)

    async def poll(self) -> int:
        """Read the whole open feed. The webhook drops events, so this is the source of truth.

        Rows can shift between pages while NDRs close; anything missed is picked up next round.
        """
        client, new, seen = self.agent.clients.get(self.settings.tms_api_key), 0, set()
        async for _page, rows in client.open_ndrs():
            seen.update(r["awb"] for r in rows)
            async with self.agent.sessions() as session:
                known = dict((await session.execute(select(Shipment.awb, Shipment.ndr_id).where(
                    Shipment.tenant == client.tenant, Shipment.awb.in_([r["awb"] for r in rows])))).all())
                events: list[Event] = []
                for ndr in rows:
                    if known.get(ndr["awb"]) != ndr["ndr_id"]:
                        await self.agent.upsert_shipment(session, client.tenant, ndr, pilot=True, page=events, new=ndr["awb"] not in known)
                        new += 1
                await session.flush()
                session.add_all(events)
                await session.commit()
        await self._follow_both_groups(client, seen)
        log.info("poll finished new=%d", new)
        return new

    async def _follow_both_groups(self, client, still_open: set[str]) -> None:
        """A shipment that left the open feed without us was settled by hand. Read how, for the assistant's group and
        the hold-out alike, or the comparison is not fair."""
        async with self.agent.sessions() as session:
            gone = [s for s in (await session.scalars(select(Shipment).where(
                Shipment.tenant == client.tenant, Shipment.pilot_group.is_not(None), Shipment.ndr_open))).all() if s.awb not in still_open]
            for ship in gone[:20]:
                try:
                    Ledger.mirror(ship, await client.shipment(ship.awb, background=True))
                except TmsError as exc:  # next round
                    log.warning("could not follow awb=%s error=%s", ship.awb, type(exc).__name__)
            await session.commit()

    async def contact_next(self, limit: int, manual: bool = False) -> int:
        """Open conversations for fresh failures, newest first, inside the brand's contact hours."""
        if not self.settings.tms_api_key:
            return 0
        now, tenant = self.agent.clock.now(), self.agent.clients.get(self.settings.tms_api_key).tenant
        query = select(Shipment.awb, Shipment.brand).where(
            Shipment.tenant == tenant, Shipment.ndr_open, Shipment.conversation_id.is_(None),
            or_(Shipment.pilot_group.is_(None), Shipment.pilot_group != "holdout")).order_by(Shipment.attempted_at.desc()).limit(limit)
        if not manual:  # a person may choose to contact older cases; the machine may not
            query = query.where(Shipment.attempted_at >= now - timedelta(hours=self.settings.outreach_max_age_h))
        async with self.agent.sessions() as session:
            rows = (await session.execute(query)).all()
            open_now = {b: (await brand_settings(session, b)).in_contact_hours(self.agent.clock.ist()) for b in {b for _, b in rows}}
        contacted = 0
        for awb, brand in rows:
            if not (manual or open_now[brand]):
                continue
            try:
                await self.agent.start(awb, self.settings.tms_api_key, background=not manual)
                contacted += 1
            except (TmsError, NotFound) as exc:
                log.warning("could not contact awb=%s error=%s", awb, type(exc).__name__)
        return contacted
