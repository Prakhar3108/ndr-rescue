"""Turn policy output into message text, and check anything a human types."""

import re
from datetime import date

from ..nlu.text import norm, words
from .policy import Say
from .templates import render, say_date, say_slot


def speak(items: list[Say], lang: str, facts: dict) -> str:
    """One chat bubble per turn, short paragraphs. `facts` holds brand, item, amount and name."""
    return "\n\n".join(filter(None, (_one(s, lang, facts) for s in items)))


def _one(say: Say, lang: str, facts: dict) -> str:
    if say.key == "confirm":
        return _confirm(say.params, lang, facts)
    params = {**facts}
    for k, v in say.params.items():
        if isinstance(v, date):
            v = say_date(v, lang)
        elif k == "slot":
            v = say_slot(v, lang)
        elif k == "days":
            v = " / ".join(say_date(x, lang) for x in v)
        params[k] = v
    text = render(say.key, lang, **params)
    return text[:1].upper() + text[1:]


def _confirm(p: dict, lang: str, facts: dict) -> str:
    lines = [render("confirm_head", lang)]
    if a := p.get("address"):
        near = render("near", lang, landmark=a["landmark"]) if a.get("landmark") else None
        shown = ", ".join(x for x in (a["line1"], near, a.get("city")) if x)
        lines.append(render("line_address", lang, address=f"{shown} - {a['pincode']}"))
    if p.get("prepaid"):
        lines.append(render("line_payment", lang, **facts))
    if w := p.get("when"):
        lines.append(render("line_delivery", lang, date=say_date(w["date"], lang), slot=say_slot(w["slot"], lang)))
    return "\n".join([*lines, render("confirm_tail", lang)])


_PROMISE = words(
    r"discount\w*|\d+ ?(?:%|percent) ?(?:off|less|discount)?|(?:rs\.? ?|₹ ?|rupees? )?\d+ ?(?:rs|rupees?|/-)? ?(?:off|less|kam|cheaper)|refund\w*|cash ?back|coupon\w*|voucher\w*|free (?:delivery|shipping|gift)|no (?:delivery )?charges?|compensat\w+|waive\w*|money back|paise? wapas",
    r"छूट|डिस्काउंट|रिफंड|कैशबैक|मुफ्त|फ्री|पैसे वापस", r"தள்ளுபடி|ரீஃபண்ட்|இலவச|கேஷ்பேக்|பணம் திரும்ப")
_GIVE = r"(?:able to |going to |allowed to )?(?:offer|give|provide|promise|do|have|get|allow|arrange|issue|approve|waive)"
_DENIAL_BEFORE = re.compile(  # "we cannot give (you) a", right before the offer: "don't worry, 10% off" is no refusal
    rf"(?:(?:can(?:no|')t|can not|cannot|do not|don't|does not|won't|will not|unable to|not) {_GIVE}(?: \w+){{0,4}}|(?:there is |there are |sorry,? )?\bno|without|not (?:a|any)|nor|or) ?$")
_DENIAL_AFTER = words(
    r"(?:\w+ ){0,3}(?:nahi+n?|nai|illa\w*|mudiya\w*)|(?:is |are )?(?:not (?:possible|available|allowed|something)|cannot)", r"(?:\S+ ){0,3}नहीं", r"(?:\S+ ){0,3}(?:முடியாது|இல்லை|இயலாது)")


def promise_in(text: str) -> str | None:
    """The word that makes this message a promise, or None. "We cannot give a discount" is fine."""
    for sentence in re.split(r"(?<!rs)[.!?\n।]", norm(text)):
        for hit in _PROMISE.finditer(sentence):
            refused = _DENIAL_BEFORE.search(sentence[: hit.start()]) or _DENIAL_AFTER.match(sentence[hit.end():].lstrip())
            if not refused:
                return hit[0]
    return None
