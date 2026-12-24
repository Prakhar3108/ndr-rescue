"""One test for every problem found in the full double-check of the code, so that none comes back."""

import json
import logging
from datetime import datetime

import httpx
import pytest

from app.clock import IST
from app.config import Settings
from app.db import Conversation, WriteIntent
from app.nlu.llm import Reading, merge
from app.nlu.understand import understand
from app.pii import SafeFormatter, mask
from testkit.harness import KEY, WEDNESDAY

SLOT = {"date": "2026-12-24", "slot": "evening"}


async def begin(w, reason="CUSTOMER_NOT_REACHABLE", turns=(), awb="DLV1", **kw):
    w.tms.add(awb, reason, "en", **kw)
    conv = (await w.agent.start(awb, KEY))[0].id
    replies = [await w.say(conv, t) for t in turns]
    return conv, replies


async def load(w, conv):
    async with w.app.state.sessions() as s:
        return await s.get(Conversation, conv)


async def test_a_yes_that_comes_too_late_offers_a_new_slot(w):
    conv, _ = await begin(w, turns=["tomorrow evening"])
    w.clock.advance(hours=36)  # the evening in question is over
    reply = await w.say(conv, "yes")
    assert "too late" in reply and w.tms.ships["DLV1"]["next_attempt"] is None
    await w.say(conv, "yes")
    assert w.tms.ships["DLV1"]["next_attempt"] == {"date": "2026-12-25", "slot": "evening"}


async def test_booking_again_after_a_return_really_books(w):
    conv, _ = await begin(w)
    await w.agent.desk_write(conv, "F", "reattempt", SLOT)
    await w.agent.desk_write(conv, "F", "rto", {"reason": "x"})
    result = await w.agent.desk_write(conv, "F", "reattempt", SLOT)
    assert not result.duplicate and w.tms.ships["DLV1"]["status"] == "REATTEMPT_SCHEDULED"


async def test_a_real_repeat_is_still_not_written_twice(w):
    conv, _ = await begin(w)
    await w.agent.desk_write(conv, "F", "reattempt", SLOT)
    assert (await w.agent.desk_write(conv, "F", "reattempt", SLOT)).duplicate
    assert w.tms.events("DLV1")["REATTEMPT_SCHEDULED"] == 1


async def test_a_second_failed_delivery_starts_a_new_conversation(w):
    jobs = w.app.state.jobs
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    await jobs.poll()
    assert await jobs.contact_next(5) == 1
    first, _ = await w.agent.start("DLV1", KEY)
    for t in ("tomorrow morning", "yes"):
        await w.agent.handle(first.id, t)
    w.clock.advance(hours=27)
    w.tms.add("DLV1", "ADDRESS_ISSUE", "en", attempted_at="2026-12-24T06:00:00Z")
    w.tms.ndrs["DLV1"]["ndr_id"] = "NDR-SECOND"
    await jobs.poll()
    assert await jobs.contact_next(5) == 1
    second, said = await w.agent.start("DLV1", KEY)
    assert second.id != first.id and "address" in said[0]


@pytest.mark.parametrize("day,slot,text", [
    (24, "afternoon", "I need it before Friday, can you do tomorrow afternoon?"), (26, "afternoon", "I'll be back on Friday night, so Saturday afternoon"),
    (26, "morning", "shukravar tak bahar hoon, shanivar subah aana"), (26, "evening", "parso ke baad shaam ko"), (24, None, "send it before Friday"),
    (25, "evening", "after tomorrow, in the evening"), (25, None, "day after tomorrow"), (26, None, "शुक्रवार के बाद"),
])
def test_limits_and_absences_are_not_the_day_asked_for(day, slot, text):
    f = understand(text, WEDNESDAY.date())
    assert (f.day.day, f.slot) == (day, slot)


