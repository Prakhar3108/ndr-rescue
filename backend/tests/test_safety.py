"""Legal's rules: personal data stays in, promises are never made, STOP means stop."""

import logging

import pytest

from app.agent import templates
from app.agent.speak import promise_in
from app.nlu.llm import LlmReader, LlmResult, Reading
from app.pii import PiiLeak, PiiLogFilter, check_egress, mask

NAME, ADDRESS = "Kavya Sharma", {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"}


class SpyLlm(LlmReader):
    """Records what would have been sent to the provider."""

    def __init__(self, reading: Reading | None = None):
        self.model, self.sent, self.reading = "spy", [], reading
        self._rates = (0.1, 0.5, 90)

    def available(self, _today):
        return True

    async def read(self, masked_text, waiting_for, reason, today):
        self.sent.append(masked_text)
        return LlmResult(self.reading, self.model, 400, 30, 5, None if self.reading else "Timeout")


@pytest.mark.parametrize("text", [
    "call me on 9876543210", "+91 98765 43210", "98765-43210 pe call karo", "mera number ९८७६५४३२१० hai", "mail kavya@example.com",
    "my id is kavya@okaxis", "I am Kavya Sharma", "awb DLV88C6100000", "pin 400013", "nine eight seven six five four three two one zero", "it is 98 765 43 210",
])
def test_personal_details_are_masked(text):
    masked = mask(text, NAME, ADDRESS)
    check_egress(masked, NAME, ADDRESS)
    for secret in ("98765", "43210", "765", "Kavya", "kavya", "Sharma", "88C61", "400013", "seven six five"):
        assert secret not in masked


@pytest.mark.parametrize("text", ["I live near Hanuman temple", "Shivaji Colony mein hoon", "flat 302 second floor", "गांधी नगर में हूँ", "காந்தி தெரு"])
def test_anything_like_an_address_is_blocked_from_leaving(text):
    with pytest.raises(PiiLeak):
        check_egress(mask(text, NAME, ADDRESS), NAME, ADDRESS)


async def test_the_llm_never_sees_an_address(make_world):
    spy = SpyLlm()
    async with make_world(llm=spy) as w:
        w.tms.add("DLV1", "ADDRESS_ISSUE", "en")
        conv, _ = await w.open("DLV1")
        for t in ("Flat 302, Shanti Apartments, near SBI ATM, 560038", "blah blah something odd here", "yes", "zxcv qwer asdf uiop hjkl"):
            await w.say(conv, t)
        assert spy.sent  # it was asked about the last message, and only that
        assert not any(s in sent for sent in spy.sent for s in ("302", "Shanti", "SBI", "560038"))


async def test_the_llm_helps_with_odd_wording_but_cannot_write_or_overrule_stop(make_world):
    spy = SpyLlm(Reading(intents=["deliver_again"], day="tomorrow", slot="evening", language="en"))
    async with make_world(llm=spy) as w:
        w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
        conv, _ = await w.open("DLV1")
        reply = await w.say(conv, "swing round once the sun has set on the morrow, good fellow")
        assert "Thu, 24 Dec, evening" in reply and "YES" in reply
        assert w.tms.ships["DLV1"]["next_attempt"] is None  # still needs the customer's yes
        await w.say(conv, "STOP")
        assert w.tms.ships["DLV1"]["opted_out"]


async def test_an_llm_outage_does_not_stop_the_conversation(make_world):
    async with make_world(llm=SpyLlm(None)) as w:
        w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
        conv, _ = await w.open("DLV1")
        assert "Which day" in await w.say(conv, "lorem ipsum dolor sit amet")
        await w.say(conv, "tomorrow evening")
        assert "Done" in await w.say(conv, "yes")


def test_logs_carry_no_numbers_mails_or_keys():
    record = logging.LogRecord("x", 20, "f", 1, "phone %s mail %s key %s", ("9876543210", "a@b.com", "tms_abc123"), None)
    PiiLogFilter().filter(record)
    assert record.getMessage() == "phone [NUMBER] mail [EMAIL] key [KEY]"


async def test_no_customer_data_reaches_the_logs(w, caplog):
    caplog.set_level(logging.DEBUG)
    w.tms.add("DLV1", "ADDRESS_ISSUE", "en")
    conv, _ = await w.open("DLV1")
    for t in ("Flat 302, Shanti Apartments, near SBI ATM, 560038. Call 9876543210", "yes"):
        await w.say(conv, t)
    ours = "\n".join(r.getMessage() for r in caplog.records if r.name in ("tms", "writeback", "agent", "jobs", "llm", "app"))
    assert not any(s in ours for s in ("Shanti", "560038", "9876543210", "Kavya", "9167021521"))


async def test_the_full_phone_number_is_never_stored(w):
    from sqlalchemy import text

    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    await w.open("DLV1")
    async with w.app.state.sessions() as s:
        row = str((await s.execute(text("select * from shipments"))).all())
    assert "9167021521" not in row and "521" in row


def test_every_template_exists_in_four_languages_and_promises_nothing():
    for key, versions in templates._T.items():
        assert len(versions) == 4 and all(versions), key
        fields = [sorted(set(_fields(v))) for v in versions]
        assert all(f == fields[0] for f in fields), f"{key}: placeholders differ {fields}"
        assert not any(promise_in(v) for v in versions), key


def _fields(text):
    from string import Formatter

    return [name for _, name, _, _ in Formatter().parse(text) if name]


@pytest.mark.parametrize("text,bad", [
    ("I'll give you 10% off if you take it", True), ("You will get a full refund", True), ("free delivery this time", True), ("आपको रिफंड मिल जाएगा", True),
    ("Sorry, we cannot give a discount", False), ("refund nahi de sakte", False), ("We will come tomorrow", False),
])
def test_promise_guard(text, bad):
    assert bool(promise_in(text)) is bad


async def test_stop_is_final(w):
    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    conv, _ = await w.open("DLV1")
    assert "not get any more" in await w.say(conv, "STOP")
    assert await w.say(conv, "tomorrow evening") == "" and await w.say(conv, "STOP") == ""
    assert w.tms.events("DLV1")["CUSTOMER_OPTED_OUT"] == 1
    w.clock.advance(hours=5)
    assert await w.agent.remind_and_hand_over() == (0, 0)
    assert (await w.open("DLV1"))[1] == ""  # a new conversation stays silent too


async def test_stop_is_obeyed_even_when_the_tms_is_down(make_world):
    down = {"now": False}
    async with make_world(faults=lambda *_: "500" if down["now"] else None, tms_write_deadline_s=0.2, tms_read_back_deadline_s=0.1) as w:
        w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
        conv, _ = await w.open("DLV1")
        down["now"] = True
        assert "not get any more" in await w.say(conv, "STOP")
        assert await w.say(conv, "hello") == ""
        down["now"] = False
        await w.agent.settle_pending()
        assert w.tms.ships["DLV1"]["opted_out"] and await w.say(conv, "hello") == ""


async def test_stop_works_while_a_person_is_typing(w):
    from app.agent.service import NotAllowed

    w.tms.add("DLV1", "CUSTOMER_NOT_REACHABLE", "en")
    conv, _ = await w.open("DLV1")
    await w.agent.take_over(conv, "Fatima")
    assert await w.say(conv, "tomorrow") == ""
    await w.say(conv, "please stop messaging me")
    with pytest.raises(NotAllowed):
        await w.agent.human_message(conv, "Fatima", "Hello, one more thing")


async def test_stop_covers_all_shipments_of_the_same_phone_in_the_pilot(w):
    from testkit.harness import KEY

    for awb in ("DLV1", "DLV2"):
        w.tms.add(awb, "CUSTOMER_NOT_REACHABLE", "en", phone="9000000001")
    conv, _ = await w.agent.start("DLV1", KEY)
    await w.agent.handle(conv.id, "STOP")
    second, said = await w.agent.start("DLV2", KEY)
    assert said == [] and second.status == "opted_out"
