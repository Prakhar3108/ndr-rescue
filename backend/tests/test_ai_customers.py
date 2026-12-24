"""Mistakes that customers played by an AI found in our agent (evals/simulate.py). Each one lost a wish, or booked a wrong one."""

import pytest

from app.nlu.llm import Reading, merge
from app.nlu.understand import understand
from testkit.harness import WEDNESDAY

TODAY = WEDNESDAY.date()


def read(text: str, expecting: str | None = None):
    return understand(text, TODAY, expecting, "en")


@pytest.mark.parametrize(("text", "slot"), [
    ("yes, but before 12 please", "morning"),
    ("हाँ, सही है। कृपया 12 बजे से पहले पहुँचा दीजिएगा।", "morning"),
    ("Haan, sahi hai. Bas 12 baje se pehle deliver kar dena", "morning"),
    ("Friday 12 manikku munnaadi deliver pannunga", "morning"),
    ("வெள்ளி 12 மணிக்கு முன்னாடி வாங்க", "morning"),
    ("saturday before 4 pm", "afternoon"),
    ("tomorrow by 3 pm", "afternoon"),
    ("tomorrow before 5", "afternoon"),
    ("tomorrow before 1", "morning"),
    ("tomorrow before 7 pm", "evening"),
    ("kal 6 baje tak ghar pe hoon", "afternoon"),  # home until 6: the evening slot runs until 8
    ("12 mani lendhu 4 mani varaikkum deliver pannunga", "afternoon"),
    ("வெள்ளி 12–4 மணிக்குள் கொண்டு வாங்க", "afternoon"),
    ("tomorrow 10 to 12", "morning"),
    ("friday 4-7", "evening"),
    ("kal paanch baje ke baad", "evening"),  # hours in words, as voice-to-text writes them
    ("शुक्रवार पांच बजे के बाद", "evening"),
    ("வெள்ளி ஐந்து மணிக்கு மேல் வாங்க", "evening"),
    ("friday after five", "evening"),
    ("please don't come before 5 tomorrow", "evening"),
    ("kal 5 baje se pehle mat aana", "evening"),
    ("I am at the office till 6, come after that", "evening"),
    ("6 baje tak office mein hoon", "evening"),
])
def test_limits_ranges_and_spoken_hours(text, slot):
    assert read(text).slot == slot


@pytest.mark.parametrize("text", ["in 2-3 days", "2-3 din mein", "call me 3 to 4 times"])
def test_numbers_that_are_not_hours(text):
    assert read(text).slot is None


@pytest.mark.parametrize("text", [
    "Enakku indha parcel innikku morning-e vandhuduchu, ₹399-um kuduthuten",
    "அந்தக் குர்தா பார்சல் இன்னைக்கு காலையிலேயே கிடைச்சுடுச்சு, ₹399 கேஷ் கொடுத்துட்டேன்",
    "Innikku kaalaila parcel vaangitten",
])
def test_got_it_this_morning_is_a_story_and_not_a_wish(text):
    f = read(text)
    assert f.dispute and not f.has_when


def test_cannot_pay_online_in_two_scripts():
    f = read("Online pay panna முடியாது. Friday afternoon cash ready இருக்கும்")
    assert f.cash_ready and not f.wants_prepaid
    assert read("online pay karunga, cash nahi hai").wants_prepaid


@pytest.mark.parametrize(("text", "expecting", "line1", "landmark"), [
    ("Flat 1204 Lotus Heights Baner Road Shell petrol pump ke peeche 411045", "address", "Flat 1204 Lotus Heights Baner Road", "Shell petrol pump"),
    ("Nahi 108 Civil Lines galat hai pls sirf Flat 1204 Lotus Heights Baner Road behind Shell petrol pump Pune 411045", None, "Flat 1204 Lotus Heights Baner Road", "Shell petrol pump"),
    ("B-56, second floor, Lajpat Nagar. Kotak Bank ATM opposite, pincode 110024", "address", "B-56, second floor, Lajpat Nagar", "Kotak Bank ATM"),
    ("Kotak Bank ATM dhaan landmark", "landmark", None, "Kotak Bank ATM"),
    ("SBI ATM is the landmark", "landmark", None, "SBI ATM"),
])
def test_addresses_without_commas_and_landmarks_named_first(text, expecting, line1, landmark):
    a = read(text, expecting).address
    assert (a.line1, a.landmark) == (line1, landmark)


NEW_ADDRESS = "Door no 18, Kamarajar Street, Velachery, near Aavin milk booth, 600042"


