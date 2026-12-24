"""Turn one customer message into a Frame: a flat list of what it says. No decisions here."""

import re
from dataclasses import dataclass, field, fields
from datetime import date

from . import denial
from . import lexicon as lx
from .address import PLACE_WORD, AddressParts, parse_address
from .dates import find_when
from .language import detect_language
from .stop import is_opt_out, without_no_calls
from .text import mend, norm, token_list

QUESTIONS = ("order", "amount", "who", "status")


@dataclass
class Frame:
    language: str | None = None
    language_sure: bool = False  # the message itself tells, not just the conversation so far
    opt_out: bool = False
    abusive: bool = False
    yes: bool = False
    no: bool = False
    wants_delivery: bool = False
    wants_return: bool = False
    not_ordered: bool = False
    wants_prepaid: bool = False
    cash_ready: bool = False
    asks_concession: bool = False
    wants_human: bool = False
    dispute: bool = False
    bad_product: bool = False
    complaint: bool = False
    no_visit: bool = False  # says the courier never came or called
    keeps_parcel: bool = False  # denies a refusal ("I did not refuse"): no reader may turn this into a return
    arrived: bool | None = None  # the answer to "did the parcel arrive?"
    return_why: str | None = None
    off_topic: bool = False
    thanks: bool = False
    question: str | None = None  # order | amount | who | status
    day: date | None = None
    day_too_far: bool = False
    day_past: bool = False
    day_exact: bool = False  # a calendar date was written down
    slot: str | None = None
    anytime: bool = False
    address: AddressParts = field(default_factory=AddressParts)
    address_wrong: bool = False
    address_fine: bool = False
    no_landmark: bool = False
    gave_phone: bool = False
    leftover: int = 0  # words we did not understand
    used_llm: bool = False

    @property
    def has_when(self) -> bool:
        return bool(self.day or self.day_too_far or self.day_past or self.slot or self.anytime)

    @property
    def actionable(self) -> bool:
        """Is there anything here we can act on?"""
        return bool(
            self.has_when or self.wants_delivery or self.wants_return or self.wants_prepaid or self.cash_ready
            or self.address or self.address_wrong or self.address_fine
        )

    @property
    def empty(self) -> bool:
        return not (self.actionable or self.yes or self.no or self.opt_out or self.abusive or self.asks_concession or self.wants_human
                    or self.dispute or self.complaint or self.question or self.thanks or self.no_landmark or self.off_topic)

    @property
    def unsure(self) -> bool:
        """Should the LLM have a look? Only when the rules missed something that could matter."""
        if self.opt_out or (self.off_topic and self.leftover <= 3):
            return False
        mixed = self.wants_return and (self.day or self.slot or self.wants_prepaid)
        return bool(self.empty or self.leftover >= 3 or mixed or (self.yes and self.no))

    def summary(self) -> dict:
        """For the timeline: signals only, never address text."""
        out = {}
        for f in fields(self):
            value = getattr(self, f.name)
            if f.name in ("address", "leftover", "language", "language_sure", "day_exact") or not value:
                continue
            out[f.name] = value.isoformat() if isinstance(value, date) else value
        if self.address:
            out["address_fields"] = [k for k in ("line1", "landmark", "pincode", "bad_pincode") if getattr(self.address, k)]
        return out


