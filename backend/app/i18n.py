"""Replies in 11 languages. The shopkeeper picks the language of the day; every spoken
and on-screen reply (and WhatsApp message) uses it.

Replies are fixed templates, not machine translation: amounts and balances are inserted
by code, so a translation step can never change a number. Ask native speakers to review
the wording.

Each language: codes for the browser (speech + voice), Sarvam speech-to-text and
Sarvam text-to-speech (None = no Sarvam voice; the browser voice is used instead).
"""

LANGUAGES = {
    "hinglish": {"name": "Hinglish", "browser": "hi-IN", "stt": "hi-IN", "tts": "hi-IN"},
    "hi": {"name": "हिन्दी Hindi", "browser": "hi-IN", "stt": "hi-IN", "tts": "hi-IN"},
    "en": {"name": "English", "browser": "en-IN", "stt": "en-IN", "tts": "en-IN"},
    "bn": {"name": "বাংলা Bengali", "browser": "bn-IN", "stt": "bn-IN", "tts": "bn-IN"},
    "or": {"name": "ଓଡ଼ିଆ Odia", "browser": "or-IN", "stt": "od-IN", "tts": "od-IN"},
    "as": {"name": "অসমীয়া Assamese", "browser": "as-IN", "stt": "as-IN", "tts": None},
    "te": {"name": "తెలుగు Telugu", "browser": "te-IN", "stt": "te-IN", "tts": "te-IN"},
    "ta": {"name": "தமிழ் Tamil", "browser": "ta-IN", "stt": "ta-IN", "tts": "ta-IN"},
    "mr": {"name": "मराठी Marathi", "browser": "mr-IN", "stt": "mr-IN", "tts": "mr-IN"},
    "gu": {"name": "ગુજરાતી Gujarati", "browser": "gu-IN", "stt": "gu-IN", "tts": "gu-IN"},
    "kn": {"name": "ಕನ್ನಡ Kannada", "browser": "kn-IN", "stt": "kn-IN", "tts": "kn-IN"},
}
DEFAULT_LANG = "hinglish"

