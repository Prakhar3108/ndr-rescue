"""One confirmed decision must become exactly one TMS write, whatever the network does."""

import pytest
from sqlalchemy import select

from app.db import WriteIntent
from testkit.fake_tms import random_faults

BOOK = ["tomorrow evening", "yes"]


def on_write(*kinds):
    """Fail the first POSTs in the given ways; reads always work."""
    queue = list(kinds)
    return lambda request, _n: queue.pop(0) if request.method == "POST" and queue else None


async def chat(w, awb, turns):
    conv, _ = await w.open(awb)
    return conv, [await w.say(conv, t) for t in turns]


async def intents(w):
    async with w.app.state.sessions() as s:
        return list((await s.scalars(select(WriteIntent).order_by(WriteIntent.created_at))).all())


@pytest.mark.parametrize("fault", ["lost_500", "lost_drop", "lost_garbage", "500", "drop", "429"])
async def test_one_failure_still_gives_exactly_one_booking(make_world, fault):
    async with make_world(faults=on_write(fault, fault)) as w:
        awb = w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
        _, replies = await chat(w, awb, BOOK)
        assert w.tms.events(awb)["REATTEMPT_SCHEDULED"] == 1
        assert w.tms.ships[awb]["next_attempt"] == {"date": "2026-12-24", "slot": "evening"}
        assert "Done" in replies[-1]


@pytest.mark.parametrize("seed", range(12))
async def test_random_chaos_never_double_writes(make_world, seed):
    """40% of all requests fail, in any of six ways, through a conversation with three writes."""
    async with make_world(faults=random_faults(seed)) as w:
        awb = w.tms.add("DLV1", "ADDRESS_ISSUE", "en")
        await chat(w, awb, ["Flat 9, Rose Villa, near City Mall, 411014. I want to pay online", "yes", "tomorrow morning", "yes"])
        events = w.tms.events(awb)
        assert events["ADDRESS_UPDATED"] == events["PAYMENT_LINK_SENT"] == events["REATTEMPT_SCHEDULED"] == 1


async def test_changing_your_mind_and_back_again_ends_on_the_last_choice(w):
    """Slot A, then B, then A. A key made from the payload would replay the first answer and leave B booked."""
    awb = w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    conv, _ = await chat(w, awb, ["tomorrow morning", "yes"])
    await w.agent.take_over(conv, "Fatima")
    await w.agent.desk_write(conv, "Fatima", "reattempt", {"date": "2026-12-24", "slot": "evening"})
    await w.agent.desk_write(conv, "Fatima", "reattempt", {"date": "2026-12-24", "slot": "morning"})
    assert w.tms.ships[awb]["next_attempt"]["slot"] == "morning"
    keys = [i.idempotency_key for i in await intents(w)]
    assert len(set(keys)) == 3 and all(awb in k for k in keys)


async def test_a_repeated_yes_does_not_call_the_tms_again(w):
    awb = w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    conv, _ = await chat(w, awb, BOOK)
    writes = len([c for c in w.tms.calls if c[0] == "POST"])
    for _ in range(3):
        assert "24 Dec" in await w.say(conv, "yes")
    assert len([c for c in w.tms.calls if c[0] == "POST"]) == writes


async def test_two_yeses_at_the_same_moment_book_once(w):
    import asyncio

    awb = w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    conv, _ = await chat(w, awb, BOOK[:1])
    await asyncio.gather(*(w.say(conv, "yes") for _ in range(5)))
    assert w.tms.events(awb)["REATTEMPT_SCHEDULED"] == 1


async def test_outage_is_admitted_then_repaired_with_the_same_key(make_world):
    down = {"now": False}
    async with make_world(faults=lambda r, _n: "500" if down["now"] else None, tms_write_deadline_s=0.2, tms_read_back_deadline_s=0.1) as w:
        awb = w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
        conv, _ = await chat(w, awb, BOOK[:1])
        down["now"] = True
        reply = await w.say(conv, "yes")
        assert "not confirmed yet" in reply and "Done" not in reply  # never claim what we do not know
        [intent] = await intents(w)
        assert intent.status == "pending"
        key = intent.idempotency_key

        down["now"] = False
        assert await w.agent.settle_pending() == 1
        [intent] = await intents(w)
        assert (intent.status, intent.idempotency_key) == ("confirmed", key)
        assert w.tms.events(awb)["REATTEMPT_SCHEDULED"] == 1
        async with w.app.state.sessions() as s:
            assert "Done" in (await w.agent._agent_texts(s, conv))[-1]  # and the customer hears about it


async def test_write_applied_but_every_answer_lost_is_found_by_reading_back(make_world):
    """Every POST is applied and every answer is lost; only the read-back can tell."""
    async with make_world(faults=lambda r, _n: "lost_500" if r.method == "POST" else None, tms_write_deadline_s=0.2, tms_read_back_deadline_s=0.1) as w:
        awb = w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
        _, replies = await chat(w, awb, BOOK)
        assert "Done" in replies[-1] and w.tms.events(awb)["REATTEMPT_SCHEDULED"] == 1


async def test_a_200_with_the_wrong_slot_is_not_believed(w):
    """The TMS replays the first response for a reused key. If that ever happens we must not say "done"."""
    awb = w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    conv, _ = await chat(w, awb, BOOK[:1])
    original = w.tms._write
    w.tms._write = lambda a, action, body: original(a, action, {**body, "slot": "morning"}) if action == "reattempt" else original(a, action, body)
    reply = await w.say(conv, "yes")
    assert "Done" not in reply
    assert (await intents(w))[0].error == "STATE_MISMATCH"
