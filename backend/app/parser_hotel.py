"""Hotel and multi-business commands, in any of the 11 languages.

"Room 101 mein Amit Kumar ka check-in, 2 raat, advance 1000"   -> hotel_checkin
"Room 101 mein 2 chai aur laundry 300"                        -> hotel_service
"Room 101 checkout"                                            -> hotel_checkout
"Sea View mein aaj kitne check-in hue?" / "kaun ruka hai?"     -> hotel_report
"Room 101 ka bill kitna hua?"                                  -> hotel_room
"Sab business ka aaj ka total batao"                           -> business_summary
"""
import re

from .parser_rules import number_spans
from .translit import skeleton, to_roman, tokenize
from .vocab import HONORIFICS, STOPWORDS, _sk_set

ROOM = _sk_set(["room", "rum", "kamra", "kamre", "kamara", "कमरा", "कमरे", "रूम", "রুম", "ঘর",
                "କୋଠରୀ", "ରୁମ", "గది", "రూమ్", "அறை", "ரூம்", "खोली", "રૂમ", "ಕೊಠಡಿ", "ರೂಮ್"])
NIGHTS = _sk_set(["raat", "raaten", "raat", "night", "nights", "din", "days", "day", "रात", "दिन",
                  "রাত", "দিন", "ରାତି", "ଦିନ", "రాత్రి", "రోజులు", "இரவு", "நாள்", "रात्र", "રાત",
                  "દિવસ", "ರಾತ್ರಿ", "ದಿನ"])
ADVANCE = _sk_set(["advance", "adwans", "advans", "booking", "एडवांस", "अग्रिम", "অ্যাডভান্স", "অগ্রিম",
                   "ଆଡଭାନ୍ସ", "అడ్వాన్స్", "அட்வான்ஸ்", "आगाऊ", "એડવાન્સ", "ಮುಂಗಡ", "ಅಡ್ವಾನ್ಸ್"])
STAYING = _sk_set(["kaun", "ruka", "ruke", "rukhe", "staying", "guest", "guests", "mehmaan",
                   "occupied", "bhare", "खाली", "कौन", "रुके", "কে", "কারা", "আছেন", "କିଏ", "ఎవరు",
                   "யார்", "कोण", "કોણ", "ಯಾರು"])
SERVICE_ASK = _sk_set(["service", "services", "seva", "sevayen", "सेवा", "सर्विस", "সার্ভিস", "পরিষেবা",
                       "ସେବା", "సేవ", "சேவை", "सेवा", "સેવા", "ಸೇವೆ"])
PAY_ASK = _sk_set(["payment", "pay", "paid", "kaise", "mode", "kaisa", "कैसे", "পেমেন্ট", "কীভাবে",
                   "ପେମେଣ୍ଟ", "ఎలా", "எப்படி", "कसे", "કેવી", "ಹೇಗೆ"])
ALL_BIZ = _sk_set(["sab", "saare", "sare", "sabhi", "all", "every", "har", "business", "dhandha",
                   "dukaan", "dukaanon", "hotels", "सब", "सारे", "সব", "ସବୁ", "అన్ని", "எல்லா", "सर्व",
                   "બધા", "ಎಲ್ಲಾ"])
HOTEL_WORDS = _sk_set(["hotel", "hotal", "lodge", "होटल", "লজ", "হোটেল", "ହୋଟେଲ", "హోటల్", "ஹோட்டல்",
                       "हॉटेल", "હોટલ", "ಹೋಟೆಲ್"])
SALES = _sk_set(["total", "kamai", "kamaai", "bikri", "sales", "sale", "income", "earning",
                 "कमाई", "बिक्री", "আয়", "বিক্রি", "ବିକ୍ରି", "అమ్మకం", "விற்பனை", "विक्री", "વેચાણ", "ಮಾರಾಟ"])