T = {
    # ------------------------------------------------------------------ Hindi
    "hi": {
        "udhaar": "{name} जी के खाते में {amt} रुपये उधार जोड़ा। कुल बाकी {bal} रुपये।",
        "payment": "{name} जी से {amt} रुपये जमा हुए। अब बाकी {bal} रुपये।",
        "cash": "{amt} रुपये की नकद बिक्री लिखी।",
        "restock": "{item} कल की ऑर्डर लिस्ट में जोड़ा।",
        "balance": "{name} जी का कुल बाकी {bal} रुपये है।",
        "today": "आज नकद {cash}, उधार {udhaar}, जमा {paid} रुपये।",
        "whatsapp": "व्हाट्सऐप मैसेज तैयार है।",
        "confirm_udhaar": "{amt} रुपये {name} जी के नाम उधार लिखूँ? हाँ या नहीं बोलिए।",
        "confirm_payment": "{name} जी से {amt} रुपये जमा करूँ? हाँ या नहीं बोलिए।",
        "confirm_cash": "{amt} रुपये नकद बिक्री लिखूँ? हाँ या नहीं बोलिए।",
        "ask_amount": "कितने रुपये लिखूँ?",
        "ask_customer": "किसके खाते में लिखूँ? नाम बोलिए।",
        "ask_customer_query": "किसका हिसाब बताऊँ? नाम बोलिए।",
        "new_customer": "{name} का खाता नहीं है। नया खाता खोलकर {amt} रुपये लिखूँ? हाँ या नहीं बोलिए।",
        "no_such_customer": "{name} नाम का खाता नहीं मिला।",
        "cancelled": "ठीक है, कुछ नहीं लिखा।",
        "corrected": "ठीक है, {old} की जगह {new} रुपये कर दिया।",
        "undone": "पिछली एंट्री हटा दी।",
        "bal_after": "{name} जी का बाकी अब {bal} रुपये।",
        "nothing_to_fix": "बदलने के लिए कोई एंट्री नहीं है।",
        "not_understood": "समझ नहीं आया, फिर से बोलिए।",
        "noise": "शोर ज़्यादा था, फिर से बोलिए।",
        "or": "या", "yes": "हाँ", "no": "नहीं",
        "wa_udhaar": "नमस्ते {name} जी, आज {what} के ₹{amt} उधार लिखे गए। कुल बाकी: ₹{bal}। - {shop}",
        "wa_payment": "नमस्ते {name} जी, ₹{amt} जमा मिल गए, धन्यवाद! बाकी: ₹{bal}। - {shop}",
        "wa_reminder": "नमस्ते {name} जी, {shop} में आपका कुल बाकी ₹{bal} है। कृपया समय पर भुगतान करें। धन्यवाद!",
    },
    # ------------------------------------------------------------------ Hinglish (screen)
    "hinglish": {
        "udhaar": "{name} ji ke khate mein {amt} rupaye udhaar joda. Kul baaki {bal} rupaye.",
        "payment": "{name} ji se {amt} rupaye jama hue. Ab baaki {bal} rupaye.",
        "cash": "{amt} rupaye ki nakad bikri likhi.",
        "restock": "{item} kal ki order list mein joda.",
        "balance": "{name} ji ka kul baaki {bal} rupaye hai.",
        "today": "Aaj nakad {cash}, udhaar {udhaar}, jama {paid} rupaye.",
        "whatsapp": "WhatsApp message taiyaar hai.",
        "confirm_udhaar": "{amt} rupaye {name} ji ke naam udhaar likhun? Haan ya nahi boliye.",
        "confirm_payment": "{name} ji se {amt} rupaye jama karun? Haan ya nahi boliye.",
        "confirm_cash": "{amt} rupaye nakad bikri likhun? Haan ya nahi boliye.",
        "ask_amount": "Kitne rupaye likhun?",
        "ask_customer": "Kiske khate mein likhun? Naam boliye.",
        "ask_customer_query": "Kiska hisaab batau? Naam boliye.",
        "new_customer": "{name} ka khata nahi hai. Naya khata kholkar {amt} rupaye likhun? Haan ya nahi boliye.",
        "no_such_customer": "{name} naam ka khata nahi mila.",
        "cancelled": "Theek hai, kuch nahi likha.",
        "corrected": "Theek hai, {old} ki jagah {new} rupaye kar diya.",
        "undone": "Pichhli entry hata di.",
        "bal_after": "{name} ji ka baaki ab {bal} rupaye.",
        "nothing_to_fix": "Badalne ke liye koi entry nahi hai.",
        "not_understood": "Samajh nahi aaya, phir se boliye.",
        "noise": "Shoor zyada tha, phir se boliye.",
        "or": "ya", "yes": "Haan", "no": "Nahi",
        "wa_udhaar": "Namaste {name} ji, aaj {what} ke ₹{amt} udhaar likhe gaye. Kul baaki: ₹{bal}. - {shop}",
        "wa_payment": "Namaste {name} ji, ₹{amt} jama mil gaye, dhanyavaad! Baaki: ₹{bal}. - {shop}",
        "wa_reminder": "Namaste {name} ji, {shop} mein aapka kul baaki ₹{bal} hai. Kripya samay par bhugtan karein. Dhanyavaad!",
    },
    # ------------------------------------------------------------------ English
    "en": {
        "udhaar": "Added {amt} rupees credit for {name}. Total due {bal} rupees.",
        "payment": "Received {amt} rupees from {name}. Balance now {bal} rupees.",
        "cash": "Cash sale of {amt} rupees recorded.",
        "restock": "{item} added to tomorrow's order list.",
        "balance": "{name} owes {bal} rupees in total.",
        "today": "Today: cash {cash}, credit {udhaar}, received {paid} rupees.",
        "whatsapp": "WhatsApp message is ready.",
        "confirm_udhaar": "Write {amt} rupees credit for {name}? Say yes or no.",
        "confirm_payment": "Record {amt} rupees received from {name}? Say yes or no.",
        "confirm_cash": "Record a cash sale of {amt} rupees? Say yes or no.",
        "ask_amount": "How many rupees should I write?",
        "ask_customer": "Whose account? Please say the name.",
        "ask_customer_query": "Whose balance? Please say the name.",
        "new_customer": "{name} has no account. Open a new account with {amt} rupees? Say yes or no.",
        "no_such_customer": "No account found for {name}.",
        "cancelled": "Okay, nothing was written.",
        "corrected": "Okay, changed {old} to {new} rupees.",
        "undone": "Removed the last entry.",
        "bal_after": "{name}'s balance is now {bal} rupees.",
        "nothing_to_fix": "There is no entry to change.",
        "not_understood": "Sorry, I didn't understand. Please say it again.",
        "noise": "Too much noise. Please say it again.",
        "or": "or", "yes": "Yes", "no": "No",
        "wa_udhaar": "Namaste {name}, today {what} for ₹{amt} was added to your credit. Total due: ₹{bal}. - {shop}",
        "wa_payment": "Namaste {name}, we received ₹{amt}. Thank you! Balance: ₹{bal}. - {shop}",
        "wa_reminder": "Namaste {name}, your total due at {shop} is ₹{bal}. Please pay when you can. Thank you!",
    },
    # ------------------------------------------------------------------ Bengali
    "bn": {
        "udhaar": "{name}-এর খাতায় {amt} টাকা ধার লেখা হলো। মোট বাকি {bal} টাকা।",
        "payment": "{name}-এর কাছ থেকে {amt} টাকা জমা হলো। এখন বাকি {bal} টাকা।",
        "cash": "{amt} টাকার নগদ বিক্রি লেখা হলো।",
        "restock": "{item} কালকের অর্ডার লিস্টে যোগ করা হলো।",
        "balance": "{name}-এর মোট বাকি {bal} টাকা।",
        "today": "আজ নগদ {cash}, ধার {udhaar}, জমা {paid} টাকা।",
        "whatsapp": "হোয়াটসঅ্যাপ মেসেজ তৈরি।",
        "confirm_udhaar": "{name}-এর নামে {amt} টাকা ধার লিখব? হ্যাঁ বা না বলুন।",
        "confirm_payment": "{name}-এর থেকে {amt} টাকা জমা নেব? হ্যাঁ বা না বলুন।",
        "confirm_cash": "{amt} টাকার নগদ বিক্রি লিখব? হ্যাঁ বা না বলুন।",
        "ask_amount": "কত টাকা লিখব?",
        "ask_customer": "কার খাতায় লিখব? নামটা বলুন।",
        "ask_customer_query": "কার হিসাব বলব? নামটা বলুন।",
        "new_customer": "{name}-এর কোনো খাতা নেই। নতুন খাতা খুলে {amt} টাকা লিখব? হ্যাঁ বা না বলুন।",
        "no_such_customer": "{name} নামে কোনো খাতা পাওয়া গেল না।",
        "cancelled": "ঠিক আছে, কিছু লেখা হলো না।",
        "corrected": "ঠিক আছে, {old}-এর জায়গায় {new} টাকা করা হলো।",
        "undone": "শেষ এন্ট্রিটা মুছে দেওয়া হলো।",
        "bal_after": "{name}-এর বাকি এখন {bal} টাকা।",
        "nothing_to_fix": "বদলানোর মতো কোনো এন্ট্রি নেই।",
        "not_understood": "বুঝতে পারলাম না, আবার বলুন।",
        "noise": "খুব আওয়াজ ছিল, আবার বলুন।",
        "or": "নাকি", "yes": "হ্যাঁ", "no": "না",
        "wa_udhaar": "নমস্কার {name}, আজ {what} বাবদ ₹{amt} ধার লেখা হলো। মোট বাকি: ₹{bal}। - {shop}",
        "wa_payment": "নমস্কার {name}, ₹{amt} জমা পেয়েছি, ধন্যবাদ! বাকি: ₹{bal}। - {shop}",
        "wa_reminder": "নমস্কার {name}, {shop}-এ আপনার মোট বাকি ₹{bal}। সময়মতো দিয়ে দেবেন। ধন্যবাদ!",
    },
    # ------------------------------------------------------------------ Odia
    "or": {
        "udhaar": "{name}-ଙ୍କ ଖାତାରେ {amt} ଟଙ୍କା ଉଧାର ଲେଖାଗଲା। ମୋଟ ବାକି {bal} ଟଙ୍କା।",
        "payment": "{name}-ଙ୍କଠାରୁ {amt} ଟଙ୍କା ଜମା ହେଲା। ଏବେ ବାକି {bal} ଟଙ୍କା।",
        "cash": "{amt} ଟଙ୍କାର ନଗଦ ବିକ୍ରି ଲେଖାଗଲା।",
        "restock": "{item} କାଲିର ଅର୍ଡର ତାଲିକାରେ ଯୋଡ଼ାଗଲା।",
        "balance": "{name}-ଙ୍କ ମୋଟ ବାକି {bal} ଟଙ୍କା।",
        "today": "ଆଜି ନଗଦ {cash}, ଉଧାର {udhaar}, ଜମା {paid} ଟଙ୍କା।",
        "whatsapp": "ହ୍ୱାଟସଆପ୍ ମେସେଜ୍ ପ୍ରସ୍ତୁତ।",
        "confirm_udhaar": "{name}-ଙ୍କ ନାମରେ {amt} ଟଙ୍କା ଉଧାର ଲେଖିବି? ହଁ କିମ୍ବା ନା କୁହନ୍ତୁ।",
        "confirm_payment": "{name}-ଙ୍କଠାରୁ {amt} ଟଙ୍କା ଜମା କରିବି? ହଁ କିମ୍ବା ନା କୁହନ୍ତୁ।",
        "confirm_cash": "{amt} ଟଙ୍କାର ନଗଦ ବିକ୍ରି ଲେଖିବି? ହଁ କିମ୍ବା ନା କୁହନ୍ତୁ।",
        "ask_amount": "କେତେ ଟଙ୍କା ଲେଖିବି?",
        "ask_customer": "କାହା ଖାତାରେ ଲେଖିବି? ନାମ କୁହନ୍ତୁ।",
        "ask_customer_query": "କାହାର ହିସାବ କହିବି? ନାମ କୁହନ୍ତୁ।",
        "new_customer": "{name}-ଙ୍କ ଖାତା ନାହିଁ। ନୂଆ ଖାତା ଖୋଲି {amt} ଟଙ୍କା ଲେଖିବି? ହଁ କିମ୍ବା ନା କୁହନ୍ତୁ।",
        "no_such_customer": "{name} ନାମରେ କୌଣସି ଖାତା ମିଳିଲା ନାହିଁ।",
        "cancelled": "ଠିକ୍ ଅଛି, କିଛି ଲେଖାଗଲା ନାହିଁ।",
        "corrected": "ଠିକ୍ ଅଛି, {old} ବଦଳରେ {new} ଟଙ୍କା କରାଗଲା।",
        "undone": "ଶେଷ ଏଣ୍ଟ୍ରି ହଟାଇ ଦିଆଗଲା।",
        "bal_after": "{name}-ଙ୍କ ବାକି ଏବେ {bal} ଟଙ୍କା।",
        "nothing_to_fix": "ବଦଳାଇବା ପାଇଁ କୌଣସି ଏଣ୍ଟ୍ରି ନାହିଁ।",
        "not_understood": "ବୁଝିପାରିଲି ନାହିଁ, ପୁଣି କୁହନ୍ତୁ।",
        "noise": "ବହୁତ ଶବ୍ଦ ଥିଲା, ପୁଣି କୁହନ୍ତୁ।",
        "or": "କିମ୍ବା", "yes": "ହଁ", "no": "ନା",
        "wa_udhaar": "ନମସ୍କାର {name}, ଆଜି {what} ପାଇଁ ₹{amt} ଉଧାର ଲେଖାଗଲା। ମୋଟ ବାକି: ₹{bal}। - {shop}",
        "wa_payment": "ନମସ୍କାର {name}, ₹{amt} ଜମା ମିଳିଲା, ଧନ୍ୟବାଦ! ବାକି: ₹{bal}। - {shop}",
        "wa_reminder": "ନମସ୍କାର {name}, {shop}ରେ ଆପଣଙ୍କ ମୋଟ ବାକି ₹{bal}। ଦୟାକରି ସମୟରେ ଦେବେ। ଧନ୍ୟବାଦ!",
    },
    # ------------------------------------------------------------------ Assamese
    "as": {
        "udhaar": "{name}-ৰ খাতাত {amt} টকা ধাৰ লিখা হ'ল। মুঠ বাকী {bal} টকা।",
        "payment": "{name}-ৰ পৰা {amt} টকা জমা হ'ল। এতিয়া বাকী {bal} টকা।",
        "cash": "{amt} টকাৰ নগদ বিক্ৰী লিখা হ'ল।",
        "restock": "{item} কাইলৈৰ অৰ্ডাৰ তালিকাত যোগ কৰা হ'ল।",
        "balance": "{name}-ৰ মুঠ বাকী {bal} টকা।",
        "today": "আজি নগদ {cash}, ধাৰ {udhaar}, জমা {paid} টকা।",
        "whatsapp": "হোৱাটছএপ মেছেজ সাজু।",
        "confirm_udhaar": "{name}-ৰ নামত {amt} টকা ধাৰ লিখিম নে? হয় বা নহয় কওক।",
        "confirm_payment": "{name}-ৰ পৰা {amt} টকা জমা ল'ম নে? হয় বা নহয় কওক।",
        "confirm_cash": "{amt} টকাৰ নগদ বিক্ৰী লিখিম নে? হয় বা নহয় কওক।",
        "ask_amount": "কিমান টকা লিখিম?",
        "ask_customer": "কাৰ খাতাত লিখিম? নামটো কওক।",
        "ask_customer_query": "কাৰ হিচাপ ক'ম? নামটো কওক।",
        "new_customer": "{name}-ৰ কোনো খাতা নাই। নতুন খাতা খুলি {amt} টকা লিখিম নে? হয় বা নহয় কওক।",
        "no_such_customer": "{name} নামৰ কোনো খাতা পোৱা নগ'ল।",
        "cancelled": "ঠিক আছে, একো লিখা নহ'ল।",
        "corrected": "ঠিক আছে, {old}ৰ সলনি {new} টকা কৰা হ'ল।",
        "undone": "শেষৰ এণ্ট্ৰিটো আঁতৰোৱা হ'ল।",
        "bal_after": "{name}-ৰ বাকী এতিয়া {bal} টকা।",
        "nothing_to_fix": "সলনি কৰিবলৈ কোনো এণ্ট্ৰি নাই।",
        "not_understood": "বুজি নাপালোঁ, আকৌ কওক।",
        "noise": "বহুত হুলস্থুল আছিল, আকৌ কওক।",
        "or": "নে", "yes": "হয়", "no": "নহয়",
        "wa_udhaar": "নমস্কাৰ {name}, আজি {what}ৰ বাবে ₹{amt} ধাৰ লিখা হ'ল। মুঠ বাকী: ₹{bal}। - {shop}",
        "wa_payment": "নমস্কাৰ {name}, ₹{amt} জমা পালোঁ, ধন্যবাদ! বাকী: ₹{bal}। - {shop}",
        "wa_reminder": "নমস্কাৰ {name}, {shop}ত আপোনাৰ মুঠ বাকী ₹{bal}। অনুগ্ৰহ কৰি সময়মতে দিব। ধন্যবাদ!",
    },
    # ------------------------------------------------------------------ Telugu
    "te": {
        "udhaar": "{name} గారి ఖాతాలో {amt} రూపాయలు అప్పు రాశాను. మొత్తం బాకీ {bal} రూపాయలు.",
        "payment": "{name} గారి నుండి {amt} రూపాయలు జమ అయ్యాయి. ఇప్పుడు బాకీ {bal} రూపాయలు.",
        "cash": "{amt} రూపాయల నగదు అమ్మకం రాశాను.",
        "restock": "{item} రేపటి ఆర్డర్ జాబితాలో చేర్చాను.",
        "balance": "{name} గారి మొత్తం బాకీ {bal} రూపాయలు.",
        "today": "ఈరోజు నగదు {cash}, అప్పు {udhaar}, జమ {paid} రూపాయలు.",
        "whatsapp": "వాట్సాప్ మెసేజ్ సిద్ధంగా ఉంది.",
        "confirm_udhaar": "{name} గారి పేరు మీద {amt} రూపాయలు అప్పు రాయనా? అవును లేదా కాదు చెప్పండి.",
        "confirm_payment": "{name} గారి నుండి {amt} రూపాయలు జమ చేయనా? అవును లేదా కాదు చెప్పండి.",
        "confirm_cash": "{amt} రూపాయల నగదు అమ్మకం రాయనా? అవును లేదా కాదు చెప్పండి.",
        "ask_amount": "ఎన్ని రూపాయలు రాయాలి?",
        "ask_customer": "ఎవరి ఖాతాలో రాయాలి? పేరు చెప్పండి.",
        "ask_customer_query": "ఎవరి లెక్క చెప్పాలి? పేరు చెప్పండి.",
        "new_customer": "{name} గారికి ఖాతా లేదు. కొత్త ఖాతా తెరిచి {amt} రూపాయలు రాయనా? అవును లేదా కాదు చెప్పండి.",
        "no_such_customer": "{name} పేరుతో ఖాతా దొరకలేదు.",
        "cancelled": "సరే, ఏమీ రాయలేదు.",
        "corrected": "సరే, {old} బదులు {new} రూపాయలు చేశాను.",
        "undone": "చివరి ఎంట్రీ తీసేశాను.",
        "bal_after": "{name} గారి బాకీ ఇప్పుడు {bal} రూపాయలు.",
        "nothing_to_fix": "మార్చడానికి ఏ ఎంట్రీ లేదు.",
        "not_understood": "అర్థం కాలేదు, మళ్ళీ చెప్పండి.",
        "noise": "చాలా శబ్దం ఉంది, మళ్ళీ చెప్పండి.",
        "or": "లేదా", "yes": "అవును", "no": "కాదు",
        "wa_udhaar": "నమస్తే {name} గారు, ఈరోజు {what} కోసం ₹{amt} అప్పు రాశాము. మొత్తం బాకీ: ₹{bal}. - {shop}",
        "wa_payment": "నమస్తే {name} గారు, ₹{amt} జమ అందింది, ధన్యవాదాలు! బాకీ: ₹{bal}. - {shop}",
        "wa_reminder": "నమస్తే {name} గారు, {shop}లో మీ మొత్తం బాకీ ₹{bal}. దయచేసి సమయానికి చెల్లించండి. ధన్యవాదాలు!",
    },
    # ------------------------------------------------------------------ Tamil
    "ta": {
        "udhaar": "{name} அவர்களின் கணக்கில் {amt} ரூபாய் கடன் எழுதப்பட்டது. மொத்த பாக்கி {bal} ரூபாய்.",
        "payment": "{name} அவர்களிடமிருந்து {amt} ரூபாய் வரவு வைக்கப்பட்டது. இப்போது பாக்கி {bal} ரூபாய்.",
        "cash": "{amt} ரூபாய் ரொக்க விற்பனை எழுதப்பட்டது.",
        "restock": "{item} நாளைய ஆர்டர் பட்டியலில் சேர்க்கப்பட்டது.",
        "balance": "{name} அவர்களின் மொத்த பாக்கி {bal} ரூபாய்.",
        "today": "இன்று ரொக்கம் {cash}, கடன் {udhaar}, வரவு {paid} ரூபாய்.",
        "whatsapp": "வாட்ஸ்அப் செய்தி தயார்.",
        "confirm_udhaar": "{name} அவர்களின் பெயரில் {amt} ரூபாய் கடன் எழுதட்டுமா? ஆமாம் அல்லது இல்லை சொல்லுங்கள்.",
        "confirm_payment": "{name} அவர்களிடமிருந்து {amt} ரூபாய் வரவு வைக்கட்டுமா? ஆமாம் அல்லது இல்லை சொல்லுங்கள்.",
        "confirm_cash": "{amt} ரூபாய் ரொக்க விற்பனை எழுதட்டுமா? ஆமாம் அல்லது இல்லை சொல்லுங்கள்.",
        "ask_amount": "எவ்வளவு ரூபாய் எழுத வேண்டும்?",
        "ask_customer": "யாருடைய கணக்கில் எழுத வேண்டும்? பெயரைச் சொல்லுங்கள்.",
        "ask_customer_query": "யாருடைய கணக்கைச் சொல்ல வேண்டும்? பெயரைச் சொல்லுங்கள்.",
        "new_customer": "{name} அவர்களுக்குக் கணக்கு இல்லை. புதிய கணக்கு தொடங்கி {amt} ரூபாய் எழுதட்டுமா? ஆமாம் அல்லது இல்லை சொல்லுங்கள்.",
        "no_such_customer": "{name} என்ற பெயரில் கணக்கு இல்லை.",
        "cancelled": "சரி, எதுவும் எழுதவில்லை.",
        "corrected": "சரி, {old} க்கு பதிலாக {new} ரூபாய் ஆக்கப்பட்டது.",
        "undone": "கடைசி பதிவு நீக்கப்பட்டது.",
        "bal_after": "{name} அவர்களின் பாக்கி இப்போது {bal} ரூபாய்.",
        "nothing_to_fix": "மாற்றுவதற்கு எந்தப் பதிவும் இல்லை.",
        "not_understood": "புரியவில்லை, மீண்டும் சொல்லுங்கள்.",
        "noise": "சத்தம் அதிகமாக இருந்தது, மீண்டும் சொல்லுங்கள்.",
        "or": "அல்லது", "yes": "ஆமாம்", "no": "இல்லை",
        "wa_udhaar": "வணக்கம் {name}, இன்று {what} க்காக ₹{amt} கடன் எழுதப்பட்டது. மொத்த பாக்கி: ₹{bal}. - {shop}",
        "wa_payment": "வணக்கம் {name}, ₹{amt} வரவு பெறப்பட்டது, நன்றி! பாக்கி: ₹{bal}. - {shop}",
        "wa_reminder": "வணக்கம் {name}, {shop} இல் உங்கள் மொத்த பாக்கி ₹{bal}. தயவுசெய்து விரைவில் செலுத்துங்கள். நன்றி!",
    },
    # ------------------------------------------------------------------ Marathi
    "mr": {
        "udhaar": "{name} यांच्या खात्यात {amt} रुपये उधार लिहिले. एकूण बाकी {bal} रुपये.",
        "payment": "{name} यांच्याकडून {amt} रुपये जमा झाले. आता बाकी {bal} रुपये.",
        "cash": "{amt} रुपयांची रोख विक्री लिहिली.",
        "restock": "{item} उद्याच्या ऑर्डर यादीत जोडले.",
        "balance": "{name} यांची एकूण बाकी {bal} रुपये आहे.",
        "today": "आज रोख {cash}, उधार {udhaar}, जमा {paid} रुपये.",
        "whatsapp": "व्हॉट्सॲप मेसेज तयार आहे.",
        "confirm_udhaar": "{name} यांच्या नावावर {amt} रुपये उधार लिहू का? हो किंवा नाही सांगा.",
        "confirm_payment": "{name} यांच्याकडून {amt} रुपये जमा करू का? हो किंवा नाही सांगा.",
        "confirm_cash": "{amt} रुपयांची रोख विक्री लिहू का? हो किंवा नाही सांगा.",
        "ask_amount": "किती रुपये लिहू?",
        "ask_customer": "कोणाच्या खात्यात लिहू? नाव सांगा.",
        "ask_customer_query": "कोणाचा हिशोब सांगू? नाव सांगा.",
        "new_customer": "{name} यांचे खाते नाही. नवीन खाते उघडून {amt} रुपये लिहू का? हो किंवा नाही सांगा.",
        "no_such_customer": "{name} नावाचे खाते सापडले नाही.",
        "cancelled": "ठीक आहे, काहीही लिहिले नाही.",
        "corrected": "ठीक आहे, {old} ऐवजी {new} रुपये केले.",
        "undone": "शेवटची नोंद काढून टाकली.",
        "bal_after": "{name} यांची बाकी आता {bal} रुपये.",
        "nothing_to_fix": "बदलण्यासाठी कोणतीही नोंद नाही.",
        "not_understood": "समजले नाही, पुन्हा सांगा.",
        "noise": "खूप आवाज होता, पुन्हा सांगा.",
        "or": "की", "yes": "हो", "no": "नाही",
        "wa_udhaar": "नमस्कार {name}, आज {what} साठी ₹{amt} उधार लिहिले. एकूण बाकी: ₹{bal}. - {shop}",
        "wa_payment": "नमस्कार {name}, ₹{amt} जमा मिळाले, धन्यवाद! बाकी: ₹{bal}. - {shop}",
        "wa_reminder": "नमस्कार {name}, {shop} मध्ये तुमची एकूण बाकी ₹{bal} आहे. कृपया वेळेवर भरा. धन्यवाद!",
    },
    # ------------------------------------------------------------------ Gujarati
    "gu": {
        "udhaar": "{name} ના ખાતામાં {amt} રૂપિયા ઉધાર લખ્યા. કુલ બાકી {bal} રૂપિયા.",
        "payment": "{name} પાસેથી {amt} રૂપિયા જમા થયા. હવે બાકી {bal} રૂપિયા.",
        "cash": "{amt} રૂપિયાનું રોકડ વેચાણ લખ્યું.",
        "restock": "{item} આવતીકાલની ઓર્ડર યાદીમાં ઉમેર્યું.",
        "balance": "{name} નું કુલ બાકી {bal} રૂપિયા છે.",
        "today": "આજે રોકડ {cash}, ઉધાર {udhaar}, જમા {paid} રૂપિયા.",
        "whatsapp": "વોટ્સએપ મેસેજ તૈયાર છે.",
        "confirm_udhaar": "{name} ના નામે {amt} રૂપિયા ઉધાર લખું? હા કે ના બોલો.",
        "confirm_payment": "{name} પાસેથી {amt} રૂપિયા જમા કરું? હા કે ના બોલો.",
        "confirm_cash": "{amt} રૂપિયાનું રોકડ વેચાણ લખું? હા કે ના બોલો.",
        "ask_amount": "કેટલા રૂપિયા લખું?",
        "ask_customer": "કોના ખાતામાં લખું? નામ બોલો.",
        "ask_customer_query": "કોનો હિસાબ કહું? નામ બોલો.",
        "new_customer": "{name} નું ખાતું નથી. નવું ખાતું ખોલીને {amt} રૂપિયા લખું? હા કે ના બોલો.",
        "no_such_customer": "{name} નામનું કોઈ ખાતું મળ્યું નહીં.",
        "cancelled": "ઠીક છે, કંઈ લખ્યું નથી.",
        "corrected": "ઠીક છે, {old} ને બદલે {new} રૂપિયા કર્યા.",
        "undone": "છેલ્લી એન્ટ્રી કાઢી નાખી.",
        "bal_after": "{name} નું બાકી હવે {bal} રૂપિયા.",
        "nothing_to_fix": "બદલવા માટે કોઈ એન્ટ્રી નથી.",
        "not_understood": "સમજાયું નહીં, ફરીથી બોલો.",
        "noise": "ખૂબ અવાજ હતો, ફરીથી બોલો.",
        "or": "કે", "yes": "હા", "no": "ના",
        "wa_udhaar": "નમસ્તે {name}, આજે {what} માટે ₹{amt} ઉધાર લખ્યા. કુલ બાકી: ₹{bal}. - {shop}",
        "wa_payment": "નમસ્તે {name}, ₹{amt} જમા મળ્યા, આભાર! બાકી: ₹{bal}. - {shop}",
        "wa_reminder": "નમસ્તે {name}, {shop} માં તમારું કુલ બાકી ₹{bal} છે. કૃપા કરીને સમયસર ચૂકવજો. આભાર!",
    },
    # ------------------------------------------------------------------ Kannada
    "kn": {
        "udhaar": "{name} ಅವರ ಖಾತೆಗೆ {amt} ರೂಪಾಯಿ ಸಾಲ ಬರೆಯಲಾಗಿದೆ. ಒಟ್ಟು ಬಾಕಿ {bal} ರೂಪಾಯಿ.",
        "payment": "{name} ಅವರಿಂದ {amt} ರೂಪಾಯಿ ಜಮೆ ಆಯಿತು. ಈಗ ಬಾಕಿ {bal} ರೂಪಾಯಿ.",
        "cash": "{amt} ರೂಪಾಯಿ ನಗದು ಮಾರಾಟ ಬರೆಯಲಾಗಿದೆ.",
        "restock": "{item} ನಾಳೆಯ ಆರ್ಡರ್ ಪಟ್ಟಿಗೆ ಸೇರಿಸಲಾಗಿದೆ.",
        "balance": "{name} ಅವರ ಒಟ್ಟು ಬಾಕಿ {bal} ರೂಪಾಯಿ.",
        "today": "ಇಂದು ನಗದು {cash}, ಸಾಲ {udhaar}, ಜಮೆ {paid} ರೂಪಾಯಿ.",
        "whatsapp": "ವಾಟ್ಸಾಪ್ ಸಂದೇಶ ಸಿದ್ಧವಾಗಿದೆ.",
        "confirm_udhaar": "{name} ಅವರ ಹೆಸರಿಗೆ {amt} ರೂಪಾಯಿ ಸಾಲ ಬರೆಯಲೇ? ಹೌದು ಅಥವಾ ಇಲ್ಲ ಹೇಳಿ.",
        "confirm_payment": "{name} ಅವರಿಂದ {amt} ರೂಪಾಯಿ ಜಮೆ ಮಾಡಲೇ? ಹೌದು ಅಥವಾ ಇಲ್ಲ ಹೇಳಿ.",
        "confirm_cash": "{amt} ರೂಪಾಯಿ ನಗದು ಮಾರಾಟ ಬರೆಯಲೇ? ಹೌದು ಅಥವಾ ಇಲ್ಲ ಹೇಳಿ.",
        "ask_amount": "ಎಷ್ಟು ರೂಪಾಯಿ ಬರೆಯಲಿ?",
        "ask_customer": "ಯಾರ ಖಾತೆಗೆ ಬರೆಯಲಿ? ಹೆಸರು ಹೇಳಿ.",
        "ask_customer_query": "ಯಾರ ಲೆಕ್ಕ ಹೇಳಲಿ? ಹೆಸರು ಹೇಳಿ.",
        "new_customer": "{name} ಅವರಿಗೆ ಖಾತೆ ಇಲ್ಲ. ಹೊಸ ಖಾತೆ ತೆರೆದು {amt} ರೂಪಾಯಿ ಬರೆಯಲೇ? ಹೌದು ಅಥವಾ ಇಲ್ಲ ಹೇಳಿ.",
        "no_such_customer": "{name} ಹೆಸರಿನ ಖಾತೆ ಸಿಗಲಿಲ್ಲ.",
        "cancelled": "ಸರಿ, ಏನನ್ನೂ ಬರೆಯಲಿಲ್ಲ.",
        "corrected": "ಸರಿ, {old} ಬದಲಿಗೆ {new} ರೂಪಾಯಿ ಮಾಡಲಾಗಿದೆ.",
        "undone": "ಕೊನೆಯ ನಮೂದನ್ನು ತೆಗೆದುಹಾಕಲಾಗಿದೆ.",
        "bal_after": "{name} ಅವರ ಬಾಕಿ ಈಗ {bal} ರೂಪಾಯಿ.",
        "nothing_to_fix": "ಬದಲಾಯಿಸಲು ಯಾವುದೇ ನಮೂದು ಇಲ್ಲ.",
        "not_understood": "ಅರ್ಥವಾಗಲಿಲ್ಲ, ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.",
        "noise": "ತುಂಬಾ ಗದ್ದಲ ಇತ್ತು, ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.",
        "or": "ಅಥವಾ", "yes": "ಹೌದು", "no": "ಇಲ್ಲ",
        "wa_udhaar": "ನಮಸ್ಕಾರ {name}, ಇಂದು {what} ಗಾಗಿ ₹{amt} ಸಾಲ ಬರೆಯಲಾಗಿದೆ. ಒಟ್ಟು ಬಾಕಿ: ₹{bal}. - {shop}",
        "wa_payment": "ನಮಸ್ಕಾರ {name}, ₹{amt} ಜಮೆ ಸಿಕ್ಕಿದೆ, ಧನ್ಯವಾದಗಳು! ಬಾಕಿ: ₹{bal}. - {shop}",
        "wa_reminder": "ನಮಸ್ಕಾರ {name}, {shop} ನಲ್ಲಿ ನಿಮ್ಮ ಒಟ್ಟು ಬಾಕಿ ₹{bal}. ದಯವಿಟ್ಟು ಸಮಯಕ್ಕೆ ಪಾವತಿಸಿ. ಧನ್ಯವಾದಗಳು!",
    },
}


