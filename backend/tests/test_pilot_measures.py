"""What the pilot has to prove: did the booked parcel arrive, and would it have been saved without us?"""

from datetime import timedelta

import pytest

from app import metrics
from app.agent.policy import NOT_ARRIVED
from app.db import Conversation, Shipment
from testkit.harness import KEY

FRESH = "2026-12-23T03:00:00.000Z"


async def book(w, awb="DLV1", language="en", turns=("tomorrow evening", "yes")):
    w.tms.add(awb, "CUSTOMER_NOT_REACHABLE", language)
    conv, _ = await w.agent.start(awb, KEY)
    for t in turns:
        await w.agent.handle(conv.id, t)
    return conv.id


async def load(w, conv):
    async with w.app.state.sessions() as s:
        return await s.get(Conversation, conv)


async def numbers(w):
    async with w.app.state.sessions() as s:
        return await metrics.compute(s)


async def test_one_question_after_the_slot_and_only_one(w):
    conv = await book(w)
    w.clock.advance(hours=30)  # Thursday 16:00, the evening is still ahead
    assert await w.agent.ask_if_arrived() == 0
    w.clock.advance(hours=7)  # 23:00: over, but nobody wants a message now
    assert await w.agent.ask_if_arrived() == 0
    w.clock.advance(hours=10)  # Friday 9:00
    assert await w.agent.ask_if_arrived() == 1
    w.clock.advance(days=1)
    assert await w.agent.ask_if_arrived() == 0 and await w.agent.remind_and_hand_over() == (0, 0)
    assert (await load(w, conv)).stage == "arrival"


@pytest.mark.parametrize("answer", ["yes", "Yes got it, thanks", "received yesterday", "haan mil gaya", "हाँ मिल गया", "ஆமா வந்துடுச்சு", "came in the evening 👍"])
async def test_it_arrived(w, answer):
    conv = await book(w)
    w.clock.advance(hours=47)
    await w.agent.ask_if_arrived()
    [said] = await w.agent.handle(conv, answer)
    c = await load(w, conv)
    assert (c.status, c.outcome, c.draft["arrived"]) == ("done", "rescheduled", True)
    assert "?" not in said and (await numbers(w))["arrival"] == {"asked": 1, "yes": 1, "no": 0}


@pytest.mark.parametrize("answer", ["no", "NO nobody came", "not yet", "still waiting for it", "I did not get it", "nahi aaya", "abhi tak nahi mila", "नहीं मिला", "இல்ல, இன்னும் வரல"])
async def test_it_did_not_arrive_goes_to_the_top_of_the_desk(w, answer):
    conv = await book(w)
    w.clock.advance(hours=47)
    await w.agent.ask_if_arrived()
    await w.agent.handle(conv, answer)
    c = await load(w, conv)
    assert (c.status, c.desk_reason, c.outcome) == ("desk", NOT_ARRIVED, "not_arrived")
    m = await numbers(w)
    assert m["rescued"] == 0 and m["broken_promises"] == 1  # a promise we did not keep is not a rescue


async def test_it_came_but_broken_needs_a_person(w):
    conv = await book(w)
    w.clock.advance(hours=47)
    await w.agent.ask_if_arrived()
    await w.agent.handle(conv, "yes it came but it is broken")
    c = await load(w, conv)
    assert c.status == "desk" and c.draft["arrived"] is True


async def test_a_new_slot_can_be_agreed_right_away(w):
    conv = await book(w)
    w.clock.advance(hours=47)
    await w.agent.ask_if_arrived()
    [said] = await w.agent.handle(conv, "No, nobody came! Send it tomorrow morning")
    assert "26 Dec" in said and "sorry" in said
    await w.agent.handle(conv, "yes")
    assert w.tms.ships["DLV1"]["next_attempt"] == {"date": "2026-12-26", "slot": "morning"}


