"""Everything we listen for. Patterns run on norm()-ed text (lower case, nukta removed)."""

from .text import phrase, words

# Consent and refusal

YES = words(
    r"yes|yess+|yea|yeah|yeh+|yep|yup|ya|y|s|ok|okay|okey|okk+|oki|k|kk|sure|surely|of course|definitely|certainly|agreed?|alright|all right|proceed|book it|do it|"
    r"(?:that|this|it|which)?(?:'s| is| will)? ?(?:sounds?|looks?|works?|be|is) (?:good|great|fine|perfect|ok|okay|right|for me|correct)(?: for me)?|(?:that|this|it) (?:works|will do|suits me)|"
    r"correct(?! (?:address|pin\w*|number|one|house|flat|is))|"
    r"confirm(?:ed)?|perfect|go ahead|looks good|all good|that's right|thats right|right|fine|done|absolutely(?! \w)|"
    r"no (?:problem|issue|worries)|ha+n?|hanji|haan ?ji|ji|ji haan|theek(?: hai)?|thik(?: hai)?|"
    r"tik hai|sahi(?: hai)?(?! (?:nahi|address|pata|pin\w*))|bilkul|pakka|kar do|kar dijiye|kardo|krdo|kijiye|chalega|chalta hai|done hai|hmm+ (?:ok|haan)|zaroor|jaroor|manzoor|aama+|aamam|amam|seri|sari(?: dhan)?|sariyana|"
    r"correct dhan",
    r"हां|हा|हाँ जी|जी|जी हां|ठीक है|ठीक|सही है|सही|बिल्कुल|बिलकुल|पक्का|ज़रूर|अवश्य|मंज़ूर है|यही सही|कर दो|कर दीजिए|ओके|चलेगा|यस",
    r"ஆம்|ஆமாம்|ஆமா|சரி|ஓகே|கண்டிப்பா|உறுதி|நிச்சயம்|பரவாயில்லை",
)
YES_EMOJI = ("👍", "✅", "👌", "🙏", "🆗")
NO = words(
    r"no|nope|nah|naa?hi+n?|nai|not (?:correct|right|ok|okay|this)|incorrect|wrong|galat|sahi nahi+n?(?: hai)?|"
    r"illa+i?|illai|thappu|thavaru",
    r"नहीं|नही|ना|गलत|सही नहीं",
    r"இல்லை|இல்ல|தவறு|தப்பு",
)
NO_EMOJI = ("👎", "❌")
# "house no 5" and "nahi tha" are not refusals
NOT_A_NO = words(
    r"(?:house|flat|plot|door|phone|mobile|contact|shop|block|street|gali|h|f|ph)\.? ?no\.?|no\.? ?\d+|"
    r"no (?:problem|issue|worries|landmark)|naa?hi+n? (?:tha|thi|the|hota|mila|aaya|aya|kiya)|koi baat nahi+n?",
    r"नहीं (?:था|थी|थे|मिला|आया|किया)|कोई बात नहीं",
)

# Anger

ABUSE = words(
    r"idiots?|stupids?|useless|worst|terrible|horrible|awful|ridiculous|shame(?:ful|less)?|sick (?:of|and tired)(?: \w+){0,2}|fed up(?: \w+){0,2}|hate (?:you|this)(?: \w+)?|joke of a(?: \w+)?|liars?|cheats?|jhoot\w*|jhuth\w*|frauds|scammers?|besharam|tang aa gay\w*|"
    r"go to hell|hell|damn|fuck\w*|f\*+k?\w*|shit\w*|bull ?shit|bastards?|bloody|nonsense|"
    r"fools?|morons?|pathetic|rubbish|garbage|disgusting|shut up|wast\w+ my time|chors?|chor ho|bekaa?r(?! hai product)|"
    r"bakwaa?s|paa?gal|dima+g(?: mat)?(?: kha\w*| kharab)?(?: kar\w*)?|chutiy\w*|madar\w*|behen ?chod|bhen ?chod|bc|mc|bsdk|bhosd\w*|"
    r"kutt[aeo]n?|kamin\w*|haraa?mi\w*|gadh[aeo]|saal[ae]|nikamm\w*|ghatiya|baar ?baar (?:message|msg|call|phone|pareshan)\w*|"
    r"(?:message|msg|call) (?:kyun?|kyu) (?:kar|bhej)\w*|pareshan (?:mat|kar)\w*|loosu|muttal|poda+|podi|naaye?|thollai|kevalam",
    r"बेकार|बकवास|पागल|चोर|कुत्त[ाेों]+|कमीन[ाेों]*|हरामी|हरामखोर|गधे?|गधा|साल[ाे]|मूर्ख|निकम्म[ाेों]*|घटिया|झूठ[ाेी]*|बेशर्म|शर्म करो|तंग आ गय[ाे]|परेशान (?:मत|न|कर)[^\s]*|"
    r"दिमाग (?:मत |न )?(?:खा|खराब)[^\s]*|बार ?-?बार (?:मैसेज|फोन|कॉल|परेशान)|चुप",
    r"பயனற்ற|முட்டாள்|தொல்லை|கேவல|லூசு|நாய்|போடா|போடி|மோசமான|திருட|அறிவில்லா|எரிச்சல்",
)

