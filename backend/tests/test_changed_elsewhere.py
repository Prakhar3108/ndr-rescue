"""The TMS is shared: desk agents, brands and couriers change shipments too, and outages make our writes late.

What the customer confirmed is only written if the shipment is still what we showed them.
"""

import pytest

from app.agent.service import NotAllowed
from app.db import Conversation
from testkit.harness import WEDNESDAY

THURSDAY_MORNING = {"date": "2026-12-24", "slot": "morning"}
THURSDAY_EVENING = {"date": "2026-12-24", "slot": "evening"}


async def begin(w, *turns, reason="CUSTOMER_NOT_REACHABLE", awb="DLV1"):
    w.tms.add(awb, reason, "en")
    conv, _ = await w.open(awb)
    for t in turns:
        await w.say(conv, t)
    return conv


async def load(w, conv):
    async with w.app.state.sessions() as s:
        return await s.get(Conversation, conv)


async def last_words(w, conv):
    async with w.app.state.sessions() as s:
        return (await w.agent._agent_texts(s, conv))[-1]


def someone_else(w, action, body, awb="DLV1"):
    """A change that did not come from us."""
    assert w.tms._write(awb, action, body).status_code == 200


def posts(w):
    return [path for method, path in w.tms.calls if method == "POST"]


@pytest.fixture
def outage(make_world):
    down = {"now": False}
    world = make_world(faults=lambda _r, _n: "500" if down["now"] else None, tms_write_deadline_s=0.2, tms_read_back_deadline_s=0.1)
    return world, down


async def test_a_slot_that_passed_during_an_outage_is_not_booked(outage):
    world, down = outage
    async with world as w:
        w.clock.at = WEDNESDAY.replace(hour=19)
        conv = await begin(w, "today evening")
        down["now"] = True
        await w.say(conv, "yes")
        down["now"] = False
        w.clock.advance(hours=3)  # 22:00, the evening is over
        await w.agent.settle_pending()
        assert w.tms.ships["DLV1"]["next_attempt"] is None and not posts(w)[1:]
        said = await last_words(w, conv)
        assert "Done" not in said and "24 Dec" in said  # told the truth, offered the next evening
        await w.say(conv, "yes")
        assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_EVENING


async def test_a_booking_that_did_arrive_in_time_is_still_reported_later(make_world):
    """The write went through, but its answer and every read after it were lost. We only find out after the slot."""
    line = {"breaks_after_a_write": False, "cut": False}

    def faults(request, _n):
        if line["breaks_after_a_write"] and request.method == "POST":
            line["cut"] = True
            return "lost_500"
        return "500" if line["cut"] else None

    async with make_world(faults=faults, tms_write_deadline_s=0.2, tms_read_back_deadline_s=0.1) as w:
        w.clock.at = WEDNESDAY.replace(hour=19)
        conv = await begin(w, "today evening")
        line["breaks_after_a_write"] = True
        assert "not confirmed yet" in await w.say(conv, "yes")
        line.update(breaks_after_a_write=False, cut=False)
        w.clock.advance(hours=3)
        assert await w.agent.settle_pending() == 1
        assert w.tms.events("DLV1")["REATTEMPT_SCHEDULED"] == 1 and "Done" in await last_words(w, conv)


async def test_nothing_is_written_blind_when_the_tms_cannot_be_read(outage):
    world, down = outage
    async with world as w:
        conv = await begin(w, "tomorrow evening")
        down["now"] = True
        await w.say(conv, "yes")
        assert not posts(w)
        down["now"] = False
        await w.agent.settle_pending()
        assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_EVENING and len(posts(w)) == 1


async def test_a_newer_choice_replaces_one_that_never_arrived(outage):
    world, down = outage
    async with world as w:
        conv = await begin(w, "tomorrow evening")
        down["now"] = True
        await w.say(conv, "yes")
        down["now"] = False
        for t in ("sorry, make it tomorrow morning", "yes"):
            await w.say(conv, t)
        assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_MORNING and w.tms.events("DLV1")["REATTEMPT_SCHEDULED"] == 1


async def test_a_return_confirmed_by_someone_else_is_not_overwritten(w):
    conv = await begin(w, "tomorrow evening")
    someone_else(w, "rto", {"reason": "Brand asked for it"})
    reply = await w.say(conv, "yes")
    assert w.tms.ships["DLV1"]["status"] == "RTO_CONFIRMED" and not posts(w)
    assert "Done" not in reply and "return" in reply
    assert (await load(w, conv)).status == "desk"


@pytest.mark.parametrize("answer,booked", [("yes", THURSDAY_EVENING), ("no", THURSDAY_MORNING)])
async def test_a_booking_made_by_someone_else_is_shown_before_it_is_changed(w, answer, booked):
    conv = await begin(w, "tomorrow evening")
    someone_else(w, "reattempt", THURSDAY_MORNING)
    reply = await w.say(conv, "yes")
    assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_MORNING
    assert "morning" in reply and "evening" in reply and "Done" not in reply
    reply = await w.say(conv, answer)
    assert w.tms.ships["DLV1"]["next_attempt"] == booked and booked["slot"] in reply
    assert (await load(w, conv)).stage == "booked"