async def test_bad_input_never_crashes(w):
    conv, _ = await begin(w)
    for text in ("a\x00b", "\ud83d", "", "x" * 9000, "%s {name} {0}"):
        r = await w.http.post(f"/api/eval/conversations/{conv}/messages", content=json.dumps({"text": text}), headers={"content-type": "application/json"})
        assert r.status_code == 200, text[:10]
    token = (await w.http.post("/api/login", json={"name": "F", "password": "rescue-demo"})).json()["token"]
    w.http.headers["Authorization"] = f"Bearer {token}"
    write = f"/api/conversations/{conv}/write"
    assert (await w.http.post(write, json={"action": "reattempt", "date": "2026-13-45", "slot": "evening"})).status_code == 422
    assert (await w.http.post(write, json={"action": "address", "line1": "      ", "pincode": "400021"})).status_code == 422
    for body in ("[1]", "nope", "null", '"x"'):
        assert (await w.http.post("/api/webhooks/tms/hook-secret", content=body)).status_code == 422
    assert (await w.http.get("/a%00b")).status_code == 404
    assert "sqlalchemy_url" not in (await w.http.get("/..%2fapp%2fconfig.py")).text


async def test_reminder_waits_for_the_answer_to_its_own_question(w):
    conv, _ = await begin(w, "ADDRESS_ISSUE", ["Green Park colony, 560038"])
    w.clock.advance(minutes=61)
    await w.agent.remind_and_hand_over()
    assert (await load(w, conv)).stage == "landmark"
    await w.say(conv, "SBI ATM")
    assert (await load(w, conv)).draft["landmark"] == "SBI ATM"


async def test_a_finished_chat_stays_finished_after_hand_back(w):
    conv, _ = await begin(w, turns=["you idiots"])
    await w.agent.take_over(conv, "F")
    await w.agent.release(conv, "F")
    w.clock.advance(minutes=61)
    assert (await load(w, conv)).status == "done" and await w.agent.remind_and_hand_over() == (0, 0)


async def test_a_booking_made_by_a_person_counts_as_resolved(w):
    conv, _ = await begin(w)
    await w.agent.take_over(conv, "F")
    await w.agent.desk_write(conv, "F", "reattempt", SLOT)
    assert (await load(w, conv)).resolved_at


async def test_one_broken_conversation_does_not_block_the_others(make_world):
    down = {"now": False}
    async with make_world(faults=lambda r, _n: "500" if down["now"] else None, tms_write_deadline_s=0.2, tms_read_back_deadline_s=0.1) as w:
        convs = [(await begin(w, turns=["tomorrow evening"], awb=f"DLV{i}"))[0] for i in range(2)]
        down["now"] = True
        for c in convs:
            await w.say(c, "yes")
        down["now"] = False
        async with w.app.state.sessions() as s:
            (await s.get(Conversation, convs[0])).tms_key_enc = "damaged"
            await s.commit()
        assert await w.agent.settle_pending() == 1
        assert w.tms.events("DLV1")["REATTEMPT_SCHEDULED"] == 1


async def test_payment_link_can_be_asked_for_again(w):
    conv, _ = await begin(w, "COD_NOT_READY", ["pay online", "yes"])
    assert "https://pay" in await w.say(conv, "send me the payment link again")
    for t in ("tomorrow evening", "yes"):
        await w.say(conv, t)
    assert "https://pay" in await w.say(conv, "please send the UPI link once more")
    again, _ = await w.open("DLV1")
    assert again != conv and w.tms.events("DLV1")["PAYMENT_LINK_SENT"] == 1


async def test_dropping_a_change_keeps_the_booking(w):
    conv, _ = await begin(w, turns=["tomorrow evening", "yes", "make it morning"])
    assert "24 Dec, evening" in await w.say(conv, "no leave it")
    await w.say(conv, "cancel it")
    assert "24 Dec, evening" in await w.say(conv, "no no, sorry")
    assert (await load(w, conv)).status == "done" and w.tms.events("DLV1")["REATTEMPT_SCHEDULED"] == 1


