"""Local address parser: house and street, landmark, pincode, city.

Runs on our own machine only. Legal does not allow addresses in third-party AI logs, so when this
parser is unsure the agent asks one field at a time. It never falls back to an LLM.
"""

import re
from dataclasses import dataclass

from .lexicon import NO, YES
from .text import norm, tidy

CITY_NAMES = {
    "Mumbai": "mumbai|bombay|navi mumbai|मुंबई|மும்பை", "Delhi": "new delhi|delhi|दिल्ली|नई दिल्ली|டெல்லி",
    "Bengaluru": "bengaluru|bangalore|banglore|बेंगलुरु|बैंगलोर|பெங்களூர்|பெங்களூரு", "Jaipur": "jaipur|जयपुर",
    "Pune": "pune|poona|पुणे", "Coimbatore": "coimbatore|kovai|कोयंबटूर|கோயம்புத்தூர்|கோவை", "Lucknow": "lucknow|लखनऊ",
    "Hyderabad": "hyderabad|hyd|हैदराबाद|ஹைதராபாத்", "Chennai": "chennai|madras|चेन्नई|சென்னை", "Patna": "patna|पटना",
}
PIN_CITY = {"400": "Mumbai", "110": "Delhi", "560": "Bengaluru", "302": "Jaipur", "411": "Pune", "641": "Coimbatore",
            "226": "Lucknow", "500": "Hyderabad", "600": "Chennai", "800": "Patna"}
_CITY = {alias: city for city, names in CITY_NAMES.items() for alias in names.split("|")}

_PIN_WORD = r"(?:pin\s*-?code|pin|zip(?:\s*code)?|postal code|पिन\s*कोड|पिनकोड|पिन|பின்\s*கோடு|பின்கோடு|பின்கோட்|பின்|அஞ்சல் குறியீடு)"
_KEYED_PIN = re.compile(rf"(?:\b|(?<=\s)|^){_PIN_WORD}\s*(?:number|no\.?|is|hai|:|-|=|है|sahi|correct|will be|\s)*?(\d[\d \-]{{1,10}}\d)", re.I)
_SIX = re.compile(r"(?<![\d+/-])([1-9]\d{2}[ -]?\d{3})(?![\d/]|[ -]\d)")
_ODD_PIN = re.compile(r"(?<![\d+/-])(0\d{5}|\d{5}|\d{7})(?![\d/-])")
_PIN_LABEL = re.compile(rf"(?:\band\b\s*)?(?:(?:the|my|correct|sahi|new|सही)\s+)*{_PIN_WORD}(?:\s*(?:is|hai|है|:|-))?\s*$", re.I)
_PHONE = re.compile(r"(?<!\d)(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?!\d)")

PLACE_WORD = re.compile(
    r"(?<![a-z])(?:flat|house|h\.? ?no|hno|plot|door(?= ?(?:no|number|#|\d))|d\.? ?no|block|sector|sec|street|st|road|rd|lane|gali|galli|nagar|colony|apartments?|appartments?|apts?|society|soc|floor|tower|building|bldg|"
    r"cross|phase|stage|layout|enclave|vihar|extension|extn|marg|chowk|mohalla|ward|villa|residency|heights|garden|gardens|salai|theru|puram|pur|bagh|kunj|complex|wing|room|quarter|qtr|"
    r"bazaar|bazar|market|area|line|lines|avenue|chawl|pg|hostel|bungalow|makaan|makan|park)(?![a-z])|"
    r"मकान|घर नंबर|घर न|गली|नगर|कॉलोनी|सेक्टर|फ्लैट|रोड|मोहल्ला|प्लॉट|मार्ग|मंजिल|अपार्टमेंट|स्ट्रीट|हाइट्स|टावर|सोसाइटी|सोसायटी|ब्लॉक|लाइंस|लाइन्स|पार्क|विहार|एन्क्लेव|क्रॉस|बिल्डिंग|फ्लोर|(?:दरवाजा|डोर) (?:नंबर|न)|வீடு|வீட்டு எண்|தெரு|நகர்|சாலை|பிளாட்|கதவு எண்|காலனி|அபார்ட்மெண்ட்|மாடி|குறுக்கு|எண்|नंबर"
)
HOUSE = re.compile(r"^(?:[a-z]{1,3}\s?[-/]?\s?)?\d{1,5}\s?[a-z]?(?:\s?[-/]\s?[a-z0-9]{1,4})*(?![a-z])", re.I)