def understand(text: str, today: date, expecting: str | None = None, language: str | None = None) -> Frame:
    """`expecting` names the address field the agent just asked for, or "arrival" after asking whether the parcel came."""
    seen_language = detect_language(text)
    f = Frame(language=seen_language or language, language_sure=seen_language is not None)
    whole = mend(norm(text))
    asked_arrival, expecting = expecting == "arrival", None if expecting == "arrival" else expecting
    f.opt_out = is_opt_out(whole)
    f.gave_phone = bool(re.search(r"(?<!\d)(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?!\d)", whole))

    f.no_landmark = expecting == "landmark" and bool(lx.NO_LANDMARK.search(whole)) and len(token_list(whole)) <= 6
    f.address = AddressParts(talk=whole) if f.no_landmark else parse_address(text, expecting)
    if expecting and f.address and _is_conversation(whole):
        f.address = AddressParts(talk=whole)
    t = mend(f.address.talk) if f.address else whole  # "Morning Star Apartments" must not become a slot

    seen: list[tuple[int, int]] = []

    def says(pattern: re.Pattern, target: str = "") -> bool:
        hits = [m.span() for m in pattern.finditer(target or t)]
        if not target:
            seen.extend(hits)
        return bool(hits)

    if asked_arrival:
        f.arrived = False if says(lx.NOT_ARRIVED) else True if says(lx.ARRIVED) else None
    f.off_topic = says(lx.OFF_TOPIC)
    f.abusive = says(lx.ABUSE)
    f.asks_concession = says(lx.CONCESSION)
    f.wants_human = says(lx.HUMAN, without_no_calls(t))
    says(lx.HUMAN)
    f.dispute = says(lx.DISPUTE)
    f.no_visit = says(lx.NO_VISIT)
    f.complaint = f.no_visit or says(lx.TOO_LATE)
    f.thanks = says(lx.THANKS)
    says(lx.EXCUSE)
    says(lx.NO_CASH)

    when = find_when(t, today)
    seen.extend(when.spans or [])
    wishes = _ruling_out_a_day(t, when.spans or [])
    f.keeps_parcel = keep = says(denial.KEEP)
    family = says(lx.FAMILY_ORDERED)
    wishes = denial.COURIER_REFUSED.sub(" ", denial.KEEP.sub(" ", wishes))
    f.not_ordered = says(lx.NOT_ORDERED, wishes) and not family
    says(lx.NOT_ORDERED)
    asked = denial.REFUSED_BEFORE.sub(" ", wishes)
    asks_return = says(lx.RETURN, asked) or says(denial.STAY_AWAY) or f.not_ordered
    # "I refused it yesterday, bring it tomorrow": a refusal in the past only counts when nothing newer is asked
    refused = says(denial.REFUSED_BEFORE, wishes) and not (says(lx.DELIVER, asked) or when.day or when.slot or keep)
    f.wants_return = (asks_return or refused) and not family
    for pattern in (lx.RETURN, denial.REFUSED_BEFORE, denial.COURIER_REFUSED):
        says(pattern)
    f.bad_product = says(lx.BAD_PRODUCT)
    f.dispute = f.dispute or (f.bad_product and not f.wants_return)  # ordered the wrong size: a plain return
    f.return_why = next((why for why, pattern in lx.RETURN_WHY if says(pattern)), None)
    f.cash_ready = says(lx.CASH_READY)
    not_prepaid = says(lx.NOT_PREPAID) | says(lx.NOT_ONLINE)
    f.wants_prepaid = says(lx.PREPAID) and not not_prepaid
    f.cash_ready = f.cash_ready or not_prepaid
    if f.wants_prepaid:
        f.cash_ready = False
    f.wants_delivery = (says(lx.DELIVER, lx.RETURN.sub(" ", t)) and not f.wants_return) or keep or family
    says(lx.DELIVER)

    f.address_wrong = says(lx.ADDRESS_WRONG)
    f.address_fine = says(lx.ADDRESS_FINE) and not f.address_wrong and not f.address
    f.anytime = says(lx.ANYTIME)
    for kind, pattern in zip(QUESTIONS, (lx.ASK_ORDER, lx.ASK_AMOUNT, lx.ASK_WHO, lx.ASK_STATUS), strict=True):
        if says(pattern) and not f.question:
            f.question = kind

    f.day, f.day_too_far, f.day_past, f.slot, f.day_exact = when.day, when.too_far, when.past, when.slot, when.exact
    if f.off_topic and not f.slot and not f.wants_delivery:  # "who won the match today?"
        f.day, f.day_too_far, f.day_past = None, False, False
    if f.question == "status" and not f.slot:
        f.wants_delivery = False
    if f.day or f.slot:
        f.anytime = False

    plain = lx.NOT_A_NO.sub(" ", t)
    f.yes = says(lx.YES) or any(e in text for e in lx.YES_EMOJI)
    f.no = says(lx.NO, plain) or any(e in text for e in lx.NO_EMOJI)
    says(lx.NO)
    if f.no and re.search(r"(?:not|sahi nahi+n?|नहीं|नही) ?(?:correct|right|ok|okay|सही)?", plain):
        f.yes = f.yes and _starts_with(lx.YES, plain)
    if f.yes and f.no:  # "no, it's fine"? whichever came first is the answer
        f.yes = _starts_with(lx.YES, plain)
        f.no = not f.yes
    if f.no and (f.wants_delivery or f.wants_prepaid or f.complaint) and not _starts_with(lx.NO, plain):
        f.no = False  # "ghar pe nahi tha, bhej do"

    f.leftover = _leftover(t, seen)
    return f


_CONVERSATION = (lx.RETURN, lx.NOT_ORDERED, lx.HUMAN, lx.ABUSE, lx.CONCESSION, lx.DISPUTE, lx.PREPAID, lx.NO_VISIT,
                 lx.ASK_ORDER, lx.ASK_AMOUNT, lx.ASK_WHO, lx.ASK_STATUS, lx.OFF_TOPIC, lx.THANKS, lx.ANYTIME)


def _is_conversation(text: str) -> bool:
    """While we wait for an address: is this a reply about something else? Digits or place words say no."""
    if re.search(r"\d", text) or PLACE_WORD.search(text):
        return False
    return any(p.search(text) for p in _CONVERSATION)


_NOT_WANTED = re.compile(r"venda+m?|vena+m|naa?hi+n? (?:chah?iye?|chaiye|chahie)|mat (?:bhejo|lao|laana|lana)|வேண்டா|வேணாம்|नहीं चाहिए|मत (?:भेजो|भेजिए|लाओ)")


def _ruling_out_a_day(text: str, when_spans: list[tuple[int, int]]) -> str:
    """'நாளை வேண்டாம்' and 'kal mat bhejo' rule out a day. Blank those words so they do not read as a return."""
    for m in _NOT_WANTED.finditer(text):
        if any(0 <= m.start() - end <= 4 for _, end in when_spans):
            text = text[: m.start()] + " " * len(m[0]) + text[m.end():]
    return text


def _starts_with(pattern: re.Pattern, text: str) -> bool:
    return bool(pattern.match(re.sub(r"^\W+", "", text)))


def _leftover(text: str, spans: list[tuple[int, int]]) -> int:
    chars = list(text)
    for a, b in spans:
        chars[a:b] = " " * (b - a)
    rest = lx.FILLER.sub(" ", "".join(chars))
    return len([w for w in token_list(rest) if len(w) > 1 and not w.isdigit()])
