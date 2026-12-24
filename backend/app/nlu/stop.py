"""STOP, in any form. Legal: once said, we never message again, so this is decided by rules and never by an LLM.

A doubtful "no more messages" counts as a STOP. But it has to be about messages: "don't send it back" is about the
parcel, "don't worry, I got your message" is not a request at all, and a wrong STOP loses the customer for good.
"""

import re

from .text import mend, norm, phrase, words

_NOT = r"(?:do not|don'?t|never|not|no need to)"
_END = r"(?= ?(?:$|[,.!?;।\n]|please|pls|plz|again|any ?more))"

_ORDERS_US_TO_STOP = words(
    r"unsubscribe|opt ?-?out|stop ?all|(?:please |pls |plz )?stop (?:it|this|that|them|these|those|now|please|pls)|"
    r"stop (?:sending|messaging|texting|contacting|calling|spamming|whatsapp\w*|messages?|msgs?|texts?|bhejna|karo|kar do|all)(?: \w+){0,3}|(?:please |pls |plz )stop(?= ?(?:$|[,.!?;।\n]|(?:now|sir|madam|bhai|bhaiya|yaar|immediately|right|doing)\b))|"  # not "please stop booking that date"
    rf"{_NOT} (?:ever )?(?:message|msg|text|contact|whatsapp|sms|spam|ping)(?: \w+){{0,3}}|{_NOT} (?:ever )?(?:want|wish|like|care) to hear (?:from|about)(?: \w+){{0,3}}|(?:end|close) (?:this|the) (?:chat|conversation)|"
    rf"{_NOT} (?:ever )?(?:bother|disturb|trouble) (?:me|us)(?: \w+){{0,2}}|"
    rf"{_NOT} (?:ever )?send(?: me| us)?(?: (?:anything|any ?more|any|more|again|these|those|such|so many|this again|spam|stuff|like this)(?: \w+){{0,3}})?{_END}|"
    r"(?:remove|delete) (?:me|(?:my|this) (?:number|name|contact))(?: \w+){0,3}|take (?:me|(?:my|this) (?:number|name|contact)) (?:off|out)(?: \w+){0,3}|leave me alone|"
    r"(?:number|naam|name) (?:ko )?(?:hata|nikal|delete|remove) ?(?:do|dijiye|dena|de|karo|kar do|pannunga)(?: \w+){0,2}|(?:number|name)(?:a|ai)? (?:neekk?\w*|eduth(?:u|i)du\w*)|"
    r"(?:message|msg|whatsapp)s? (?:mat|nahi+n?) (?:karo|karna|kare|karein|bhejo|bhejna|bheje|bhejein)|(?:mat|nahi+n?) (?:karo|bhejo|bhejna) (?:message|msg)s?|"
    r"(?:band|bandh) (?:karo|kar do|kijiye) (?:ye |yeh )?(?:message|msg)s?|(?:band|bandh) karo(?: ye| yeh| yaar)?|niruth?thu\w*|niruthu\w*|(?:kuch|edhuvum|ethuvum) (?:bhi )?(?:mat|na) bhej\w*|(?:edhuvum|ethuvum) anuppa (?:venda+m?|vena+m)",
    r"स्टॉप|बंद (?:करो|करें|कीजिए)|(?:मैसेज|मेसेज|संदेश) न(?:हीं)? (?:आए|आएं|आना|आने)(?: \S+)?|(?:नंबर|नाम) (?:को )?(?:हटा|निकाल|डिलीट) ?(?:दो|दीजिए|देना|दें|करो|कीजिए|कर दो)",
    r"ஸ்டாப்|நிறுத்து|நிறுத்த|எதுவும் அனுப்ப(?:\u0bbeத| வேண்டா| வேணா)|(?:நம்பர|எண்ண|பெயர)\S* (?:நீக்கு|நீக்கி|எடுத்துடு|எடுத்திடு|எடுத்துரு|டெலீட்)",
)
# "Don't bother me" is anger too: the client's own sample chats close it politely, without an opt-out.
# "stop wasting my time" is anger, "stop by tomorrow" an invitation, "bus stop" a landmark, "stop the delivery" a return
_OTHER_STOPS = words(
    r"stop (?:wast\w+|being|lying|by|at|near|ke|ki|par|pe|playing|irritating|bothering|(?:the |this |my |that )?(?:delivery|order|parcel|package|shipment))|"
    r"(?:bus|metro|auto|next|last|near|the) ?stop|non ?-?stop|don'?t stop|(?:bakwaa?s|natak|drama|mazaa?k|phone|mobile) (?:band|bandh)(?: \w+){0,2}",
    r"(?:बकवास|नाटक|फोन|मोबाइल) बंद(?: \S+)?",
)

# "No more messages": the word "message" and the "no" in one breath, with only small words in between