_LANDMARK_BEFORE = re.compile(
    r"(?:\b(?:near(?:est)?(?: landmark)?(?: to)?|nr\.?|opp(?:osite)?\.?(?: to)?|behind|beside|besides|next to|adjacent to|in front of|close to|landmark(?:\s+(?:is|hai|:|-))?)\b[\s:.\-]*|"
    r"(?:लैंडमार्क|नजदीकी)(?:\s*(?:है|:|-))?\s*|(?:லேண்ட்மார்க்|அடையாளம்)\s*[:\-]?\s*)(?P<x>.+)$", re.I)
_NEAR = (r"ke (?:bilkul )?(?:paas|pass|pas|saamne|samne|peeche|piche|bagal|bagal mein|baju mein|baju me|nazdeek|najdeek|karib|kareeb)(?: mein| me)?(?: hai)?|"
         r"(?:pakkathula|pakkathil|pakkam|arugil|arugile|kitta|ethiril|edhiril|ethirla|pinnadi|pinnaadi|munnadi)|"
         r"के (?:बिल्कुल )?(?:पास|सामने|पीछे|बगल में|बगल|नज़दीक|नजदीक|करीब|निकट)(?: में)?(?: है)?|"
         r"(?:க்கு |ுக்கு )?(?:அருகில்|அருகே|எதிரில்|எதிரே|பக்கத்தில்|பக்கத்துல|பின்னால்|பின்புறம்|முன்னால்|கிட்ட)(?: உள்ளது)?")
_NEAR = rf"(?:(?:ke |ku |-?k?ku )?(?:opposite|opp)(?: (?:la|side|mein|me))?|{_NEAR})"  # "Kotak Bank ATM opposite"
_LANDMARK_AFTER = re.compile(rf"^(?P<x>.+?)\s*(?:{_NEAR})\s*$", re.I)
_LANDMARK_AFTER_LOOSE = re.compile(rf"^(?P<x>.+?)\s+(?:{_NEAR})(?:\s+.*)?$", re.I)

_IS_THE_LANDMARK = re.compile(  # "SBI ATM is the landmark", "Kotak Bank ATM dhaan landmark"
    r"[\s,]+(?:(?:dhaa?n|thaa?n|is|hi|hai|the|my|our|en|mera|nearest|தான்|ही|है)\s+)*(?:landmark|लैंडमार्क|லேண்ட்மார்க்)(?:\s+(?:dhaa?n|hai|is|है|தான்))*$", re.I)
_HOUSE_FIRST = re.compile(r"(?:फ्लैट|मकान|दरवाज़?ा|डोर|प्लॉट|हाउस|கதவு|வீட்டு|பிளாட்|டோர்)\S*\s|(?:(?:flat|house|plot|door|room|shop|h|d)\b\.?\s*(?:no\b\.?|number\b)?\s*[:#-]?\s*)?[a-z]{0,2}\s?-?\s?\d", re.I)
_CORRECTED = re.compile(  # "no, 108 Civil Lines is wrong, only Flat 1204 ...": the address starts at the flat
    r"^.*\b(?:galat(?: hai)?|wrong|hata(?: ?(?:ke|do|kar|dijiye))|remove(?: it)?|nahi+n?)\b[\s,:-]*(?:(?:pls|please|sirf|only|just|bas|it is|its|address|mein|me)\b[\s,:-]*)*"
    r"(?=(?:flat|house|plot|door|room|shop|h\.? ?no|d\.? ?no)\b)|"
    r"^.*(?:ग़?लत(?: है)?|हटा(?:कर| कर| के| दीजिए| दो)?|नहीं)[\s,:-]+(?:(?:बस|सिर्फ|केवल|मेरा|सही|पूरा|पता|है|में|का)[\s,:-]+)*(?=(?:फ्लैट|मकान|दरवाज़?ा|डोर|प्लॉट|हाउस)\s)", re.I)
