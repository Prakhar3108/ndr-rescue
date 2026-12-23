"""Which language is the customer writing in? en, hinglish, hi or ta."""

import re

from .text import norm, token_list, words

LANGUAGES = ("en", "hinglish", "hi", "ta")

# Where the TMS gives a preference it is fully determined by the city, so use the same map when it is missing.
CITY_LANGUAGE = {
    "mumbai": "hi", "delhi": "hi", "jaipur": "hi", "lucknow": "hi", "patna": "hi",
    "chennai": "ta", "coimbatore": "ta",
    "bengaluru": "en", "pune": "en", "hyderabad": "en",
}

HINGLISH = words(
    r"hai|hain|hoon|nahi+n?|nai|kal|parso+n?|aaj|subah?|subha|dopaha?r|shaa?m|raat|baje|haa+n|han|ji|kya|kyu+n?|kaise|kab|kaha+n?|kaun|konsa|kaunsa|mera|meri|mere|mujhe|muje|"
    r"aap|aapka|tum|tumhara|hum|ghar|bhej\w*|chah?iye?|chaiye|karo|kar|kardo|karna|karunga|kijiye|dijiye|dena|dunga|lunga|lungi|lena|wala|aana|aao|aa|jao|raha|rahi|tha|thi|"
    r"galat|sahi|theek|thik|paas|pass|saamne|samne|peeche|gali|makaan|pata|bhai|bhaiya|yaar|matlab|lekin|toh|aur|bhi|abhi|baad|pehle|paise?|paisa|wa+pa+s|dobara|phir|koi|kuch|"
    r"accha|acha|batao|bolo|bakwas|bekaa?r|pagal|dimaa?g|mat|band|ko|se|ka|ki|ke|pe|mein|kitna|kitne|bilkul|pakka|somva+r|mangalva+r|budhva+r|guruva+r|shukrava+r|shaniva+r|raviva+r|itva+r"
)
TANGLISH = words(
    r"naalai\w*|nalai\w*|naalaiku|nalaiku|naalanaiku|nalannaiku|innaiku|innikku|inniki|kaalai\w*|kalaila|maalai\w*|malaila|mathiyam\w*|madhiyam\w*|venum|vendum|venda+m|vena+m|illai|aama+|aamam|seri|"
    r"anupp?u\w*|vaa?nga|pannu\w*|panna\w*|enakku|enaku|naan|neenga|unga|enga|veetla|veedu|irukku|iruken|irukken|theriya\w*|eppo\w*|enna|evlo|mugavari|arugil|pakkathula|pakkam|kitta|nandri|thappu|podunga|order pannala"
)
ENGLISH = words(
    r"the|is|are|was|were|i|i'm|my|me|you|your|it|this|that|have|has|had|not|don't|dont|didn't|please|want|need|deliver\w*|come|tomorrow|morning|afternoon|evening|today|after|before|never|ordered|address|"
    r"wrong|correct address|send|pay|can|will|would|what|when|where|who|why|how|which|give|take|cancel it|return it|near|monday|tuesday|wednesday|thursday|friday|saturday|sunday|and|for|with|again|full"
)
# Said in every language, so these say nothing about which one
NEUTRAL = re.compile(
    r"^(?:yes|no|ok|okay|k|correct|stop|sorry|thanks?|thank|you|hi|hello|hey|cancel|please|pls|confirm|done|fine|online|upi|cash|cod|return|discount|refund|otp|link|\d+|sure|y|n|right|sir)$"
)


def detect_language(text: str, current: str | None = None) -> str | None:
    """The language of this message, or `current` when the message does not tell."""
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    t = norm(text)
    tokens = token_list(t)
    if not tokens or all(NEUTRAL.match(w) for w in tokens):
        return current
    tamil, hindi, english = (len(p.findall(t)) for p in (TANGLISH, HINGLISH, ENGLISH))
    if tamil and tamil >= hindi:
        return "ta"
    if hindi and hindi * 2 >= english:
        return "hinglish"
    if english:
        return "en"
    return current


def opening_language(preferred: str | None, city: str | None) -> str:
    if preferred in LANGUAGES:
        return preferred
    return CITY_LANGUAGE.get((city or "").strip().lower(), "en")