def lang_or_default(lang: str | None) -> str:
    return lang if lang in LANGUAGES else DEFAULT_LANG


def screen_and_voice(key: str, lang: str) -> tuple[str, str]:
    """Template for the screen and for the voice. Hinglish is shown in Roman script
    but spoken from the Hindi (Devanagari) text so the Hindi voice pronounces it well."""
    lang = lang_or_default(lang)
    if lang == "hinglish":
        return T["hinglish"][key], T["hi"][key]
    return T[lang][key], T[lang][key]


def word(key: str, lang: str) -> str:
    return T[lang_or_default(lang)][key]


# Connected apps (reports, calls) — added for every language
_APPS = {'hi': ('{kind} रिपोर्ट तैयार है। शेयर बटन दबाइए।', '{name} जी को कॉल लगा रहे हैं।', '{name} जी का फ़ोन नंबर नहीं है।'), 'hinglish': ('{kind} report taiyaar hai. Share button dabaiye.', '{name} ji ko call laga rahe hain.', '{name} ji ka phone number nahi hai.'), 'en': ('Your {kind} report is ready. Tap Share.', 'Calling {name}.', 'No phone number saved for {name}.'), 'bn': ('{kind} রিপোর্ট তৈরি। শেয়ার বোতাম টিপুন।', '{name}-কে ফোন করা হচ্ছে।', '{name}-এর ফোন নম্বর নেই।'), 'or': ('{kind} ରିପୋର୍ଟ ପ୍ରସ୍ତୁତ। ସେୟାର ବଟନ ଦବାନ୍ତୁ।', '{name}-ଙ୍କୁ ଫୋନ କରାଯାଉଛି।', '{name}-ଙ୍କ ଫୋନ ନମ୍ବର ନାହିଁ।'), 'as': ('{kind} ৰিপৰ্ট সাজু। শ্বেয়াৰ বুটামটো টিপক।', '{name}-ক ফোন কৰা হৈছে।', '{name}-ৰ ফোন নম্বৰ নাই।'), 'te': ('{kind} రిపోర్ట్ సిద్ధంగా ఉంది. షేర్ బటన్ నొక్కండి.', '{name} గారికి కాల్ చేస్తున్నాను.', '{name} గారి ఫోన్ నంబర్ లేదు.'), 'ta': ('{kind} அறிக்கை தயார். பகிர் பொத்தானை அழுத்துங்கள்.', '{name} அவர்களை அழைக்கிறேன்.', '{name} அவர்களின் தொலைபேசி எண் இல்லை.'), 'mr': ('{kind} अहवाल तयार आहे. शेअर बटण दाबा.', '{name} यांना कॉल करत आहे.', '{name} यांचा फोन नंबर नाही.'), 'gu': ('{kind} રિપોર્ટ તૈયાર છે. શેર બટન દબાવો.', '{name} ને કૉલ કરી રહ્યા છીએ.', '{name} નો ફોન નંબર નથી.'), 'kn': ('{kind} ವರದಿ ಸಿದ್ಧವಾಗಿದೆ. ಶೇರ್ ಬಟನ್ ಒತ್ತಿ.', '{name} ಅವರಿಗೆ ಕರೆ ಮಾಡುತ್ತಿದ್ದೇನೆ.', '{name} ಅವರ ಫೋನ್ ಸಂಖ್ಯೆ ಇಲ್ಲ.')}
for _lang, (_report, _calling, _no_phone) in _APPS.items():
    T[_lang].update({"report_ready": _report, "calling": _calling, "no_phone": _no_phone})