_DIGITS_SAID = {word: str(n) for n, names in enumerate([
    "zero oh shunya शून्य जीरो ज़ीरो பூஜ்யம் ஜீரோ", "one ek एक ஒன்று ஒன்னு", "two do दो இரண்டு ரெண்டு", "three teen तीन மூன்று மூணு", "four char chaar चार நான்கு நாலு", "five paanch panch पांच पाँच ஐந்து அஞ்சு",
    "six chhe che chah छह छः छे ஆறு", "seven saat सात ஏழு", "eight aath आठ எட்டு", "nine nau नौ ஒன்பது ஒம்பது"]) for word in names.split()}
_DIGIT = "(?:" + "|".join(sorted(_DIGITS_SAID, key=len, reverse=True)) + ")"
_SPOKEN_DIGITS = re.compile(rf"(?<!\S){_DIGIT}(?:[ ,-]+{_DIGIT})+(?![^\s,.;!?।])", re.I)
_AN_HOUR = re.compile(r"\d ?(?:mani|மணி|baje|बजे|am\b|pm\b|o'?clock)", re.I)
_LEAD = re.compile(
    r"^(?:(?:the |my )?new (?:one|place)\b(?:\s+is)?[\s:.,!-]*|(?:hi+|hello|hey|sorry|sir|madam|bhai|bhaiya|ok(?:ay)?|yes|haan|no(?!\.? ?\d)|actually|please|pls|kindly|and|aur|so|theek hai|thik hai)\b[\s,!.:]*|"
    r"(?:the |my |your )?(?:given |old )?(?:address|pin ?code|house (?:no\.?|number)|flat (?:no\.?|number)|landmark|location)(?: \w+)? (?:is |was )?(?:wrong|incorrect|missing|incomplete|not correct|changed|not complete)\b[\s.:,!-]*|"
    r"(?:it is wrong|that is wrong|wrong address|incomplete address)\b[\s.:,!-]*|"
    r"(?:please |pls )?(?:update|change|correct|note)(?: down)?(?: (?:it|the|my))*(?: address)?(?: (?:to|as))?\b[\s.:,!-]*|"
    r"(?:please |pls )?(?:deliver|send|bring)(?: it| the order| the parcel)?(?: to| at)\b[\s.:,!-]*|"
    r"(?:i |we )?(?:live|stay|am|have (?:moved|shifted)|moved|shifted)(?: now)? (?:in|at|to)\b[\s.:,!-]*|"
    r"(?:(?:here is|this is|here's|the|my|our|its|new|full|complete|correct|right|actual|updated|current|proper|exact|delivery|home|office)\s+)*(?:address|location)(?:\s+(?:is|hai|:|-))*[\s.:,!-]*|"
    r"(?:it is|it's|its|it should be|should be|this is)(?: (?:on|in|at))?\b[\s.:,!-]*|"
    r"(?:my |the |our )?(?:house|flat|door|plot|apartment) (?:no\.?|number) (?:is|hai|:)\s*|"
    r"(?:address|pata|pincode|ghar ka (?:number|no)|house number|mugavari)(?: (?:thoda|hi|mein))? (?:galat|missing|adhura|thappu|thavaru|incomplete|maari\w*)(?: (?:hai|tha|likha hai|diya hai|gaya hai))?\b[\s.:,!-]*|"
    r"(?:(?:mera|meri|humara|sahi|naya|poora|pura|asli|yeh|ye|en|correct|pudhu)\s+)*(?:address|pata|ghar(?! ?(?:no|number|\d))|mugavari)(?:\s+(?:yeh|ye|mein|me|la|hai|idhu|dhan|likho|likhiye|likh lo|note karo|note kijiye|:|-))*[\s.:,!-]*|"
    r"(?:yeh|ye) hai\b[\s.:,!-]*|"
    r"(?:(?:मेरा|मेरे|हमारा|सही|नया|पूरा|असली|यह|ये)\s+)*(?:पता|एड्रेस)(?:\s+(?:यह|ये|है|गलत|ग़लत|अधूरा|था|:|-))*[\s।.:,!-]*|(?:घर|मकान) का नंबर (?:छूट गया|गलत|नहीं)(?: \S+)?[\s।.:,!-]*|"
    r"(?:माफ़? ?कीजिए|यह है|ये है|हाँ|जी)[\s।.:,!-]*|"
    r"(?:(?:என்|எங்கள்|சரியான|புதிய|முழு|அந்த)\s+)*(?:முகவரி|அட்ரஸ்)(?:\s+(?:தவறு|தப்பு|இது|மாறிவிட்டது|:|-))*[\s.:,!-]*|வீட்டு எண் (?:இல்லை|விடுபட்டது)[\s.:,!-]*|(?:மன்னிக்கவும்|ஆம்)[\s.:,!-]*)", re.I)
