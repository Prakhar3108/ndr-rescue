"""What does a "not" deny?

"I did not refuse", "wapas mat bhejo" and "வேண்டாம்னு சொல்லல" are built from refusal words, yet they ask for the
parcel. So before we look for a return, we find the refusals that are denied. English puts the "not" in front, Hindi
and Tamil behind, people mix scripts, and only small words may stand in between: in "not interested, cancel it" the
"not" belongs to the interest, not to the cancelling.
"""

from .text import phrase

_W = r"[^\s,.!?;।]+"  # one word: never jumps over a comma

# English: not ... cancel

_NOT = (r"(?:(?<!why )(?:(?:do|did|have|has|had|was|is|are|were|does|wo|would|should)n'?t(?! (?:i|we|you|u)\b)|not|never)|you (?:can'?t|cannot|can not)|nobody|no ?one|no need|no reason|without|"
        r"who(?: (?:said|says|told|asked))?|why(?! (?:do|ca|wo|would|could)n'?t|(?: do| can| will)? not|(?: \w+)? not\b)|when did|how come)")
_SMALL = (r"(?: (?:even|ever|really|actually|at all|yet|have|has|had|been|be|being|get|getting|got|going|trying|planning|to|for|of|i|we|you|u|he|she|they|anyone|anybody|did|do|does|was|were|"
          r"is|are|am|should|would|will|it|this|that|me|one|who|marked|as|by|a|an|any|the|my|your|our|parcel|order|package|delivery))*")
_SAID = r"(?: (?:say|said|saying|tell|told|ask|asked|asking|agree|agreed|request|requested|mean|meant)(?: (?:you|u|him|them|anyone|anybody|your \w+))?(?: (?:to|be|for|that|i|we|it|a|any|the|about|want|wanted))*)?"
_THING = r"(?:it|this|that|them|(?:the|my|this|your) \w+)"
_WISH = rf"(?: (?:want|wanted|need|wish|like|intend|interested|willing)(?: (?:you|u|him|anyone))?(?: {_THING}(?= to\b| be\b| being\b| \w+ed\b| sent\b| taken\b))?(?: (?:to|be|being|in|a|any|the|for|of|my))*)?"
_BACK = r"(?:send|sent|sending|take|taken|taking|ship|give)(?: (?:it|this|that|them|(?:the|my|your) \w+))? back"
_CANCEL = rf"(?:cancel\w*|return(?:ed|ing|s)?|refus\w+|reject\w*|declin\w+|{_BACK})"
_ENGLISH = rf"{_NOT}{_SMALL}{_SAID}{_WISH} {_CANCEL}"
_BY_MISTAKE = r"(?:(?:by mistake|mistakenly|accidentally|wrongly|falsely)(?: \w+){0,3}? (?:refused|cancell?ed|rejected|returned)|(?:refused|cancell?ed|rejected|returned)(?: \w+){0,2} (?:by mistake|mistakenly|accidentally|wrongly))"

# Hindi and Hinglish: cancel ... nahi

_RADD = r"(?:cancel|refuse|reject|return|wa+pa+s|vapas|mana+|inka+r|radd|कैंसल|कैंसिल|रद्द|वापस|वापिस|रिटर्न|रिफ्यूज|रिजेक्ट|मना|इनकार|इंकार)"
_THODA = (r"(?: (?:karna|karni|karne|karwana|karvana|karwane|kiya|kia|kari|bhejna|bhejne|lena|hua|hi|to|toh|bhi|ko|ka|ke|liye|bola|kaha|bilkul|kabhi|order|parcel|"
          r"करना|करने|करवाना|किया|भेजना|हुआ|ही|तो|भी|को|का|के|लिए|बोला|कहा|बिल्कुल|बिलकुल|कभी))")
_NAHI = r"(?:nahi+n?|nhi+|nai|mat|na|नहीं|नही|मत|न|ना)"
_HINDI = "|".join((
    rf"{_RADD} {_NAHI}(?: (?:kar|bhej|le|ho|चाहि|chah|कर|भेज|ले|हो)\S*)?",
    rf"{_RADD}{_THODA}{{1,3}} {_NAHI}(?! (?:chah?iye?|chaiye|lena|mangta|चाहिए|लेना))",  # "mana kiya nahi chahiye" is a refusal after all
    rf"(?:mat|मत) {_RADD}(?: {_W})?",
    rf"(?:nahi+n?|नहीं|na|न|ना) {_RADD} (?:karna|karni|karwana|kiya|hua|bhejna|करना|करवाना|किया|हुआ|भेजना)",
    rf"(?:kisne|kaun|kab|kyu+n?|किसने|कौन|कब|क्यों|क्यूं)(?: {_W}){{0,4}}? {_RADD} (?:kiya|kia|kar diya|kar di|kar rahe|bhej (?:rahe|diya)|ho gaya|hua|किया|कर दिया|कर रहे|भेज (?:रहे|दिया)|हो गया|हुआ)",
    rf"{_RADD} (?:kisne|kyu+n?|kaise|kab|किसने|क्यों|क्यूं|कैसे|कब) (?:kiya|kar diya|kar rahe|hua|ho gaya|किया|कर दिया|कर रहे|हुआ|हो गया)",
    rf"(?:galti se|गलती से)(?: {_W})? {_RADD} (?:kiya|kar diya|ho gaya|hua|किया|कर दिया|हो गया|हुआ)",
))