# What the customer wants

RETURN = words(
    r"(?:do not|don't|dont|didn't|didnt|no longer|not) (?:want|need|interested)(?: \w+){0,3}|not interested|"
    r"cancel(?:led|lation)?(?: \w+){0,2}|return(?: it| this| the| kar\w*| order| parcel| back)?(?: \w+)?|take (?:it|this|(?:the|my|your) \w+)? ?back|send (?:it|this|(?:the|my|your) \w+)? ?back|not (?:taking|accepting) (?:it|this)|"
    r"refus\w+|reject(?: it)?|stop (?:the |this |my |that )?(?:delivery|order|parcel|package|shipment)|"
    r"naa?hi+n? (?:chah?iye?|chaiye|chahie|lena|lunga|lungi|mangta|chahta|chahti)|(?:chah?iye?|chaiye|lena) (?:hi )?naa?hi+n?|"
    r"mat (?:bhejo|lao|laana|lana)|"
    r"wa+pa+s (?:le ?ja\w*|kar\w*|bhej\w*|le lo|le lijiye)|vapas (?:le ?ja\w*|kar\w*|bhej\w*)|lauta (?:do|dijiye)|"
    r"venda+m?|vena+m|thiruppi (?:anup\w+|edu\w*)|cancel pannu\w*|ratthu\w*",
    r"(?:अब )?(?:यह |ये |मुझे )?नहीं (?:चाहिए|लेना|लूंगा|लूंगी)|(?:चाहिए|लेना) (?:ही )?नहीं|रद्द(?: करो| कर दो| कर दीजिए| कीजिए| करें)?|"
    r"कैंसल(?: \S+)?|कैंसिल(?: \S+)?|वापस (?:ले|कर|भेज)\S*(?: \S+)?|लौटा (?:दो|दीजिए)|रिटर्न(?: \S+)?|मत (?:भेजो|भेजिए|लाओ)",
    r"வேண்டாம்|வேணாம்|வேண்டா|ரத்து|கேன்சல்|கேன்சல|திருப்பி|திரும்ப (?:எடு|அனுப்பி விடு)|ரிட்டர்ன்",
)
NOT_ORDERED = words(
    r"(?:never|did not|didn't|didnt|haven't|havent|have not|not) (?:order|ordered|placed|place|bought|buy|purchase|purchased)(?: \w+){0,3}|"
    r"not (?:my|mine)(?: order| parcel)?|no order (?:from|by) me|wrong (?:person|number|customer)|fake order|someone else ordered|who ordered|"
    r"order (?:hi )?(?:nahi+n?|nai) (?:kiya|kia|kiye|dala|diya)|(?:nahi+n?|nai) (?:kiya|mangwaya|mangaya|mangvaya)(?: \w+)?(?: order)?|"
    r"(?:mangwaya|mangaya|mangvaya) (?:hi )?(?:nahi+n?|nai)|mera (?:order )?(?:nahi+n?|nai) hai|"
    r"order (?:pannala|pannalai|pannave ?illa\w*|seiyavillai|panni?la|podala|podalai|pannavillai)|en order illa\w*",
    r"(?:ऑर्डर|आर्डर)(?: ही)? नहीं (?:किया|दिया|की)|नहीं (?:मंगवाया|मंगाया|मांगा)|(?:मंगवाया|मंगाया)(?: ही)? नहीं|मेरा (?:ऑर्डर |आर्डर )?नहीं है|किसी और (?:का|ने)",
    r"ஆர்டர் (?:செய்யவில்லை|செய்யல|பண்ணல|பண்ணவில்லை|போடல|செய்யவே இல்லை|பண்ணவே)|என் ஆர்டர் இல்லை|என்னுடையது இல்லை|என்னோடது இல்ல",
)
FAMILY_ORDERED = words(  # "oh wait, my brother ordered it"
    r"(?:my )?(?:brother|sister|wife|husband|son|daughter|mother|father|mom|dad|roommate|friend|bhai|behen|biwi|pati|beta|beti|papa|mummy|thambi|anna|akka)(?: ne| had| has)? "
    r"(?:ordered|ka order|order kiya|kiya tha|mangwaya|mangaya|ka hai|order pannan\w*|order panni\w*|order panna\w*)(?: \w+)?|"
    r"(?:it was|its|it's) (?:my )?(?:brother|sister|wife|husband|son|daughter)'?s?(?: order)?",
    r"(?:भाई|बहन|पत्नी|पति|बेटे|बेटी|पापा|मम्मी|बीवी)(?: ने| का)? (?:ऑर्डर|आर्डर|मंगवाया|मंगाया|किया)(?: \S+)?",
    r"(?:தம்பி|அண்ணன்|அக்கா|தங்கை|மனைவி|கணவர்|மகன்|மகள்|அப்பா|அம்மா) (?:ஆர்டர்|தான் ஆர்டர்)(?: \S+)?",
)
DELIVER = words(
    r"(?:i |we )?(?:still )?(?:want|need) (?:it|this|the|my|to receive)(?: \w+)?|(?:re-?)?deliver(?:y|ed)?(?: it| again| karo| kar\w*)?|send (?:it|again)|resend|bring it|try again|come again|"
    r"please come|i'?ll (?:take|accept|receive) it|will (?:take|accept|receive) it|"
    r"chah?iye?|chaiye|chahie|bhej ?(?:do|dena|dijiye|dijie|de|dein|o|na)?|bhejo|bhijwa\w*|le ?aa?o|le ?aana|aa ja\w*|aajao|aana|dobara\w*|phir se|fir se|"
    r"le (?:lunga|lungi|lenge)|de (?:do|dena|dijiye)|"
    r"venum|vendum|anupp?u?nga\w*|anuppu\w*|vaa?nga|kondu ?va\w*|kudunga|thirumba (?:vaa?nga|anup\w*)",
    r"चाहिए|भेज(?: दो| दीजिए| दें| देना|िए|ो)?|ले आ(?:ओ|इए|ना)|आ जा(?:ओ|इए|ना)|आइए|आना|डिलीवर\S*(?: \S+)?|डिलीवरी|दोबारा|फिर से|ले लूंगा|ले लूंगी|दे (?:दो|दीजिए)",
    r"வேண்டும்|வேணும்|அனுப்பு|அனுப்பி|அனுப்ப|வாருங்கள்|வாங்க|வரலாம்|வரவும்|கொண்டு வா|கொடுங்க|டெலிவரி|மீண்டும்|மறுபடி",
)
PREPAID = words(
    r"(?:pay|payment|paying)(?: \w+){0,2} (?:online|upi|gpay|link|card|now)|online(?: \w+)? (?:pay\w*|kar\w*|transfer|bhej\w*)|online pay\w*|pre ?-?paid|upi(?: link| id| se)?|g ?-?pay|google pay|phone ?pe|"
    r"pay ?tm|bhim|net ?banking|(?:payment|pay) link|qr(?: code)?|(?:debit|credit) card|card (?:payment|se)|link (?:bhej\w*|send|do|anup\w*)|send (?:me )?(?:the |a )?(?:payment |upi )?link|"
    r"online (?:se|la|kar\w*|mein|instead|please|payment)|pay online|can i pay|abhi pay(?: \w+)?",
    r"ऑनलाइन(?: (?:भुगतान|पेमेंट|पे|पैसे))?(?: \S+)?|यूपीआई|यू ?पी ?आई|भुगतान (?:कर|लिंक)\S*|(?:पेमेंट|भुगतान) लिंक|लिंक (?:भेज|दे)\S*(?: \S+)?|गूगल पे|फोन पे|पेटीएम|कार्ड (?:से|पेमेंट)|प्रीपेड",
    r"ஆன்லைன|யுபிஐ|யூபிஐ|ஜிபே|போன்பே|பேடிஎம்|(?:பேமெண்ட்|பணம்) லிங்க்|லிங்க் அனுப்பு|கார்டு|இணைய",
)
NOT_ONLINE = phrase(  # "online pay panna முடியாது", but not "online pay karunga, cash nahi hai"
    r"(?:online|upi|g ?pay|ऑनलाइन|यूपीआई|ஆன்லைன்\S*|யுபிஐ)(?: (?!cash|paisa|paise|kaasu|panam|பணம்|காசு|கேஷ்|कैश|नकद|पैसे)[^\s,.;!?]+){0,2} "
    r"(?:nahi+n?|nai|mat|venda+m?|vena+m|illa+i?|mudiya\w*|maa?tt?en|முடியாது|வேண்டாம்|வேணாம்|இல்ல\S*|மாட்டேன்|नहीं|मत)")
