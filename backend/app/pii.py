"""Keep personal data out of LLM prompts and logs.

mask() replaces what we can recognise. check_egress() then refuses to send anything that still
looks personal. Messages with address parts never get this far (see Agent.understand).
"""

import hashlib
import hmac
import logging
import re
import traceback

from .nlu.address import CITY_NAMES, PLACE_WORD
from .nlu.text import norm, tidy, words

_URL = re.compile(r"https?://\S+|www\.\S+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)  # Indian tax id
_CODE = re.compile(r"\b(otp|pin|cvv|password|code)\b(\W+(?:is|hai|no|number)\b)?\W*\d{3,}", re.I)
_UPI = re.compile(r"[\w.\-]{2,}@[a-zA-Z]{2,}")
_AWB = re.compile(r"\bDLV\w+\b", re.I)
_PHONE = re.compile(r"(?<!\d)(?:\+?91[ -]?|0)?[6-9](?:[ -]?\d){9}(?!\d)")
_LONG_NUMBER = re.compile(r"\d(?:[ -]?\d){4,}")
_SPOKEN_DIGITS = re.compile(
    r"(?:(?:zero|one|two|three|four|five|six|seven|eight|nine|double|triple|ek|do|teen|char|paanch|chhe|saat|aath|nau|shunya)[ ,-]+){5,}", re.I)
_CITY = re.compile("|".join(sorted((n for names in CITY_NAMES.values() for n in names.split("|")), key=len, reverse=True)), re.I)
_COMMON = {"road", "nagar", "street", "sector", "main", "cross", "stage", "near", "house", "flat", "the", "and", "civil", "lines", "station"}


# Words that make a message look like an address even without a number
_NAMED_PLACE = words(
    r"nagar|colony|street|road|rd|gali|galli|vihar|enclave|marg|chowk|mohalla|salai|theru|sector|layout|extension|puram|society|apartments?|villa|residency|bagh|"
    r"near|opposite|opp|behind|beside|next to|landmark|ke (?:paas|pass|saamne|samne|peeche)|arugil|pakkathula|ethiril",
    r"गली|नगर|कॉलोनी|सेक्टर|मोहल्ला|मार्ग|रोड|के (?:पास|सामने|पीछे)", r"தெரு|நகர்|சாலை|அருகில்|எதிரில்|பக்கத்தில்")


class PiiLeak(Exception):
    """The masked text still looks personal, so it must not leave the building."""


def mask(text: str, name: str = "", address: dict | None = None) -> str:
    text = tidy(text)
    text = _URL.sub("[URL]", text)
    text = _EMAIL.sub("[EMAIL]", text)
    text = _UPI.sub("[UPI]", text)
    text = _AWB.sub("[AWB]", text)
    text = _PAN.sub("[ID]", text)
    text = _PHONE.sub("[PHONE]", text)
    text = _CODE.sub(r"\1 [CODE]", text)
    text = _LONG_NUMBER.sub("[NUMBER]", text)
    text = _SPOKEN_DIGITS.sub("[NUMBER] ", text)
    text = _CITY.sub("[CITY]", text)
    for label, terms in (("[NAME]", _name_terms(name)), ("[ADDRESS]", _address_terms(address))):
        for term in terms:
            text = re.sub(rf"(?<!\w){re.escape(term)}(?!\w)", label, text, flags=re.I)
    return text


def check_egress(text: str, name: str = "", address: dict | None = None) -> None:
    bare = re.sub(r"\[[A-Z]+\]", " ", text)
    lowered = norm(bare)
    if _LONG_NUMBER.search(bare) or "@" in bare or _PAN.search(bare) or _SPOKEN_DIGITS.search(bare):
        raise PiiLeak("number or contact detail")
    if _NAMED_PLACE.search(lowered) or (PLACE_WORD.search(lowered) and re.search(r"\d", bare)):
        raise PiiLeak("possible address")
    for term in _name_terms(name) + _address_terms(address):
        if re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", lowered):
            raise PiiLeak("customer detail")


def mask_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    return f"{'•' * max(len(digits) - 3, 0)}{digits[-3:]}" if digits else ""


def hash_phone(phone: str, secret: str) -> str:
    digits = re.sub(r"\D", "", phone)[-10:]
    return hmac.new(secret.encode(), digits.encode(), hashlib.sha256).hexdigest() if digits else ""


def _name_terms(name: str) -> list[str]:
    return [p for p in re.split(r"\W+", name or "") if len(p) >= 3]


def _address_terms(address: dict | None) -> list[str]:
    blob = " ".join(str((address or {}).get(k) or "") for k in ("line1", "landmark"))
    return [p for p in re.split(r"[^\w-]+", blob) if len(p) >= 4 and p.lower() not in _COMMON]


class PiiLogFilter(logging.Filter):
    """Last line of defence: no long numbers, e-mails or keys in any log line."""

    _KEY = re.compile(r"(?:tms_|sk-)[\w-]+|Bearer \S+")

    def filter(self, record: logging.LogRecord) -> bool:
        message = self._KEY.sub("[KEY]", record.getMessage())
        record.msg, record.args = _LONG_NUMBER.sub("[NUMBER]", _EMAIL.sub("[EMAIL]", message)), ()
        return True


class SafeFormatter(logging.Formatter):
    """Error traces keep where it broke and which kind of error, not the text: that can quote a customer."""

    def formatException(self, ei) -> str:
        lines = []
        exc: BaseException | None = ei[1]
        while exc is not None:
            frames = traceback.extract_tb(exc.__traceback__)[-6:]
            lines.append(type(exc).__name__ + "".join(f"\n  at {f.filename}:{f.lineno} {f.name}" for f in frames))
            exc = exc.__cause__ or exc.__context__
        return "\ncaused by ".join(lines)
