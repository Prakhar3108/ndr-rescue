"""Find the day and slot a customer means, in four languages.

The hard parts: "kal" is both yesterday and tomorrow, people say what does NOT work first ("kal nahi, parso
aana"), and they tell us what happened before they say what they want ("nobody came today, send it tomorrow").
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from .text import words

PAST, TOO_FAR = -1, 99  # offsets with a special meaning
MANY = 12  # nobody names more days than this; a message made of 500 is an attack on our time

_RELATIVE: list[tuple[int, re.Pattern]] = [
    (PAST, words(r"yesterday|day before yesterday|last (?:night|week|time)|beeta kal|nettru|neththu", r"बीता कल|बीते कल", r"நேற்று|முந்தாநாள்")),
    (3, words(r"tarso+n?|narso+n?", r"तरसों|नरसों")),
    (2, words(
        r"(?:the )?day after (?:tomorrow|tmrw|tmr|tomo)|day after|overmorrow|parso+n?|parsu|naalai ?maru\w*|naala+n\w*|nalann\w*|naalanaiku|nalanaiku",
        r"परसों|परसो", r"நாளை ?மறுநாள்|நாளை ?மறுதினம்|மறுநாள்|நாளன்னைக்கு|நாளான்னைக்கு|நாளன்னிக்கு|நாளண்ணைக்கு")),
    (1, words(r"tomorrow|tommorow|tommorrow|tomorow|tomorro|tmrw|tmr|tmw|tomo|2moro|next day|kal|naalai\w*|naalaiku|naala(?:kku|ki|iki)?|nalai\w*|nalaiku|naleku|nalaki",
              r"कल", r"நாளை|நாளைக்கு|நாளைக்")),
    (0, words(r"today|2day|tonight|this (?:morning|afternoon|evening)|aaj|aj|innaiku|innaikku|innikku|inniki|indru|inru",
              r"आज", r"இன்று|இன்றைக்கு|இன்னைக்கு|இன்னிக்கு")),
]
_FAR = words(
    r"next (?:week|month|year)|after (?:a|one|1|two|2) (?:week|month)s?|in (?:a|one|1|two|2) (?:week|month)s?|(?:agle|agli|next) (?:hafte|haftey|week|mahine|month)|(?:ek|do|1|2) (?:hafte|haftey|mahine) (?:ke )?baad|"
    r"adutha (?:vaaram|varam|maasam|maadham)|end of (?:the )?month|month end|new year",
    r"अगले (?:हफ्ते|सप्ताह|महीने)|(?:एक|दो) (?:हफ्ते|सप्ताह|महीने) (?:के )?बाद", r"அடுத்த (?:வாரம்|மாதம்)|ஒரு வாரம்",
)
_NUMBER = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10, "ek": 1, "do": 2, "teen": 3,
           "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "ek do": 2, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाच": 5,
           "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3, "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5,
           "rendu": 2, "moonu": 3, "naalu": 4, "anju": 5}
_N = r"(\d{1,2}|" + "|".join(sorted(_NUMBER, key=len, reverse=True)) + r")"
_IN_DAYS = re.compile(
    rf"(?:(?:after|in|within) {_N} days?|{_N} days? (?:later|after|from now)|{_N} (?:din|दिन) (?:ke |के )?(?:baad|bad|बाद|mein|me|में)|"
    rf"{_N} (?:naal|naala|நாள்|நாட்கள்|நாளில்|நாட்களில்)\S* ?(?:kazhi\w*|kalichu|kazhichu|aprom|கழித்து|கழிச்சு|பிறகு|அப்புறம்)?)"
)
_WEEKDAYS: list[tuple[int, re.Pattern]] = [
    (0, words(r"monday|mon|som[vw]a+r|thingal\w*|thingakizhamai", r"सोमवार", r"திங்கள்|திங்கட்")),
    (1, words(r"tuesday|tues?|mangal[vw]a+r|sevvai\w*|chevvai\w*", r"मंगलवार|मंगल", r"செவ்வாய்")),
    (2, words(r"wednesday|wed|budh[vw]a+r|budhan\w*|pudhan\w*", r"बुधवार", r"புதன்")),
    (3, words(r"thursday|thurs?|thu|guru[vw]a+r|veer[vw]a+r|brihaspati[vw]a+r|viyazhan\w*|vyazhan\w*", r"गुरुवार|वीरवार|बृहस्पतिवार", r"வியாழன்|வியாழக்")),
    (4, words(r"friday|fri|shukra[vw]a+r|sukra[vw]a+r|jumma|velli\w*", r"शुक्रवार|जुम्मा", r"வெள்ளி")),
    (5, words(r"saturday|shani[vw]a+r|shanichar|sanikizhamai|sani|(?:this )?weekend", r"शनिवार", r"சனி")),
    (6, words(r"sunday|ravi[vw]a+r|it[vw]a+r|et[vw]a+r|nyayiru|nyaayiru|gnayiru", r"रविवार|इतवार", r"ஞாயிறு|ஞாயிற்று")),
]
_MONTHS = {m: i + 1 for i, names in enumerate([
    "january jan जनवरी ஜனவரி", "february feb फरवरी பிப்ரவரி", "march mar मार्च மார்ச்", "april apr अप्रैल ஏப்ரல்",
    "may मई மே", "june jun जून ஜூன்", "july jul जुलाई ஜூலை", "august aug अगस्त ஆகஸ்ட்",
    "september sept sep सितंबर செப்டம்பர்", "october oct अक्टूबर அக்டோபர்", "november nov नवंबर நவம்பர்",
    "december dec दिसंबर டிசம்பர்"]) for m in names.split()}
_M = "(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + ")"
_DATES = [
    re.compile(rf"(?<!\d)(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m>{_M[1:-1]})(?![a-z])"),
    re.compile(rf"(?<![a-z])(?P<m>{_M[1:-1]}) (?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)"),
    re.compile(r"(?<![\d/-])(?P<d>\d{1,2})[/-](?P<n>1[0-2]|0?[1-9])(?:[/-](?:20)?\d{2})?(?![\d/-])"),
    re.compile(r"(?<!\d)(?P<d>\d{1,2})(?:st|nd|rd|th)(?! (?:half|time|attempt|cross|floor|main|street|block|stage|phase|lane|avenue|sector|road|class))"),
    re.compile(r"(?<!\d)(?P<d>\d{1,2}) ?(?:tarikh|tareekh|taarikh|तारीख|தேதி|ம் தேதி|ஆம் தேதி|thethi|date)"),
]

_SLOTS: list[tuple[str, re.Pattern]] = [
    ("morning", words(r"(?:before|by) (?:noon|lunch|midday|12(?: ?pm| noon)?)|(?:do?pa+ha+r|lunch)(?: ke| me| mein)?(?: 12 *(?:baje)?)? (?:se|ke) pehle|ma[td]h?iya\w* 12 *mani\w* *(?:munn\w*|kulla)|early (?:in the )?(?:day|morning)|forenoon",
                      r"दोपहर(?: के| में)?(?: 12 *(?:बजे)?)? (?:से|के) पहले", r"மதியத்துக்கு முன்|மதியத்திற்கு முன்|மதியம் 12 *மணிக்கு(?:ள்| ?முன்)")),
    ("afternoon", words(r"after ?-?noon|noon|lunch(?: ?time)?|second half|2nd half|do?pa+ha+r|dope?ha?r|dupa?her|dupahar|mathiyam\w*|madhiyam\w*|mathiyanam|mathyanam",
                        r"दोपहर", r"மதியம்|மதியத்|பிற்பகல்|மத்தியான")),
    ("morning", words(r"morning|mrng|mornin|first half|1st half|subah?|subha|subeh|savere|sawere|kaalai\w*|kalaila|kalai", r"सुबह|सवेरे|प्रातः", r"காலை")),
    ("evening", words(r"evening|evng|eve|evenin|night|tonight|after (?:office|work)|office ke baad|shaa?a?m|sha+m|raat|raath|maalai\w*|malaila|malai|saa?yan(?:g|d|th)\w*|iravu|nightla",
                      r"शाम|रात|ऑफिस के बाद", r"மாலை|சாயங்கால|சாய்ந்தர|இரவு|நைட்")),
]
_CLOCK = re.compile(
    r"(?<![\d/-])(?P<h>1[0-2]|0?[1-9])(?:[:.](?P<min>[0-5]\d))?\s*(?P<to>(?:-|to|se|से|and|till)\s*(?:1[0-2]|0?[1-9])(?:[:.][0-5]\d)?\s*)?"
    r"(?P<u>(?:am|pm|a\.m\.?|p\.m\.?|baje|bje|o'?clock)(?![a-z])|बजे|மணி|mani(?:kku|ku)?(?=kulla|[^a-z]|$))"
)
_BARE_HOUR = re.compile(
    r"(?:(?:after|before|by|around|till|until|post|between|at) (?P<h1>1[0-2]|[1-9])(?! ?(?:days?|din|hours?|weeks?|minutes?|\d|%))|"
    r"(?<!\d)(?P<h2>1[0-2]|[1-9]) *(?:ke baad|se pehle|ke pehle|के बाद|से पहले|tak|तक|k?ku (?:mela|apram|aprom|munn\w*)|க்கு ?(?:மேல|அப்புறம்|பிறகு|முன்|உள்)))(?![\d/])"
)
_BARE_RANGE = re.compile(  # "10 to 12", "12-4", but not "2-3 days"
    r"(?<![\d/:.-])(?P<h>1[0-2]|[1-9]) ?(?:-|to|se|till) ?(?P<e>1[0-2]|[1-9])(?![\d/:.-]| ?(?:days?|din|weeks?|months?|min\w*|hours?|hrs?|times?|baar|people|items?|%|दिन|बार|நாள்))")
_BY_AHEAD = re.compile(r"(?:before|by|within|(?P<until>till|until|upto|up to)) (?:the )?$")
_BY_BEHIND = re.compile(r"^ ?(?:(?:se|ke|से|के) (?:pehle|pahle|phle|पहले)|(?:ke|के) (?:andar|अंदर)|kulla|munn|க்குள்|(?:க்கு)? ?முன்|(?P<until>tak|तक|varai|vara?ikk|வரை))")
# Said the other way round, both mean "after": "don't come before 5", "I am at the office till 6"
_H = r"(?:1[0-2]|0?[1-9])"
_OCLOCK = r"(?: ?(?:pm|baje|बजे|mani\w*|மணி\S*))?"
_NOT_BEFORE = re.compile(
    rf"(?:don't|do not|dont|not|never|nobody|no one)(?: \w+){{0,4}} (?:before|till|until) (?P<a>{_H}){_OCLOCK}(?![\d:])|"
    rf"(?<!\d)(?P<b>{_H}){_OCLOCK} ?(?:se |से |ke |के )?(?:pehle|pahle|पहले|munn\w*|முன்\S*)(?: \S+)? (?:mat|nahi+n?|na|मत|नहीं|venda+m|vena+m|வேண்டாம்|வேணாம்|வராதீ\S*)(?![a-z])|"
    rf"(?:office|work|busy|out|away|college|school|class|meeting|duty|shift)(?: \w+){{0,2}} (?:till|until|upto|up to) (?P<c>{_H}){_OCLOCK}(?![\d:])|"
    rf"(?<!\d)(?P<d>{_H}){_OCLOCK} (?:tak|तक|varai\w*|வரை\S*)(?: \S+)? (?:office|busy|bahar|duty|kaam|work|college|class|velai|ऑफिस|दफ्तर|बाहर|व्यस्त|काम|ड्यूटी|ஆபீஸ|ஆபிஸ|வேலை)\w*")
_HOURS = {word: n + 1 for n, names in enumerate([
    "one ek एक onnu ஒன்று", "two do दो rendu இரண்டு ரெண்டு", "three teen तीन moonu மூன்று மூணு", "four char chaar चार naalu நான்கு நாலு", "five paanch panch पांच anju ஐந்து அஞ்சு",
    "six chhe che chah छह छः छे aaru ஆறு", "seven saat सात ezhu ஏழு", "eight aath आठ ettu எட்டு", "nine nau नौ ombadhu onbadhu ஒன்பது ஒம்பது", "ten das दस pathu பத்து",
    "eleven gyarah gyaarah ग्यारह padhinonnu பதினொன்று பதினோரு", "twelve barah baarah बारह pannendu pannandu பன்னிரண்டு பன்னண்டு"]) for word in names.split()}
_SPOKEN_HOUR = re.compile(
    r"(?<![a-z\u0900-\u0963\u0b80-\u0bff])(?:" + "|".join(sorted(_HOURS, key=len, reverse=True)) + r")(?= ?(?:baje|bje|बजे|o'?clock|pm\b|am\b|mani|மணி)|க்கு ?(?:மேல|முன்|அப்புறம்|பிறகு))|"
    r"(?<=after |efore )(?:" + "|".join(w for w in _HOURS if w.isascii()) + r")(?![a-z]| ?(?:days?|weeks?|months?|hours?|minutes?|din))")
_24H = re.compile(r"(?<!\d)(?P<h>1[3-9]|2[0-2])[:.](?:[0-5]\d)(?!\d)")

_CLAUSE = re.compile(r"[,.!?;।\n]+|(?<![a-z])(?:but|lekin|magar|because|kyu+nki|isliye|so|then|instead)(?![a-z])|लेकिन|मगर|इसलिए|क्योंकि|ஆனால்|ஆனா")
_NEG_AHEAD = words(  # English puts the "not" before the day
    r"not|don't|dont|do not|can't|cant|cannot|won't|wont|never|avoid|except|isn't|unavailable|instead of|rather than|"
    r"(?:am|i'm|im|i'll be|will be|be) (?:busy|out|away|travell?ing|unavailable)")
_NEG_BEHIND = words(  # Hindi and Tamil put it after; English sometimes does
    r"nahi+n?|nai|mat|na(?= )|venda+m?|vena+m|illa+i?|mudiya\w*|maa?tt?en|matten|[a-z]+a(?:dh|th)(?:i|ee|e)ng\w*|bahar|busy|(?:is |are |will )?not|won't|can't|doesn't|isn't|not possible|(?:ke )?bajay|ki jagah",
    r"नहीं|मत|बाहर|व्यस्त|के बजाय|की जगह", r"வேண்டாம்|வேணாம்|இல்லை|இல்ல|முடியாது|\S*\u0bbeதீ|\S*\u0bbeதே|வெளியே|பதிலாக|\S*மாட்டே|\S*மாட்டோ")
_PAST_AFTER = words(r"tha|thi|aaya|aya|gaya|aaye|kiya|bola|bheja", r"था|थी|थे|आया|गया|किया|बोला")
# The verb next to a day tells whether it is part of the story or of the wish. English verbs come before the day,
# Indian ones after it: "nobody came today", "aaj koi nahi aaya".
_HAPPENED = (r"(?:did not|didn'?t|never|could not|couldn'?t|supposed)(?: to)?(?: \w+)?|came|went|waited|was|were|wasn'?t|weren'?t|had|missed|called|rang|knocked|visited|tried|received|"
             r"reached|arrived|showed up|turned up|slept|forgot|saw|got (?:it|them|mine|(?:a|the|your|his|my|no) \w+)|paid|collected|handed|picked")
_ASKED_FOR = (r"send|deliver|bring|come|drop|give|book|schedule|reschedule|arrange|try|please|pls|plz|kindly|can|could|prefer|want|need|make it|thinking|hoping|planning|asked|told|said")
_SUITS = r"ok|okay|fine|good|great|better|best|perfect|works?|suits?|possible|convenient|free|available"
_ENGLISH_VERB = re.compile(rf"(?<![a-z'])(?:(?P<past>{_HAPPENED})|(?P<wish>{_ASKED_FOR}))(?![a-z'])")
_ENGLISH_AFTER = re.compile(rf"(?<![a-z'])(?:(?P<past>{_HAPPENED})|(?P<wish>{_ASKED_FOR}|{_SUITS}))(?![a-z'])")
_INDIAN_PAST = words(
    r"tha|thi|aaya|aya|aayi|gaya|gayi|aaye|gaye|kiya|bola|bheja|mila|mili|varala(?!a?m)\w*|varavill?ai|vandh?(?:aa?nga|aaru?|(?:u|i)?(?:du|ru)?chu|achu)|k[ie]dai?ch\w*|vaangit\w*|k[uo]duthut\w*|irund?h?en|irunthen|pon(?:en|om)|poirundh\w*|edukkala\w*|pannala\w*",
    r"था|थी|थे|आया|आए|आई|गया|गई|गए|किया|बोला|मिला|मिली",
    r"வரல(?![\u0b80-\u0bff])|வரலை|வரவில்லை|வரவே இல்ல|வந்தார்|வந்தாங்க|வந்தாரு|வந்துச்சு|வந்துடுச்சு|வந்துருச்சு|வந்தாச்சு|கிடைச்ச|கிடைச்சு|கிடைச்சி|கிடைத்த|வாங்கிட்ட|வாங்கின|கொடுத்துட்ட|குடுத்துட்ட|இருந்தேன்|இருந்தோம்|போயிருந்|போனேன்|போயிட்டேன்|எடுக்கல|எடுக்கவில்லை|பண்ணல|கிடைக்கல")
_INDIAN_WISH = words(
    r"bhej(?!a(?![a-z]))\w*|bhijwa\w*|aana|aao|aajao|aa ?ja\w*|aaiy\w*|laana|lao|le ?aa\w*|la ?do|de ?(?:do|dena|dijiye|jana|jao)|kar ?(?:do|dena|dijiye)|karo|kijiye|chah?iye?|chalega|chalegi|theek|thik|sahi|"
    r"anupp?u\w*|vaa?nga\w*|varala+m|kond?u\w*|kudu\w*|venum\w*|vendum\w*|pannu?nga",
    r"भेज(?!ा)\S*|आना|आओ|आइए\S*|आ जा\S*|लाना|लाओ|ले आ\S*|दे (?:दो|देना|दीजिए|जाना)|कर (?:दो|देना|दीजिए)|करो|कीजिए|चाहिए|चलेगा|ठीक|सही|डिलीवर\S*",
    r"அனுப்பு|அனுப்பலாம்|வாங்க|வாருங்கள்|வரலாம்|வரவும்|வரட்டும்|கொண்டு|கொடு|வேணும்|வேண்டும்|பண்ணுங்க|செய்யுங்கள்|ஓகே|சரி")
_UNTIL = re.compile(r" ?(?:tak|तक|varai|வரை)(?![a-z])")
_JOINS = re.compile(r"\s*(?:(?:in|at|the|by|on|around|about|of|after|before|ko|ke|ki|mein|me|se|को|के|में|से)\s+)*")
_LIST = re.compile(r"\s*(?:or|and|/|ya|aur|या|और|அல்லது)?\s*")
_INSTEAD = re.compile(r"^\W*(?:or|otherwise|else|if not|warna|ya|nahi to|या|वरना|அல்லது)(?![a-z])|(?<![a-z])also(?![a-z])")
_SMALL_WORD = re.compile(r"(?<![a-z])(?:in|at|the|by|on|around|of|after|before|ok|yes|haan|ko|ke|ki|mein|me|se)(?![a-z])|[\W_]+|को|के|में|से|हां")
_CORRECTION = words(
    r"actually|no|nope|sorry|wait|instead|rather|i mean|make (?:it|that)|change (?:it )?to|nahi+n?|nai|balki|matlab|illa+i?", r"नहीं|बल्कि|मतलब|नही", r"இல்லை|இல்ல|அல்ல")
# A day can be a limit or an absence instead of a wish: "before Friday", "I'm back on Friday", "shukrawar tak bahar hoon"
_EARLIER = re.compile(r"(?:before|prior to) (?:the |this )?$")
_LATER = re.compile(r"(?<!day )(?:after) (?:the |this )?$")
_AWAY = re.compile(r"(?:until|till|untill|upto|up to|(?:back|return\w*|home|free) (?:only )?(?:on|by|from)|(?:back|returning)) (?:the |this )?$")
_EARLIER_BEHIND = re.compile(r"^ (?:ke|se|के|से) (?:pehle|pahle|पहले)|^\S* முன்")
_LATER_BEHIND = re.compile(r"^ (?:ke|के) (?:baad|बाद)|^\S* (?:பிறகு|அப்புறம்)")
_AWAY_BEHIND = re.compile(r"^ (?:tak|तक)(?![a-z])|^ ?(?:varai|வரை)")
_POLITE_NOT = re.compile(r"(?:can't|cant|couldn't|won't|why not|why don't) (?:you|we|u)|why not|if not")


@dataclass
class When:
    day: date | None = None
    too_far: bool = False  # "next week": later than we can book, with no exact date
    past: bool = False
    slot: str | None = None
    exact: bool = False  # a calendar date ("the 25th"), not "tomorrow" or "Friday"
    spans: list[tuple[int, int]] | None = None


def find_when(text: str, today: date) -> When:
    """`text` must be norm()-ed and free of address parts."""
    text = _POLITE_NOT.sub(lambda m: "~" * len(m[0]), text)  # every change keeps the length, so that positions still fit
    text = _SPOKEN_HOUR.sub(lambda m: str(_HOURS[m[0]]).ljust(len(m[0])), text)
    text = _NOT_BEFORE.sub(lambda m: f"after {next(filter(None, m.groups()))}".ljust(len(m[0]), "~"), text)
    days = _day_mentions(text, today)
    slots = _slot_mentions(text, days)
    out = When(spans=[m[:2] for m in days + slots])
    days, slots = days[:MANY], slots[:MANY]

    weight = _weigh(text, days + slots)
    good_slots = [m for m in _drop_negated(text, slots) if weight[m[:2]] >= 0]
    good_days = [m for m in _drop_negated(text, days) if weight[m[:2]] >= 0]
    if not good_days and good_slots:  # "not tomorrow morning, evening" rules out the morning, not the day
        lost = [s for s in slots if s not in good_slots]
        good_days = [d for d in days if any(0 <= s[0] - d[1] <= 6 or 0 <= d[0] - s[1] <= 6 for s in lost)]
    kept = _last_word(text, _wishes(text, _heaviest([m for m in good_days if m[2] != PAST], weight)))
    if kept:
        values = [m[2] for m in kept]
        concrete = [v for v in values if v != TOO_FAR]
        # "25 Dec, Friday" names one day twice: a written date wins over a weekday or relative word
        value = concrete[0] if concrete else TOO_FAR
        if isinstance(value, date):
            out.day, out.past = value, value < today
            out.exact = any(m[2] == value and any(p.search(text[m[0] : m[1]]) for p in _DATES) for m in kept)
        else:
            out.too_far = True
    good_slots = _last_word(text, _heaviest(good_slots, weight))
    if good_slots:  # "at work till 6, so Saturday around 1 pm": the time closest to the day counts
        best = min(("name", "clock", "bare").index(m[3]) for m in good_slots)
        good_slots = [m for m in good_slots if ("name", "clock", "bare").index(m[3]) == best]
        anchor = kept[0][0] if kept else 0
        out.slot = min(good_slots, key=lambda m: abs(m[0] - anchor))[2]
    return out


def _weigh(text: str, mentions: list[tuple]) -> dict[tuple, int]:
    """How much a day or slot looks like the wish: 2 it goes with "send" or "bhejo", 1 it stands alone,
    0 it is said about something else ("tomorrow is my exam"), -1 it tells what happened ("nobody came today")."""
    groups: list[list[tuple]] = []  # days and slots said in one breath: "tomorrow evening", "at 6 pm on Friday"
    for m in sorted(mentions, key=lambda m: m[:2]):
        if groups and _one_breath(text, groups[-1], m):
            groups[-1].append(m)
        else:
            groups.append([m])
    spans = [(min(m[0] for m in g), max(m[1] for m in g)) for g in groups]
    breaks = [0, *(e for m in _CLAUSE.finditer(text) for e in m.span()), len(text)]
    weights: list[int] = []
    for i, (start, end) in enumerate(spans):
        lo, hi = max(b for b in breaks if b <= start), min(b for b in breaks if b >= end)
        before = text[max(lo, spans[i - 1][1] if i else 0) : start]
        after = text[end : min(hi, spans[i + 1][0] if i + 1 < len(spans) else hi)]
        verb = None if _UNTIL.match(after) else _verb(before, after)  # "kal subah tak paise aa jayenge": a limit, not a wish
        if verb == "past" and not any(m[3] == "day" and _is_future_word(text[m[0] : m[1]]) for m in groups[i]):
            weights.append(-1)
        elif _INSTEAD.search(text[lo:start]) or _INSTEAD.search(after):
            weights.append(0)
        elif verb == "wish":
            weights.append(2)
        else:
            weights.append(0 if _SMALL_WORD.sub("", _without(text, spans, lo, hi)) else 1)
    for i in range(1, len(spans)):  # "tomorrow or Friday please": a list shares its verb
        if _LIST.fullmatch(text[spans[i - 1][1] : spans[i][0]]) and min(weights[i - 1 : i + 1]) >= 0:
            weights[i - 1] = weights[i] = max(weights[i - 1 : i + 1])
    return {m[:2]: w for g, w in zip(groups, weights, strict=True) for m in g}


def _verb(before: str, after: str) -> str | None:
    english, after_english = list(_ENGLISH_VERB.finditer(before)), _ENGLISH_AFTER.search(after)
    indian = [(m.start(), k) for k, p in (("past", _INDIAN_PAST), ("wish", _INDIAN_WISH)) for m in p.finditer(after)]
    indian_before = [(m.start(), k) for k, p in (("past", _INDIAN_PAST), ("wish", _INDIAN_WISH)) for m in p.finditer(before)]
    if english:
        return english[-1].lastgroup
    if indian:
        return min(indian)[1]
    if after_english:
        return after_english.lastgroup
    return max(indian_before)[1] if indian_before else None


def _one_breath(text: str, group: list[tuple], m: tuple) -> bool:
    last = group[-1]
    if m[0] < last[1]:  # "this morning" is a day and a slot at once
        return True
    if m[3] == "day" and any(g[3] == "day" for g in group):
        return False
    gap = text[last[1] : m[0]]
    return bool(_JOINS.fullmatch(gap.replace(",", " ") if last[3] == "day" else gap))


def _is_future_word(word: str) -> bool:
    return any(offset > 0 and pattern.fullmatch(word) for offset, pattern in _RELATIVE)


def _without(text: str, spans: list[tuple[int, int]], lo: int, hi: int) -> str:
    chars = list(text)
    for a, b in spans:
        chars[a:b] = " " * (b - a)
    return "".join(chars[lo:hi])


def _heaviest(mentions: list[tuple], weight: dict[tuple, int]) -> list[tuple]:
    top = max((weight[m[:2]] for m in mentions), default=0)
    return [m for m in mentions if weight[m[:2]] == top]


def _wishes(text: str, days: list[tuple]) -> list[tuple]:
    """Keep the days that are asked for. A limit only counts when no other day is named, moved to the right side of it."""
    asked, limits = [], []
    for start, end, value, kind in days:
        head, tail = text[:start], text[end:]
        shift = -1 if _EARLIER.search(head) or _EARLIER_BEHIND.search(tail) else 1 if _LATER.search(head) or _LATER_BEHIND.search(tail) else 0
        if shift or _AWAY.search(head) or _AWAY_BEHIND.search(tail):
            limits.append((start, end, value + timedelta(days=shift) if isinstance(value, date) else value, kind))
        else:
            asked.append((start, end, value, kind))
    return asked or limits


def _last_word(text: str, mentions: list[tuple]) -> list[tuple]:
    """"evening tomorrow, actually no, morning": after a correction only the later wish counts."""
    if len(mentions) > 1:
        for m in reversed(list(_CORRECTION.finditer(text, mentions[0][1], mentions[-1][0]))):
            if later := [x for x in mentions if x[0] >= m.end()]:
                return later
    return mentions


def _day_mentions(text: str, today: date) -> list[tuple]:
    found: list[tuple] = []
    free = text

    def take(start: int, end: int, value) -> None:
        nonlocal free
        end = _word_end(free, end)
        found.append((start, end, value, "day"))
        free = free[:start] + "\0" * (end - start) + free[end:]

    for pattern in _DATES:
        for m in pattern.finditer(free):
            groups = m.groupdict()
            month = _MONTHS.get(groups.get("m") or "") or int(groups.get("n") or 0)
            value = _calendar_day(int(m["d"]), month, today)
            if value is None or _BARE_RANGE.fullmatch(m[0]) and _is_range(m["d"], m["n"]) and not 0 <= (value - today).days <= 14:
                continue  # "4-7" on Friday are hours, not the 4th of July
            take(m.start(), m.end(), value)
    for m in _IN_DAYS.finditer(free):
        raw = next(g for g in m.groups() if g)
        n = int(raw) if raw.isdigit() else _NUMBER[raw]
        take(m.start(), m.end(), today + timedelta(days=n) if n <= 60 else TOO_FAR)
    for m in _FAR.finditer(free):
        take(m.start(), m.end(), TOO_FAR)
    for offset, pattern in _RELATIVE:
        for m in pattern.finditer(free):
            past = offset == PAST or (m[0] in ("kal", "कल", "parso", "parson", "परसों", "परसो") and _is_past(free, m.end()))
            take(m.start(), m.end(), PAST if past else today + timedelta(days=offset))
    for weekday, pattern in _WEEKDAYS:
        for m in pattern.finditer(free):
            ahead = (weekday - today.weekday()) % 7
            if re.search(r"(?:next|agle|agli|अगले|அடுத்த) $", free[: m.start()]) and ahead <= 1:
                ahead += 7
            take(m.start(), m.end(), today + timedelta(days=ahead))
    return sorted(found, key=lambda f: f[0])


def _is_range(start: str, end: str) -> bool:
    return (int(end) - int(start)) % 12 in range(1, 7)


def _slot_mentions(text: str, days: list[tuple]) -> list[tuple]:
    found: list[tuple] = []
    for slot, pattern in _SLOTS:
        for m in pattern.finditer(text):
            if not any(a < m.end() and m.start() < b for a, b, *_ in found):
                found.append((m.start(), _word_end(text, m.end()), slot, "name"))
    named = found[0][2] if found else None
    for m in _CLOCK.finditer(text):
        limit = None if m["to"] else _BY_AHEAD.search(text[: m.start()]) or _BY_BEHIND.search(text[m.end() :])
        slot = _slot_by(int(m["h"]), m["u"], named, bool(limit["until"])) if limit else _slot_of(int(m["h"]), m["u"], named)
        found.append((m.start(), m.end(), slot, "clock"))
    for m in _24H.finditer(text):
        found.append((m.start(), m.end(), "afternoon" if int(m["h"]) < 16 else "evening", "clock"))
    for m in _BARE_HOUR.finditer(text):
        if not any(a < m.end() and m.start() < b for a, b, *_ in found):
            limit, hour = re.search(r"before|by|pehle|पहले|munn|முன்|உள்|(?P<until>till|until|tak|तक)", m[0]), int(m["h1"] or m["h2"])
            found.append((m.start(), m.end(), _slot_by(hour, "", named, bool(limit["until"])) if limit else _slot_of(hour, "", named), "bare"))
    for m in _BARE_RANGE.finditer(text):
        if _is_range(m["h"], m["e"]) and not any(a < m.end() and m.start() < b for a, b, *_ in [*found, *days]):
            found.append((m.start(), m.end(), _slot_of(int(m["h"]), "", named), "bare"))
    return sorted(found, key=lambda f: f[0])


def _word_end(text: str, end: int) -> int:
    """Tamil adds endings to its words (சனி + க்கிழமை): the whole word names the day."""
    return end + len(re.match(r"[\u0b80-\u0bff]*", text[end:])[0]) if text[end - 1 : end] >= "\u0b80" else end


def _hour24(hour: int, unit: str) -> int:
    unit = unit.replace(".", "")
    if unit == "am" or unit != "pm" and 8 <= hour <= 11:  # nobody asks for a parcel at 9 at night by saying just "9"
        return hour % 12
    return hour % 12 + 12


def _slot_of(hour: int, unit: str, named: str | None) -> str:
    """The slot in which this hour lies, or that follows "after 5"."""
    if named and unit.replace(".", "") not in ("am", "pm"):
        return named
    h = _hour24(hour, unit)
    return "morning" if h < 12 else "afternoon" if h < 16 else "evening"


def _slot_by(hour: int, unit: str, named: str | None, until: bool) -> str:
    """"Before 12", "by 3 pm": the last slot that lies mostly before that hour. "I'm home until 6": the last one that is over by then."""
    if named and unit.replace(".", "") not in ("am", "pm"):
        return named
    h = _hour24(hour, unit)
    return "morning" if h < (16 if until else 14) else "afternoon" if h < (20 if until else 18) else "evening"


def _drop_negated(text: str, mentions: list[tuple]) -> list[tuple]:
    """Remove days or slots the customer ruled out."""
    if not mentions:
        return []
    cuts = [0, *(m.start() for m in _CLAUSE.finditer(text)), len(text)]
    dropped: set[int] = set()
    for lo, hi in zip(cuts, cuts[1:], strict=False):
        inside = [i for i, m in enumerate(mentions) if lo <= m[0] < hi]
        if not inside:
            continue
        for neg in _NEG_AHEAD.finditer(text, lo, hi):
            nxt = next((i for i in inside if mentions[i][0] >= neg.end()), None)
            if nxt is not None and mentions[nxt][0] - neg.end() <= 32:
                dropped.add(nxt)
        for neg in _NEG_BEHIND.finditer(text, lo, hi):
            before = [i for i in inside if mentions[i][1] <= neg.start()]
            after = [i for i in inside if mentions[i][0] >= neg.end()]
            english = neg[0].split()[-1] in ("not", "won't", "can't", "doesn't", "isn't", "possible", "busy")
            if before and neg.start() - mentions[before[-1]][1] <= 28 and not (english and after):
                dropped.add(before[-1])
        for i in [i for i in inside if i in dropped and mentions[i][3] == "day"]:  # "not Thursday the 24th" names one day twice
            dropped.update(j for j in inside if mentions[j][2] == mentions[i][2])
    return [m for i, m in enumerate(mentions) if i not in dropped]


def _is_past(text: str, end: int) -> bool:
    """'kal ghar pe nahi tha' talks about yesterday."""
    clause_end = _CLAUSE.search(text, end)
    rest = text[end : min(clause_end.start() if clause_end else len(text), end + 45)]
    return bool(_PAST_AFTER.search(rest))


def _calendar_day(day: int, month: int, today: date) -> date | None:
    """The next time this date comes round (within reason)."""
    if not 1 <= day <= 31:
        return None
    months = [(today.year, month), (today.year + 1, month)] if month else [
        (today.year, today.month), (today.year + today.month // 12, today.month % 12 + 1)]
    options = []
    for y, m in months:
        try:
            options.append(date(y, m, day))
        except ValueError:
            continue
    future = [d for d in options if d >= today]
    if month and options and (today - options[0]).days in range(1, 61):
        return options[0]  # "20 Dec" said on 24 Dec: a past date, not next year
    return future[0] if future else (options[-1] if options else None)
