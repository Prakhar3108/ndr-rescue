"""Every sentence the agent can say, in four languages.

Replies are fixed on purpose: a template cannot promise a refund. {slots} are filled by code.
"""

from datetime import date

from ..clock import SLOTS

_MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "ta": "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்".split(),
}
_WEEKDAYS = {
    "en": "Mon Tue Wed Thu Fri Sat Sun".split(),
    "hinglish": "Somvaar Mangalvaar Budhvaar Guruvaar Shukravaar Shanivaar Ravivaar".split(),
    "hi": "सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार".split(),
    "ta": "திங்கள் செவ்வாய் புதன் வியாழன் வெள்ளி சனி ஞாயிறு".split(),
}
_SLOT = {
    "en": dict(zip(SLOTS, ("morning", "afternoon", "evening"), strict=True)),
    "hinglish": dict(zip(SLOTS, ("subah", "dopahar", "shaam"), strict=True)),
    "hi": dict(zip(SLOTS, ("सुबह", "दोपहर", "शाम"), strict=True)),
    "ta": dict(zip(SLOTS, ("காலை", "மதியம்", "மாலை"), strict=True)),
}


def say_date(day: date, lang: str) -> str:
    months = _MONTHS.get(lang, _MONTHS["en"])
    return f"{_WEEKDAYS[lang][day.weekday()]}, {day.day} {months[day.month - 1]}"


def say_slot(slot: str, lang: str) -> str:
    return _SLOT[lang][slot]