# Incoming payments (UPI / QR / tap & pay) — every language
_PAYMENTS = {'hinglish': ('{account} mein {amt} rupaye aaye.', '{name} se {amt} rupaye {account} mein aaye.', 'Aaj {n} payment aaye, kul {total} rupaye.', 'Aaj abhi tak koi online payment nahi aaya.'), 'hi': ('{account} में {amt} रुपये आए।', '{name} से {amt} रुपये {account} में आए।', 'आज {n} पेमेंट आए, कुल {total} रुपये।', 'आज अभी तक कोई ऑनलाइन पेमेंट नहीं आया।'), 'en': ('{amt} rupees received in {account}.', '{amt} rupees received from {name} in {account}.', 'Today {n} payments came in, total {total} rupees.', 'No online payments yet today.'), 'bn': ('{account}-এ {amt} টাকা এসেছে।', '{name}-এর থেকে {account}-এ {amt} টাকা এসেছে।', 'আজ {n}টি পেমেন্ট এসেছে, মোট {total} টাকা।', 'আজ এখনও কোনো অনলাইন পেমেন্ট আসেনি।'), 'or': ('{account}ରେ {amt} ଟଙ୍କା ଆସିଲା।', '{name}-ଙ୍କଠାରୁ {account}ରେ {amt} ଟଙ୍କା ଆସିଲା।', 'ଆଜି {n}ଟି ପେମେଣ୍ଟ ଆସିଲା, ମୋଟ {total} ଟଙ୍କା।', 'ଆଜି ଏପର୍ଯ୍ୟନ୍ତ କୌଣସି ଅନଲାଇନ ପେମେଣ୍ଟ ଆସିନାହିଁ।'), 'as': ('{account}ত {amt} টকা আহিল।', '{name}-ৰ পৰা {account}ত {amt} টকা আহিল।', 'আজি {n}টা পেমেণ্ট আহিল, মুঠ {total} টকা।', 'আজি এতিয়ালৈ কোনো অনলাইন পেমেণ্ট অহা নাই।'), 'te': ('{account} లో {amt} రూపాయలు వచ్చాయి.', '{name} గారి నుండి {account} లో {amt} రూపాయలు వచ్చాయి.', 'ఈరోజు {n} పేమెంట్లు వచ్చాయి, మొత్తం {total} రూపాయలు.', 'ఈరోజు ఇంకా ఆన్\u200cలైన్ పేమెంట్ ఏదీ రాలేదు.'), 'ta': ('{account} இல் {amt} ரூபாய் வந்தது.', '{name} அவர்களிடமிருந்து {account} இல் {amt} ரூபாய் வந்தது.', 'இன்று {n} பேமெண்ட்கள் வந்தன, மொத்தம் {total} ரூபாய்.', 'இன்று இதுவரை ஆன்லைன் பேமெண்ட் எதுவும் வரவில்லை.'), 'mr': ('{account} मध्ये {amt} रुपये आले.', '{name} यांच्याकडून {account} मध्ये {amt} रुपये आले.', 'आज {n} पेमेंट आले, एकूण {total} रुपये.', 'आज अजून एकही ऑनलाइन पेमेंट आले नाही.'), 'gu': ('{account} માં {amt} રૂપિયા આવ્યા.', '{name} પાસેથી {account} માં {amt} રૂપિયા આવ્યા.', 'આજે {n} પેમેન્ટ આવ્યા, કુલ {total} રૂપિયા.', 'આજે હજુ સુધી કોઈ ઓનલાઇન પેમેન્ટ આવ્યું નથી.'), 'kn': ('{account} ಗೆ {amt} ರೂಪಾಯಿ ಬಂದಿದೆ.', '{name} ಅವರಿಂದ {account} ಗೆ {amt} ರೂಪಾಯಿ ಬಂದಿದೆ.', 'ಇಂದು {n} ಪಾವತಿಗಳು ಬಂದಿವೆ, ಒಟ್ಟು {total} ರೂಪಾಯಿ.', 'ಇಂದು ಇನ್ನೂ ಯಾವುದೇ ಆನ್\u200cಲೈನ್ ಪಾವತಿ ಬಂದಿಲ್ಲ.')}
for _lang, (_in, _in_from, _summary, _none) in _PAYMENTS.items():
    T[_lang].update({"payment_in": _in, "payment_in_from": _in_from, "pay_summary": _summary,
                     "pay_none": _none})

