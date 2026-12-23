"""Retries, rate limits and pagination, without a network."""

import httpx
import pytest

from app.clock import Clock
from app.tms.client import TmsClient, TmsRejected, TmsUnavailable
from app.tms.limiter import RateLimiter
from testkit.fake_tms import FakeTms


class FakeTime:
    def __init__(self):
        self.now, self.slept = 0.0, []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def client_for(tms: FakeTms, time: FakeTime, per_minute: int = 30, background: int = 18) -> TmsClient:
    http = httpx.AsyncClient(transport=tms, base_url="http://tms")
    return TmsClient("k", http, RateLimiter(per_minute, background, time.clock, time.sleep), sleep=time.sleep, clock=time.clock)


async def test_reads_every_page_of_the_feed():
    tms = FakeTms(Clock())
    for i in range(120):
        tms.add(f"A{i}", "CUSTOMER_NOT_REACHABLE")
    pages = [(n, len(rows)) async for n, rows in client_for(tms, FakeTime()).open_ndrs()]
    assert pages == [(1, 50), (2, 50), (3, 20)]


async def test_a_long_feed_is_read_to_the_end_inside_the_polling_budget():
    """2,000 NDRs are 40 pages at 18 calls a minute. The poller must wait for budget, not stop at page 18."""
    time, tms = FakeTime(), FakeTms(Clock())
    for i in range(2000):
        tms.add(f"A{i}", "CUSTOMER_NOT_REACHABLE")
    rows = [r["awb"] async for _n, page in client_for(tms, time).open_ndrs() for r in page]
    assert len(set(rows)) == 2000 and 120 <= time.now < 180


async def test_retries_server_errors_with_growing_pauses():
    time = FakeTime()
    tms = FakeTms(Clock(), lambda _r, n: "500" if n <= 3 else None)
    tms.add("A1", "ADDRESS_ISSUE")
    assert (await client_for(tms, time).shipment("A1"))["awb"] == "A1"
    assert len(time.slept) == 3 and time.slept[0] < time.slept[1] < time.slept[2]


async def test_obeys_retry_after_on_429():
    time = FakeTime()
    tms = FakeTms(Clock(), lambda _r, n: "429" if n == 1 else None)
    tms.add("A1", "ADDRESS_ISSUE")
    await client_for(tms, time).shipment("A1")
    assert sum(time.slept) >= 2  # the fake TMS says Retry-After: 2


async def test_does_not_retry_a_refusal():
    tms = FakeTms(Clock())
    with pytest.raises(TmsRejected) as err:
        await client_for(tms, FakeTime()).shipment("NOPE")
    assert err.value.code == "NOT_FOUND" and len(tms.calls) == 1


async def test_gives_up_at_the_deadline_instead_of_hanging():
    time = FakeTime()
    with pytest.raises(TmsUnavailable):
        await client_for(FakeTms(Clock(), lambda *_: "500"), time).shipment("A1")
    assert time.now <= 66


async def test_a_write_without_an_idempotency_key_is_refused():
    with pytest.raises(ValueError):
        await client_for(FakeTms(Clock()), FakeTime()).write("A1", "rto", {}, "")


async def test_never_more_than_30_calls_in_any_60_seconds():
    time, stamps = FakeTime(), []
    limiter = RateLimiter(30, 18, time.clock, time.sleep)
    for _ in range(100):
        await limiter.acquire()
        stamps.append(time.now)
        time.now += 0.1
    assert all(sum(1 for t in stamps if s <= t < s + 60) <= 30 for s in stamps)


async def test_polling_leaves_room_for_customers():
    time = FakeTime()
    limiter = RateLimiter(30, 18, time.clock, time.sleep)
    for _ in range(18):
        await limiter.acquire(background=True)
    assert not await limiter.acquire(background=True, deadline=time.now + 1)
    assert await limiter.acquire(background=False, deadline=time.now + 1)
    assert time.slept == []
