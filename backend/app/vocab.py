"""Kirana vocabulary: product catalog, units, numbers and intent keywords.

All lookups go through `skeleton()`, so list natural spellings here.
"""
from .translit import skeleton, to_roman


def _sk_set(words):
    """Keywords may be written in any Indian script; they go through the same
    transliteration as speech, so both sides always compare equal."""
    return {skeleton(to_roman(w)) for w in words}


# --- Product catalog: (display name, spoken aliases, default unit, price per unit in ₹)
CATALOG = [
    ("Aata", ["aata", "atta", "ata", "aataa"], "kg", 45),
    ("Chawal", ["chawal", "chaval", "chaawal", "rice"], "kg", 60),
    ("Dal", ["dal", "daal", "arhar", "toor", "masoor"], "kg", 120),
    ("Tel", ["tel", "oil", "sarson", "refined"], "litre", 150),
    ("Cheeni", ["cheeni", "chini", "shakkar", "sugar"], "kg", 45),
    ("Amul Doodh", ["doodh", "dudh", "milk", "amul"], "packet", 30),
    ("Parle-G", ["parle", "parleg", "biscuit", "biskut", "biscut"], "packet", 10),
    ("Namak", ["namak", "salt"], "packet", 25),
    ("Sabun", ["sabun", "saabun", "soap"], "piece", 35),
    ("Chai Patti", ["chai", "chaay", "patti", "tea"], "packet", 100),
    ("Ande", ["anda", "ande", "egg", "eggs", "andey"], "piece", 7),
    ("Maggi", ["maggi", "megi", "noodles"], "packet", 14),
]
# words for the same items in other Indian languages (any script)
NATIVE_ALIASES = {'Aata': ['आटा', 'আটা', 'ଅଟା', 'ఆటా', 'ஆட்டா', 'ಆಟಾ', 'આટો', 'कणीक'], 'Chawal': ['चावल', 'চাল', 'ଚାଉଳ', 'బియ్యం', 'அரிசி', 'ಅಕ್ಕಿ', 'ચોખા', 'तांदूळ'], 'Dal': ['दाल', 'ডাল', 'ଡାଲି', 'పప్పు', 'பருப்பு', 'ಬೇಳೆ', 'દાળ', 'डाळ'], 'Tel': ['तेल', 'তেল', 'ତେଲ', 'నూనె', 'எண்ணெய்', 'ಎಣ್ಣೆ', 'તેલ'], 'Cheeni': ['चीनी', 'চিনি', 'ଚିନି', 'చక్కెర', 'சர்க்கரை', 'ಸಕ್ಕರೆ', 'ખાંડ', 'साखर'], 'Amul Doodh': ['दूध', 'দুধ', 'ଦୁଧ', 'పాలు', 'பால்', 'ಹಾಲು', 'દૂધ'], 'Maggi': ['मैगी', 'ম্যাগি', 'ମ୍ୟାଗି', 'మ్యాగీ', 'மேகி', 'ಮ್ಯಾಗಿ', 'મેગી'], 'Namak': ['नमक', 'নুন', 'ଲୁଣ', 'ఉప్పు', 'உப்பு', 'ಉಪ್ಪು', 'મીઠું', 'मीठ'], 'Sabun': ['साबुन', 'সাবান', 'ସାବୁନ', 'సబ్బు', 'சோப்பு', 'ಸೋಪು', 'સાબુ', 'साबण'], 'Ande': ['अंडे', 'ডিম', 'ଅଣ୍ଡା', 'గుడ్లు', 'முட்டை', 'ಮೊಟ್ಟೆ', 'ઈંડા', 'अंडी']}
ALIAS_TO_ITEM = {skeleton(to_roman(a)): name for name, aliases, _, _ in CATALOG for a in aliases}
ALIAS_TO_ITEM.update({skeleton(to_roman(a)): n for n, words in NATIVE_ALIASES.items() for a in words})
ITEM_UNIT = {name: unit for name, _, unit, _ in CATALOG}
ITEM_PRICE = {name: price for name, _, _, price in CATALOG}
# "daal do" means "put it", not the lentil
VERB_AFTER_DAAL = _sk_set(["do", "de", "dena", "diya", "dijiye", "di", "dalo", "dal"])