_BATCH = {'hinglish': '{n} payment aaye, kul {total} rupaye.', 'hi': '{n} पेमेंट आए, कुल {total} रुपये।', 'en': '{n} payments came in, total {total} rupees.', 'bn': '{n}টি পেমেন্ট এসেছে, মোট {total} টাকা।', 'or': '{n}ଟି ପେମେଣ୍ଟ ଆସିଲା, ମୋଟ {total} ଟଙ୍କା।', 'as': '{n}টা পেমেণ্ট আহিল, মুঠ {total} টকা।', 'te': '{n} పేమెంట్లు వచ్చాయి, మొత్తం {total} రూపాయలు.', 'ta': '{n} பேமெண்ட்கள் வந்தன, மொத்தம் {total} ரூபாய்.', 'mr': '{n} पेमेंट आले, एकूण {total} रुपये.', 'gu': '{n} પેમેન્ટ આવ્યા, કુલ {total} રૂપિયા.', 'kn': '{n} ಪಾವತಿಗಳು ಬಂದಿವೆ, ಒಟ್ಟು {total} ರೂಪಾಯಿ.'}
for _lang, _txt in _BATCH.items():
    T[_lang]["pay_batch"] = _txt


# Billing and stock replies — every language
from .i18n_retail import RETAIL as _RETAIL  # noqa: E402
for _lang, _d in _RETAIL.items():
    T[_lang].update(_d)

from .i18n_hotel import HOTEL as _HOTEL  # noqa: E402
for _lang, _d in _HOTEL.items():
    T[_lang].update(_d)