_TAIL = re.compile(r"\s*(?:[-–,.]+|\b(?:hai|please|pls|plz|sir|bhai|ji|only|dhan|thanks|thank you|par bhej\w*(?: \w+)?|pe bhej\w*(?: \w+)?|mein|me)\b|(?:है|जी|பார்|தான்|पर भेज\S*(?: \S+)?))\s*$", re.I)
_VERBS = (
    r"deliver\w*|please|thanks?|thank you|come|call|bhej\w*|aana|aa ja\w*|karo|kar do|dijiye|wrong|galat|missing|correct|sorry|want|chahiye|update|change|check|boy|guy|again|yes|haan|ok|okay|came|coming|tried|trying|refus\w*|nobody|no one|never|didn't|waiting|waited|knock\w*|ring|rang|try|"
    r"venum|anuppunga|vaanga|cancel|return|order|went|gone|old|address|don't|dont|know|what|why|who|how|wait")
_VERBS_INDIC = r"भेज|दीजिए|कीजिए|चाहिए|गलत|धन्यवाद|हाँ|हां|அனுப்பு|வாருங்கள்|வேண்டும்|தவறு|நன்றி|ஆம்|சரி"
_TIMES = r"tomorrow|today|kal|parso|aaj|morning|evening|afternoon|subah|shaa?m|dopahar|baje|naalai\w*|kaalai|maalai"
_TALK_ONLY = re.compile(rf"(?<![a-z])(?:{_VERBS})(?![a-z])|{_VERBS_INDIC}", re.I)  # conversation, not address
_TALK = re.compile(rf"(?<![a-z])(?:{_VERBS}|{_TIMES})(?![a-z])|{_VERBS_INDIC}|कल|परसों|आज|सुबह|शाम|दोपहर|நாளை|இன்று|காலை|மாலை|மதியம்", re.I)
_ABBREVIATION = re.compile(r"\b(?:no|st|rd|opp|nr|apt|bldg|sec|h|f|d|dr|mr|mrs|extn|soc|flr|ph|pl|blk)\.$", re.I)
_SAME = re.compile(r"^(?:same|wahi|vahi|वही|அதே)\b", re.I)


@dataclass
class AddressParts:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None  # six digits
    bad_pincode: str | None = None  # what they typed when it is not a pincode
    city: str | None = None
    talk: str = ""  # the rest of the message, with every address part removed

    def __bool__(self) -> bool:
        return any((self.line1, self.landmark, self.pincode, self.bad_pincode))