UNITS = {}
for unit, words in {
    "kg": ["kilo", "kg", "kilogram", "kgs", "kilu"],
    "g": ["gram", "gm", "gms", "grams"],
    "litre": ["liter", "litre", "ltr", "litar", "leetar", "lit"],
    "packet": ["packet", "paket", "pack", "pkt", "packat", "pakit", "packets"],
    "dozen": ["dozen", "darjan", "darzan", "dajan"],
    "piece": ["piece", "pieces", "pis", "pc", "pcs", "nag"],
    "bottle": ["bottle", "botal", "bottal", "बोतल", "বোতল"],
}.items():
    for w in words:
        UNITS[skeleton(to_roman(w))] = unit
for unit, words in {  # same units in other scripts
    "kg": ["किलो", "কেজি", "কিলো", "କିଲୋ", "కిలో", "கிலோ", "ಕಿಲೋ", "કિલો"],
    "litre": ["लीटर", "লিটার", "ଲିଟର", "లీటర్", "லிட்டர்", "ಲೀಟರ್", "લિટર"],
    "packet": ["पैकेट", "প্যাকেট", "ପ୍ୟାକେଟ", "ప్యాకెట్", "பாக்கெட்", "ಪ್ಯಾಕೆಟ್", "પેકેટ"],
    "piece": ["पीस", "পিস", "ପିସ", "పీస్", "பீஸ்", "ಪೀಸ್", "પીસ", "नग"],
}.items():
    for w in words:
        UNITS[skeleton(to_roman(w))] = unit

RUPEE_WORDS = _sk_set(["rupaye", "rupay", "rupaiye", "rupya", "rupiya", "rupaiya", "rupees",
                       "rupee", "rs", "rupae", "rupe", "inr", "₹", "rupiye",
                       # bn, as, or, te, ta, kn, gu, mr
                       "টাকা", "টকা", "ଟଙ୍କା", "రూపాయలు", "రూపాయి", "రూపాయల", "ரூபாய்", "ರೂಪಾಯಿ",
                       "રૂપિયા", "રૂપિયાનું", "रुपये", "रुपयांची"])