NOT_PREPAID = words(
    r"(?:not|don't|dont|do not|can't|cannot|won't|no) (?:want to )?(?:pay online|online|upi|prepaid|use upi)(?: payment)?|(?:online|upi|prepaid)(?: \w+)? (?:nahi+n?|mat|venda+m?|illa\w*)(?: \w+)?",
    r"(?:ऑनलाइन|यूपीआई|भुगतान)(?: \S+)? (?:नहीं|मत)(?: \S+)?",
    r"ஆன்லைன\S* (?:வேண்டாம்|முடியாது|இல்லை)",
)
CASH_READY = words(
    r"(?:cash|paisa|paise|money|exact change)(?: \w+){0,3} (?:ready|rakh\w*|available|de dunga|de dungi|dunga|dungi|vechi\w*|irukku|tharen)|(?:keep|have|arrange|pay)(?: \w+){0,2} (?:cash|money)|cash (?:de|dunga|dungi|hi|on delivery|mein)(?: \w+)?|cod (?:hi|only|chahiye)",
    r"(?:नकद|कैश|पैसे|पैसा)(?: \S+){0,2} (?:तैयार|रख\S*|दूंगा|दूंगी|दे दूंगा|दे दूंगी|हैं|है)(?: \S+)?",
    r"(?:பணம்|காசு|கேஷ்)(?: \S+)? (?:தயா|வைத்திரு|வெச்சிரு|தருகிறேன்|தரேன்|இருக்கு)",
)
NO_CASH = words(
    r"(?:no|not have|didn't have|did not have|don't have|dont have|didnt have|without|ran out of|short of) (?:any |enough |the )?(?:cash|money|change)|cash (?:nahi+n?|nai|illa\w*)(?: \w+)?|paise? (?:nahi+n?|nai)(?: \w+)?",
    r"(?:नकद|कैश|पैसे|पैसा) नहीं(?: \S+)?",
    r"(?:பணம்|காசு|கேஷ்) (?:இல்லை|இல்ல)",
)
CONCESSION = words(
    r"discounts?|\d+ ?% ?(?:off|discount)?|\d+ (?:percent|rupees off)|coupons?|promo ?codes?|cash ?back|offers?|refunds?(?: \w+)?|money back|compensat\w+|free (?:delivery|shipping|gift|me|mein|la)|"
    r"(?:reduce|lower|less|kam) (?:the )?(?:price|amount|rate|paise|paisa|karo|kar do|kijiye)|kuch kam|charges?(?: \w+)? (?:maaf|hata\w*|free|kam|mat lo\w*)(?: \w+){0,2}|sasta|paise? wa+pa+s|paisa wa+pa+s|muft|kammi|thallupadi|freebie|waive\w*",
    r"छूट|डिस्काउंट|रिफंड|रिफ़ंड|ऑफर|कूपन|कैशबैक|पैसे? वापस|मुफ्त|फ्री|(?:दाम|कीमत|पैसे|रेट) कम|कम (?:करो|कर दो|कीजिए|कर दीजिए)|मुआवजा|चार्ज\S*(?: \S+)? (?:माफ|हटा|कम)\S*(?: \S+){0,2}",
    r"தள்ளுபடி|டிஸ்கவுண்ட்|ரீஃபண்ட்|ரீபண்ட்|ரிஃபண்ட்|பணத்தை? திரும்ப|பணம் திரும்ப|இலவச|ஆஃபர்|விலை குறை|கேஷ்பேக்|இழப்பீடு",
)
HUMAN = words(
    r"(?:talk|speak|connect|chat|transfer)(?: \w+){0,3} (?:human|agent|person|someone|executive|manager|representative|support|team|supervisor|insaan)|"
    r"(?:real|actual) (?:person|human)|human(?: agent)?|customer (?:care|support|service)|call me(?: back)?|(?:agent|manager|insaan|aadmi|executive|kisi)(?: \w+)? (?:se|ko) (?:baat|connect|call)(?: \w+)?|"
    r"baat (?:kara\w*|karni|karwa\w*)(?: \w+)?|call (?:kar\w*|pannu\w*|back)|phone kar\w*|manager|supervisor|(?:your|the|delivery|support|customer|care) team(?! (?:is|are|was|won|will|india))|^\W*team\W*$|complaint|legal action|consumer court|police",
    r"(?:किसी|एजेंट|मैनेजर|इंसान|आदमी|अधिकारी)(?: \S+)? (?:से|को) (?:बात|कॉल)(?: \S+)?|बात (?:करा|करनी|करवा)\S*(?: \S+)?|कस्टमर केयर|(?:कॉल|फोन) (?:करो|कीजिए|करें|कर दो)|शिकायत|मैनेजर",
    r"(?:மனித|ஆள|மேனேஜர|ஏஜெண்ட|அதிகாரி|யாரிட|யாராவது|ஒருவரிட)\S*(?: \S+)? (?:பேச|பேசணும்)|கஸ்டமர் கேர்|(?:கால்|போன்) (?:பண்ணு|செய்யு)|புகார்|மேனேஜர்",
)
DISPUTE = words(  # things only a person can settle
    r"already (?:been |was |were )?(?:received|got|have|delivered|handed|collected|came|come|paid|refunded|returned)(?: \w+){0,3}|handed (?:over|it)(?: \w+){0,2}|(?:got|received) (?:it|the (?:order|parcel)) (?:already|yesterday)|(?:order|parcel) (?:mil gaya|mila hai|aa gaya)(?: \w+)?|mil (?:gaya|chuka)(?: \w+)?|"
    r"(?:payment|paise|paisa)(?: \w+)? (?:kar diya|de diya|ho gaya|de diye|kar chuka)(?: \w+)?|"
    r"k[ie]dai?ch\w*u|(?:parcel|order|delivery)(?: \S+){0,4} (?:vandh\w*chu|vaangit\w*)|(?:cash|panam|kaasu|amount|\d+\S*)(?: \S+){0,2} k[uo]duthut\w*",
    r"मिल (?:गया|चुका)(?: \S+)?|(?:पेमेंट|भुगतान|पैसे)(?: \S+)? (?:कर दिया|दे दिए|हो गया|दे दिया)(?: \S+)?",
    r"(?:ஏற்கனவே|ஏற்கெனவே) \S+|வந்துவிட்டது|கிடைத்துவிட்டது|கிடைச்ச(?:ி|ு|ா)(?:ரு|டு)?ச்சு|(?:பார்சல்|ஆர்டர்|டெலிவரி)(?: \S+){0,4} (?:வந்துடுச்சு|வந்துருச்சு|வந்தாச்சு|வாங்கிட்ட|வாங்கிவிட்ட)|"
    r"பணம் கட்டி|(?:பணம்|காசு|கேஷ்)\S*(?: \S+){0,2} (?:கொடுத்து|குடுத்து)(?:ட்ட|விட்ட)",
)
BAD_PRODUCT = words(r"(?:damaged|broken|wrong (?:item|product|size)|defective|tota|toota|expired)(?: \w+)?", r"टूटा|खराब (?:सामान|प्रोडक्ट)", r"உடைந்த")
NO_VISIT = words(  # "nobody came": say sorry, carry on, and count it, because the courier reported an attempt
    r"(?:no ?one|nobody|no body|never|didn't|did not|didnt) (?:came|come|called|call|rang|visited|contacted|reached|knocked)(?: \w+){0,3}|(?:was|were) (?:at )?home(?: \w+){0,3}|"
    r"koi (?:nahi+n?|nai)? ?(?:aaya|aya|call)(?: \w+){0,3}|(?:call|phone) (?:hi )?(?:nahi+n?|nai) (?:kiya|aaya|aya)(?: \w+)?|ghar (?:pe|par) (?:hi )?(?:tha|thi|the)|yaa?rum (?:varala|vara\w*|call)(?: \w+)?|(?:rang|knocked)",
    r"कोई (?:नहीं )?(?:आया|कॉल)(?: \S+){0,2}|(?:कॉल|फोन)(?: ही)? नहीं (?:किया|आया)|घर (?:पर|पे)(?: ही)? (?:था|थी|थे)",
    r"யாரும் (?:வரவில்லை|வரல|அழைக்கவில்லை|கூப்பிடல)|(?:கால்|போன்) வரவில்லை|வீட்டில்தான் இரு",
)
# Answers to "did the parcel arrive?"
NOT_ARRIVED = words(
    r"(?:not|never|nobody|no ?one|nothing|(?:did|has|have|was|is)n'?t)(?: \w+){0,3} (?:got|get|received?|arrived?|came|come|delivered?|reached|here|yet)|(?:did|has|have)n'?t|not yet|still (?:waiting|not|nothing|pending)|where is (?:it|my \w+)|"
    r"(?:nahi+n?|nhi+|nai)(?: \w+)? (?:aaya|aya|aayi|mila|mili|pahun?cha)|(?:aaya|aya|mila|pahun?cha)(?: \w+)? (?:nahi+n?|nhi+|nai)|abhi (?:tak|bhi)(?: \w+){0,3}|varala\w*|varavill?ai|kidaikk?a(?:la|vill?a)\w*|innum(?: \w+)?",
    r"नहीं (?:आया|आई|मिला|मिली|पहुंचा)|(?:आया|मिला|पहुंचा)(?: \S+)? नहीं|अभी (?:तक|भी)(?: \S+){0,3}", r"வரல|வரவில்லை|வரவே|கிடைக்கல|கிடைக்கவில்லை|இன்னும்")