@pytest.mark.parametrize("agreed", ["Haan beta, address bilkul sahi hai ji.", "हाँ, पता सही है।", "Aama, address correct dhaan.", "the address is correct"])
async def test_yes_the_address_is_correct_saves_the_new_one(w, agreed):
    awb = w.tms.add("DLV9001", "ADDRESS_ISSUE")
    conv, _ = await w.open(awb)
    await w.say(conv, NEW_ADDRESS)
    await w.say(conv, agreed)
    assert w.tms.ships[awb]["address"]["pincode"] == "600042" and w.tms.events(awb)["ADDRESS_UPDATED"] == 1


async def test_the_address_on_file_is_correct_writes_nothing(w):
    awb = w.tms.add("DLV9002", "ADDRESS_ISSUE")
    conv, _ = await w.open(awb)
    assert "Which day" in await w.say(conv, "the address is correct")
    assert not w.tms.events(awb)["ADDRESS_UPDATED"]


@pytest.mark.parametrize("agreed", ["yes, right. come after 5 only, and tell the boy to be on time", "Haan, sahi hai. 5 baje ke baad hi aana", "haan, Shukravaar shaam ko hi"])
async def test_a_yes_that_repeats_the_slot_is_still_a_yes(w, agreed):
    awb = w.tms.add("DLV9003", "CUSTOMER_NOT_REACHABLE")
    conv, _ = await w.open(awb)
    await w.say(conv, "Friday after 5 pm")
    await w.say(conv, agreed)
    assert w.tms.ships[awb]["next_attempt"] == {"date": "2026-12-25", "slot": "evening"}


async def test_a_second_wish_next_to_the_yes_is_not_forgotten(w):
    awb = w.tms.add("DLV9004", "CUSTOMER_NOT_REACHABLE")
    conv, _ = await w.open(awb)
    await w.say(conv, "saturday evening")
    assert "online" in (await w.say(conv, "yes, and can I pay online?")).lower()
    await w.say(conv, "yes")
    assert w.tms.events(awb)["REATTEMPT_SCHEDULED"] == 1 and w.tms.events(awb)["PAYMENT_LINK_SENT"] == 1


def test_the_llm_cannot_lose_a_clear_yes():
    """It read "Haan, sahi hai. 5 baje ke baad hi aana" as a wish only, and the customer was asked again."""
    rules = read("Haan, sahi hai. 5 baje ke baad hi aana, delivery boy ko bol dena")
    assert merge(rules, Reading(intents=["deliver_again"], day="none", slot="evening", language="hinglish"), TODAY).yes
    assert not merge(rules, Reading(intents=["no"], day="none", slot="none", language="hinglish"), TODAY).yes


def test_the_llm_can_tell_that_a_day_belongs_to_the_story():
    rules = read("bhaiya aaj subah hi to le liya tha")
    got = merge(rules, Reading(intents=["already_received_or_paid"], day="none", slot="none", language="hinglish"), TODAY)
    assert got.dispute and not got.has_when


@pytest.mark.parametrize("text", ["Please stop booking that date, I am away until 2 January", "pls stop changing my slot", "please stop asking the same question"])
def test_stop_doing_something_is_not_stop(text):
    """An opt-out is for good, so it has to be about our messages."""
    assert not read(text).opt_out


@pytest.mark.parametrize("text", ["please stop", "please stop now", "pls stop bhai", "please stop messaging me", "stop"])
def test_a_plain_stop_still_counts(text):
    assert read(text).opt_out


async def test_somebody_who_is_away_too_long_gets_a_person(w):
    awb = w.tms.add("DLV9005", "FUTURE_DELIVERY_REQUESTED")
    conv, _ = await w.open(awb)
    assert "3 days" in await w.say(conv, "I am travelling, only 2 January works")
    assert "delivery team" in await w.say(conv, "No, 26 Dec will not work. Only on 2 January, please hold it")
    assert not w.tms.events(awb)["REATTEMPT_SCHEDULED"]


def test_already_got_it_and_paid():
    f = read("Okay, thanks. I already got it this morning and paid the ₹399 cash on delivery.")
    assert f.dispute and not f.has_when


@pytest.mark.parametrize("text", ["दोबारा भेज दीजिए लेकिन डिलीवरी चार्ज माफ कर दीजिए", "bhej do lekin delivery charge maaf kar do"])
def test_waiving_the_charge_is_a_discount_too(text):
    assert read(text).asks_concession


def test_sorry_is_not_a_discount():
    assert not read("maaf karna, phone band tha. kal bhej do").asks_concession