def parse_address(text: str, expecting: str | None = None) -> AddressParts:
    """`expecting` is what the agent just asked for: address, house, landmark, pincode or None.

    When nothing was asked, only clear evidence counts, so "call me at 5" is not an address.
    """
    raw = _SPOKEN_DIGITS.sub(_spoken_pin, _PHONE.sub(" ", tidy(text)))
    out = AddressParts()
    raw = _take_pincode(raw, out, expecting)
    has_place = bool(PLACE_WORD.search(norm(raw)))
    keyed_landmark = re.search(r"landmark|लैंडमार्क|லேண்ட்மார்க்", raw, re.I)
    evidence = bool(out.pincode or out.bad_pincode or keyed_landmark or (has_place and re.search(r"\d", raw)))
    if not evidence and expecting is None:
        out.talk = norm(raw)
        return out

    lines, talk = [], []
    for segment in _segments(raw):
        segment = _strip_lead(_CORRECTED.sub("", segment))
        if not segment:
            continue
        head, colon, rest = segment.partition(":")  # "Write this down: Block C": what introduces the address is not part of it
        if colon and rest.strip() and not re.search(r"\d|landmark|लैंडमार्क|லேண்ட்மார்க்", head, re.I) and not PLACE_WORD.search(norm(head)):
            talk.append(head.strip())
            segment = rest.strip()
        before, landmark = _split_landmark(segment, expecting)
        if landmark:
            out.landmark = out.landmark or landmark
        for piece in filter(None, [before]):
            city = _CITY.get(norm(piece))
            if city:
                out.city = city
            elif _is_place(piece, expecting, bool(lines)):
                lines.append(_clean(piece))
            else:
                talk.append(piece)
    out.talk = norm(", ".join(talk))

    if expecting == "landmark" and not out.landmark:
        candidates = lines or [t for t in talk if not _TALK.search(norm(t))]
        if candidates and len(candidates[0]) >= 3 and not (lines and out.pincode):
            out.landmark, lines = _clean(re.sub(r"^(?:there is|there's|it is|a|an|the|ek|paas mein|pass mein)\s+(?:a\s+)?", "", candidates[0], flags=re.I)), []
            out.talk = ""
    line1 = ", ".join(x for x in lines if x)
    if line1 and not _SAME.match(line1):
        out.line1 = line1[:160]
    if out.landmark:
        out.landmark = out.landmark[:80]
    return out


def has_house_number(line1: str | None) -> bool:
    return bool(line1 and re.search(r"\d", line1))


def has_street(line1: str | None) -> bool:
    """Is there more than just "27A" or "Flat no 5"?"""
    rest = re.sub(r"(?:flat|house|plot|door|room|h)\b\.?|\b(?:no|number)\b\.?|मकान|घर|नंबर|फ्लैट|வீடு|வீட்டு|எண்|பிளாட்", " ", norm(line1 or ""))
    return bool(re.search(r"[a-z]{3,}|[\u0900-\u0963]{2,}|[\u0b80-\u0bff]{2,}", rest))


def city_for(pincode: str | None, named: str | None, current: str | None) -> str | None:
    return PIN_CITY.get((pincode or "")[:3]) or named or current


def _take_pincode(raw: str, out: AddressParts, expecting: str | None) -> str:
    found: list[tuple[int, int, str]] = []
    for m in _KEYED_PIN.finditer(raw):
        found.append((m.start(), m.end(), re.sub(r"\D", "", m[1])))
    if not found:
        for m in _SIX.finditer(raw):
            found.append((m.start(), m.end(), re.sub(r"\D", "", m[1])))
    if not found and (expecting or PLACE_WORD.search(norm(raw)) or re.search(_PIN_WORD, raw, re.I)):
        for m in _ODD_PIN.finditer(raw):
            found.append((m.start(), m.end(), m[1]))
        if not found and expecting == "pincode" and (m := re.search(r"(?<!\d)\d{3,9}(?!\d)", raw)):
            found.append((m.start(), m.end(), m[0]))
    if not found:
        return raw
    start, end, digits = found[-1]  # "not 400021, 400022": the last one is the correction
    if len(digits) == 6 and digits[0] != "0":
        out.pincode = digits
    else:
        out.bad_pincode = digits
    for a, b, _ in reversed(found):
        head = _PIN_LABEL.sub("", raw[:a])
        raw = head + " , " + raw[b:]
    return raw


def _spoken_pin(m: re.Match) -> str:
    """Voice typing writes "four one one zero four five". Six of them are a pincode, more are a phone number."""
    digits = [_DIGITS_SAID[w.lower()] for w in re.split(r"[ ,-]+", m[0])]
    return "".join(digits) if len(digits) == 6 else m[0]