# --- Numbers --------------------------------------------------------------
_NUMBER_WORDS = {
    0: ["shunya", "zero"], 1: ["ek", "one"], 2: ["do", "two"], 3: ["teen", "tin", "three"],
    4: ["char", "chaar", "four"], 5: ["paanch", "panch", "five"],
    6: ["chhah", "chhe", "chah", "che", "chheh", "six"], 7: ["saat", "seven"],
    8: ["aath", "eight"], 9: ["nau", "nine"], 10: ["das", "dus", "ten"],
    11: ["gyarah", "gyara", "eleven"], 12: ["barah", "bara", "twelve"],
    13: ["terah", "tera", "thirteen"], 14: ["chaudah", "chauda", "fourteen"],
    15: ["pandrah", "pandra", "fifteen"], 16: ["solah", "sola", "sixteen"],
    17: ["satrah", "satra", "seventeen"], 18: ["atharah", "athara", "attharah", "eighteen"],
    19: ["unnis", "unees", "nineteen"],
    20: ["bees", "bis", "twenty"], 21: ["ikkis", "ikkees"], 22: ["baais", "bais"],
    23: ["teis", "teyis", "taees"], 24: ["chaubis", "chaubees"], 25: ["pachchis", "pachis", "pachees"],
    26: ["chhabbis", "chhabbees"], 27: ["sattais", "satais"], 28: ["atthais", "athais"],
    29: ["untis", "unatis"], 30: ["tees", "tis", "thirty"], 31: ["ikattis", "iktis"],
    32: ["battis", "batis"], 33: ["taintis", "tetis"], 34: ["chautis", "chauntis"],
    35: ["paintis", "pentis"], 36: ["chhattis", "chattis"], 37: ["saintis", "sentis"],
    38: ["adtis", "artis", "atthatis"], 39: ["untalis", "unchalis"],
    40: ["chalis", "chaalis", "chalees", "forty"], 41: ["iktalis", "iktaalis"],
    42: ["bayalis", "bayaalis"], 43: ["taintalis", "tetalis"], 44: ["chavalis", "chauvalis"],
    45: ["paintalis", "pentalis"], 46: ["chhiyalis", "chhiyaalis"], 47: ["saintalis", "sentalis"],
    48: ["adtalis", "artalis"], 49: ["unchas", "unachas"], 50: ["pachas", "pachaas", "fifty"],
    51: ["ikyavan", "ikyaavan"], 52: ["bavan", "baavan"], 53: ["tirpan", "tirepan"],
    54: ["chauvan", "chauvaan"], 55: ["pachpan"], 56: ["chhappan"], 57: ["sattavan", "satavan"],
    58: ["atthavan", "athavan"], 59: ["unsath", "unsaath"], 60: ["saath", "sath", "sixty"],
    61: ["iksath", "iksaath"], 62: ["basath", "baasath"], 63: ["tirsath", "tirsaath"],
    64: ["chausath", "chausaath"], 65: ["painsath", "pensath"], 66: ["chhiyasath", "chhiyaasath"],
    67: ["sadsath", "sarsath"], 68: ["adsath", "arsath"], 69: ["unhattar"],
    70: ["sattar", "seventy"], 71: ["ikhattar"], 72: ["bahattar"], 73: ["tihattar"],
    74: ["chauhattar"], 75: ["pachhattar", "pachattar"], 76: ["chhihattar"],
    77: ["satattar", "sathattar"], 78: ["athattar"], 79: ["unasi", "unaasi"],
    80: ["assi", "eighty"], 81: ["ikyasi"], 82: ["bayasi"], 83: ["tirasi"], 84: ["chaurasi"],
    85: ["pachasi"], 86: ["chhiyasi"], 87: ["sattasi"], 88: ["athasi"], 89: ["navasi", "nawasi"],
    90: ["nabbe", "nabe", "ninety"], 91: ["ikyanve"], 92: ["banve", "baanve"], 93: ["tiranve"],
    94: ["chauranve"], 95: ["pachanve"], 96: ["chhiyanve"], 97: ["sattanve"],
    98: ["atthanve"], 99: ["ninyanve", "ninnyanve"],
}
NUMBER_WORDS = {skeleton(w): float(n) for n, ws in _NUMBER_WORDS.items() for w in ws}
NUMBER_WORDS.update({skeleton(w): v for w, v in {
    "dedh": 1.5, "derh": 1.5, "dhai": 2.5, "dhaai": 2.5, "adhai": 2.5,
    "aadha": 0.5, "adha": 0.5, "half": 0.5, "pav": 0.25, "paav": 0.25,
}.items()})
MULTIPLIERS = {skeleton(w): v for w, v in {
    "sau": 100, "so": 100, "hundred": 100, "saw": 100,
    "hazaar": 1000, "hazar": 1000, "hajar": 1000, "hajaar": 1000, "thousand": 1000,
    "lakh": 100000, "lac": 100000,
}.items()}
MODIFIERS = {skeleton(w): v for w, v in {"saadhe": 0.5, "sade": 0.5, "sava": 0.25, "sawa": 0.25,
                                         "paune": -0.25}.items()}
# words that are also everyday Hindi ("daal do" = put it, "ke saath" = with)
AMBIGUOUS_NUMBERS = _sk_set(["do", "saath", "sath", "bara", "tera", "so", "saw"])

# --- Intent keywords ------------------------------------------------------
# Hindi/Hinglish first, then English, then Bengali, Assamese, Odia, Telugu, Tamil,
# Kannada, Gujarati, Marathi. Numbers in other languages come through as digits
# from speech recognition ("240 টাকা").
UDHAAR = _sk_set(["udhaar", "udhar", "udhari", "udhaari", "credit", "khate", "khata", "khaate",
                  "baad",
                  "ধার", "ধাৰ", "বাকিতে", "ଉଧାର", "అప్పు", "கடன்", "ಸಾಲ", "ઉધાર", "उधारी"])
WRITE_VERBS = _sk_set(["likh", "likho", "likhlo", "likhna", "likhiye", "jod", "jodo", "chadha",
                       "chadhao", "daalo", "add", "write", "note",
                       "লিখে", "লেখো", "লিখো", "লিখা", "ଲେଖ", "ଲେଖନ୍ତୁ", "రాయి", "రాయండి",
                       "எழுது", "எழுதுங்கள்", "ಬರೆ", "ಬರೆಯಿರಿ", "લખો", "લખી", "लिहा", "लिही"])
PAYMENT = _sk_set(["jama", "payment", "paid", "chukaya", "chuka", "chukta", "chukaye", "wapas",
                   "vapas", "lautaya", "lautaye", "bhugtan", "received", "mile", "mila",
                   "gave", "deposit", "deposited", "returned",
                   "জমা", "দিয়েছে", "দিলেন", "দিলে", "ଦେଲେ", "ଦେଇଛନ୍ତି", "ଜମା", "జమ",
                   "చెల్లించారు", "కట్టారు", "ఇచ్చారు", "கொடுத்தார்", "செலுத்தினார்", "வரவு",
                   "ಕೊಟ್ಟರು", "ಪಾವತಿಸಿದರು", "ಜಮೆ", "આપ્યા", "ચૂકવ્યા", "જમા", "दिले", "भरले"])
