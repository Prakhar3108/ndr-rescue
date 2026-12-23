"""Text clean-up and pattern helpers for English, Hinglish, Hindi and Tamil."""

import re
import unicodedata

_DIGITS = {ord(c): str(i) for block in ("०१२३४५६७८९", "௦௧௨௩௪௫௬௭௮௯") for i, c in enumerate(block)}
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)


def tidy(text: str) -> str:
    """Safe clean-up that keeps the customer's own spelling: used for addresses."""
    text = unicodedata.normalize("NFC", text).translate(_DIGITS).translate(_INVISIBLE)
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"[ \t\u00a0]+", " ", text).strip()


def norm(text: str) -> str:
    """For matching only: lower case, one spelling for nukta and nasal signs."""
    return _one_spelling(tidy(text).lower())


def _one_spelling(text: str) -> str:
    text = unicodedata.normalize("NFD", text).replace("\u093c", "")
    return unicodedata.normalize("NFC", text).replace("\u0901", "\u0902")


def words(latin: str = "", hindi: str = "", tamil: str = "") -> re.Pattern:
    """One pattern over all scripts, each with the right idea of a word edge.

    Python's \\b breaks inside Hindi and Tamil words (vowel signs are not \\w), so edges are spelled
    out. Patterns are not lower-cased: that would turn \\S into \\s. Tamil adds endings to words (மாலை -> மாலையில்), so it only gets a left edge.
    """
    parts = []
    if latin:
        parts.append(rf"(?<![a-z0-9])(?:{latin})(?![a-z0-9])")
    if hindi:
        parts.append(rf"(?<![\u0900-\u0963\u0970-\u097f])(?:{_one_spelling(hindi)})(?![\u0900-\u0963\u0970-\u097f])")
    if tamil:
        parts.append(rf"(?<![\u0b80-\u0bff])(?:{_one_spelling(tamil)})")
    return re.compile("|".join(parts))


def token_list(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+|[\u0900-\u0963\u0970-\u097f]+|[\u0b80-\u0bff]+", text)
