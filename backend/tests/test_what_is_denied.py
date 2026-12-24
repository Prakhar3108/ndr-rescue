"""A "not" only means something together with what it denies: the parcel, the return, a day, or our messages."""

import pytest

from app.nlu.understand import understand
from testkit.harness import WEDNESDAY

TODAY, TOMORROW, FRIDAY, SATURDAY = 23, 24, 25, 26


def read(text):
    return understand(text, WEDNESDAY.date())


@pytest.mark.parametrize("text", [
    "I did not refuse the parcel. Please deliver it tomorrow evening", "I never refused it", "who said I refused? I was waiting for it",
    "I haven't cancelled anything", "there is no need to return it", "I don't want to cancel", "do not return my parcel please", "it was not rejected by me",
    "I don't want it to be sent back", "please don't take it back", "Please don't send it back, I want it", "never asked you to cancel, bring it again",
    "maine refuse nahi kiya, kal shaam ko bhej do", "maine mana nahi kiya tha", "cancel nahi karna hai", "wapas mat bhejna, mujhe chahiye", "kisne bola maine refuse kiya",
    "return mat karo bhai", "maine kab mana kiya, bhej do",
    "मैंने मना नहीं किया था, कल शाम को भेज दीजिए", "मैंने रिफ्यूज नहीं किया", "वापस मत भेजिए, मुझे चाहिए", "कैंसल नहीं करना है", "किसने कहा मैंने मना किया",
    "நான் வேண்டாம்னு சொல்லல, நாளை மாலை அனுப்புங்க", "திருப்பி அனுப்பாதீங்க, எனக்கு வேணும்", "நான் மறுக்கவில்லை", "naan refuse pannala, naalaikku anuppunga", "cancel pannadhinga",
])
def test_denying_a_refusal_keeps_the_parcel(text):
    f = read(text)
    assert not f.wants_return and not f.not_ordered and not f.opt_out and f.wants_delivery


@pytest.mark.parametrize("text", [
    "I refused it because the colour was wrong, take it back", "I don't want it, return it", "not interested, cancel it", "no, cancel it", "yes I refused it", "I don't want this cancel it",
    "don't deliver it, send it back", "don't bring it again", "please don't send it", "do not deliver this parcel", "I did not like it, return it", "I have not used it, please take it back",
    "nahi chahiye, wapas le jao", "haan maine mana kiya tha, nahi chahiye", "mat bhejo, nahi chahiye", "abhi nahi, cancel kar do",
    "नहीं चाहिए, वापस ले जाइए", "मत भेजिए, रद्द कर दीजिए", "வேண்டாம், திருப்பி அனுப்புங்க", "வேண்டாம்", "vendam, cancel pannunga",
])
def test_a_real_return_is_still_a_return(text):
    f = read(text)
    assert f.wants_return and not f.opt_out


@pytest.mark.parametrize("text", [
    "don't send me messages", "do not message me", "don't text me again", "stop this", "don't send me anything", "never contact me again", "don't call me", "don't call or message",
    "I don't want your messages", "no messages please", "please stop these messages", "don't send me this again", "do not send any more", "stop them", "I am not interested in your messages",
    "don't message me. deliver it tomorrow", "message mat karo", "mujhe message mat bhejna", "aage se message nahi chahiye", "ye message band karo",
    "I don't wish to hear from you people again", "never ping me", "please end this chat", "आगे कोई संदेश न आए", "எதுவும் அனுப்ப வேண்டாம்",
    "take this number off your list", "remove my number please", "mera number hata do apni list se", "मेरा नंबर हटा दीजिए", "என் நம்பரை நீக்குங்க",
    "संदेश मत भेजिए", "मुझे मैसेज नहीं चाहिए", "மெசேஜ் அனுப்பாதீங்க", "மெசேஜ் வேண்டாம்", "message anuppadhinga",
])
def test_stop_in_any_form_still_counts(text):
    assert read(text).opt_out