GAVE = _sk_set(["diye", "diya", "dia", "die", "diyo", "gaye", "bheje", "bheja"])
CASH = _sk_set(["cash", "nakad", "nagad", "nakd", "naqad", "nagdi", "upi", "gpay", "phonepe",
                "paytm", "online",
                "নগদ", "ନଗଦ", "నగదు", "ரொக்கம்", "ರೊಕ್ಕ", "ನಗದು", "રોકડ", "रोख"])
RESTOCK = _sk_set(["khatam", "khatm", "khtm", "khattam", "order", "mangwana", "mangwao", "mangao",
                   "mangvana", "mangana", "restock", "stock", "laana", "lana",
                   "finished", "over", "empty", "out",
                   "শেষ", "ଶେଷ", "ସରିଗଲା", "ସରିଯାଇଛି", "అయిపోయింది", "తీరిపోయింది",
                   "தீர்ந்துவிட்டது", "தீர்ந்தது", "ಖಾಲಿ", "ಮುಗಿದಿದೆ", "પૂરું", "ખતમ", "संपले",
                   "संपला"])
UNDO = _sk_set(["hatao", "hata", "hatado", "mitao", "mita", "delete", "undo", "remove", "nikalo",
                "nikal", "cancel",
                "মুছে", "মুছো", "ହଟାଅ", "ତୁଳିଦିଅ", "తీసేయి", "తొలగించు", "நீக்கு", "அழி",
                "ತೆಗೆ", "ಅಳಿಸು", "કાઢી", "હટાવો", "काढून", "खोडा"])
CORRECT = _sk_set(["galat", "galti", "sudhar", "sudharo", "badlo", "badal", "change", "correct",
                   "karo", "kar"])
CORRECT_STRONG = _sk_set(["galat", "galti", "sudhar", "sudharo", "badlo", "badal", "change",
                          "correct", "wrong", "mistake",
                          "ভুল", "ଭୁଲ", "తప్పు", "தப்பு", "தவறு", "ತಪ್ಪು", "ખોટું", "चूक", "चुकीचे"])
QUERY = _sk_set(["baaki", "baki", "bakaya", "kitna", "kitne", "hisaab", "hisab", "batao",
                 "bataiye", "bata", "balance", "total", "bikri", "sunao", "how", "much", "due", "owe",
                 "owes",
                 "বাকি", "বাকী", "কত", "কিমান", "ବାକି", "କେତେ", "ହିସାବ", "బాకీ", "ఎంత", "లెక్క",
                 "பாக்கி", "எவ்வளவு", "கணக்கு", "ಬಾಕಿ", "ಎಷ್ಟು", "ಲೆಕ್ಕ", "બાકી", "કેટલા",
                 "હિસાબ", "किती", "हिशोब"])
TODAY = _sk_set(["aaj", "today", "abhi",
                 "আজ", "আজকের", "আজি", "ଆଜି", "ఈరోజు", "இன்று", "ಇಂದು", "ಇವತ್ತು", "આજે"])
WHATSAPP = _sk_set(["whatsapp", "watsapp", "whatsap", "message", "msg", "sms", "reminder",
                    "yaad", "bhejo", "bhej", "bhejdo", "receipt", "rasid", "send",
                    "পাঠাও", "পঠিয়াই", "ପଠାଅ", "పంపు", "పంపండి", "அனுப்பு", "ಕಳುಹಿಸು",
                    "મોકલો", "पाठवा"])
YES = _sk_set(["haan", "ha", "haa", "han", "hanji", "haanji", "yes", "sahi", "theek", "thik",
               "ok", "okay", "bilkul", "zaroor", "jarur", "hmm", "yeah",
               "হ্যাঁ", "হ্যা", "হয়", "ହଁ", "ହଁ", "అవును", "ஆமாம்", "ஆமா", "ಹೌದು", "હા", "हो",
               "हाँ"])
NO = _sk_set(["nahi", "nahin", "nai", "na", "no", "mat", "cancel", "rehne", "rahne", "ruko",
              "galat", "না", "নহয়", "ନା", "ନାହିଁ", "కాదు", "వద్దు", "இல்லை", "வேண்டாம்",
              "ಇಲ್ಲ", "ಬೇಡ", "ના", "नाही", "नहीं"])
