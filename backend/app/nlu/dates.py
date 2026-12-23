"""Find the day and slot a customer means, in four languages.

The hard parts: "kal" is both yesterday and tomorrow, and people say what does NOT work first
("kal nahi, parso aana").
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from .text import words

PAST, TOO_FAR = -1, 99  # offsets with a special meaning

_RELATIVE: list[tuple[int, re.Pattern]] = [
    (PAST, words(r"yesterday|day before yesterday|last (?:night|week|time)|beeta kal|nettru|neththu", r"बीता कल|बीते कल", r"நேற்று|முந்தாநாள்")),
    (3, words(r"tarso+n?|narso+n?", r"तरसों|नरसों")),
    (2, words(
        r"(?:the )?day after (?:tomorrow|tmrw|tmr|tomo)|day after|overmorrow|parso+n?|parsu|naalai ?maru\w*|naala+n\w*|nalann\w*|naalanaiku|nalanaiku",
        r"परसों|परसो", r"நாளை ?மறுநாள்|நாளை ?மறுதினம்|மறுநாள்|நாளன்னைக்கு|நாளான்னைக்கு|நாளன்னிக்கு|நாளண்ணைக்கு")),
    (1, words(r"tomorrow|tommorow|tommorrow|tomorow|tomorro|tmrw|tmr|tmw|tomo|2moro|next day|kal|naalai\w*|naalaiku|nalai\w*|nalaiku|naleku|nalaki",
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
    ("morning", words(r"(?:before|by) (?:noon|lunch|midday|12(?: ?pm| noon)?)|(?:do?pa+ha+r|lunch) (?:se|ke) pehle|early (?:in the )?(?:day|morning)|forenoon",
                      r"दोपहर (?:से|के) पहले", r"மதியத்துக்கு முன்|மதியத்திற்கு முன்")),
    ("afternoon", words(r"after ?-?noon|noon|lunch(?: ?time)?|second half|2nd half|do?pa+ha+r|dope?ha?r|dupa?her|dupahar|mathiyam\w*|madhiyam\w*|mathiyanam|mathyanam",
                        r"दोपहर", r"மதியம்|மதியத்|பிற்பகல்|மத்தியான")),
    ("morning", words(r"morning|mrng|mornin|first half|1st half|subah?|subha|subeh|savere|sawere|kaalai\w*|kalaila|kalai", r"सुबह|सवेरे|प्रातः", r"காலை")),
    ("evening", words(r"evening|evng|eve|evenin|night|tonight|after (?:office|work)|office ke baad|shaa?a?m|sha+m|raat|raath|maalai\w*|malaila|malai|sayang\w*|saayang\w*|iravu|nightla",
                      r"शाम|रात|ऑफिस के बाद", r"மாலை|சாயங்கால|சாய்ந்தர|இரவு|நைட்")),
]
_CLOCK = re.compile(
    r"(?<![\d/-])(?P<h>1[0-2]|0?[1-9])(?:[:.](?P<min>[0-5]\d))?\s*(?:(?:-|to|se|से|and)\s*(?:1[0-2]|0?[1-9])(?:[:.][0-5]\d)?\s*)?"
    r"(?P<u>am|pm|a\.m\.?|p\.m\.?|baje|bje|बजे|o'?clock|மணி|mani)(?![a-z])"
)
_BARE_HOUR = re.compile(
    r"(?:(?:after|before|by|around|till|until|post|between|at) (?P<h1>1[0-2]|[1-9])(?! ?(?:days?|din|hours?|weeks?|minutes?|\d|%))|"
    r"(?<!\d)(?P<h2>1[0-2]|[1-9]) (?:ke baad|se pehle|ke pehle|के बाद|से पहले|tak|तक))(?![\d/])"
)
_24H = re.compile(r"(?<!\d)(?P<h>1[3-9]|2[0-2])[:.](?:[0-5]\d)(?!\d)")

_CLAUSE = re.compile(r"[,.!?;।\n]+|(?<![a-z])(?:but|lekin|magar|because|kyu+nki|isliye|so|then|instead)(?![a-z])|लेकिन|मगर|इसलिए|क्योंकि|ஆனால்|ஆனா")
_NEG_AHEAD = words(  # English puts the "not" before the day
    r"not|don't|dont|do not|can't|cant|cannot|won't|wont|never|avoid|except|isn't|unavailable|instead of|rather than|"
    r"(?:am|i'm|im|i'll be|will be|be) (?:busy|out|away|travell?ing|unavailable)")
_NEG_BEHIND = words(  # Hindi and Tamil put it after; English sometimes does
    r"nahi+n?|nai|mat|na(?= )|venda+m?|vena+m|illa+i?|mudiya\w*|maa?tt?en|matten|bahar|busy|(?:is |are |will )?not|won't|can't|doesn't|isn't|not possible|(?:ke )?bajay|ki jagah",
    r"नहीं|मत|बाहर|व्यस्त|के बजाय|की जगह", r"வேண்டாம்|வேணாம்|இல்லை|இல்ல|முடியாது|வராதீ|வெளியே|பதிலாக|\S*மாட்டே|\S*மாட்டோ")
_PAST_AFTER = words(r"tha|thi|aaya|aya|gaya|aaye|kiya|bola|bheja", r"था|थी|थे|आया|गया|किया|बोला")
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
    spans: list[tuple[int, int]] | None = None


def find_when(text: str, today: date) -> When:
    """`text` must be norm()-ed and free of address parts."""
    text = _POLITE_NOT.sub(lambda m: "~" * len(m[0]), text)
    days = _day_mentions(text, today)
    slots = _slot_mentions(text)
    out = When(spans=[m[:2] for m in days + slots])

    good_slots = _drop_negated(text, slots)
    good_days = _drop_negated(text, days)
    if not good_days and good_slots:  # "not tomorrow morning, evening" rules out the morning, not the day
        lost = [s for s in slots if s not in good_slots]
        good_days = [d for d in days if any(0 <= s[0] - d[1] <= 6 or 0 <= d[0] - s[1] <= 6 for s in lost)]
    kept = _last_word(text, _wishes(text, [m for m in good_days if m[2] != PAST]))
    if kept:
        values = [m[2] for m in kept]
        concrete = [v for v in values if v != TOO_FAR]
        # "25 Dec, Friday" names one day twice: a written date wins over a weekday or relative word
        value = concrete[0] if concrete else TOO_FAR
        if isinstance(value, date):
            out.day, out.past = value, value < today
        else:
            out.too_far = True
    good_slots = _last_word(text, good_slots)
    if good_slots:  # "at work till 6, so Saturday around 1 pm": the time closest to the day counts
        best = min(("name", "clock", "bare").index(m[3]) for m in good_slots)
        good_slots = [m for m in good_slots if ("name", "clock", "bare").index(m[3]) == best]
        anchor = kept[0][0] if kept else 0
        out.slot = min(good_slots, key=lambda m: abs(m[0] - anchor))[2]
    return out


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
        found.append((start, end, value, "day"))
        free = free[:start] + "\0" * (end - start) + free[end:]

    for pattern in _DATES:
        for m in pattern.finditer(free):
            groups = m.groupdict()
            month = _MONTHS.get(groups.get("m") or "") or int(groups.get("n") or 0)
            if (value := _calendar_day(int(m["d"]), month, today)) is not None:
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


def _slot_mentions(text: str) -> list[tuple]:
    found: list[tuple] = []
    for slot, pattern in _SLOTS:
        for m in pattern.finditer(text):
            if not any(a < m.end() and m.start() < b for a, b, *_ in found):
                found.append((m.start(), m.end(), slot, "name"))
    named = found[0][2] if found else None
    for m in _CLOCK.finditer(text):
        found.append((m.start(), m.end(), _slot_of(int(m["h"]), m["u"], named), "clock"))
    for m in _24H.finditer(text):
        found.append((m.start(), m.end(), "afternoon" if int(m["h"]) < 16 else "evening", "clock"))
    for m in _BARE_HOUR.finditer(text):
        if not any(a < m.end() and m.start() < b for a, b, *_ in found):
            hour = int(m["h1"] or m["h2"])
            if re.search(r"before|by|till|until|pehle|पहले|tak|तक", m[0]):
                hour = hour - 1 or 12
            found.append((m.start(), m.end(), _slot_of(hour, "", named), "bare"))
    return sorted(found, key=lambda f: f[0])


def _slot_of(hour: int, unit: str, named: str | None) -> str:
    unit = unit.replace(".", "")
    if unit == "am":
        return "morning"
    if unit != "pm":
        if named:
            return named
        if 8 <= hour <= 11:  # nobody asks for a parcel at 9 at night by saying just "9"
            return "morning"
    hour24 = hour % 12 + 12
    return "afternoon" if hour24 < 16 else "evening"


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