# Tamil and Tanglish: cancel pannala, திருப்பி அனுப்பாதீங்க, வேண்டாம்னு சொல்லல

_RATTHU = r"(?:cancel|refuse|reject|return|thiruppi|thirupi|ரத்து|கேன்சல்|ரிட்டர்ன்|ரிட்டன்|ரிஜெக்ட்|திருப்பி|வாபஸ்)"
_PANNA = r"(?:panna+|seiya+|anuppa+|edukka+|poda+|பண்ண|செய்ய|அனுப்ப|எடுக்க|போட)"
_ILLA = (r"(?:la+i?(?![a-z])|vill?a+i?|ve ?illa\w*|dh(?:i|e)\w*|th(?:i|e)\w*|dinga| (?:vendaa?m?|venaa?m?|koodadhu)|"
         r"ல(?:ை|யே)?|வில்லை|வே ?இல்ல\S*|\u0bbeத\S*| வேண்டா\S*| வேணா\S*| கூடாது)")
_VENDAM = r"(?:venda+m?|vena+m?|வேண்டாம்|வேணாம்|வேண்டா|வேணா)"
_TAMIL = "|".join((
    rf"{_RATTHU} {_PANNA}{_ILLA}", rf"{_RATTHU} (?:venda+m?|vena+m|வேண்டா\S*|வேணா\S*)",
    rf"{_VENDAM} ?(?:nu|னு|ன்னு|முன்னு|endru|என்று)?(?: {_W})? (?:solla+(?:la+i?|vill?a+i?|ve illa\w*)|சொல்லல\S*|சொல்லவில்லை|சொல்லவே \S+|சொன்னதில்லை)",
    r"marukka+(?:la\w*|vill?a+i?)|மறுக்க(?:ல\S*|வில்லை|வே \S+)|நிராகரிக்க(?:ல\S*|வில்லை)",
    rf"(?:yaa?ru?|யார்|யாரு)(?: {_W})? (?:sonn\w*|சொன்ன\S*)(?: {_W})?? (?:{_VENDAM}\S*|{_RATTHU}\S*)",
))

KEEP = phrase(f"{_ENGLISH}|{_BY_MISTAKE}|{_HINDI}|{_TAMIL}")

# "I refused it yesterday, but bring it tomorrow": what happened at the door is not what they want now

REFUSED_BEFORE = phrase(
    r"(?:refused|rejected|declined|cancell?ed|returned)(?: (?:it|this|the \w+))?|"
    r"(?:mana|refuse|reject|cancel|return|wapas|मना|रिफ्यूज|रिजेक्ट|कैंसल|कैंसिल|वापस) (?:kiya|kia|kar ?diya|kar di|किया|कर दिया|कर दी)(?: (?:tha|thi|hai|था|थी|है))?|"
    r"(?:refuse|cancel|return) (?:pannen|panniten|pannitten|panninen|பண்ணேன்|பண்ணிட்டேன்|பண்ணினேன்)|vendam(?:nu| nu) sonn\w*|(?:வேண்டாம்னு|வேணாம்னு) சொன்ன\S*")
COURIER_REFUSED = phrase(r"(?:guy|boy|man|person|agent|courier|driver|rider|executive|he|they)(?: \w+)? refused(?: to \w+)?|refused to (?!(?:take|accept|receive|pay)\b)\w+")

# "Don't bring it": a return, unless it only rules out a day, a place or a person

_ONLY_THE_PARCEL = r"(?: (?:it|this|that|here|me|to me|(?:the|my|this|that|any) (?:order|parcel|package|product|item|delivery)))*(?: (?:again|any ?more|now|at all|please|pls|plz|sir|bro|thanks|thank you|ok))*"
STAY_AWAY = phrase(rf"(?:do not|don'?t|never|no need to|not) (?:want you to |try to )?(?:(?:send|bring|deliver|ship) (?:it|this|that|here|again|(?:the|my|this|that|any) (?:order|parcel|package|product|item|delivery))|deliver|come(?: again| here)?){_ONLY_THE_PARCEL}(?= ?(?:$|[,.!?;\n]))")