HONORIFICS = _sk_set(["ji", "jee", "bhai", "bhaiya", "bhaiyya", "didi", "bhabhi", "aunty", "uncle",
                      "sahab", "saab", "madam", "babu", "chacha", "kaka", "dada", "mausi"])
PARTICLES = _sk_set(["ka", "ki", "ke", "ne", "ko", "se"])
NAME_BEFORE = _sk_set(["for", "to", "from"])          # English: "credit for Mohan"

STOPWORDS = (UDHAAR | WRITE_VERBS | PAYMENT | GAVE | CASH | RESTOCK | UNDO | CORRECT | QUERY |
             TODAY | WHATSAPP | YES | NO | HONORIFICS | PARTICLES | RUPEE_WORDS |
             set(UNITS) | set(NUMBER_WORDS) | set(MULTIPLIERS) | set(ALIAS_TO_ITEM) |
             _sk_set(["excel", "pdf", "word", "report", "call", "phone", "powerpoint", "sheet",
                      "month", "mahine"]) |
             _sk_set(["aur", "and", "mein", "me", "main", "hai", "hain", "ho", "gaya", "gayi",
                      "kal", "lo", "le", "do", "de", "dena", "dijiye", "karo", "kar", "ye", "yeh",
                      "wo", "vo", "us", "iss", "is", "uska", "unka", "pe", "par", "liye", "tak",
                      "entry", "last", "pichhli", "aakhri", "wala", "wali", "naam", "please",
                      "bhi", "sab", "abhi", "ab", "to", "toh", "the", "a", "of", "for", "just",
                      "rupees", "from", "is", "it", "make", "please", "account", "his", "her",
                      "today", "and", "in"]))

# --- Connected apps: reports and calls ------------------------------------
EXPORT_KIND = {}
for kind, words in {
    "xlsx": ["excel", "eksel", "exel", "sheet", "spreadsheet", "xlsx", "एक्सेल", "এক্সেল", "ଏକ୍ସେଲ",
             "ఎక్సెల్", "எக்செல்", "ಎಕ್ಸೆಲ್", "એક્સેલ"],
    "pdf": ["pdf", "pidiyef", "पीडीएफ", "পিডিএফ", "ପିଡିଏଫ", "పీడీఎఫ్", "பிடிஎஃப்", "ಪಿಡಿಎಫ್", "પીડીએફ"],
    "docx": ["word", "doc", "docx", "document", "वर्ड", "ওয়ার্ড", "ୱାର୍ଡ", "వర్డ్", "வேர்ட்", "ವರ್ಡ್",
             "વર્ડ"],
    "pptx": ["powerpoint", "ppt", "pptx", "slides", "slide", "presentation", "पावरपॉइंट", "পাওয়ারপয়েন্ট",
             "పవర్పాయింట్", "பவர்பாயிண்ட்", "ಪವರ್‌ಪಾಯಿಂಟ್", "પાવરપોઈન્ટ"],
}.items():
    for w in _sk_set(words):
        EXPORT_KIND[w] = kind
REPORT_WORDS = _sk_set(["report", "riport", "रिपोर्ट", "রিপোর্ট", "ରିପୋର୍ଟ", "రిపోర్ట్", "அறிக்கை",
                        "ವರದಿ", "રિપોર્ટ", "अहवाल"])
MONTH_WORDS = _sk_set(["mahina", "mahine", "month", "monthly", "महीने", "মাসের", "মাহৰ", "ମାସ",
                       "నెల", "மாத", "ತಿಂಗಳ", "મહિના", "महिन्याचा"])
CALL = _sk_set(["call", "phone", "fon", "kol", "dial", "कॉल", "फोन", "ফোন", "কল", "ଫୋନ",
                "ఫోన్", "கால்", "போன்", "ಕರೆ", "ಫೋನ್", "ફોન", "कॉल करा"])
PAYMENT_SUMMARY = _sk_set(["payments", "upi", "bank", "online", "account", "paise", "पेमेंट",
                           "পেমেন্ট", "ପେମେଣ୍ଟ", "పేమెంట్", "பேமெண்ட்", "ಪಾವತಿ", "પેમેન્ટ", "summary"])