@pytest.mark.parametrize("text,day,slot", [
    ("please don't send it today, tomorrow evening is fine", TOMORROW, "evening"), ("don't send it in the morning, evening is better", None, "evening"),
    ("don't send the parcel to my office, home only", None, None), ("don't send anyone today, come tomorrow morning", TOMORROW, "morning"),
    ("don't call, just ring the bell. tomorrow morning is fine", TOMORROW, "morning"), ("don't worry, I got your message. Deliver tomorrow morning", TOMORROW, "morning"),
    ("message me before coming, don't leave it at the gate", None, None), ("I don't have WhatsApp on my other phone, come tomorrow evening", TOMORROW, "evening"),
    ("don't know who sent this message, but tomorrow evening is ok", TOMORROW, "evening"), ("don't send your boy without calling me first", None, None),
    ("तुम लोग बेकार हो, परेशान मत करो।", None, None), ("mujhe pareshan mat karo", None, None),
    ("which team is winning? anyway, tomorrow evening", TOMORROW, "evening"), ("the end of this lane, come tomorrow morning", TOMORROW, "morning"),
    ("take my number and call me tomorrow morning", TOMORROW, "morning"), ("mera number le lo, kal subah aana", TOMORROW, "morning"),
    ("aaj mat bhejo, message mil gaya tha, kal subah aana", TOMORROW, "morning"), ("tension mat lo, message dekh liya, kal shaam ko aa jao", TOMORROW, "evening"),
    ("आज मत भेजिए, कल सुबह आइए", TOMORROW, "morning"), ("இன்னைக்கு அனுப்பாதீங்க, நாளைக்கு காலைல வாங்க", TOMORROW, "morning"),
])
def test_not_every_dont_is_a_stop(text, day, slot):
    f = read(text)
    assert not f.opt_out and not f.wants_return
    assert (f.day and f.day.day, f.slot) == (day, slot)


@pytest.mark.parametrize("text", ["it's my brother's birthday", "that's not what I asked", "what's this", "he's out"])
def test_the_s_in_its_is_not_a_yes(text):
    assert not read(text).yes
    assert read("s").yes and read("S").yes  # but people do type just that


@pytest.mark.parametrize("text,day,slot", [
    ("Nobody came today. Send it tomorrow evening", TOMORROW, "evening"), ("nobody came today please send tomorrow morning", TOMORROW, "morning"),
    ("your guy did not come today, bring it on friday afternoon", FRIDAY, "afternoon"), ("I waited at home all day today", None, None),
    ("I was out today, tomorrow evening please", TOMORROW, "evening"), ("today I was in a meeting, come tomorrow evening", TOMORROW, "evening"),
    ("I was home this morning and nobody rang the bell. Come on Friday afternoon", FRIDAY, "afternoon"),
    ("I missed your call this morning, come in the evening today", TODAY, "evening"), ("he came at 2 pm when I was sleeping, please come at 6 pm tomorrow", TOMORROW, "evening"),
    ("aaj main ghar pe nahi tha, kal subah bhejo", TOMORROW, "morning"), ("aaj subah koi nahi aaya, parso shaam ko aana", FRIDAY, "evening"),
    ("आज कोई नहीं आया, कल सुबह भेज दीजिए", TOMORROW, "morning"), ("मैं आज बाहर था, परसों दोपहर को आइए", FRIDAY, "afternoon"),
    ("இன்னைக்கு யாரும் வரல, நாளைக்கு காலைல வாங்க", TOMORROW, "morning"), ("innaikku yaarum varala, naalaikku kaalaila vaanga", TOMORROW, "morning"),
    ("இன்று நான் வீட்டில் இல்லை, நாளை மாலை வாருங்கள்", TOMORROW, "evening"),
    ("kal mera exam hai, parso shaam ko bhej dena", FRIDAY, "evening"), ("tomorrow is my brother's wedding. can you bring it on friday morning", FRIDAY, "morning"),
    ("kal subah tak paise aa jayenge, kal dopahar ko aana", TOMORROW, "afternoon"), ("நாளைக்கு எனக்கு எக்ஸாம் இருக்கு, சனிக்கிழமை மாலை வாங்க", SATURDAY, "evening"),
])
def test_what_happened_today_is_not_a_wish_for_today(text, day, slot):
    f = read(text)
    assert (f.day and f.day.day, f.slot) == (day, slot) and not f.day_past


@pytest.mark.parametrize("text,day,slot", [
    ("come today evening", TODAY, "evening"), ("I am home today, send it in the evening", TODAY, "evening"), ("can you come today evening, I was out earlier", TODAY, "evening"),
    ("I'll be home today after 5", TODAY, "evening"), ("I was busy, come today evening", TODAY, "evening"), ("I was out in the morning, now I am home, send it today evening", TODAY, "evening"),
    ("today is not possible, tomorrow morning", TOMORROW, "morning"), ("aaj shaam ko aa jao", TODAY, "evening"), ("आज शाम को भेज दीजिए", TODAY, "evening"),
    ("இன்று மாலை அனுப்புங்கள்", TODAY, "evening"), ("I was thinking tomorrow afternoon", TOMORROW, "afternoon"), ("can the boy who came yesterday come again tomorrow evening", TOMORROW, "evening"),
])
def test_real_wishes_for_today_still_count(text, day, slot):
    f = read(text)
    assert (f.day and f.day.day, f.slot) == (day, slot)