async def test_another_question_first_keeps_ours_open(w):
    conv = await book(w)
    w.clock.advance(hours=47)
    await w.agent.ask_if_arrived()
    await w.agent.handle(conv, "who is this?")
    assert (await load(w, conv)).stage == "arrival"
    await w.agent.handle(conv, "ok, yes it came")
    assert (await load(w, conv)).draft["arrived"] is True


async def test_nobody_is_asked_about_a_delivery_that_was_moved(w):
    await book(w)
    w.tms._write("DLV1", "reattempt", {"date": "2026-12-25", "slot": "morning"})
    w.clock.advance(hours=47)
    assert await w.agent.ask_if_arrived() == 0


async def test_automated_tests_are_never_asked(w):
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    conv, _ = await w.open("DLV1")
    for t in ("tomorrow evening", "yes"):
        await w.say(conv, t)
    w.clock.advance(hours=47)
    assert await w.agent.ask_if_arrived() == 0


async def test_the_hold_out_group_is_left_alone_and_compared(make_world):
    async with make_world(holdout_pct=30) as w:
        for i in range(40):
            w.tms.add(f"DLV{i}", "CUSTOMER_NOT_REACHABLE", "en", attempted_at=FRESH)
        w.tms.add("OLD1", "CUSTOMER_NOT_REACHABLE", "en", attempted_at="2026-11-01T03:00:00.000Z")
        jobs = w.app.state.jobs
        await jobs.poll()
        contacted = 0
        while n := await jobs.contact_next(25):
            contacted += n
        async with w.app.state.sessions() as s:
            from sqlalchemy import select
            ships = {x.awb: x for x in (await s.scalars(select(Shipment))).all()}
        held = sorted(a for a, x in ships.items() if x.pilot_group == "holdout")
        assert 5 <= len(held) <= 20 and contacted == 40 - len(held)
        assert all(ships[a].conversation_id is None for a in held) and ships["OLD1"].pilot_group is None  # too old to be part of the comparison

        w.tms._write(held[0], "reattempt", {"date": "2026-12-24", "slot": "morning"})  # the desk settled these two by phone
        w.tms._write(held[1], "rto", {"reason": "x"})
        await jobs.poll()
        g = (await numbers(w))["groups"]
        assert g["holdout"] == {"shipments": len(held), "booked": 1, "returned": 1} and g["assistant"]["shipments"] == 40 - len(held)


async def test_nobody_can_message_the_hold_out_by_accident(make_world):
    async with make_world(holdout_pct=100) as w:
        w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en", attempted_at=FRESH)
        await w.app.state.jobs.poll()
        assert await w.app.state.jobs.contact_next(5, manual=True) == 0
        token = (await w.http.post("/api/login", json={"name": "F", "password": "rescue-demo"})).json()["token"]
        w.http.headers["Authorization"] = f"Bearer {token}"
        [row] = (await w.http.get("/api/shipments")).json()["rows"]
        assert row["group"] == "holdout"
        assert (await w.http.post(f"/api/shipments/{row['id']}/contact")).status_code == 422


async def test_a_lot_cannot_be_chosen(w):
    w.agent.settings.holdout_pct = 10
    share = sum(w.agent.draw_group(f"DLVS{i:06d}") == "holdout" for i in range(5000)) / 5000
    assert 0.08 < share < 0.12 and len({w.agent.draw_group("DLV7") for _ in range(5)}) == 1


async def test_a_booking_that_is_over_does_not_count_as_booked(w):
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    w.tms._write("DLV1", "reattempt", {"date": "2026-12-23", "slot": "morning"})
    w.clock.advance(hours=5)
    conv, said = await w.agent.start("DLV1", KEY)
    assert "booked for" not in said[0]
    for t in ("tomorrow morning", "yes"):
        said = await w.agent.handle(conv.id, t)
    assert "Done" in said[0] and w.clock.now() < (await load(w, conv.id)).slot_over_at < w.clock.now() + timedelta(days=1)