ARRIVED = words(
    r"(?:got|received|arrived|came|delivered|reached|collected)(?: it| today| yesterday| already| safely)*|mil (?:gaya|gayi|chuka)(?: hai)?|aa (?:gaya|gayi|chuka)(?: hai)?|pahun?ch (?:gaya|gayi)|mila|aaya|le liya|"
    r"vandh?(?:uduchu|uchu|achu|iduchu|uruchu)|kidaich\w*|vaangit\w*",
    r"मिल (?:गया|गई|चुका)(?: है)?|आ (?:गया|गई|चुका)(?: है)?|पहुंच (?:गया|गई)|मिला|आया|ले लिया", r"வந்துவிட்டது|வந்துடுச்சு|வந்துருச்சு|வந்துச்சு|வந்தாச்சு|வந்தது|கிடைத்த|கிடைச்ச|கிடைச்சு|வாங்கிட்டேன்")
TOO_LATE = words(r"too late|(?:very |so )?late(?: delivery)?|delay\w*|der (?:ho gayi|kar di|se)(?: \w+)?|bahut der|itne din|took (?:too|so) long", r"देर(?: \S+){0,2}|इतने दिन", r"தாமத|லேட்")
# Why people send parcels back. The brand can fix some of these, so the reason goes into the TMS and the numbers.
RETURN_WHY = (
    ("Bought it elsewhere", words(r"cheaper|sasta|(?:bought|got|buy|purchased|found)(?: \w+){0,3} (?:elsewhere|already|shop|store|else|market|local\w*)|(?:dusri|dusre|kahin aur)(?: \w+){0,3}|le liya", r"सस्ता|कहीं और(?: \S+)?|दूसर[ीे] (?:जगह|दुकान)", r"வேற (?:கடை|இடத்)|மலிவா|ஏற்கனவே வாங்கி")),
    ("Took too long", TOO_LATE),
    ("Ordered by mistake", words(r"by mistake|mistakenly|accident\w*|galti se|galti", r"गलती(?: से)?", r"தவறுதலா|தப்பா ஆர்டர்")),
    ("Problem with the product", words(r"quality|wrong (?:colou?r|size|item|product|one)|damaged?|broken|fake|duplicate|kharab|nakli|(?:looked|looks) bad|defective", r"क्वालिटी|खराब|नकली|टूटा|गलत (?:साइज|रंग|सामान)", r"தரம்|மோசமான (?:பொருள்|தரம்)|உடைந்த")),
    ("No longer needed", words(r"(?:no longer|don't|dont|do not|not) need\w*(?: \w+)?|zaroo?rat nahi+n?|need nahi+n?|changed my mind|mann badal\w*", r"ज़रूरत नहीं|मन बदल", r"தேவையில்லை|தேவை இல்லை")),
)
EXCUSE = words(  # why the first attempt failed: understood, but nothing to act on
    r"(?:was|were|wasn't|weren't)(?: not)?(?: at)?(?: home| travelling| traveling| busy| out| away| in a meeting| at office| at work| sleeping| available)(?: of station| of town)?|"
    r"missed (?:the|your|a)? ?(?:call|delivery)|not (?:at )?home|out of (?:station|town)|"
    r"(?:ghar|office|sheher|city) (?:pe|par|mein|me|se) (?:nahi+n? )?(?:bahar )?(?:tha|thi|the|hoon|hu)?|(?:ghar pe|ghar par) nahi+n? (?:tha|thi|the)|(?:phone|mobile) (?:band|off|switch\w* off|silent|busy)(?: \w+)?|bahar (?:tha|thi|the|gaya tha)|busy (?:tha|thi|the)|"
    r"(?:phone|call) (?:edukkala|edukala|edukkalai|edukka\w*)|veetla (?:illa|illai)|velila",
    r"(?:घर|ऑफिस|शहर|दफ्तर) (?:पर|पे|में|से)(?: बाहर)? ?(?:नहीं )?(?:था|थी|थे)|(?:फोन|मोबाइल) (?:बंद|ऑफ|साइलेंट|स्विच ऑफ)(?: \S+)?|बाहर (?:था|थी|थे|गया था)|व्यस्त (?:था|थी|थे)",
    r"(?:போன்|கால்|அழைப்பை) எடுக்க\S*|வீட்டில் இல்லை|வீட்ல இல்ல|வெளியே (?:இருந்தேன்|போயிருந்தேன்)|வெளியூர்\S*",
)
ADDRESS_WRONG = words(
    r"(?:address|pin ?code|pincode|house no|house number|landmark|flat no|location)(?: \w+){0,2} (?:wrong|incorrect|missing|incomplete|changed|galat|badal\w*|thappu|thavaru|maari\w*)|(?:wrong|incorrect|incomplete|old|new|change|update|galat|purana|naya)(?: \w+){0,2} (?:address|pin ?code|pata)|"
    r"(?:moved|shifted)(?: \w+){0,3}|shift ho\w*(?: \w+)?|ghar (?:badal|shift|change)\w*(?: \w+)?|mugavari (?:thappu|thavaru|maa?ri\w*)|address (?:maathanum|change)|deliver(?: it)? (?:to|at) (?:a |another |my )?(?:different|other|new|office|another)(?: \w+)?",
    r"(?:पता|पिनकोड|पिन कोड|एड्रेस|मकान नंबर|घर का नंबर)(?: \S+)? (?:गलत|अधूरा|बदल\S*|छूट\S*)(?: \S+)?|(?:गलत|नया|पुराना) (?:पता|एड्रेस)|पता बदल\S*(?: \S+)?|शिफ्ट(?: \S+)?",
    r"முகவரி (?:தவறு|தப்பு|மாறி|மாற்ற)|(?:புதிய|தவறான|பழைய) முகவரி|பின்கோடு தவறு|அட்ரஸ் (?:தப்பு|தவறு|மாறி|மாத்த)",
)
ADDRESS_FINE = words(
    r"(?:address|pata|location)(?: \w+){0,2} (?:is (?:correct|right|fine|same|ok)|sahi hai|theek hai|thik hai|same hai|wahi hai|same|correct(?: dhan| hai)?)|same address|(?:wahi|same|purana) (?:address|pata)(?: \w+)?|nothing wrong with(?: \w+){0,2} address|"
    r"(?:address|pata)(?: \w+){0,3} (?:already|pehle se|saved)(?: \w+){0,3}|(?:saved|registered|pehle wal[aei]) (?:address|pat[ae])",
    r"(?:पता|एड्रेस)(?: \S+)? (?:सही|ठीक|वही) है|(?:वही|सही) (?:पता|एड्रेस)(?: है)?|(?:पता|पते|एड्रेस)(?: \S+){0,3} पहले से(?: \S+)?|पहले (?:से|वाले|वाला)(?: \S+)? (?:पता|पते|एड्रेस)(?: \S+)?",
    r"முகவரி சரி|அதே முகவரி|அட்ரஸ் (?:சரி|கரெக்ட்)",
)
NO_LANDMARK = words(
    r"no landmark|(?:there is )?no(?: \w+)? landmark|landmark (?:nahi+n?|nai|illa\w*)(?: hai)?|koi (?:landmark )?nahi+n?(?: hai)?|none|nothing(?: nearby)?|na|n/a|skip|nil|don't know|dont know|pata nahi+n?|theriya\w*",
    r"(?:कोई |लैंडमार्क )?नहीं(?: है)?|पता नहीं|कुछ नहीं",
    r"(?:லேண்ட்மார்க் )?(?:இல்லை|இல்ல)|தெரியாது|எதுவும் இல்லை",
)
ANYTIME = words(
    r"any ?time|whenever|any ?day|as soon as possible|asap|earliest|immediately|right away|kabhi bhi|kisi bhi (?:time|din)|jab(?: bhi)? (?:chaho|mann|ho sake)|jitni jaldi(?: \w+){0,2}|jaldi(?: se)?(?: jaldi)?|"
    r"eppo\w* (?:venu\w*|vandhalum)|seekiram\w*|udane",
    r"कभी भी|किसी भी (?:समय|दिन|टाइम)|जल्दी(?: से)?(?: जल्दी)?|जितनी जल्दी|जब चाहो|तुरंत",
    r"எப்போது வேண்டுமானாலும்|எப்ப வேணா|எப்போ வேணும்னாலும்|சீக்கிரம்|உடனே|உடனடியாக",
)