def _segments(raw: str) -> list[str]:
    out, buf = [], ""
    for part in re.split(r"([,;\n|।]|\.(?=\s|$)|!|\?)", raw):
        if part == "." and _ABBREVIATION.search(buf + "."):
            buf += "."
        elif part and re.fullmatch(r"[,;\n|।.!?]", part):
            out.append(buf)
            buf = ""
        else:
            buf += part or ""
    out.append(buf)
    return [s.strip() for s in out if s.strip(" -:.")]


def _strip_lead(segment: str) -> str:
    for _ in range(6):
        shorter = _LEAD.sub("", segment, count=1).strip(" :.-")
        if shorter == segment:
            break
        segment = shorter
    return segment.strip()


def _split_landmark(segment: str, expecting: str | None) -> tuple[str | None, str | None]:
    """'Flat 3 Rose Villa near SBI ATM' -> ('Flat 3 Rose Villa', 'SBI ATM')"""
    if _AN_HOUR.search(segment):  # "12 manikku munnadi" is before noon, not in front of a 12
        return segment, None
    if named := _IS_THE_LANDMARK.search(segment):
        segment = segment[: named.start()]
    if m := _LANDMARK_BEFORE.search(segment):
        name = re.sub(r"^(?:add|likh|likho|note|update)(?: (?:karo|kar do|kijiye|lo|do|it|as))*[\s:,-]+", "", m["x"], flags=re.I)
        while (inner := _LANDMARK_BEFORE.match(name)) and inner["x"] != name:  # "Landmark: opposite City Mall"
            name = inner["x"]
        if inner := _LANDMARK_AFTER.match(name):  # "landmark shiv mandir ke paas"
            name = inner["x"]
        return _clean(segment[: m.start()]) or None, _without_city(_clean(name)) or None
    if m := _LANDMARK_AFTER.match(segment) or _LANDMARK_AFTER_LOOSE.match(segment):
        name = _clean(re.sub(r"^(?:landmark|लैंडमार्क|லேண்ட்மார்க்)\s*[:\-]?\s*", "", m["x"], flags=re.I))
        if _HOUSE_FIRST.match(name) and len(name.split()) > 4:  # no comma: the landmark starts after "Baner Road", or is the last two words
            cut = max((p.end() for p in PLACE_WORD.finditer(name.lower()) if p.end() < len(name)), default=0)
            if len(name[:cut].split()) > 2:
                return name[:cut], name[cut:].strip()
            tokens = name.split()
            return " ".join(tokens[:-2]), " ".join(tokens[-2:])
        return None, name or None
    return (None, _clean(segment) or None) if named else (segment, None)


def _without_city(name: str) -> str:
    """"Shell petrol pump Pune": the city comes from the pincode."""
    first, _, last = name.rpartition(" ")
    return first if first and norm(last) in _CITY else name


def _is_place(piece: str, expecting: str | None, started: bool) -> bool:
    n = norm(piece)
    if len(n) < 2 and not n.isdigit() or re.fullmatch(r"[\W_]+", n):
        return False
    if YES.fullmatch(n) or NO.fullmatch(n):
        return False
    if re.match(r"(?:c/o|s/o|w/o|d/o|care of)\b", n):
        return True
    if HOUSE.match(piece) and not re.search(r"\b(?:am|pm|baje|days?|din)\b|\bmani|बजे|மணி", n):
        return True
    if re.search(r"(?<![a-z])(?:no|number)\.? ?\d", n):  # "ghar no 118"
        return True
    if PLACE_WORD.search(n):
        return bool(re.search(r"\d", n)) or not _TALK_ONLY.search(n)  # "Morning Star Society" is a place
    if _TALK.search(n):
        return False
    return started or expecting == "house" and len(n.split()) <= 5


def _clean(piece: str) -> str:
    piece = re.sub(r"(?<=\d)[ ,]+(?:not|nahi|instead of|नहीं|இல்லை) \S*\d\S*$", "", piece, flags=re.I)  # "19 not 9"
    for _ in range(3):
        shorter = _TAIL.sub("", piece).strip(" ,.;:-")
        if shorter == piece:
            break
        piece = shorter
    return piece.strip()