_MESSAGE = r"(?:messages?|msgs?|texts?|texting|messaging|whats ?app|notifications?|sms|मैसेज|मेसेज|मैसेजेस|संदेश|व्हाट्सएप|एसएमएस|(?:மெசேஜ|மெசெஜ|செய்தி|குறுஞ்செய்தி|வாட்ஸ்அப்)\S*)"
_IT_CAME = r"(?! (?:mil\w*|dekh\w*|padh\w*|aa ?ya|aa gaya|मिल\S*|देख\S*|पढ\S*|आया|आ गया))"
_EN = r"(?: (?:ever|want|wants|need|like|wish|send|sending|get|getting|receive|receiving|give|keep|to|me|us|any|more|your|you|the|these|those|this|such|so|many|further|on|in|my|a|be|with|of|all|other|from|interested|silly|stupid|useless|annoying))*"
_HI = (r"(?: (?:bhejna|bhejo|bhej|karna|karo|kar|karke|kare|aana|aane|bhi|aur|ab|hi|ko|ye|yeh|ye sab|mujhe|muje|phir|dobara|koi|aap|aapka|aapke|aapki|tumhara|tumhare|aage se|"
       r"भेजना|भेजो|भेजें|करना|करो|करें|आना|आने|भी|और|अब|ही|को|ये|यह|मुझे|फिर|दोबारा|कोई|आपका|आपके|आगे से|ellam|inime|enakku|எல்லாம்|இனிமே|இனி|எனக்கு|இந்த|உங்க|உங்கள்))")
_ENOUGH = (r"(?:mat|band|bandh|na (?:kar\w*|bhej\w*)|naa?hi+n? (?:chah?iye?|chaiye|karna|karo|kare\w*|bhej\w*)|venda+m?|vena+m|anupp?a(?:dh|th|d|t)\w*|panna(?:dh|th|d|t)\w*|niruth?\w*|podhum|"
           r"मत|बंद|न (?:करें|करो|भेजें|भेजो|कीजिए)|नहीं (?:चाहिए|करना|भेजना|भेजो|करो)|रोक\S*|हटा\S*|நிறுத்\S*|வேண்டா\S*|வேணா\S*|அனுப்பாத\S*|அனுப்ப வேண்டா\S*|பண்ணாத\S*|போதும்|தேவையில்லை)")
_NO_MORE_MESSAGES = phrase("|".join((
    rf"(?:{_NOT}|not|stop\w*|quit|cease|enough|no more|no further|block (?:this|you|your)){_EN} {_MESSAGE}",
    rf"no (?:more |further )?{_MESSAGE}{_END}",
    rf"{_MESSAGE}(?: \w+){{0,2}} (?:stop\w*|not (?:needed|required|wanted|allowed)|no more)",
    rf"{_MESSAGE}{_HI}{{0,4}} {_ENOUGH}",
    rf"(?:mat|band|bandh|nahi+n? chah?iye?|मत|बंद|नहीं चाहिए|வேண்டா\S*|நிறுத்து\S*|அனுப்பாத\S*){_HI}{{0,4}} {_MESSAGE}{_IT_CAME}",
)))
# These are about a message that did or did not arrive, not about the next one
_ABOUT_ONE_MESSAGE = words(
    r"(?:message|msg|sms|text)s? (?:nahi+n?|nai) (?:mila|aaya|aya|dekha)|(?:didn't|did not|never|haven't|not) (?:get|got|see|saw|receive|received|read)(?: \w+){0,3}|"
    r"(?:don't|dont|do not) (?:understand|get|see|have|know|use|check)(?: \w+){0,3}|(?:got|get|received|saw|had|there (?:is|was)) no (?:message|msg|sms|text)s?|why(?: \w+){0,4}",
    r"(?:मैसेज|मेसेज|संदेश) नहीं (?:मिला|आया|देखा)", r"(?:மெசேஜ|செய்தி)\S* (?:வரவில்லை|வரல|பார்க்கல)")

# "Don't call me" is a STOP too, unless the same message tells us when or how to bring the parcel
_NO_CALLS = words(rf"{_NOT} (?:ever )?(?:call|phone|calling)(?: \w+){{0,3}}|no (?:more )?calls|(?:call|phone) (?:mat|nahi+n?) (?:karo|karna|kare\w*)", r"(?:कॉल|फोन) मत (?:करो|करना|करें|कीजिए)", r"(?:கால்|போன்) (?:பண்ணாத|செய்யாத)")
_STILL_WANTS_IT = words(
    r"deliver\w*|bring|come|drop|leave it|ring|knock|gate|door|today|tomorrow|morning|afternoon|evening|monday|tuesday|wednesday|thursday|friday|saturday|before|after|until|till|now|"
    r"bhej\w*|aana|aa ?jao|aaiye|la ?do|kal|aaj|parso+n?|subah|dopahar|shaa?m|pehle|baad|anupp?u\w*|vaa?nga|naalai\w*|kaalai\w*|maalai\w*|mathiyam",
    r"भेज\S*|आना|आइए|आ जा\S*|कल|आज|परसों|सुबह|दोपहर|शाम|पहले|बाद|घंटी", r"அனுப்பு\S*|வாங்க|வாருங்கள்|நாளை|இன்று|காலை|மாலை|மதியம்")


def without_no_calls(text: str) -> str:
    """"Don't call me" must not read as "call me"."""
    return _NO_CALLS.sub(" ", text)


def is_opt_out(text: str) -> bool:
    text = _OTHER_STOPS.sub(" ", mend(norm(text)))
    if _ORDERS_US_TO_STOP.search(text) or re.match(r"\W*stop\b(?!\s+\w)", text) or re.search(r"(?:^|[.!?,;\n])\s*stop\W*$", text):
        return True
    if _NO_MORE_MESSAGES.search(_ABOUT_ONE_MESSAGE.sub(" | ", text)):
        return True
    return bool((calls := _NO_CALLS.search(text)) and not _STILL_WANTS_IT.search(text[: calls.start()] + " | " + text[calls.end():]))