# hotel services: spoken word -> product name in the hotel's list
SERVICE_ALIASES = {
    "Tea": ["chai", "tea", "चाय", "চা", "ଚା", "టీ", "டீ", "चहा", "ચા", "ಟೀ"],
    "Coffee": ["coffee", "kofi", "कॉफी", "কফি", "କଫି", "కాఫీ", "காபி", "કોફી", "ಕಾಫಿ"],
    "Breakfast": ["breakfast", "nashta", "naashta", "नाश्ता", "নাস্তা", "জলখাবার", "ଜଳଖିଆ", "టిఫిన్",
                  "சிற்றுண்டி", "न्याहारी", "નાસ્તો", "ತಿಂಡಿ"],
    "Meal Thali": ["thali", "khana", "khaana", "lunch", "dinner", "meal", "खाना", "थाली", "খাবার",
                   "ଖାଦ୍ୟ", "భోజనం", "சாப்பாடு", "जेवण", "જમવાનું", "ಊಟ"],
    "Laundry": ["laundry", "londri", "dhulai", "dhobi", "kapde", "लॉन्ड्री", "धुलाई", "লন্ড্রি", "ধোলাই",
                "ଲଣ୍ଡ୍ରି", "లాండ్రీ", "சலவை", "धुलाई", "લોન્ડ્રી", "ಲಾಂಡ್ರಿ"],
    "Mineral Water": ["pani", "paani", "water", "bisleri", "पानी", "জল", "ପାଣି", "నీళ్ళు", "தண்ணீர்",
                      "पाणी", "પાણી", "ನೀರು"],
    "Spa": ["spa", "massage", "maalish", "मसाज", "स्पा", "স্পা", "ମସାଜ", "స్పా", "ஸ்பா", "મસાજ", "ಸ್ಪಾ"],
    "Taxi": ["taxi", "cab", "gaadi", "टैक्सी", "ট্যাক্সি", "ଟ୍ୟାକ୍ସି", "టాక్సీ", "டாக்ஸி", "ટેક્સી", "ಟ್ಯಾಕ್ಸಿ"],
}
_SERVICE_BY_SK = {skeleton(to_roman(w)): name for name, ws in SERVICE_ALIASES.items() for w in ws}

_HOTEL_STOP = _sk_set(["mein", "me", "main", "ka", "ki", "ke", "ko", "naam", "name", "guest", "aur",
                       "and", "number", "no", "hai", "hain", "karo", "kardo", "kar", "do", "de",
                       "liye", "hua", "hue", "hui", "ho", "gaya", "per", "rate", "rupaye", "rs",
                       "check", "in", "out", "chek", "aut", "checkin", "checkout", "for", "with",
                       "mr", "mrs", "ms", "sir", "jodo", "add", "lagao", "likho", "bhejo"])

_CHECKIN_RE = re.compile(r"(che?c?k|sek)[-]?(in|ain|inn)(?!\w*aut)")
_CHECKOUT_RE = re.compile(r"(che?c?k|sek)[-]?(a+ut|out)")


def _joined(sks: list[str]) -> str:
    return "".join(sks)


def _room_number(tokens, sks, spans) -> tuple[str | None, int | None]:
    """The number spoken right after (or before) the word room: 'room 101', '101 number kamra'."""
    for i, s in enumerate(sks):
        if s in ROOM:
            for a, b, v in spans:
                if a in (i + 1, i + 2) or b == i:
                    return str(int(v)), a
    for a, b, v in spans:                    # "101 checkout" without the word room
        if 100 <= v <= 9999 and float(v).is_integer():
            return str(int(v)), a
    return None, None


def _near(spans, sks, words, skip_start=None, keyword_first=True) -> float | None:
    """Number tied to a keyword. 'advance 5000' has the keyword first; '2 raat' has it after."""
    before = lambda a, b: a > 0 and sks[a - 1] in words
    after = lambda a, b: b < len(sks) and sks[b] in words
    for test in ((before, after) if keyword_first else (after, before)):
        for a, b, v in spans:
            if a != skip_start and test(a, b):
                return v
    return None


def _guest(tokens, sks, used: set[int]) -> str | None:
    words = []
    for i, (t, s) in enumerate(zip(tokens, sks)):
        if i in used or t.isdigit() or s in STOPWORDS or s in _HOTEL_STOP or s in ROOM or s in NIGHTS \
                or s in ADVANCE or s in HONORIFICS or s in _SERVICE_BY_SK or len(s) < 2:
            continue
        if _CHECKIN_RE.search(s) or _CHECKOUT_RE.search(s):
            continue
        words.append(t if not t.isascii() else t.title())
    return " ".join(words[:3]) or None