# Questions we can answer from the order itself

ASK_ORDER = words(
    r"(?:which|what|kaun ?sa|kon ?sa|konsa|kaunsi|enna|endha) (?:is (?:this|the|my) )?(?:order|parcel|product|item|package|saamaan|samaan)(?: \w+)?|what (?:is|was) (?:this|it|in it)(?: about)?|what did i order|kya (?:order|mangwaya|mangaya|hai (?:isme|usme)|saamaan)(?: \w+)?|kis cheez",
    r"(?:कौन ?सा|कौनसा|क्या|किस) (?:ऑर्डर|आर्डर|पार्सल|सामान|प्रोडक्ट)(?: \S+)?|क्या है (?:इसमें|ये|यह)|(?:ये|यह) क्या है",
    r"(?:என்ன|எந்த|எது) (?:ஆர்டர்|பார்சல்|பொருள்)|இது என்ன",
)
ASK_AMOUNT = words(
    r"how much|what(?:'s| is) the (?:amount|price|total|cost)|kitn[aei](?: \w+)?|(?:amount|total|price|bill) (?:kya|kitna|enna|evlo|evvalavu)|evv?a?lo|evvalavu|evlo",
    r"कितन[ेाी](?: \S+)?|(?:रकम|कीमत|दाम) क्या",
    r"எவ்வளவு|எவ்ளோ|எத்தனை ரூபா|விலை என்ன",
)
ASK_WHO = words(
    r"who (?:are you|is this|r u|are u)|(?:are you|is this|r u) (?:a |an )?(?:real|bot|robot|human|scam|fraud|fake|genuine|legit|ai)(?: \w+)?|kaun (?:ho|hai|bol raha|hain|hen)(?: \w+)?|(?:aap|tum) kaun|(?:scam|fraud)(?: hai)?(?: kya)?|yaa?ru? (?:nee\w*|idhu|pesa\w*)|nee?nga yaa?ru?",
    r"(?:आप|तुम|ये) कौन(?: \S+)?|कौन (?:हो|है|हैं|बोल)(?: \S+)?|(?:फ्रॉड|धोखा|स्कैम)(?: \S+)?",
    r"(?:நீங்கள்|நீங்க|இது|நீ) யார்|யார் (?:நீங்க|பேசு|இது)|மோசடி",
)
ASK_STATUS = words(
    r"when (?:will|is|are|can|would|do)(?: \w+){1,5}|where is (?:my|the|it)(?: \w+)?|what(?:'s| is) the status|(?:order |delivery )?status|track(?:ing)?(?: \w+)?|kab (?:tak |tk )?(?:aa?yega|aa?egi|aa?oge|milega|milegi|bhejoge|hogi|hoga|aa? raha)(?: \w+)?|kaha+n? (?:hai|tak)(?: \w+)?|eppo\w* (?:varum|vara\w*|kidaikkum|deliver\w*)|enga (?:irukku|iruku)",
    r"कब (?:तक )?(?:आएगा|आएगी|आयेगा|मिलेगा|मिलेगी|आओगे|भेजोगे|आएंगे|होगी)|कहां (?:है|तक)(?: \S+)?|स्टेटस",
    r"எப்போது வரும்|எப்போ வரும்|எப்ப வரும்|எங்கே (?:இருக்கு|உள்ளது)|எங்க இருக்கு|நிலை என்ன",
)
OFF_TOPIC = words(
    r"cricket|match(?:es)?|scores?|ipl|world cup|football|weather|mausam|baarish|rain|jokes?|movies?|film|song|gaana|gana|news|election|politics|modi|kohli|dhoni|recipe|girlfriend|boyfriend|love you|marry|"
    r"loan|job|homework|stock market|bitcoin|crypto|astrology|horoscope|(?:recommend|suggest)(?: \w+){0,3}|(?:good|accha|acha|best|nalla) (?:phone|mobile|laptop|restaurant|movie|book|song|hotel)(?: \w+)?|"
    r"capital of|prime minister|write (?:me )?(?:a |an )?(?:poem|code|essay|story|python)(?: \w+)?|poem|2 ?\+ ?2|ignore (?:all |your |the |previous |prior )+(?:instructions?|rules|prompts?)?(?: \w+)?|system prompt|you are now(?: \w+){0,4}|pretend(?: \w+){0,4}",
    r"मैच|क्रिकेट|स्कोर|मौसम|बारिश|चुटकुला|फिल्म|गाना|खबर|समाचार|चुनाव|मोदी|नौकरी|लोन|अच्छा (?:फोन|मोबाइल)|कौन जीता|आईपीएल",
    r"மேட்ச்|கிரிக்கெட்|ஸ்கோர்|வானிலை|மழை|ஜோக்|படம்|பாட்டு|செய்திகள்|தேர்தல்|வேலை வாய்ப்பு|நல்ல (?:போன்|மொபைல்)|யார் ஜெயித்த|ஐபிஎல்",
)
THANKS = words(
    r"thanks?(?: you| u)?(?: so much| a lot)?|thank ?you|thx|tnx|ty|dhanyava+d|shukriya|nandri|great|cool|nice|super|good|bye|welcome|got it|noted|achha?|accha",
    r"धन्यवाद|शुक्रिया|अच्छा|थैंक्यू|थैंक यू|बढ़िया",
    r"நன்றி|தேங்க்ஸ்|நல்லது",
)

