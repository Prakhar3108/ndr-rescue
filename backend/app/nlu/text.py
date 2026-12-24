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


def storable(text: str) -> str:
    """Drop what a database cannot store: NUL characters and halves of broken emoji."""
    return text.encode("utf-8", "ignore").decode().replace("\x00", "").strip()


def norm(text: str) -> str:
    """For matching only: lower case, one spelling for nukta and nasal signs."""
    return _one_spelling(tidy(text).lower())


# Words that decide what happens. A slip in one of them is mended; anything else is left alone.
_KEYWORDS = ("tomorrow", "morning", "afternoon", "evening", "tonight", "cancel", "return", "person", "payment", "online", "deliver", "delivery",
             "address", "landmark", "pincode", "message", "messages", "unsubscribe", "interested", "ordered", "dopahar", "shukravar", "shanivar",
             "saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "before", "after", "subah")
_REAL_WORDS = {"parson", "sundar"}  # one letter away from a keyword, but words of their own ("parson" is Hinglish for the day after tomorrow)


def mend(text: str) -> str:
    """Correct one wrong, missing, doubled or swapped letter in a keyword: "tomorow evenign" -> "tomorrow evening"."""
    return re.sub(r"(?<![a-z0-9'])[a-z]{5,12}(?![a-z0-9'])", lambda m: next((k for k in _KEYWORDS if _one_slip(m[0], k)), m[0]), text)


def _one_slip(word: str, target: str) -> bool:
    if word[0] != target[0] or word == target or abs(len(word) - len(target)) > 1 or word.startswith(target) or word in _KEYWORDS or word in _REAL_WORDS:
        return False
    i = next((i for i, (a, b) in enumerate(zip(word, target, strict=False)) if a != b), min(len(word), len(target)))
    a, b = word[i:], target[i:]
    return a[1:] == b[1:] or a[1:] == b or a == b[1:] or (a[:2] == b[:2][::-1] and a[2:] == b[2:])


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
        parts.append(rf"(?<![a-z0-9'])(?:{latin})(?![a-z0-9])")  # the "s" of "it's" is not the "s" people type for yes
    if hindi:
        parts.append(rf"(?<![\u0900-\u0963\u0970-\u097f])(?:{_one_spelling(hindi)})(?![\u0900-\u0963\u0970-\u097f])")
    if tamil:
        parts.append(rf"(?<![\u0b80-\u0bff])(?:{_one_spelling(tamil)})")
    return re.compile("|".join(parts))


def phrase(pattern: str) -> re.Pattern:
    """For phrases that mix scripts ("मैंने refuse नहीं किया"): one pattern, whole words in any script. Tamil words may go on."""
    return re.compile(rf"(?<![a-z0-9\u0900-\u0963\u0970-\u097f\u0b80-\u0bff])(?:{_one_spelling(pattern)})(?![a-z0-9\u0900-\u0963\u0970-\u097f])")


def token_list(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+|[\u0900-\u0963\u0970-\u097f]+|[\u0b80-\u0bff]+", text)