def parse_hotel(text: str, business_names: list[str]) -> dict | None:
    """Returns a dict for hotel / owner commands, or None if this isn't one."""
    tokens = tokenize(text)
    sks = [skeleton(to_roman(t)) for t in tokens]
    S = set(sks)
    joined = _joined(sks)
    spans = number_spans(tokens)
    room, room_at = _room_number(tokens, sks, spans)
    has_room_word = bool(S & ROOM)
    is_in = bool(_CHECKIN_RE.search(joined)) and not _CHECKOUT_RE.search(joined)
    is_out = bool(_CHECKOUT_RE.search(joined))
    asks = bool(S & _sk_set(["kitne", "kitna", "kitni", "batao", "bataiye", "how", "many", "much",
                             "kya", "what", "list", "dikhao", "show", "कितने", "कितना", "बताओ", "কত",
                             "କେତେ", "ఎన్ని", "எத்தனை", "किती", "કેટલા", "ಎಷ್ಟು"]))
    biz = None
    low = to_roman(text).lower()
    for name in business_names:
        parts = [p for p in name.lower().split() if len(p) > 2
                 and p not in ("hotel", "store", "shop", "bolkhata", "the", "and")]
        if parts and all(p in low for p in parts):
            biz = name
            break

    # owner: all businesses together
    if S & ALL_BIZ and S & SALES and not room:
        return {"intent": "business_summary"}

    if is_in and not asks and room:
        used = {room_at} if room_at is not None else set()
        nights = _near(spans, sks, NIGHTS, room_at, keyword_first=False)
        if nights and nights > 60:
            nights = None
        advance = _near(spans, sks, ADVANCE, room_at)
        for a, b, v in spans:
            if v in (nights, advance) or a == room_at:
                used.update(range(a, b))
        rate = None
        for a, b, v in spans:
            if a not in used and v >= 300 and v not in (nights, advance):
                rate = v
                used.update(range(a, b))
        mode = None
        from .vocab import MODE_CARD, MODE_CASH, MODE_UPI
        if advance:
            mode = "upi" if S & MODE_UPI else "card" if S & MODE_CARD else "cash" if S & MODE_CASH else "cash"
        return {"intent": "hotel_checkin", "room": room, "guest": _guest(tokens, sks, used),
                "nights": int(nights) if nights else 1, "advance": advance or 0,
                "advance_mode": mode, "rate": rate, "business": biz}
    if is_out and not asks and room:
        return {"intent": "hotel_checkout", "room": room, "business": biz}

    services = []
    if room and has_room_word and not asks:
        used = {room_at}
        for i, s in enumerate(sks):
            name = _SERVICE_BY_SK.get(s)
            if not name:
                continue
            qty, amount = 1.0, None
            for a, b, v in spans:
                if a == room_at:
                    continue
                if b == i:                        # "2 chai"
                    qty = v
                elif a == i + 1 or a == i + 2:    # "laundry 300"
                    amount = v
            services.append({"name": name, "qty": qty, "amount": amount})
        if services:
            return {"intent": "hotel_service", "room": room, "services": services, "business": biz}

    if room and has_room_word and (asks or S & _sk_set(["bill", "hisaab", "status"])):
        return {"intent": "hotel_room", "room": room, "business": biz}

    ctx = biz or S & HOTEL_WORDS or has_room_word
    hotelish = is_in or is_out or (S & STAYING and ctx) or (
        ctx and (S & SERVICE_ASK or (S & PAY_ASK and asks) or S & STAYING))
    if hotelish or (is_in or is_out) and asks:
        what = ("checkins" if is_in else "checkouts" if is_out and not S & PAY_ASK else
                "payments" if S & PAY_ASK else "services" if S & SERVICE_ASK else
                "staying" if S & STAYING else "all")
        if is_out and S & PAY_ASK:
            what = "payments"
        return {"intent": "hotel_report", "what": what, "business": biz}
    if S & SERVICE_ASK and asks and (S & _sk_set(["hotel", "होटल", "হোটেল", "ହୋଟେଲ", "హోటల్",
                                                    "ஹோட்டல்", "हॉटेल", "હોટલ", "ಹೋಟೆಲ್"]) or biz):
        return {"intent": "hotel_report", "what": "services", "business": biz}
    return None