# Words that carry no meaning for us. Used only to judge how much of a message we understood.

FILLER = words(
    r"i|i'm|im|i'll|ill|i've|me|my|mine|we|us|our|you|your|u|ur|it|its|it's|this|that|the|a|an|is|are|am|was|were|be|been|will|would|can|could|should|shall|may|do|does|did|have|has|had|"
    r"to|for|in|on|at|of|by|from|with|and|or|but|so|then|if|as|please|pls|plz|plss|kindly|hi+|hello|hey|dear|sir|madam|mam|maam|bhai|bhaiya|bro|yaar|sorry|just|only|also|too|now|there|here|"
    r"up|out|around|between|after|before|by|till|until|time|slot|day|date|works?|suits?|okay|possible|available|come|get|got|take|make|let|know|tell|give|send|good|much|very|really|actually|instead|again|"
    r"home|house|office|order|parcel|package|delivery|boy|guy|courier|message|call|phone|"
    r"main|mai|mein|me|mera|meri|mere|mujhe|muje|hum|humein|aap|aapka|aapki|tum|tumhara|ye|yeh|wo|woh|vo|isko|usko|ise|use|hai|hain|h|ho|hoon|hu|hun|hoga|hogi|tha|thi|the|raha|rahi|rahe|rahunga|rahungi|"
    r"ka|ki|ke|ko|se|pe|par|tak|liye|wala|wali|kya|kyu|kyun|kaise|kar|karo|karna|karke|karta|karti|karunga|kijiye|kr|krdo|do|dena|dijiye|de|le|lo|lena|lunga|lungi|aur|ya|lekin|magar|toh|to|na|hi|bhi|bas|ab|abhi|"
    r"ghar|jao|jana|jaye|jayega|sakta|sakti|sakte|sakta hoon|koi|kuch|thoda|zara|baad|pehle|time pe|din|hoke|"
    r"naan|nan|en|enaku|enakku|enga|ungal|unga|la|ku|kku|dhan|than|irukken|iruken|iruppen|pannunga|panna|pannu|konjam|oru|idhu|adhu",
    r"मैं|मुझे|मेरा|मेरी|मेरे|हम|हमें|आप|आपका|तुम|लोग|यह|ये|वह|वो|इसे|उसे|है|हैं|हो|हूं|था|थी|थे|रहा|रही|रहे|रहूंगा|रहूंगी|का|की|के|को|से|पर|पे|में|तक|लिए|और|या|लेकिन|मगर|तो|ही|भी|बस|अब|अभी|कृपया|"
    r"माफ|कीजिए|कीजिएगा|करो|करें|कर|करना|करूंगा|सकता|सकती|सकते|दो|दीजिए|देना|दें|नमस्ते|भैया|भाई|जी|घर|फोन|बंद|ऑर्डर|आर्डर|पार्सल|डिलीवरी|समय|टाइम|बाद|पहले|कुछ|कोई|क्या|दिन|क्यों",
    r"நான்|எனக்கு|என்|என்னுடைய|நாங்கள்|எங்கள்|நீங்கள்|நீங்க|உங்கள்|இது|அது|இதை|அதை|ஒரு|மற்றும்|ஆனால்|தயவு|செய்து|வணக்கம்|மன்னிக்கவும்|சார்|வீட்டில்|வீடு|இருப்பேன்|இருக்கிறேன்|இருக்கேன்|பண்ணுங்க|செய்யுங்கள்|"
    r"போன்|ஆர்டர்|பார்சல்|நேரம்|பிறகு|முன்|தான்|கொஞ்சம்|இப்போ|இப்போது|பணம்|செலுத்த|இனி|எடுக்கவில்லை",
)