async def test_a_return_is_asked_again_if_a_delivery_was_booked_meanwhile(w):
    conv = await begin(w, "return it", reason="CUSTOMER_REFUSED")
    someone_else(w, "reattempt", THURSDAY_MORNING)
    reply = await w.say(conv, "yes")
    assert w.tms.ships["DLV1"]["status"] == "REATTEMPT_SCHEDULED" and "morning" in reply
    await w.say(conv, "yes")
    assert w.tms.ships["DLV1"]["status"] == "RTO_CONFIRMED"


async def test_the_same_booking_made_by_someone_else_needs_no_write(w):
    conv = await begin(w, "tomorrow evening")
    someone_else(w, "reattempt", THURSDAY_EVENING)
    assert "Done" in await w.say(conv, "yes")
    assert not posts(w) and (await load(w, conv)).outcome == "rescheduled"


async def test_a_late_retry_does_not_overwrite_what_someone_booked_during_the_outage(outage):
    world, down = outage
    async with world as w:
        conv = await begin(w, "tomorrow evening")
        down["now"] = True
        await w.say(conv, "yes")
        down["now"] = False
        someone_else(w, "reattempt", THURSDAY_MORNING)
        await w.agent.settle_pending()
        assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_MORNING
        assert "morning" in await last_words(w, conv)
        await w.say(conv, "yes")
        assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_EVENING


async def test_the_desk_is_told_before_it_overwrites_something_new(w):
    conv = await begin(w)
    someone_else(w, "rto", {"reason": "Brand asked for it"})
    with pytest.raises(NotAllowed, match="return"):
        await w.agent.desk_write(conv, "Fatima", "reattempt", THURSDAY_EVENING)
    assert w.tms.ships["DLV1"]["status"] == "RTO_CONFIRMED"
    await w.agent.desk_write(conv, "Fatima", "reattempt", THURSDAY_EVENING)  # now they know, and decide
    assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_EVENING


async def test_a_stop_is_never_held_up_by_a_look(outage):
    world, down = outage
    async with world as w:
        conv = await begin(w, "tomorrow evening")
        before = len(w.tms.calls)
        assert "will not get any more" in await w.say(conv, "stop")
        assert [m for m, _ in w.tms.calls[before:]] == ["POST"]


async def test_two_writes_cost_one_look(w):
    conv = await begin(w, "Flat 9, Rose Villa, near City Mall, 411014, tomorrow evening", reason="ADDRESS_ISSUE")
    before = len(w.tms.calls)
    await w.say(conv, "yes")
    assert [m for m, _ in w.tms.calls[before:]] == ["GET", "POST", "POST"]


async def stuck(w, down, *turns, reason="CUSTOMER_NOT_REACHABLE"):
    """A decision that was confirmed by the customer, but could not reach the TMS."""
    conv = await begin(w, *turns, reason=reason)
    down["now"] = True
    await w.say(conv, "yes")
    down["now"] = False
    return conv


async def test_a_stuck_slot_is_dropped_when_slot_and_payment_change_together(outage):
    world, down = outage
    async with world as w:
        conv = await stuck(w, down, "tomorrow evening")
        for t in ("I want to pay online, and bring it tomorrow morning", "yes"):
            await w.say(conv, t)
        events = w.tms.events("DLV1")
        assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_MORNING and events["REATTEMPT_SCHEDULED"] == events["PAYMENT_LINK_SENT"] == 1


async def test_a_stuck_booking_is_dropped_when_the_customer_returns_the_parcel(outage):
    world, down = outage
    async with world as w:
        conv = await stuck(w, down, "tomorrow evening")
        for t in ("cancel it, I don't want it any more", "yes"):
            await w.say(conv, t)
        assert w.tms.events("DLV1")["RTO_CONFIRMED"] == 1 and not w.tms.events("DLV1")["REATTEMPT_SCHEDULED"]


async def test_a_stuck_return_is_dropped_when_the_customer_wants_it_after_all(outage):
    world, down = outage
    async with world as w:
        conv = await stuck(w, down, "return it", reason="CUSTOMER_REFUSED")
        for t in ("no wait, bring it tomorrow evening", "yes"):
            await w.say(conv, t)
        assert w.tms.ships["DLV1"]["next_attempt"] == THURSDAY_EVENING and not w.tms.events("DLV1")["RTO_CONFIRMED"]


async def test_a_return_that_did_go_through_is_not_undone_by_us(make_world):
    """The return arrived, we never heard back, and the customer changes their mind: the parcel may be moving, so a person decides."""
    lost = {"now": False}

    def faults(request, _n):
        if lost["now"]:
            return "lost_500" if request.method == "POST" else "500" if len(w.tms.calls) > lost["from"] else None
        return None

    async with make_world(faults=faults, tms_write_deadline_s=0.2, tms_read_back_deadline_s=0.1) as w:
        conv = await begin(w, "return it", reason="CUSTOMER_REFUSED")
        lost.update({"now": True, "from": len(w.tms.calls) + 1})
        await w.say(conv, "yes")
        lost["now"] = False
        assert w.tms.ships["DLV1"]["status"] == "RTO_CONFIRMED"
        for t in ("no wait, bring it tomorrow evening", "yes"):
            await w.say(conv, t)
        assert w.tms.ships["DLV1"]["status"] == "RTO_CONFIRMED" and (await load(w, conv)).status == "desk"
