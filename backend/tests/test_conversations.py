"""Edge cases the 525 evaluation conversations do not reach: calendar limits, late changes, silence, takeover."""

from datetime import datetime

import pytest

from app.clock import IST
from app.db import Conversation
from app.nlu.address import parse_address


def at(day, hour):
    return datetime(2026, 12, day, hour, 0, tzinfo=IST)


async def status(w, conv):
    async with w.app.state.sessions() as s:
        return await s.get(Conversation, conv)


async def start(w, reason="CUSTOMER_NOT_REACHABLE", lang="en", awb="DLV1", **kw):
    w.tms.add(awb, reason, lang, **kw)
    return (await w.open(awb))[0]


@pytest.mark.parametrize("lang,text,yes", [("en", "tomorrow morning", "yes"), ("hinglish", "kal subah bhej do", "haan"), ("hi", "कल सुबह भेज दीजिए", "हाँ"), ("ta", "நாளை காலை வாருங்கள்", "ஆம்")])
async def test_tomorrow_on_a_saturday_is_sunday_so_monday_is_offered(make_world, lang, text, yes):
    async with make_world(at=at(26, 11)) as w:
        conv = await start(w, lang=lang)
        reply = await w.say(conv, text)
        assert w.tms.ships["DLV1"]["next_attempt"] is None and "28" in reply
        await w.say(conv, yes)
        assert w.tms.ships["DLV1"]["next_attempt"] == {"date": "2026-12-28", "slot": "morning"}


async def test_a_slot_that_is_over_today_moves_to_tomorrow(make_world):
    async with make_world(at=at(23, 21)) as w:
        conv = await start(w)
        assert "too late" in await w.say(conv, "today evening")
        await w.say(conv, "ok")
        assert w.tms.ships["DLV1"]["next_attempt"]["date"] == "2026-12-24"


async def test_midnight_between_question_and_yes_does_not_shift_the_date(make_world):
    async with make_world(at=at(23, 23)) as w:
        conv = await start(w)
        await w.say(conv, "tomorrow evening")
        w.clock.advance(hours=2)
        await w.say(conv, "yes")
        assert w.tms.ships["DLV1"]["next_attempt"]["date"] == "2026-12-24"


async def test_one_change_after_booking_then_the_desk(w):
    conv = await start(w)
    for t in ("tomorrow morning", "yes", "make it evening", "yes"):
        await w.say(conv, t)
    assert w.tms.ships["DLV1"]["next_attempt"]["slot"] == "evening"
    await w.say(conv, "sorry, afternoon please")
    assert w.tms.ships["DLV1"]["next_attempt"]["slot"] == "evening"
    assert (await status(w, conv)).status == "desk"


async def test_a_delivery_due_today_is_not_changed_by_the_assistant(w):
    conv = await start(w)
    for t in ("today evening", "yes", "no, tomorrow"):
        await w.say(conv, t)
    assert w.tms.events("DLV1")["REATTEMPT_SCHEDULED"] == 1
    assert (await status(w, conv)).status == "desk"


async def test_wanting_it_after_a_confirmed_return_goes_to_a_person(w):
    conv = await start(w, "CUSTOMER_REFUSED")
    for t in ("return it", "yes", "wait, please deliver it tomorrow morning"):
        await w.say(conv, t)
    assert w.tms.ships["DLV1"]["status"] == "RTO_CONFIRMED"  # the TMS would have accepted the re-attempt
    assert (await status(w, conv)).status == "desk"


async def test_same_message_delivered_twice_is_handled_once(w):
    conv = await start(w)
    assert await w.agent.handle(conv, "tomorrow morning", "msg-1")
    assert await w.agent.handle(conv, "tomorrow morning", "msg-1") == []


async def test_unservable_pincodes_end_at_the_desk_and_are_never_written(w):
    conv = await start(w, "ADDRESS_ISSUE")
    for t in ("Flat 1, Rose Villa, near City Mall, 999999", "999998", "99999"):
        await w.say(conv, t)
    assert (await status(w, conv)).status == "desk"
    assert w.tms.events("DLV1")["ADDRESS_UPDATED"] == 0


async def test_starting_twice_returns_the_same_conversation(w):
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    assert await w.open("DLV1") == await w.open("DLV1")


async def test_an_already_booked_shipment_is_not_asked_again(w):
    conv = await start(w)
    for t in ("tomorrow morning", "yes"):
        await w.say(conv, t)
    _, opening = await w.open("DLV1")
    assert "booked for Thu, 24 Dec" in opening


async def test_silence_gets_one_reminder_then_the_desk(w):
    conv = await start(w)
    seen = []
    for _ in range(5):
        w.clock.advance(minutes=61)
        seen.append(await w.agent.remind_and_hand_over())
    assert seen[:3] == [(1, 0), (0, 1), (0, 0)]
    c = await status(w, conv)
    assert c.status == "desk" and "No reply" in c.desk_reason
    assert "24 Dec" in await w.say(conv, "sorry! tomorrow morning")  # a late answer is still welcome


async def test_no_reminders_at_night(make_world):
    async with make_world(at=at(23, 20)) as w:
        await start(w)
        w.clock.advance(hours=3)  # 23:00
        assert await w.agent.remind_and_hand_over() == (0, 0)
        w.clock.advance(hours=10)  # 09:00
        assert await w.agent.remind_and_hand_over() == (1, 0)


async def test_brand_can_forbid_an_action(w):
    from app.brands import BrandSettings, save_brand_settings

    async with w.app.state.sessions() as s:
        await save_brand_settings(s, "Wakefit", BrandSettings(allowed_actions=["reattempt", "address"]), "Ritu", w.clock.now())
    conv = await start(w, "CUSTOMER_REFUSED")
    await w.say(conv, "return it")
    assert (await status(w, conv)).status == "desk" and w.tms.ships["DLV1"]["status"] == "NDR"


async def test_junk_while_waiting_for_an_address_is_not_saved_as_one(w):
    conv = await start(w, "ADDRESS_ISSUE")
    for t in ("who are you?", "yes", "what?", ):
        await w.say(conv, t)
    assert not (await status(w, conv)).draft.get("line1")


@pytest.mark.parametrize("text,line1", [
    ("Write this down: Block C, Room 12, College Road, near State Bank, 411007", "Block C, Room 12, College Road"), ("gali galat hai, sahi hai: 22, Subhash Gali, HDFC bank ke saamne, 226003", "22, Subhash Gali"),
    ("सही पता लिखिए: 5, टैगोर गली, डाकघर के सामने, 226002", "5, टैगोर गली"), ("Flat no: 12, Rose Villa, landmark: City Mall, 411014", "Flat no: 12, Rose Villa"),
    ("5, Tagore Street, near City Mall, 411014", "5, Tagore Street"),
])
def test_what_introduces_an_address_is_not_part_of_it(text, line1):
    a = parse_address(text, "address")
    assert a.line1 == line1 and a.landmark and a.pincode