# --- Stock in + billing ---------------------------------------------------
BILL_WORDS = _sk_set(["bill", "billing", "बिल", "বিল", "ବିଲ", "బిల్లు", "బిల్", "பில்", "ಬಿಲ್", "બિલ"])
STOCK_IN = _sk_set(["aaya", "aayi", "aaye", "aagaya", "aagayi", "maal", "arrived", "delivered",
                    "delivery", "purchase", "purchased", "kharida", "kharidi", "kharide", "supply",
                    "inward", "आया", "आई", "आए", "माल", "এসেছে", "এল", "এসেছে", "আহিছে", "আহিল",
                    "ଆସିଲା", "ଆସିଛି", "వచ్చింది", "వచ్చాయి", "வந்தது", "வந்தன", "ಬಂದಿದೆ", "ಬಂತು",
                    "આવ્યો", "આવ્યું", "આવ્યા", "आला", "आले", "आली"])
FROM_WORDS = _sk_set(["se", "from", "theke", "থেকে", "ৰ পৰা", "ପାଖରୁ", "నుండి", "నుంచి",
                      "இருந்து", "ಇಂದ", "પાસેથી", "कडून"])
SUPPLIER_PAID = _sk_set(["diye", "diya", "de", "paid", "payment", "advance", "chukaye", "दिए",
                         "দিয়েছি", "দিলাম", "ଦେଲି", "ఇచ్చాను", "கொடுத்தேன்", "ಕೊಟ್ಟೆ", "આપ્યા",
                         "दिले"])
BILL_TOTAL = _sk_set(["bill", "kul", "total", "invoice", "maal", "ka", "worth", "मोट", "মোট",
                      "ମୋଟ", "మొత్తం", "மொத்தம்", "ಒಟ್ಟು", "કુલ", "एकूण"])
STOCK_ASK = _sk_set(["stock", "bacha", "bachi", "bache", "baki", "inventory", "kitna", "kitne",
                     "left", "remaining", "স্টক", "ସ୍ଟକ", "స్టాక్", "ஸ்டாக்", "ಸ್ಟಾಕ್", "સ્ટોક",
                     "स्टॉक", "शिल्लक"])
LOW_WORDS = _sk_set(["kam", "low", "khatam", "khatm", "short", "kami", "कम", "কম", "କମ", "తక్కువ",
                     "குறைவு", "ಕಡಿಮೆ", "ઓછો", "ओछा", "कमी"])
MODE_CASH = _sk_set(["cash", "nakad", "nagad", "nakd", "naqad", "नकद", "নগদ", "ନଗଦ", "నగదు",
                     "ரொக்கம்", "ನಗದು", "રોકડ", "रोख", "kesh", "kyash", "kaish", "कैश", "ক্যাশ",
                     "କ୍ୟାସ", "క్యాష్", "கேஷ்", "कॅश", "કેશ", "ಕ್ಯಾಶ್", "ক্যাশে", "ক্যাশত"])
MODE_UPI = _sk_set(["upi", "gpay", "phonepe", "paytm", "online", "qr", "scan", "bhim", "googlepay",
                    "यूपीआई", "ইউপিআই", "ୟୁପିଆଇ", "యూపీఐ", "யுபிஐ", "ಯುಪಿಐ", "યુપીઆઈ"])
MODE_CARD = _sk_set(["card", "kard", "debit", "swipe", "pos", "tap", "कार्ड", "কার্ড", "କାର୍ଡ",
                     "కార్డ్", "கார்டு", "ಕಾರ್ಡ್", "કાર્ડ"])
DONE_WORDS = _sk_set(["hogaya", "hogya", "ho", "gaya", "mil", "milgaya", "aagaya", "done",
                      "received", "approved", "success", "successful", "complete", "हो", "गया",
                      "মিলেছে", "হয়ে", "ହେଲା", "అయింది", "ஆச்சு", "ಆಯಿತು", "થઈ", "झाले"])

EXPIRY_WORDS = _sk_set(["expire", "expiry", "expiri", "expired", "mudat", "kharab", "date", "एक्सपायर",
                        "एक्सपायरी", "মেয়াদ", "এক্সপায়ার", "ମିଆଦ", "గడువు", "காலாவதி", "मुदत", "એક્સપાયર",
                        "ಅವಧಿ"])
SUPPLIER_WORDS = _sk_set(["supplier", "suppliers", "vendor", "wholesaler", "agency", "सप्लायर",
                          "সাপ্লায়ার", "ସପ୍ଲାୟର", "సప్లయర్", "சப்ளையர்", "पुरवठादार", "સપ્લાયર", "ಸರಬರಾಜುದಾರ"])