# key -> (English, Hinglish, Hindi, Tamil)
_T: dict[str, tuple[str, str, str, str]] = {
    # Opening, by failure reason
    "greet_friendly": (
        "Hi {name}! This is Dellivery, about your {brand} order ({item}, ₹{amount}).",
        "Hi {name}! Main Dellivery se, aapke {brand} order ({item}, ₹{amount}) ke baare mein.",
        "नमस्ते {name}! मैं Dellivery से, आपके {brand} ऑर्डर ({item}, ₹{amount}) के बारे में।",
        "வணக்கம் {name}! Dellivery-லிருந்து, உங்கள் {brand} ஆர்டர் ({item}, ₹{amount}) பற்றி.",
    ),
    "greet_formal": (
        "Dear {name}, this is Dellivery regarding your {brand} order ({item}, ₹{amount}).",
        "Namaste {name} ji, yeh Dellivery hai, aapke {brand} order ({item}, ₹{amount}) ke sambandh mein.",
        "नमस्ते {name} जी, यह Dellivery है, आपके {brand} ऑर्डर ({item}, ₹{amount}) के संबंध में।",
        "அன்புள்ள {name}, உங்கள் {brand} ஆர்டர் ({item}, ₹{amount}) தொடர்பாக Dellivery-லிருந்து.",
    ),
    "open_CUSTOMER_NOT_REACHABLE": (
        "We came to deliver it but could not reach you. When should we come again? Tell me the day, and morning, afternoon or evening.",
        "Hum delivery ke liye aaye the par aapse baat nahi ho paayi. Dobara kab aayein? Din bataiye, aur subah, dopahar ya shaam.",
        "हम डिलीवरी के लिए आए थे पर आपसे संपर्क नहीं हो पाया। दोबारा कब आएँ? दिन बताइए, और सुबह, दोपहर या शाम।",
        "டெலிவரிக்கு வந்தோம், ஆனால் உங்களை தொடர்பு கொள்ள முடியவில்லை. மீண்டும் எப்போது வரலாம்? எந்த நாள், காலை, மதியம் அல்லது மாலை என்று சொல்லுங்கள்.",
    ),
    "open_FUTURE_DELIVERY_REQUESTED": (
        "You asked us to come later. Which day suits you, and morning, afternoon or evening?",
        "Aapne baad mein aane ko kaha tha. Kaunsa din theek rahega, aur subah, dopahar ya shaam?",
        "आपने बाद में आने को कहा था। कौन सा दिन ठीक रहेगा, और सुबह, दोपहर या शाम?",
        "பிறகு வரச் சொன்னீர்கள். எந்த நாள் வசதி, காலை, மதியம் அல்லது மாலை?",
    ),
    "open_ADDRESS_ISSUE": (
        "Our courier could not find your address. Please send your house number and street, a landmark, and the 6-digit pincode.",
        "Hamare courier ko aapka address nahi mila. Please apna house number aur gali, ek landmark, aur 6 ank ka pincode bhejiye.",
        "हमारे कूरियर को आपका पता नहीं मिला। कृपया अपना मकान नंबर और गली, एक लैंडमार्क, और 6 अंकों का पिनकोड भेजिए।",
        "எங்கள் கூரியரால் உங்கள் முகவரியை கண்டுபிடிக்க முடியவில்லை. வீட்டு எண், தெரு, ஒரு லேண்ட்மார்க், 6 இலக்க பின்கோடு ஆகியவற்றை அனுப்புங்கள்.",
    ),
    "open_COD_NOT_READY": (
        "Cash was not ready when we came. Would you like to pay online instead? Or tell me a day and time when cash will be ready.",
        "Jab hum aaye tab cash ready nahi tha. Kya aap online pay karna chahenge? Ya woh din aur samay bataiye jab cash ready rahega.",
        "जब हम आए तब नकद तैयार नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे? या वह दिन और समय बताइए जब नकद तैयार रहेगा।",
        "நாங்கள் வந்தபோது பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த விரும்புகிறீர்களா? அல்லது பணம் எந்த நாள், எந்த நேரத்தில் தயாராக இருக்கும் என்று சொல்லுங்கள்.",
    ),
    "open_CUSTOMER_REFUSED": (
        "The parcel was not accepted at the door. Should we deliver it again, or return it to the seller?",
        "Parcel darwaze par nahi liya gaya. Dobara deliver karein, ya seller ko wapas bhej dein?",
        "पार्सल दरवाज़े पर नहीं लिया गया। दोबारा डिलीवर करें, या विक्रेता को वापस भेज दें?",
        "பார்சல் பெறப்படவில்லை. மீண்டும் டெலிவரி செய்யலாமா, அல்லது விற்பனையாளருக்கு திருப்பி அனுப்பலாமா?",
    ),
    "open_ALREADY_BOOKED": (
        "It is booked for {date}, {slot}. Tell me if you want to change that.",
        "Delivery {date}, {slot} ke liye book hai. Badalna ho to bataiye.",
        "डिलीवरी {date}, {slot} के लिए बुक है। बदलना हो तो बताइए।",
        "டெலிவரி {date}, {slot} பதிவாகியுள்ளது. மாற்ற வேண்டுமென்றால் சொல்லுங்கள்.",
    ),
    "stop_hint": (
        "Reply STOP to get no more messages.",
        "Message band karne ke liye STOP likhein.",
        "मैसेज बंद करने के लिए STOP लिखें।",
        "செய்திகளை நிறுத்த STOP என்று அனுப்புங்கள்.",
    ),
    "language_hint": (
        "You can reply in English, हिंदी or தமிழ்.",
        "Aap English, हिंदी ya தமிழ் mein jawab de sakte hain.",
        "आप English, हिंदी या தமிழ் में जवाब दे सकते हैं।",
        "English, हिंदी அல்லது தமிழில் பதிலளிக்கலாம்.",
    ),
    # Asking for what is missing
    "ask_when": (
        "Which day should we deliver, and morning, afternoon or evening? We can come on {days}.",
        "Kis din deliver karein, aur subah, dopahar ya shaam? Hum {days} ko aa sakte hain.",
        "किस दिन डिलीवर करें, और सुबह, दोपहर या शाम? हम {days} को आ सकते हैं।",
        "எந்த நாள் டெலிவரி செய்யலாம், காலை, மதியம் அல்லது மாலை? {days} வர முடியும்.",
    ),
    "ask_day": (
        "Which day should we come in the {slot}? We can do {days}.",
        "{slot} ko kis din aayein? Hum {days} ko aa sakte hain.",
        "{slot} को किस दिन आएँ? हम {days} को आ सकते हैं।",
        "{slot} நேரத்தில் எந்த நாள் வரலாம்? {days} வர முடியும்.",
    ),
    "ask_slot": (
        "{date} it is. Morning, afternoon or evening?",
        "Theek hai, {date}. Subah, dopahar ya shaam?",
        "ठीक है, {date}। सुबह, दोपहर या शाम?",
        "சரி, {date}. காலை, மதியம் அல்லது மாலை?",
    ),
    "ask_address": (
        "Please send the full address: house number and street, a landmark, and the 6-digit pincode.",
        "Please poora address bhejiye: house number aur gali, ek landmark, aur 6 ank ka pincode.",
        "कृपया पूरा पता भेजिए: मकान नंबर और गली, एक लैंडमार्क, और 6 अंकों का पिनकोड।",
        "முழு முகவரியை அனுப்புங்கள்: வீட்டு எண், தெரு, ஒரு லேண்ட்மார்க், 6 இலக்க பின்கோடு.",
    ),
    "ask_house": (
        "What is the house or flat number, and the street?",
        "House ya flat number aur gali ka naam kya hai?",
        "मकान या फ़्लैट नंबर और गली का नाम क्या है?",
        "வீடு அல்லது பிளாட் எண், தெரு பெயர் என்ன?",
    ),
    "ask_landmark": (
        "Is there a landmark nearby, like a shop, school or temple? If not, reply \"no landmark\".",
        "Paas mein koi landmark hai, jaise dukaan, school ya mandir? Agar nahi, to \"no landmark\" likhein.",
        "पास में कोई लैंडमार्क है, जैसे दुकान, स्कूल या मंदिर? अगर नहीं, तो \"नहीं\" लिखें।",
        "அருகில் கடை, பள்ளி, கோயில் போன்ற லேண்ட்மார்க் உள்ளதா? இல்லையென்றால் \"இல்லை\" என்று சொல்லுங்கள்.",
    ),
    "ask_pincode": (
        "What is the 6-digit pincode?",
        "6 ank ka pincode kya hai?",
        "6 अंकों का पिनकोड क्या है?",
        "6 இலக்க பின்கோடு என்ன?",
    ),
    "pin_not_valid": (
        "{pincode} does not look right. A pincode has 6 digits. Please check and send it again.",
        "{pincode} sahi nahi lag raha. Pincode 6 ank ka hota hai. Please check karke dobara bhejiye.",
        "{pincode} सही नहीं लग रहा। पिनकोड 6 अंकों का होता है। कृपया जाँचकर दोबारा भेजिए।",
        "{pincode} சரியாக இல்லை. பின்கோடு 6 இலக்கங்கள் கொண்டது. சரிபார்த்து மீண்டும் அனுப்புங்கள்.",
    ),
    "pin_not_served": (
        "Sorry, we do not deliver to {pincode}. Is there another pincode we can use?",
        "Sorry, hum {pincode} par deliver nahi karte. Kya koi aur pincode hai?",
        "माफ़ कीजिए, हम {pincode} पर डिलीवरी नहीं करते। क्या कोई और पिनकोड है?",
        "மன்னிக்கவும், {pincode} பகுதிக்கு நாங்கள் டெலிவரி செய்வதில்லை. வேறு பின்கோடு உள்ளதா?",
    ),
    # Dates we cannot book: a reason, followed by a concrete alternative
    "date_sunday": (
        "We do not deliver on Sundays.", "Sunday ko delivery nahi hoti.", "रविवार को डिलीवरी नहीं होती।", "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை.",
    ),
    "date_too_far": (
        "We can only book up to 3 days ahead.", "Hum sirf agle 3 din tak ki booking kar sakte hain.",
        "हम सिर्फ़ अगले 3 दिन तक की बुकिंग कर सकते हैं।", "அடுத்த 3 நாட்களுக்கு மட்டுமே பதிவு செய்ய முடியும்.",
    ),
    "date_past": (
        "That date has already passed.", "Woh tareekh nikal chuki hai.", "वह तारीख़ निकल चुकी है।", "அந்த தேதி கடந்துவிட்டது.",
    ),
    "date_slot_over": (
        "It is too late for that slot today.", "Aaj ke us samay ke liye ab der ho gayi hai.",
        "आज उस समय के लिए अब देर हो गई है।", "இன்று அந்த நேரத்திற்கு தாமதமாகிவிட்டது.",
    ),
    # Reading it back
    "confirm_head": ("Please check:", "Please check kijiye:", "कृपया जाँच लीजिए:", "சரிபார்க்கவும்:"),
    "line_address": ("📍 Address: {address}", "📍 Address: {address}", "📍 पता: {address}", "📍 முகவரி: {address}"),
    "near": ("landmark: {landmark}", "landmark: {landmark}", "लैंडमार्क: {landmark}", "லேண்ட்மார்க்: {landmark}"),
    "line_payment": (
        "💳 Pay online: ₹{amount}, by payment link", "💳 Online payment: ₹{amount}, payment link se",
        "💳 ऑनलाइन भुगतान: ₹{amount}, पेमेंट लिंक से", "💳 ஆன்லைன் கட்டணம்: ₹{amount}, பேமெண்ட் லிங்க் மூலம்",
    ),
    "line_delivery": ("🚚 Delivery: {date}, {slot}", "🚚 Delivery: {date}, {slot}", "🚚 डिलीवरी: {date}, {slot}", "🚚 டெலிவரி: {date}, {slot}"),
    "confirm_tail": (
        "Is this correct? Reply YES, or tell me what to change.",
        "Kya yeh sahi hai? HAAN likhiye, ya bataiye kya badalna hai.",
        "क्या यह सही है? हाँ लिखिए, या बताइए क्या बदलना है।",
        "இது சரியா? ஆம் என்று சொல்லுங்கள், அல்லது என்ன மாற்ற வேண்டும் என்று சொல்லுங்கள்.",
    ),
    "confirm_rto": (
        "Understood. Shall I cancel the delivery and send the parcel back to the seller? Reply YES to confirm.",
        "Samajh gaya. Kya main delivery cancel karke parcel seller ko wapas bhej doon? Confirm karne ke liye HAAN likhiye.",
        "समझ गया। क्या मैं डिलीवरी रद्द करके पार्सल विक्रेता को वापस भेज दूँ? पुष्टि के लिए हाँ लिखिए।",
        "புரிந்தது. டெலிவரியை ரத்து செய்து பார்சலை விற்பனையாளருக்கு திருப்பி அனுப்பலாமா? உறுதி செய்ய ஆம் என்று சொல்லுங்கள்.",
    ),
    "ask_change": (
        "No problem. What should I change?", "Koi baat nahi. Kya badalna hai?", "कोई बात नहीं। क्या बदलना है?", "பரவாயில்லை. என்ன மாற்ற வேண்டும்?",
    ),
    "ask_choice": (
        "Should we deliver it again, or return it to the seller?",
        "Dobara deliver karein, ya seller ko wapas bhej dein?",
        "दोबारा डिलीवर करें, या विक्रेता को वापस भेज दें?",
        "மீண்டும் டெலிவரி செய்யலாமா, அல்லது விற்பனையாளருக்கு திருப்பி அனுப்பலாமா?",
    ),
    # Done
    "done_reattempt": (
        "Done ✅ We will deliver on {date}, {slot}. Please keep your phone on.",
        "Ho gaya ✅ Hum {date}, {slot} ko deliver karenge. Please phone on rakhiye.",
        "हो गया ✅ हम {date}, {slot} को डिलीवर करेंगे। कृपया फ़ोन चालू रखिए।",
        "முடிந்தது ✅ {date}, {slot} டெலிவரி செய்வோம். உங்கள் போனை ஆன் செய்து வையுங்கள்.",
    ),
    "done_address": ("Your address is updated ✅", "Aapka address update ho gaya ✅", "आपका पता अपडेट हो गया ✅", "உங்கள் முகவரி மாற்றப்பட்டது ✅"),
    "done_prepaid": (
        "Switched to online payment ✅ Pay ₹{amount} here: {link}",
        "Online payment par badal diya ✅ ₹{amount} yahan pay karein: {link}",
        "ऑनलाइन भुगतान पर बदल दिया ✅ ₹{amount} यहाँ भुगतान करें: {link}",
        "ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது ✅ ₹{amount} இங்கே செலுத்துங்கள்: {link}",
    ),
    "done_rto": (
        "Done. The delivery is cancelled and the parcel will go back to the seller. Thank you for telling us.",
        "Ho gaya. Delivery cancel kar di hai aur parcel seller ko wapas jayega. Batane ke liye dhanyavaad.",
        "हो गया। डिलीवरी रद्द कर दी है और पार्सल विक्रेता को वापस जाएगा। बताने के लिए धन्यवाद।",
        "முடிந்தது. டெலிவரி ரத்து செய்யப்பட்டது, பார்சல் விற்பனையாளருக்கு திரும்பும். தெரிவித்ததற்கு நன்றி.",
    ),
    "already_booked": (
        "Your delivery is booked for {date}, {slot}. Tell me if you want to change it.",
        "Aapki delivery {date}, {slot} ke liye book hai. Badalna ho to bataiye.",
        "आपकी डिलीवरी {date}, {slot} के लिए बुक है। बदलना हो तो बताइए।",
        "உங்கள் டெலிவரி {date}, {slot} பதிவாகியுள்ளது. மாற்ற வேண்டுமென்றால் சொல்லுங்கள்.",
    ),
    "already_returning": (
        "This parcel is already going back to the seller.", "Yeh parcel seller ko wapas ja raha hai.",
        "यह पार्सल विक्रेता को वापस जा रहा है।", "இந்த பார்சல் விற்பனையாளருக்கு திரும்பிச் செல்கிறது.",
    ),
    "write_pending": (
        "I have noted this, but our system is slow right now, so it is not confirmed yet. We will message you here once it is.",
        "Maine note kar liya hai, par hamara system abhi slow hai, isliye yeh abhi confirm nahi hua. Confirm hote hi yahan message karenge.",
        "मैंने नोट कर लिया है, पर हमारा सिस्टम अभी धीमा है, इसलिए यह अभी पक्का नहीं हुआ। पक्का होते ही यहाँ मैसेज करेंगे।",
        "குறித்துக்கொண்டேன், ஆனால் எங்கள் சிஸ்டம் மெதுவாக உள்ளது, எனவே இன்னும் உறுதியாகவில்லை. உறுதியானதும் இங்கே தெரிவிப்போம்.",
    ),
    # After the booked slot
    "ask_arrived": (
        "Did your {brand} parcel arrive? Please reply YES or NO.", "Kya aapka {brand} parcel mil gaya? HAAN ya NAHI likhiye.",
        "क्या आपका {brand} पार्सल मिल गया? हाँ या नहीं लिखिए।", "உங்கள் {brand} பார்சல் கிடைத்ததா? ஆம் அல்லது இல்லை என்று சொல்லுங்கள்.",
    ),
    "arrived_thanks": ("Good to hear. Thank you!", "Yeh sunkar achha laga. Dhanyavaad!", "यह सुनकर अच्छा लगा। धन्यवाद!", "மகிழ்ச்சி. நன்றி!"),
    # The shipment changed while we were talking
    "booked_meanwhile": (
        "One thing changed while we were talking: this delivery is now booked for {date}, {slot}.",
        "Baat karte karte ek cheez badal gayi: yeh delivery ab {date}, {slot} ke liye book hai.",
        "बात करते-करते एक चीज़ बदल गई: यह डिलीवरी अब {date}, {slot} के लिए बुक है।",
        "பேசிக்கொண்டிருக்கும்போது ஒன்று மாறியது: இந்த டெலிவரி இப்போது {date}, {slot} பதிவாகியுள்ளது.",
    ),
    "returned_meanwhile": (
        "I have not booked it, because this parcel has just been marked for return to the seller. I am asking our delivery team to check. They will reply to you here.",
        "Maine ise book nahi kiya, kyunki yeh parcel abhi seller ko return ke liye mark hua hai. Main apni delivery team se check karwa raha hoon. Woh aapko yahin jawab denge.",
        "मैंने इसे बुक नहीं किया, क्योंकि यह पार्सल अभी विक्रेता को वापसी के लिए मार्क हुआ है। मैं अपनी डिलीवरी टीम से जाँच करवा रहा हूँ। वे आपको यहीं जवाब देंगे।",
        "இதை நான் பதிவு செய்யவில்லை, ஏனெனில் இந்த பார்சல் இப்போது விற்பனையாளருக்கு திருப்பி அனுப்ப குறிக்கப்பட்டுள்ளது. எங்கள் டெலிவரி குழுவிடம் சரிபார்க்கச் சொல்கிறேன். அவர்கள் இங்கேயே பதிலளிப்பார்கள்.",
    ),
    "slot_missed": (
        "I am sorry: our system was down, and I could not book your delivery in time.",
        "Maaf kijiye: hamara system band tha, aur main aapki delivery time par book nahi kar paaya.",
        "माफ़ कीजिए: हमारा सिस्टम बंद था, और मैं आपकी डिलीवरी समय पर बुक नहीं कर पाया।",
        "மன்னிக்கவும்: எங்கள் சிஸ்டம் இயங்கவில்லை, அதனால் உங்கள் டெலிவரியை சரியான நேரத்தில் பதிவு செய்ய முடியவில்லை.",
    ),
    # Boundaries
    "no_promise": (
        "I am not able to offer any discount or refund.", "Main koi discount ya refund nahi de sakta.",
        "मैं कोई छूट या रिफ़ंड नहीं दे सकता।", "என்னால் தள்ளுபடி அல்லது ரீஃபண்ட் தர முடியாது.",
    ),
    "redirect": (
        "I can only help with this delivery.", "Main sirf is delivery mein madad kar sakta hoon.",
        "मैं सिर्फ़ इस डिलीवरी में मदद कर सकता हूँ।", "இந்த டெலிவரி பற்றி மட்டுமே என்னால் உதவ முடியும்.",
    ),
    "clarify": (
        "Sorry, I did not understand that.", "Sorry, main samajh nahi paaya.", "माफ़ कीजिए, मैं समझ नहीं पाया।", "மன்னிக்கவும், எனக்கு புரியவில்லை.",
    ),
    "apology": (
        "I am sorry for the trouble.", "Pareshani ke liye maaf kijiye.", "परेशानी के लिए माफ़ कीजिए।", "சிரமத்திற்கு மன்னிக்கவும்.",
    ),
    "close_politely": (
        "I am sorry for the trouble. I will not trouble you further. If you need help with this parcel, our delivery team is here: just reply \"team\".",
        "Pareshani ke liye maaf kijiye. Main aapko aur pareshan nahi karunga. Is parcel mein madad chahiye ho to hamari delivery team yahin hai: bas \"team\" likhiye.",
        "परेशानी के लिए माफ़ कीजिए। मैं आपको और परेशान नहीं करूँगा। इस पार्सल में मदद चाहिए हो तो हमारी डिलीवरी टीम यहीं है: बस \"team\" लिखिए।",
        "சிரமத்திற்கு மன்னிக்கவும். இனி தொந்தரவு செய்யமாட்டேன். இந்த பார்சலுக்கு உதவி வேண்டுமென்றால் எங்கள் டெலிவரி குழு உள்ளது: \"team\" என்று அனுப்புங்கள்.",
    ),
    "opt_out": (
        "Done. You will not get any more messages from us.",
        "Ho gaya. Ab aapko hamari taraf se koi message nahi aayega.",
        "हो गया। अब आपको हमारी तरफ़ से कोई मैसेज नहीं आएगा।",
        "முடிந்தது. இனி எங்களிடமிருந்து உங்களுக்கு எந்த செய்தியும் வராது.",
    ),
    "desk": (
        "I am passing this to our delivery team. They will reply to you here.",
        "Main yeh hamari delivery team ko de raha hoon. Woh aapko yahin jawab denge.",
        "मैं यह हमारी डिलीवरी टीम को दे रहा हूँ। वे आपको यहीं जवाब देंगे।",
        "இதை எங்கள் டெலிவரி குழுவிடம் ஒப்படைக்கிறேன். அவர்கள் இங்கேயே பதிலளிப்பார்கள்.",
    ),
    "reminder": (
        "Just checking about your {brand} parcel.", "Aapke {brand} parcel ke baare mein yaad dila rahe hain.",
        "आपके {brand} पार्सल के बारे में याद दिला रहे हैं।", "உங்கள் {brand} பார்சல் பற்றி நினைவூட்டுகிறோம்.",
    ),
    # Questions about the order
    "info_order": (
        "It is your {brand} order: {item}, ₹{amount}.", "Yeh aapka {brand} order hai: {item}, ₹{amount}.",
        "यह आपका {brand} ऑर्डर है: {item}, ₹{amount}।", "இது உங்கள் {brand} ஆர்டர்: {item}, ₹{amount}.",
    ),
    "info_amount": (
        "The amount to pay is ₹{amount}.", "Aapko ₹{amount} dene hain.", "आपको ₹{amount} देने हैं।", "செலுத்த வேண்டிய தொகை ₹{amount}.",
    ),
    "info_who": (
        "I am the automated assistant of Dellivery, the courier for your {brand} order. We never ask for an OTP, PIN or card number.",
        "Main Dellivery ka automated assistant hoon, aapke {brand} order ka courier. Hum kabhi OTP, PIN ya card number nahi maangte.",
        "मैं Dellivery का ऑटोमेटेड असिस्टेंट हूँ, आपके {brand} ऑर्डर का कूरियर। हम कभी OTP, PIN या कार्ड नंबर नहीं माँगते।",
        "நான் Dellivery-இன் தானியங்கி உதவியாளர், உங்கள் {brand} ஆர்டரின் கூரியர். OTP, PIN அல்லது கார்டு எண்ணை நாங்கள் ஒருபோதும் கேட்கமாட்டோம்.",
    ),
    "info_not_booked": (
        "The next delivery is not booked yet.", "Agli delivery abhi book nahi hui hai.", "अगली डिलीवरी अभी बुक नहीं हुई है।", "அடுத்த டெலிவரி இன்னும் பதிவாகவில்லை.",
    ),
    "welcome": ("You are welcome!", "Aapka swagat hai!", "आपका स्वागत है!", "நன்றி!"),
}
_ORDER = ("en", "hinglish", "hi", "ta")
KEYS = tuple(_T)


def render(key: str, lang: str, **params) -> str:
    return _T[key][_ORDER.index(lang if lang in _ORDER else "en")].format(**params)