async def test_a_wrong_saved_address_is_asked_for_again(w):
    conv, _ = await begin(w, "ADDRESS_ISSUE", ["Flat 3, Rose Villa, near City Mall, 411014", "yes"])
    assert "full address" in await w.say(conv, "sorry the address is wrong")


def test_public_defaults_are_safe():
    assert Settings(_env_file=None).demo_mode is False


def test_error_traces_keep_no_customer_text():
    try:
        raise ValueError("Flat 302 Shanti Apartments")
    except ValueError as exc:
        record = logging.LogRecord("x", 40, "f", 1, "job failed", (), (type(exc), exc, exc.__traceback__))
    text = SafeFormatter("%(message)s").format(record)
    assert "ValueError" in text and "test_double_check.py" in text and "Shanti" not in text


@pytest.mark.parametrize("text,secret", [("my pan is ABCDE1234F", "ABCDE1234F"), ("OTP is 4821", "4821"), ("otp hai 482", "482"), ("pin: 9921", "9921")])
def test_id_numbers_and_codes_are_masked(text, secret):
    assert secret not in mask(text)


async def test_broken_compressed_answers_are_retried(make_world):
    async with make_world() as w:
        conv, _ = await begin(w, turns=["tomorrow evening"])
        real, failed = w.tms.handle_async_request, []

        async def flaky(request):
            response = await real(request)
            if request.method == "POST" and not failed:
                failed.append(1)
                raise httpx.DecodingError("cut off", request=request)
            return response

        w.tms.handle_async_request = flaky
        assert "Done" in await w.say(conv, "yes") and w.tms.events("DLV1")["REATTEMPT_SCHEDULED"] == 1


async def test_an_impossible_key_is_refused_at_once(w):
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    r = await w.http.post("/api/eval/conversations", json={"awb": "DLV1", "tms_api_key": "ключ"})
    assert r.status_code == 401


def test_bought_elsewhere_is_a_return_and_not_a_dispute():
    text = "I already picked one up from Croma so I won't be needing yours"
    f = merge(understand(text, WEDNESDAY.date()), Reading(intents=["return_parcel", "already_received_or_paid"], day="none", slot="none", language="en"), WEDNESDAY.date())
    assert f.wants_return and not f.dispute


def test_the_llm_cannot_turn_a_no_into_a_yes():
    rules = understand("no no that is not right", WEDNESDAY.date())
    merged = merge(rules, Reading(intents=["yes"], day="none", slot="none", language="en"), WEDNESDAY.date())
    assert not merged.yes


async def test_a_crash_in_one_turn_hands_over_instead_of_going_silent(w):
    conv, _ = await begin(w)
    good = w.agent.graph

    class Broken:
        async def ainvoke(self, _state):
            raise RuntimeError("Flat 302")

    w.agent.graph = Broken()
    assert "delivery team" in await w.say(conv, "tomorrow evening")
    w.agent.graph = good
    assert (await load(w, conv)).status == "desk"


# Improvements


@pytest.fixture
async def desk(w):
    token = (await w.http.post("/api/login", json={"name": "Fatima", "password": "rescue-demo"})).json()["token"]
    w.http.headers["Authorization"] = f"Bearer {token}"
    return w


async def test_desk_queue_puts_repeat_failures_and_value_first(desk):
    for awb, attempt, amount in (("A", 1, 5000), ("B", 2, 300), ("C", 2, 900)):
        await begin(desk, turns=["I want to talk to a person"], awb=awb, attempt_no=attempt, cod_amount=amount)
    rows = (await desk.http.get("/api/shipments", params={"state": "desk"})).json()["rows"]
    assert [r["awb"] for r in rows] == ["C", "B", "A"]


