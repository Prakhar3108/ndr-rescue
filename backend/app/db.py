"""Database models.

Customer phone numbers are never stored: only a masked form for the screen and a keyed hash
for opt-out matching. TMS keys brought by eval conversations are stored encrypted.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text, TypeDecorator
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id() -> str:
    return uuid.uuid4().hex


class UTCDateTime(TypeDecorator):
    """Always timezone-aware UTC, also on SQLite, which drops the offset."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC) if value else None

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UTCDateTime, dict: JSON, list: JSON}


class Shipment(Base):
    """One NDR as we know it. (tenant, awb) is unique; tenant is a hash of the TMS key."""

    __tablename__ = "shipments"
    __table_args__ = (Index("ux_shipment", "tenant", "awb", unique=True),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant: Mapped[str] = mapped_column(String(16), index=True)
    awb: Mapped[str] = mapped_column(String(40), index=True)
    ndr_id: Mapped[str] = mapped_column(String(40))
    brand: Mapped[str] = mapped_column(String(80), index=True)
    reason_code: Mapped[str] = mapped_column(String(40), index=True)
    courier_remark: Mapped[str] = mapped_column(String(200), default="")
    attempt_no: Mapped[int] = mapped_column(Integer, default=1)
    attempted_at: Mapped[datetime]
    payment_mode: Mapped[str] = mapped_column(String(20), default="COD")
    cod_amount: Mapped[int] = mapped_column(Integer, default=0)
    customer_name: Mapped[str] = mapped_column(String(120), default="")
    phone_masked: Mapped[str] = mapped_column(String(20), default="")
    phone_hash: Mapped[str] = mapped_column(String(64), index=True, default="")
    preferred_language: Mapped[str | None] = mapped_column(String(10))
    address: Mapped[dict] = mapped_column(default=dict)
    items: Mapped[list] = mapped_column(default=list)
    ndr_open: Mapped[bool] = mapped_column(default=True)
    tms_status: Mapped[str] = mapped_column(String(40), default="NDR")  # as last seen in the TMS
    pilot_group: Mapped[str | None] = mapped_column(String(10), index=True)  # assistant | holdout, drawn when a fresh failure arrives
    conversation_id: Mapped[str | None] = mapped_column(String(32), index=True)  # the latest one
    created_at: Mapped[datetime]


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)
    chat_token: Mapped[str] = mapped_column(String(32), unique=True, default=new_id)
    source: Mapped[str] = mapped_column(String(10), default="pilot")  # pilot | eval | demo | example
    tms_key_enc: Mapped[str] = mapped_column(Text, default="")

    # waiting (for the customer) | desk (needs a human) | human (taken over) | done | opted_out
    status: Mapped[str] = mapped_column(String(12), default="waiting", index=True)
    stage: Mapped[str] = mapped_column(String(20), default="opening")
    draft: Mapped[dict] = mapped_column(default=dict)
    outcome: Mapped[str | None] = mapped_column(String(20), index=True)
    desk_reason: Mapped[str | None] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(10), default="en", index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(80))

    llm_cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    message_cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(index=True)
    updated_at: Mapped[datetime]
    last_customer_at: Mapped[datetime | None]
    last_agent_at: Mapped[datetime | None]
    reminded_at: Mapped[datetime | None]
    resolved_at: Mapped[datetime | None]
    slot_over_at: Mapped[datetime | None] = mapped_column(index=True)  # end of the booked slot, until we have asked whether the parcel came


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ux_message_client_id", "conversation_id", "client_id", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender: Mapped[str] = mapped_column(String(10))  # customer | agent | human
    author: Mapped[str | None] = mapped_column(String(80))
    text: Mapped[str] = mapped_column(Text)
    english: Mapped[str | None] = mapped_column(Text)  # the same reply in English, for colleagues who cannot read the customer's language
    client_id: Mapped[str | None] = mapped_column(String(64))  # dedupes redelivered messages
    created_at: Mapped[datetime]


class WriteIntent(Base):
    """The write-back ledger: one row per confirmed decision, saved before the first TMS call."""

    __tablename__ = "write_intents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)
    awb: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(20))  # reattempt | address | prepaid | rto | opt_out
    payload: Mapped[dict] = mapped_column(default=dict)
    believed: Mapped[dict] = mapped_column(default=dict)  # booking and return as the customer was last told
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)  # pending | confirmed | rejected (by the TMS) | held (by us)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(200))
    actor: Mapped[str] = mapped_column(String(80), default="agent")
    created_at: Mapped[datetime]
    settled_at: Mapped[datetime | None]


class Event(Base):
    """Append-only timeline of everything that happened to a shipment."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    detail: Mapped[dict] = mapped_column(default=dict)
    actor: Mapped[str] = mapped_column(String(80), default="agent")
    created_at: Mapped[datetime]


class LlmCall(Base):
    """Exactly what we sent to the LLM provider, kept so that Legal can check it."""

    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(String(32), index=True)
    model: Mapped[str] = mapped_column(String(60))
    masked_input: Mapped[str] = mapped_column(Text)
    output: Mapped[dict] = mapped_column(default=dict)
    ok: Mapped[bool] = mapped_column(default=True)
    error: Mapped[str | None] = mapped_column(String(200))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime]


class OptOut(Base):
    """Customers who said STOP. In production the scope is the phone, across all shipments."""

    __tablename__ = "opt_outs"

    scope: Mapped[str] = mapped_column(String(120), primary_key=True)
    created_at: Mapped[datetime]


class Kept(Base):
    """Small secrets the service looks after itself, encrypted. Only used by the demo, for its sandbox key."""

    __tablename__ = "kept"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    sealed: Mapped[str] = mapped_column(Text)


class BrandConfig(Base):
    __tablename__ = "brand_configs"

    brand: Mapped[str] = mapped_column(String(80), primary_key=True)
    config: Mapped[dict] = mapped_column(default=dict)
    updated_by: Mapped[str] = mapped_column(String(80), default="default")
    updated_at: Mapped[datetime]


def make_engine(url: str) -> AsyncEngine:
    if url.startswith("sqlite"):
        engine = create_async_engine(url, connect_args={"timeout": 30}, hide_parameters=True)
        from sqlalchemy import event as sa_event

        @sa_event.listens_for(engine.sync_engine, "connect")
        def _pragmas(conn, _):
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        return engine
    return create_async_engine(url, pool_size=8, max_overflow=8, pool_pre_ping=True, hide_parameters=True)


def make_sessions(engine: AsyncEngine) -> async_sessionmaker:
    return async_sessionmaker(engine, expire_on_commit=False)


async def create_tables(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