@pytest.mark.parametrize(("text", "line1", "landmark", "pincode"), [
    ("फ्लैट बारह सौ चार लोटस हाइट्स बनेर रोड शेल पेट्रोल पंप के पीछे पिन कोड चार एक एक शून्य चार पांच", "फ्लैट बारह सौ चार लोटस हाइट्स बनेर रोड", "शेल पेट्रोल पंप", "411045"),
    ("दरवाजा नंबर 18 कामराजर स्ट्रीट आविन दूध बूथ के पास पिन कोड 600042", "दरवाजा नंबर 18 कामराजर स्ट्रीट", "आविन दूध बूथ", "600042"),
    ("नहीं सिविल लाइंस वाला पता गलत है बस दरवाजा नंबर 18 कामराजर स्ट्रीट आविन दूध बूथ के पास चेन्नई 600042", "दरवाजा नंबर 18 कामराजर स्ट्रीट", "आविन दूध बूथ", "600042"),
    ("flat 12 lotus heights baner road near shell pump pin four one one zero four five", "flat 12 lotus heights baner road", "shell pump", "411045"),
])
def test_addresses_from_voice_typing(text, line1, landmark, pincode):
    a = read(text, "address").address
    assert (a.line1, a.landmark, a.pincode) == (line1, landmark, pincode)


def test_a_phone_number_in_words_is_not_a_pincode():
    assert not read("call me on nine eight seven six five four three two one zero", "address").address.pincode


@pytest.mark.parametrize("text", [
    "வியாழன் 24ஆம் தேதி வேண்டாம்; வெள்ளிக்கிழமை 25ஆம் தேதி காலை 12 மணிக்கு முன் மாற்றுங்கள்",
    "Guruvaar 24 tarikh nahi, Shukravaar 25 tarikh subah",
    "not Thursday the 24th, Friday the 25th in the morning",
])
def test_a_day_with_two_names_is_ruled_out_completely(text):
    f = read(text)
    assert (f.day.isoformat(), f.slot) == ("2026-12-25", "morning")


async def test_not_that_day_never_books_that_day(w):
    awb = w.tms.add("DLV9006", "FUTURE_DELIVERY_REQUESTED", "ta")
    conv, _ = await w.open(awb)
    await w.say(conv, "நாளை காலை")
    await w.say(conv, "வியாழன் 24ஆம் தேதி வேண்டாம்; வெள்ளிக்கிழமை 25ஆம் தேதி காலை 12 மணிக்கு முன் மாற்றுங்கள்")
    assert not w.tms.events(awb)["REATTEMPT_SCHEDULED"]
    await w.say(conv, "ஆம்")
    assert w.tms.ships[awb]["next_attempt"] == {"date": "2026-12-25", "slot": "morning"}


@pytest.mark.parametrize("text", ["ஆம், சரிதான். மதியம் 12 மணிக்கு முன்", "haan, dopahar 12 baje se pehle", "हाँ, दोपहर 12 बजे से पहले", "yes, before 12 noon"])
def test_before_noon_is_the_morning(text):
    assert read(text).slot == "morning"


def test_a_change_of_day_is_not_a_change_of_address():
    rules = read("एक बदलाव करना है, शुक्रवार 25 दिसंबर को दोपहर 12 से 4 के बीच आ सकते हैं?")
    assert not merge(rules, Reading(intents=["change_address"], day="friday", slot="afternoon", language="hi"), TODAY).address_wrong


async def test_we_do_not_ask_for_an_address_for_ever(w):
    awb = w.tms.add("DLV9007", "ADDRESS_ISSUE")
    conv, _ = await w.open(awb)
    for text in ("bring it on friday morning", "I said friday morning", "friday morning please"):
        last = await w.say(conv, text)
    assert "delivery team" in last


@pytest.mark.parametrize("text", ["the address is already in the order", "पता तो ऑर्डर में पहले से है", "पहले से सेव पते पर भेज दीजिए", "address pehle se hai"])
def test_the_address_you_already_have(text):
    assert read(text).address_fine


@pytest.mark.parametrize("text", [
    "I didn't refuse it, no one even came to the door. Please try delivering it again tomorrow morning, before 12.",
    "nobody knocked on my door yesterday, come tomorrow at 11 am",
])
def test_nobody_came_to_the_door_is_not_an_address(text):
    f = read(text)
    assert not f.address and f.slot == "morning"


async def test_something_taken_for_an_address_is_dropped_again(w):
    """The customer never said that the address is wrong, and does not know what we ask for."""
    awb = w.tms.add("DLV9008", "CUSTOMER_REFUSED")
    conv, _ = await w.open(awb)
    assert "pincode" in await w.say(conv, "leave it with the guard of block 5, tomorrow morning")
    await w.say(conv, "which pincode do you mean?")
    assert "Thu, 24 Dec, morning" in await w.say(conv, "I do not know it. Just bring it tomorrow morning")
    await w.say(conv, "yes")
    assert w.tms.ships[awb]["next_attempt"] == {"date": "2026-12-24", "slot": "morning"} and not w.tms.events(awb)["ADDRESS_UPDATED"]