async def test_quick_replies_speak_the_customers_language(desk):
    desk.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "ta")
    conv = (await desk.agent.start("DLV1", KEY))[0].id
    await desk.http.post(f"/api/conversations/{conv}/takeover")
    replies = (await desk.http.get(f"/api/conversations/{conv}/quick-replies")).json()
    assert len(replies) == 7
    for r in replies:
        assert any("\u0b80" <= c <= "\u0bff" for c in r["text"]), r
        assert (await desk.http.post(f"/api/conversations/{conv}/messages", json={"text": r["text"]})).status_code == 200


async def test_notes_are_for_colleagues_only(desk):
    conv, _ = await begin(desk)
    [row] = (await desk.http.get("/api/shipments")).json()["rows"]
    assert (await desk.http.post(f"/api/shipments/{row['id']}/notes", json={"text": "Called twice"})).status_code == 200
    detail = (await desk.http.get(f"/api/shipments/{row['id']}")).json()
    assert detail["timeline"][-1]["detail"] == {"text": "Called twice"} and detail["timeline"][-1]["actor"] == "Fatima"
    chat = (await desk.http.get(f"/api/chat/{detail['chat_token']}")).json()
    assert "Called twice" not in str(chat)


async def test_return_reasons_and_nobody_came_are_counted(desk):
    await begin(desk, "CUSTOMER_REFUSED", ["I got it cheaper in a shop, take it back", "yes"], awb="A")
    await begin(desk, "CUSTOMER_REFUSED", ["galti se order ho gaya, nahi chahiye", "haan"], awb="B")
    await begin(desk, turns=["Nobody came! come tomorrow evening", "yes"], awb="C")
    m = (await desk.http.get("/api/metrics")).json()
    assert m["return_reasons"] == {"Bought it elsewhere": 1, "Ordered by mistake": 1}
    assert m["claimed_no_visit"] == 1 and m["claimed_no_visit_by_city"] == {"Mumbai": 1}
    assert desk.tms.ships["A"]["timeline"][-1]["detail"] == "Bought it elsewhere"


async def test_webhook_is_registered_when_we_have_a_public_address(make_world):
    async with make_world(public_url="https://ndr.example/") as w:
        seen = []
        w.agent.clients.get(KEY).register_webhook = lambda url: _record(seen, url)
        await w.app.state.jobs.register_webhook()
        assert seen == ["https://ndr.example/api/webhooks/tms/hook-secret"]


async def _record(seen, url):
    seen.append(url)


async def test_pending_writes_survive_a_restart(tmp_path):
    from testkit.harness import world

    down = {"now": True}
    async with world(tmp_path / "x.db", at=datetime(2026, 12, 23, 10, tzinfo=IST), tms_write_deadline_s=0.2, tms_read_back_deadline_s=0.1,
                     database_url=f"sqlite+aiosqlite:///{tmp_path / 'x.db'}", faults=lambda r, _n: "500" if down["now"] and r.method == "POST" else None) as w:
        await begin(w, turns=["tomorrow evening", "yes"])
        ships = w.tms.ships, w.tms.ndrs
    async with world(tmp_path / "x.db", database_url=f"sqlite+aiosqlite:///{tmp_path / 'x.db'}") as again:
        again.tms.ships, again.tms.ndrs = ships
        assert await again.agent.settle_pending() == 1
        from sqlalchemy import select

        async with again.app.state.sessions() as s:
            assert [i.status for i in (await s.scalars(select(WriteIntent))).all()] == ["confirmed"]
        assert again.tms.events("DLV1")["REATTEMPT_SCHEDULED"] == 1


@pytest.mark.parametrize("typed,meant", [
    ("tomoorow evenign", "tomorrow evening"), ("tommorrow", "tomorrow"), ("cancle my order", "cancel my order"), ("real preson", "real person"),
    ("adress", "address"), ("order older mornings person", "order older mornings person"), ("reason refund evenings", "reason refund evenings"), ("parson aana", "parson aana"),
])
def test_one_letter_slips_in_keywords_are_mended(typed, meant):
    from app.nlu.text import mend

    assert mend(typed) == meant
